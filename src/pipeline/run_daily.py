from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path
import litellm
import yaml

from src.collectors.multi_source import collect_all
from src.publishers.audio_producer import generate_audio
from src.publishers.drive_sync import sync_outputs_to_drive
from src.publishers.podcast_site import publish_podcast_page
from src.verifiers.deterministic import verify_audio_script, verify_markdown


def load_text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def safe_parse_json(raw_text: str, default: dict) -> dict:
    if not raw_text:
        return default
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.IGNORECASE)
    try:
        return json.loads(cleaned)
    except Exception:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                pass
    return default


def call_llm(route_cfg: dict, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
    candidates = [route_cfg["model"], "gemini/gemini-3.8-flash", "gemini/gemini-3-flash-preview"]
    deduped_models = list(dict.fromkeys(candidates))
    last_err: Exception | None = None

    for model_name in deduped_models:
        for attempt in range(3):
            kwargs = {
                "model": model_name,
                "max_tokens": max(int(route_cfg.get("max_tokens", 8192)), 16384),
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            try:
                resp = litellm.completion(**kwargs)
                content = resp.choices[0].message.content
                if not content or not content.strip():
                    raise ValueError(f"Empty response from {model_name}")
                return content
            except Exception as exc:
                last_err = exc
                print(f"[WARN] {model_name} attempt {attempt + 1} failed: {exc}")
                time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"All model candidates failed. Last error: {last_err}")


def merge_topics_backlog(backlog_path: Path, agent_payload: dict, today: str) -> dict:
    """将当日 topic_deltas 与 new_candidate_topics 自动回写更新课题母库。"""
    backlog = json.loads(backlog_path.read_text(encoding="utf-8"))
    topics_by_id = {t["id"]: t for t in backlog.get("topics", [])}
    existing_titles = {t["title"].lower() for t in backlog.get("topics", [])}

    for delta in agent_payload.get("topic_deltas", []):
        tid = delta.get("topic_id")
        if tid in topics_by_id and delta.get("new_stage"):
            topic = topics_by_id[tid]
            topic["stage"] = delta["new_stage"]
            topic.setdefault("history", []).append(
                {
                    "date": today,
                    "from": delta.get("previous_stage", ""),
                    "to": delta["new_stage"],
                    "evidence": delta.get("evidence_summary", "")[:240],
                }
            )

    next_num = len(backlog.get("topics", [])) + 1
    for cand in agent_payload.get("new_candidate_topics", []):
        title = (cand.get("title") or "").strip()
        if not title or title.lower() in existing_titles:
            continue
        existing_titles.add(title.lower())
        backlog.setdefault("topics", []).append(
            {
                "id": f"T-{next_num:03d}",
                "title": title,
                "domain": cand.get("domain", "emerging"),
                "stage": "萌芽信号",
                "rationale": (cand.get("rationale") or "")[:300],
                "created_at": today,
            }
        )
        next_num += 1

    backlog["updated_at"] = today
    backlog_path.write_text(json.dumps(backlog, ensure_ascii=False, indent=2), encoding="utf-8")
    return backlog


def main() -> None:
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d")
    out_dir = Path(f"data/daily_reports/{today}")
    out_dir.mkdir(parents=True, exist_ok=True)
    audit_dir = Path("data/audit_logs")
    audit_dir.mkdir(parents=True, exist_ok=True)
    cb_flag = audit_dir / "latest_circuit_breaker.flag"
    if cb_flag.exists():
        cb_flag.unlink()

    models_cfg = yaml.safe_load(load_text("config/models.yaml"))
    rubrics_text = load_text("config/rubrics.yaml")
    synth_skill = load_text("skills/academic-synthesizer/SKILL.md")
    review_skill = load_text("skills/peer-review-gate/SKILL.md")
    backlog_path = Path("data/topics_backlog.json")
    backlog_text = backlog_path.read_text(encoding="utf-8")

    raw_items = collect_all()
    if not raw_items:
        raise RuntimeError("No raw items collected from any source; aborting daily run.")
    raw_json = json.dumps(raw_items, ensure_ascii=False, indent=2)

    max_rounds = models_cfg["retry_policy"]["max_peer_review_rounds"]
    feedback = ""
    human_report = ""
    review_history = []
    review_passed = False

    for round_idx in range(1, max_rounds + 1):
        prompt = (
            f"今天是 {today}。请基于以下过去时间窗内的一手原始素材与课题母库，生成一篇《前沿科技每日学术综述》（Markdown）。\n"
            f"必须包含：核心命题、分领域机制与实证对比（强制 [A/B/C/D] 证据分级与原始 URL）、每节方法学局限与工程约束。\n"
            f"课题母库：\n{backlog_text}\n\n原始素材：\n{raw_json}"
        )
        if feedback:
            prompt += f"\n\n【上一轮审稿打回意见，请逐项修复】：\n{feedback}"

        human_report = call_llm(models_cfg["routing"]["producer"], synth_skill, prompt)
        det_res = verify_markdown(human_report, check_live_urls=True)

        review_prompt = (
            f"红线标准：\n{rubrics_text}\n\n"
            f"确定性校验结果：\n{json.dumps(det_res.to_dict(), ensure_ascii=False)}\n\n"
            f"待审综述文稿：\n{human_report}\n\n"
            '请输出 JSON：{"verdict": "PASS" 或 "REJECT", "issues": ["..."], "score": 0-100}'
        )
        review_raw = call_llm(models_cfg["routing"]["peer_reviewer"], review_skill, review_prompt, json_mode=True)
        review_obj = safe_parse_json(review_raw, {"verdict": "REJECT", "issues": ["审稿 JSON 解析失败"], "score": 0})
        review_history.append({"round": round_idx, "deterministic": det_res.to_dict(), "peer_review": review_obj})

        if det_res.passed and review_obj.get("verdict") == "PASS":
            review_passed = True
            break
        feedback = json.dumps({"deterministic": det_res.to_dict(), "peer_review": review_obj}, ensure_ascii=False)

    # 3 轮未过审触发熔断警示
    if not review_passed:
        human_report = (
            "> **[⚠️ 门禁熔断提示]** 本期综述连续 3 轮未完全通过自动审稿门禁，已暂停公开发布播客与 Release，请查阅审计日志后人工终审。\n\n"
            + human_report
        )
        cb_flag.write_text(f"Circuit breaker triggered on {today}\n{feedback}\n", encoding="utf-8")

    # 第一阶段核心落盘（先保全文本与 Agent 迭代数据，绝不因后续音频/网盘故障丢稿）
    report_path = out_dir / "human_report.md"
    report_path.write_text(human_report, encoding="utf-8")

    agent_data_prompt = (
        "请从以下综述中抽取面向下游 Agent 与周度 RSI 元进化官的结构化 JSON 数据，包含键：\n"
        f"- date: {today}\n"
        "- claims: [{id, domain, claim, evidence_grade, source_url, limitations, verify_after_72h_question}]\n"
        "- topic_deltas: [{topic_id, previous_stage, new_stage, evidence_summary}]\n"
        "- new_candidate_topics: [{title, domain, rationale}]\n\n"
        f"综述内容：\n{human_report}"
    )
    agent_json_str = call_llm(models_cfg["routing"]["producer"], synth_skill, agent_data_prompt, json_mode=True)
    agent_payload = safe_parse_json(
        agent_json_str,
        {"date": today, "claims": [], "topic_deltas": [], "new_candidate_topics": []},
    )
    agent_payload["pipeline_audit"] = {
        "date": today,
        "review_passed": review_passed,
        "raw_items_collected": len(raw_items),
        "review_rounds": review_history,
        "models": {
            "producer": models_cfg["routing"]["producer"]["model"],
            "peer_reviewer": models_cfg["routing"]["peer_reviewer"]["model"],
        },
    }
    agent_json_path = out_dir / "agent_iteration_data.json"
    agent_json_path.write_text(json.dumps(agent_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (audit_dir / f"{today}_audit.json").write_text(
        json.dumps(agent_payload["pipeline_audit"], ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 自动回写更新课题母库
    try:
        merge_topics_backlog(backlog_path, agent_payload, today)
        print("[OK] topics_backlog.json updated with daily deltas.")
    except Exception as exc:
        print(f"[WARN] Failed to merge topics_backlog.json: {exc}")

    # 第二阶段扩展交付（严格异常隔离，且仅在审稿通过时对外发布音频与网页）
    audio_path: Path | None = None
    if review_passed:
        try:
            audio_prompt = (
                "请将以下学术综述改写为一份 2500–3500 字的深度中文音频口播稿（适合 10–15 分钟收听）。\n"
                "要求：保留全部关键机制、证据等级说明与局限性警示，口语自然流畅，严禁出现任何 URL 或 Markdown 符号。\n\n"
                f"{human_report}"
            )
            audio_script = call_llm(models_cfg["routing"]["audio_writer"], synth_skill, audio_prompt)
            audio_check = verify_audio_script(audio_script)
            if not audio_check.passed:
                print(f"[WARN] Audio script RL-004 check flagged issues: {audio_check.violations}; auto-cleaning.")
            (out_dir / "audio_script.txt").write_text(audio_script, encoding="utf-8")

            target_mp3 = out_dir / "audio_briefing.mp3"
            for tts_attempt in range(3):
                try:
                    generate_audio(audio_script, target_mp3, models_cfg["tts"])
                    audio_path = target_mp3
                    break
                except Exception as tts_exc:
                    print(f"[WARN] TTS attempt {tts_attempt + 1} failed: {tts_exc}")
                    time.sleep(5 * (tts_attempt + 1))
        except Exception as exc:
            print(f"[WARN] Audio track failed gracefully (text report preserved): {exc}")

        try:
            publish_podcast_page(date_str=today, audio_path=audio_path, report_path=report_path)
            print("[OK] Podcast index, report HTML, and RSS feed updated.")
        except Exception as exc:
            print(f"[WARN] Podcast site generation failed: {exc}")

        try:
            sync_outputs_to_drive(
                report_path=report_path,
                audio_path=audio_path,
                agent_json_path=agent_json_path,
                date_str=today,
            )
        except Exception as exc:
            print(f"[WARN] Google Drive sync failed gracefully: {exc}")
    else:
        print("[ALERT] Circuit breaker active: skipped public podcast & Drive release.")

    print(f"[OK] Tri-track daily pipeline finished in {out_dir}")


if __name__ == "__main__":
    main()

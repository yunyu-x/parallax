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
from src.verifiers.deterministic import verify_markdown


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


def main() -> None:
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d")
    out_dir = Path(f"data/daily_reports/{today}")
    out_dir.mkdir(parents=True, exist_ok=True)

    models_cfg = yaml.safe_load(load_text("config/models.yaml"))
    rubrics_text = load_text("config/rubrics.yaml")
    synth_skill = load_text("skills/academic-synthesizer/SKILL.md")
    review_skill = load_text("skills/peer-review-gate/SKILL.md")
    backlog_text = load_text("data/topics_backlog.json")

    raw_items = collect_all()
    raw_json = json.dumps(raw_items[:40], ensure_ascii=False, indent=2)

    max_rounds = models_cfg["retry_policy"]["max_peer_review_rounds"]
    feedback = ""
    human_report = ""
    review_history = []

    for round_idx in range(1, max_rounds + 1):
        prompt = (
            f"今天是 {today}。请基于以下过去48小时一手原始素材与课题母库，生成一篇《前沿科技每日学术综述》（Markdown）。\n"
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
            break
        feedback = json.dumps({"deterministic": det_res.to_dict(), "peer_review": review_obj}, ensure_ascii=False)

    (out_dir / "human_report.md").write_text(human_report, encoding="utf-8")

    audio_prompt = (
        "请将以下学术综述改写为一份 2500–3500 字的深度中文音频口播稿（适合 10–15 分钟收听）。\n"
        "要求：保留全部关键机制、证据等级说明与局限性警示，口语自然流畅，严禁出现任何 URL 或 Markdown 符号。\n\n"
        f"{human_report}"
    )
    audio_script = call_llm(models_cfg["routing"]["audio_writer"], synth_skill, audio_prompt)
    (out_dir / "audio_script.txt").write_text(audio_script, encoding="utf-8")
    generate_audio(audio_script, out_dir / "audio_briefing.mp3", models_cfg["tts"])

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
        "raw_items_collected": len(raw_items),
        "review_rounds": review_history,
        "models": {
            "producer": models_cfg["routing"]["producer"]["model"],
            "peer_reviewer": models_cfg["routing"]["peer_reviewer"]["model"],
        },
    }
    (out_dir / "agent_iteration_data.json").write_text(
        json.dumps(agent_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    audit_dir = Path("data/audit_logs")
    audit_dir.mkdir(parents=True, exist_ok=True)
    (audit_dir / f"{today}_audit.json").write_text(
        json.dumps(agent_payload["pipeline_audit"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    sync_outputs_to_drive(
        report_path=out_dir / "human_report.md",
        audio_path=out_dir / "audio_briefing.mp3",
        agent_json_path=out_dir / "agent_iteration_data.json",
        date_str=today,
    )
    print(f"[OK] Tri-track daily outputs generated in {out_dir}")


if __name__ == "__main__":
    main()

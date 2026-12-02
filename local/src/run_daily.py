#!/usr/bin/env python3
"""Parallax local daily pipeline (deterministic spine).

The editorial plan (which items become deep segments, the main question) is
prepared by the daily agent from the collected pool + project memory, and
handed in as plan.json. This script runs every mechanical stage with hard
gates; any gate failure stops the run and nothing is published.

Stages: quota -> collect -> generate segments (agy-run, Gemini Hydrogen,
explicit model, no fallback) -> deterministic verify -> heterogeneous
review (agy-run, Claude Sonnet) -> adjudication file must say PASS ->
TTS (sentence turns) -> audio QC hook -> publish (docs, 7-day audio) ->
memory writeback (sources, anchors, topics, usage).
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "src"))
import memory_store as ms          # noqa: E402
import quota                        # noqa: E402
import verify_deterministic as vd   # noqa: E402

CST = timezone(timedelta(hours=8))
AGY = str(Path.home() / ".local" / "bin" / "agy-run")
PROMPTS = BASE / "prompts"


def yesterday() -> str:
    return (datetime.now(CST) - timedelta(days=1)).strftime("%Y-%m-%d")


def agy(prompt: str, model: str, timeout="10m") -> str:
    r = subprocess.run([AGY, prompt, "--model", model, "--no-fallback",
                        "--print-timeout", timeout],
                       capture_output=True, text=True, timeout=1500)
    if r.returncode != 0:
        raise RuntimeError(f"agy {model} failed: {r.stderr[-400:]}")
    return r.stdout


def render(template: str, **kw) -> str:
    return (PROMPTS / template).read_text(encoding="utf-8").format(**kw)


def run(date_str: str, plan: dict, workdir: Path) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    pools = quota.read_pools()
    tier = quota.decide_tier(pools)
    quota.log_usage({"event": "run_start", "date": date_str, "tier": tier})
    if tier["tier"] == "skip":
        return {"status": "skipped_quota", "tier": tier}

    pack_text = plan["source_pack_text"]
    (workdir / "source_pack.txt").write_text(pack_text, encoding="utf-8")
    anchors = ms.due_anchors(date_str)
    anchor_block = ("回访到期锚点并逐条给出结论：\n" + "\n".join(
        f"- （{a['from_episode']}期）{a['claim']}" for a in anchors)
        if anchors else "本期无到期锚点，用一句话说明即可。")

    parts = []
    specs = [("gen_open_map.txt", "gemini-4-hydrogen-medium",
              dict(main_question=plan["main_question"],
                   map_n=len(plan["map_items"]),
                   word_lo=850, word_hi=1050, source_pack=pack_text))]
    for topic in plan["deep_topics"][: tier["deep_segments"]]:
        specs.append(("gen_deep.txt", "gemini-4-hydrogen-high",
                      dict(topic=topic, word_lo=1300, word_hi=1500,
                           source_pack=pack_text)))
    specs.append(("gen_close.txt", "gemini-4-hydrogen-medium",
                  dict(word_lo=750, word_hi=950, source_pack=pack_text,
                       anchor_block=anchor_block)))
    for i, (tpl, model, kw) in enumerate(specs, 1):
        out = agy(render(tpl, **kw), model)
        (workdir / f"part{i}.txt").write_text(out, encoding="utf-8")
        parts.append(out.strip())
        quota.log_usage({"event": "generate", "date": date_str,
                         "part": i, "model": model})

    script = "\n\n".join(parts)
    script_path = workdir / "script.txt"
    script_path.write_text(script, encoding="utf-8")

    det = vd.verify(script_path, workdir / "source_pack.txt",
                    tier_c_claims=plan.get("tier_c_claims", []))
    (workdir / "verify.json").write_text(
        json.dumps(det, ensure_ascii=False, indent=2), encoding="utf-8")
    if not det["pass"]:
        return {"status": "blocked_deterministic", "issues": det["issues"]}

    # Humanize pass (Humanizer-zh rules + spoken-style additions): the
    # reviewer must see the final wording listeners will hear, so this runs
    # BEFORE review, and deterministic verify re-runs on the result.
    human = agy(render("humanize.txt", script=script), "claude-sonnet-4-6")
    human = human.replace("**", "").replace("---", "").strip()
    (workdir / "script_raw.txt").write_text(script, encoding="utf-8")
    script_path.write_text(human, encoding="utf-8")
    script = human
    quota.log_usage({"event": "humanize", "date": date_str,
                     "model": "claude-sonnet-4-6"})
    det2 = vd.verify(script_path, workdir / "source_pack.txt",
                     tier_c_claims=plan.get("tier_c_claims", []))
    (workdir / "verify_after_humanize.json").write_text(
        json.dumps(det2, ensure_ascii=False, indent=2), encoding="utf-8")
    if not det2["pass"]:
        return {"status": "blocked_humanize_verify", "issues": det2["issues"]}

    review_raw = agy(render("review.txt", source_pack=pack_text,
                            script=script), "claude-sonnet-4-6")
    (workdir / "review_raw.txt").write_text(review_raw, encoding="utf-8")
    quota.log_usage({"event": "review", "date": date_str,
                     "model": "claude-sonnet-4-6"})
    return {"status": "awaiting_adjudication", "date": date_str,
            "script": str(script_path),
            "note": "Agent adjudicates review findings against the source "
                    "pack, fixes or clears each, writes adjudication.json "
                    "with verdict PASS, then calls finalize()."}


def finalize(date_str: str, workdir: Path, docs_dir: Path) -> dict:
    """After adjudication PASS: TTS -> QC hook -> publish -> memory."""
    import publish as pub
    import tts_local
    adj = json.loads((workdir / "adjudication.json").read_text(encoding="utf-8"))
    if adj.get("verdict") != "PASS":
        return {"status": "blocked_review"}
    script = (workdir / "script.txt").read_text(encoding="utf-8")
    audio = workdir / "audio_raw.mp3"
    info = tts_local.synthesize(script, audio, workdir)
    site_mp3 = workdir / "audio_briefing.mp3"
    tts_local.to_site_mp3(audio, site_mp3)
    report = (workdir / "report.md").read_text(encoding="utf-8") \
        if (workdir / "report.md").exists() else script
    plan_f = workdir / "plan.json"
    overview_md = ""
    if plan_f.exists():
        overview_md = json.loads(plan_f.read_text(encoding="utf-8")).get("overview_md", "")
    pub.publish(date_str, site_mp3, report, docs_dir, overview_md=overview_md)
    for claim in adj.get("new_anchors", []):
        ms.add_anchor(claim, date_str)
    quota.log_usage({"event": "published", "date": date_str, **info})
    return {"status": "published", **info}


if __name__ == "__main__":
    plan = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    result = run(sys.argv[1], plan, BASE / "archive" / sys.argv[1])
    print(json.dumps(result, ensure_ascii=False, indent=2))

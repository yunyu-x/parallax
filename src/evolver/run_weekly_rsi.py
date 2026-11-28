from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
import litellm
import yaml


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()

    models_cfg = yaml.safe_load(Path("config/models.yaml").read_text(encoding="utf-8"))
    evolver_skill = Path("skills/rsi-meta-evolver/SKILL.md").read_text(encoding="utf-8")

    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=args.days)
    audit_files = sorted(Path("data/audit_logs").glob("*_audit.json"))
    recent_audits = []
    for f in audit_files[-args.days :]:
        recent_audits.append({"file": f.name, "content": json.loads(f.read_text(encoding="utf-8"))})

    prompt = (
        f"以下是过去 {args.days} 天的系统审稿拦截日志与信源表现（截至 {cutoff.strftime('%Y-%m-%d')}）：\n"
        f"{json.dumps(recent_audits, ensure_ascii=False, indent=2)}\n\n"
        f"请输出本周《RSI 元进化诊断与 PR 修改提案》（Markdown），明确指出：\n"
        f"1. L1 信源池淘汰/新增建议\n2. L2 综述 Skill 需修补的指令\n3. L3 需新增的审稿红线与回归测试用例。"
    )
    resp = litellm.completion(
        model=models_cfg["routing"]["meta_evolver"]["model"],
        temperature=0.1,
        messages=[
            {"role": "system", "content": evolver_skill},
            {"role": "user", "content": prompt},
        ],
    )
    proposal = resp.choices[0].message.content
    out_path = Path("data/audit_logs/latest_rsi_proposal.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(proposal, encoding="utf-8")
    print(f"[OK] Weekly RSI proposal written to {out_path}")


if __name__ == "__main__":
    main()

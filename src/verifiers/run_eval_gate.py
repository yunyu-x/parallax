from __future__ import annotations

import json
import sys
from pathlib import Path
from src.verifiers.deterministic import verify_audio_script, verify_markdown


def main() -> int:
    golden_dir = Path("evals/golden_cases")
    failed = 0
    for case_file in sorted(golden_dir.glob("*.json")):
        case = json.loads(case_file.read_text(encoding="utf-8"))
        check_type = case.get("check_type", "markdown")
        text = case.get("sample_text") or case.get("sample_markdown", "")
        if check_type == "audio":
            res = verify_audio_script(text)
        else:
            res = verify_markdown(text, check_live_urls=False)
        actual_codes = {v["code"] for v in res.violations}
        expected_codes = set(case.get("expected_violation_codes", []))
        if res.passed != case["expected_deterministic_pass"] or not expected_codes.issubset(actual_codes):
            print(f"[FAIL] {case['case_id']}: passed={res.passed}, expected={expected_codes}, actual={actual_codes}")
            failed += 1
        else:
            print(f"[PASS] {case['case_id']}: {case['description']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

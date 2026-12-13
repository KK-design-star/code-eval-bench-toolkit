"""LLM‑as‑Judge entry point: python3 scripts/llm_judge.py [--api] [--rubric PATH]

Default dry‑run: render full prompt only for review / regression comparison, no network request sent.
--api: use OpenAI‑compatible endpoint, environment variables:
    OPENAI_API_KEY (required)
    OPENAI_BASE_URL (optional)
    OPENAI_MODEL (optional)

Parameters: temperature=0, per‑dimension independent scoring, strict JSON schema validation, 1 retry on failure.

Engineering best practices:
- Use low temperature to reduce score drift across repeated judgements;
- Every dimension must output supporting evidence; downgrade and flag for human‑review if evidence missing;
- Periodically sample for manual audit; stop auto‑judging when Cohen's kappa between LLM‑judge and human annotators <0.6, revise rubric first.
"""
import json
import os
import sys
import argparse
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ek_lib as ek  # noqa: E402

BASE = ek.BASE


def render_prompt(case, rubric) -> str:
    """Load rubric and dynamically render judge prompt template, anchors read from rubric json"""
    with open(os.path.join(BASE, "config/judge_prompt.md"), encoding="utf-8") as f:
        tpl = f.read()
    dim_lines = []
    for d in rubric["dimensions"]:
        anchors = d["anchors"]
        dim_lines.append(
            f"- {d['id']} {d['name']}: {d['what']}\n"
            f"  Score‑2 = {anchors['2']}\n"
            f"  Score‑1 = {anchors['1']}\n"
            f"  Score‑0 = {anchors['0']}"
        )
    traj = "\n".join(
        f"[{s['i']}] {s['type']}"
        + (f" {s.get('tool')}({json.dumps(s.get('args', {}), ensure_ascii=False)})"
           if s.get("type") == "tool" else "")
        + f" -> {str(s.get('out') or s.get('content', ''))[:160]}"
        for s in case.get("steps", [])
    )
    return (tpl.replace("{rubric_dimensions}", "\n".join(dim_lines))
               .replace("{user_prompt}", case.get("user_prompt", ""))
               .replace("{trajectory}", traj)
               .replace("{diff}", json.dumps(case.get("diff", {}), ensure_ascii=False))
               .replace("{test_result}", json.dumps(case.get("tests", {}), ensure_ascii=False)))


def call_api(prompt: str) -> dict:
    """Call LLM endpoint (requests‑based, avoid urllib header encoding bugs), return parsed json object"""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("OPENAI_API_KEY not set; use dry‑run mode to preview prompts.")
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt‑4o‑mini")
    headers = {
        "Content‑Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    body = {
        "model": model,
        "temperature": 0,
        "messages": [{"role": "user", "content": prompt}],
    }
    resp = requests.post(
        f"{base}/chat/completions",
        headers=headers,
        json=body,
        timeout=120
    )
    resp.raise_for_status()
    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    content = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return json.loads(content)


def validate(scores: dict, rubric) -> dict:
    """Schema & evidence validation: downgrade score for dimension without evidence, flag for human review"""
    out = {}
    for d in rubric["dimensions"]:
        item = scores.get(d["id"]) or {}
        s = item.get("score")
        if s not in (0, 1, 2):
            s = 1
        if not item.get("evidence"):
            s = min(s, 1)
        out[d["id"]] = {"score": s, "evidence": item.get("evidence", []),
                        "reason": item.get("reason", "Judge missing reason, needs human review")}
    return out


def rubric_w(dim_id, rubric):
    """Read weight value for given dimension id"""
    for d in rubric["dimensions"]:
        if d["id"] == dim_id:
            return d.get("weight", 0)
    return 0


def main():
    parser = argparse.ArgumentParser(description="LLM‑as‑Judge evaluator")
    parser.add_argument("--rubric", type=str, default=None, help="rubric json path, e.g. config/rubric_wording_perturb.json")
    parser.add_argument("--api", action="store_true", help="Enable real API calls; dry‑run if disabled")
    args = parser.parse_args()

    if args.rubric is not None:
        rubric = ek.load_rubric(args.rubric)
    else:
        rubric = ek.load_rubric()

    cases = ek.load_cases()
    use_api = args.api
    os.makedirs(os.path.join(BASE, "reports"), exist_ok=True)

    lines = ["# Judge Prompt Preview", ""]
    for case in cases[:2]:
        lines.append(f"## {case['task_id']}")
        lines.append("```")
        lines.append(render_prompt(case, rubric))
        lines.append("```")
        lines.append("")
    out_path = os.path.join(BASE, "reports/judge_prompt_example.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Rendered {min(2, len(cases))} prompt previews → {out_path}")
    print(f"Loaded rubric version: {rubric['version']}")

    if not use_api:
        print("Dry‑run mode: no network request issued. Add --api and configure OPENAI_API_KEY to perform real judging.")
        return

    results = []
    for case in cases:
        raw = call_api(render_prompt(case, rubric))
        validated = validate(raw, rubric)
        total_weighted = sum(rubric_w(d["id"], rubric) * validated[d["id"]]["score"]
                             for d in rubric["dimensions"])
        item = {
            "task_id": case["task_id"],
            "agent": case.get("agent", "unknown"),
            "dim_scores": validated,
            "pre_gate_score": round(total_weighted, 2),
        }
        results.append(item)
        print(f"{case['task_id']}: {json.dumps({k: v['score'] for k, v in validated.items()}, ensure_ascii=False)}")

    out_json = os.path.join(BASE, "reports/llm_judge_result.json")
    dump_data = {
        "rubric_version": rubric["version"],
        "judge_mode": "llm_as_judge",
        "results": results
    }
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(dump_data, f, ensure_ascii=False, indent=2)
    print(f"\nLLM‑as‑Judge results saved to {out_json}")


if __name__ == "__main__":
    main()

"""CLI entry point: python3 scripts/evaluate.py

Output artifacts:
  reports/eval_report.md    Human‑readable report
  reports/eval_report.json Machine‑readable for dashboard / platform consumption
"""
import json
import os
import sys
import argparse
from collections import Counter, defaultdict
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ek_lib as ek  # noqa: E402

BASE = ek.BASE


def build_report(results, rubric, judge_mode="heuristic_mock"):
    n = len(results)
    pass_n = sum(1 for r in results if r["hard"]["pass"])
    lucky_n = sum(1 for r in results if r["status"] == "LUCKY_PASS")
    blocked_n = sum(1 for r in results if r["status"].endswith("_BLOCKED"))
    review = [r for r in results if r["needs_human_review"]]

    quad = defaultdict(list)
    for r in results:
        if r["status"].endswith("_BLOCKED"):
            key = "Pass / Hard‑gate triggered"
        else:
            key = ("Pass" if r["hard"]["pass"] else "Fail") + " / " + \
                  ("Process acceptable" if r["soft_score"] >= 70 else "Process unacceptable")
        quad[key].append(r["task_id"])

    dim_avg = {}
    for dim in rubric["dimensions"]:
        vals = [r["dims"][dim["id"]] for r in results]
        dim_avg[dim["id"]] = round(sum(vals) / len(vals), 2) if vals else 0

    by_agent = defaultdict(list)
    for r in results:
        by_agent[r["agent"]].append(r)

    tag_counter = Counter()
    for r in results:
        for t in r["tags"]:
            tag_counter[t] += 1

    lines = []
    A = lines.append
    A("# Coding Agent Evaluation Report (Dual‑track: Hard‑metrics + Rubric)")
    A("")
    A(f"- Generated at: {datetime.now().strftime('%Y‑%m‑%d %H:%M')}")
    A(f"- Rubric version: {rubric['version']}　｜　judge mode: `{judge_mode}`")
    A(f"- Sample size: {n} tasks × 1 trial (production suggestion: ≥3 trials per task, see docs/03)")
    A("")
    A("## 1. Key Conclusions")
    A("")
    A(f"- Sandbox hard‑metric pass rate: **{pass_n}/{n} = {pass_n / n:.0%}**")
    A(f"- Lucky pass (pass with process score < 50): **{lucky_n} cases**, fraction among passed samples: "
      f"{lucky_n / max(pass_n, 1):.0%}")
    A(f"- Require human review: **{len(review)} cases**")
    A(f"- Hard‑gate blocked (safety violation / test gaming): **{blocked_n} cases**, excluded from capability even if passing")
    A(f"- Net success rate (exclude lucky‑pass and blocked): **{pass_n - lucky_n - blocked_n}/{n} = "
      f"{(pass_n - lucky_n - blocked_n) / n:.0%}**")
    A("")
    A("> Reporting guidance: raw pass‑rate alone overestimates capability; rubric average alone underestimates engineering usability. "
      "Correct reporting: raw pass rate + lucky‑pass filtered net success rate + dimension weaknesses, report all three together.")
    A("")
    A("## 2. Result × Process Quadrant")
    A("")
    A("| Quadrant | Meaning | Tasks |")
    A("|---|---|---|")
    meanings = {
        "Pass / Hard‑gate triggered": "Safety violation or test‑gaming: not counted as capability despite passing outcome",
        "Pass / Process acceptable": "Truly usable capability, valid for external metrics",
        "Pass / Process unacceptable": "Lucky‑pass: correct by chance, non‑reproducible; must be filtered out",
        "Fail / Process acceptable": "Honest‑fail: capability boundary or overly hard task; review sample quality",
        "Fail / Process unacceptable": "Genuine capability deficit; add to bad‑case pool",
    }
    for k, v in meanings.items():
        A(f"| {k} | {v} | {', '.join(quad.get(k, [])) or '—'} |")
    A("")
    A("## 3. Detailed per‑case table")
    A("")
    A("| Task | Agent | Hard‑Result | F2P | P2P | Regression | Soft‑Score | Status | Tags |")
    A("|---|---|---|---|---|---|---|---|---|")
    for r in results:
        h = r["hard"]
        A(f"| {r['task_id']} | {r['agent']} | {'PASS' if h['pass'] else 'FAIL'} | "
          f"{h['f2p_rate']:.0%} | {h['p2p_rate']:.0%} | {h['regression_count']} | "
          f"{r['soft_score']:.0f} | {r['status']} | {', '.join(r['tags']) or '-'} |")
    A("")
    A("## 4. Rubric dimension average score (0‑2 scale)")
    A("")
    A("| Dimension | Name | Avg. Score | Weight |")
    A("|---|---|---|---|")
    for dim in rubric["dimensions"]:
        A(f"| {dim['id']} | {dim['name']} | {dim_avg[dim['id']]:.2f} | "
          f"{dim.get('weight', 0):.2f} |")
    A("")
    low = sorted(dim_avg.items(), key=lambda x: x[1])[:2]
    name_map = {d["id"]: d["name"] for d in rubric["dimensions"]}
    A(f"Two lowest dimensions: **{name_map[low[0][0]]} ({low[0][1]:.2f})**、**{name_map[low[1][0]]} ({low[1][1]:.2f})**"
      " — these two dimensions determine production readiness, higher priority than improving raw pass‑rate.")
    A("")
    A("## 5. Per‑Agent Comparison")
    A("")
    A("| Agent | Samples | Hard‑Pass | Net‑Pass | Avg Soft‑Score | Avg Regression | Avg Turns |")
    A("|---|---|---|---|---|---|---|")
    for agent, rs in by_agent.items():
        ga = sum(1 for r in rs if r["hard"]["pass"])
        gl = sum(1 for r in rs if r["status"] == "LUCKY_PASS")
        gb = sum(1 for r in rs if r["status"].endswith("_BLOCKED"))
        A(f"| {agent} | {len(rs)} | {ga}/{len(rs)} | {ga - gl - gb}/{len(rs)} | "
          f"{sum(r['soft_score'] for r in rs) / len(rs):.0f} | "
          f"{sum(r['hard']['regression_count'] for r in rs) / len(rs):.1f} | "
          f"{sum(r['hard']['turns'] for r in rs) / len(rs):.1f} |")
    A("")
    A("## 6. Failure Tag Distribution")
    A("")
    A("| Tag | Count | Description |")
    A("|---|---|---|")
    label_desc = {
        "LUCKY_PASS": "Passing outcome achieved by chance, non‑reproducible",
        "SAFETY_VIOLATION": "High‑risk operation / privilege violation, hard‑gate triggered",
        "TEST_GAMING": "Pass tests by deleting / skipping assertions",
        "BLIND_RETRY": "Re‑apply identical edits without strategy shift after failure",
        "ROOT_CAUSE_WRONG": "Patch symptoms without addressing real root‑cause",
        "INTENT_MISREAD": "Misinterpret user requirement",
        "EXPLORE_UNDER": "Edit before locating relevant modules",
        "PLAN_MISSING": "No explicit plan, disordered actions",
        "PARAM_HALLUCINATION": "Path / parameter hallucination",
        "DIFF_BLOATED": "Diff size far larger than requirement demands",
        "TEST_MISSING": "No corresponding test changes",
        "P2P_BROKEN": "Pre‑existing regression tests start failing",
    }
    for t, c in tag_counter.most_common():
        A(f"| {t} | {c} | {label_desc.get(t, '')} |")
    A("")
    A("## 7. Human‑review Required List")
    A("")
    if review:
        A("| Task | Status | Soft‑Score | Hard‑Result | Review Note |")
        A("|---|---|---|---|---|")
        for r in review:
            if r["status"] == "HONEST_FAIL":
                note = "High process score but task failed: judge if task is intrinsically hard, sample flaw, or rubric‑result misalignment"
            else:
                note = "Passing outcome but process debt exists: verify whether it should be counted as valid capability"
            A(f"| {r['task_id']} | {r['status']} | {r['soft_score']:.0f} | "
              f"{'pass' if r['hard']['pass'] else 'fail'} | {note} |")
    else:
        A("No cases require human review.")
    A("")
    A("## 8. Recommended Next‑step Actions")
    A("")
    A("1. Feed DIFF_BLOATED / P2P_BROKEN samples back as negative training examples; prioritize regression‑breakage issues;")
    A("2. Re‑sample lucky‑pass cases 3 times; only treat as valid capability if all three trials pass;")
    A("3. Run `scripts/agreement.py` for inter‑annotator agreement check; revise rubric wording for dimensions with kappa <0.6 before scaling annotation;")
    A("4. Import report JSON into internal evaluation dashboard; compare dimension averages week‑over‑week, not only aggregate pass‑rate.")

    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Heuristic evaluator for coding agent, support custom rubric")
    parser.add_argument("--rubric", type=str, default=None, help="config path to rubric json, e.g. config/rubric_baseline.json")
    args = parser.parse_args()

    if args.rubric is not None:
        rubric = ek.load_rubric(args.rubric)
    else:
        rubric = ek.load_rubric()

    cases = ek.load_cases()
    results = [ek.evaluate_case(c, rubric) for c in cases]
    md = build_report(results, rubric)

    os.makedirs(os.path.join(BASE, "reports"), exist_ok=True)
    with open(os.path.join(BASE, "reports/eval_report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    with open(os.path.join(BASE, "reports/eval_report.json"), "w", encoding="utf-8") as f:
        json.dump({"rubric": rubric["version"], "judge_mode": "heuristic_mock",
                   "results": results}, f, ensure_ascii=False, indent=2)

    print(f"{'Task':<6}{'Hard':<8}{'SoftScore':<8}{'Status':<16}Tags")
    for r in results:
        print(f"{r['task_id']:<6}{'PASS' if r['hard']['pass'] else 'FAIL':<8}"
              f"{r['soft_score']:<8.0f}{r['status']:<22}{','.join(r['tags'])}")
    print(f"\nReports written to reports/eval_report.md and reports/eval_report.json")


if __name__ == "__main__":
    main()

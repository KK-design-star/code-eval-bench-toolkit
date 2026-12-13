"""Annotation inter‑annotator agreement checker: python3 scripts/agreement.py --rubric config/rubric_baseline.json

Purpose:
1) Compute inter‑annotator agreement (annotator_a vs annotator_b): verify whether rubric criteria can be stably applied by human annotators.
   Convention: kappa ≥0.6 → safe to scale annotation; 0.4‑0.6 → hold calibration meeting; <0.4 → rubric wording must be revised, do NOT scale up.
2) (Optional) judge vs senior‑human‑annotation: validate reliability of heuristic / LLM‑judge scoring.

Supports bootstrap 95% confidence interval, resample count configurable.
Output contains copy‑ready markdown snippets for paper tables.

Additional argument descriptions:
  --multi‑anno‑list
      【For this paper RPS experiment only】Read merged list‑format human_annotations.json, filter samples by rubric_type inside rubric file.
      Do NOT enable for general external reproduction; use dict format output from preprocess_human instead.
  --eval‑report PATH
      Path for LLM‑judge output json; defaults to reports/eval_report.json if not specified.
"""
import argparse
import json
import os
import sys
import random
from scipy.stats import spearmanr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ek_lib as ek  # noqa: E402

BASE = ek.BASE
THRESHOLD_OK, THRESHOLD_FIX = 0.6, 0.4
BOOTSTRAP_N = 1000  # Appendix E requirement: >=1000
RANDOM_SEED = 42


def cohen_weighted_kappa(a_list, b_list):
    """Quadratic‑weighted Cohen's κ for 0/1/2 scoring scale"""
    if len(a_list) == 0 or len(b_list) == 0:
        return 0.0
    cats = [0, 1, 2]
    n = len(a_list)
    # Observation matrix O
    O = [[0] * 3 for _ in range(3)]
    for ai, bi in zip(a_list, b_list):
        O[ai][bi] += 1
    # Weight matrix wij: quadratic weight w_ij = (i-j)^2
    w = [[(i - j) ** 2 for j in cats] for i in cats]
    sum_obs = 0.0
    for i in range(3):
        for j in range(3):
            sum_obs += w[i][j] * O[i][j]
    # Expectation matrix E
    sum_i = [sum(row) for row in O]
    sum_j = [sum(col) for col in zip(*O)]
    sum_exp = 0.0
    for i in range(3):
        for j in range(3):
            e_ij = sum_i[i] * sum_j[j] / n
            sum_exp += w[i][j] * e_ij
    if sum_exp <= 1e-9:
        return 1.0
    kw = 1.0 - (sum_obs / n) / (sum_exp / n)
    return kw


def bootstrap_kappa_ci(a_arr, b_arr, n_boot=BOOTSTRAP_N, seed=RANDOM_SEED):
    """Compute bootstrap 95% CI for weighted kappa"""
    random.seed(seed)
    n = len(a_arr)
    samples = []
    for _ in range(n_boot):
        idx = [random.randint(0, n - 1) for _ in range(n)]
        a_samp = [a_arr[i] for i in idx]
        b_samp = [b_arr[i] for i in idx]
        k = cohen_weighted_kappa(a_samp, b_samp)
        samples.append(k)
    samples.sort()
    lower = samples[int(n_boot * 0.025)]
    upper = samples[int(n_boot * 0.975)]
    point = cohen_weighted_kappa(a_arr, b_arr)
    return point, lower, upper


def collect(source: dict) -> dict:
    """Transform structure {case_id:{dim:score}} → {dim:[score_list]}"""
    out: dict = {}
    for case_id, dims in source.items():
        for k, v in dims.items():
            out.setdefault(k, []).append(v)
    return out


def main():
    parser = argparse.ArgumentParser(description="Calculate inter‑annotator agreement with bootstrap CI")
    parser.add_argument("--rubric", required=True, help="Path to rubric json, e.g. config/rubric_baseline.json")
    parser.add_argument("--multi-anno-list", action="store_true",
                        help="【This‑paper‑only for RPS experiment】Read list‑format human_annotations.json, filter by rubric_type; disable for external reproduction.")
    parser.add_argument("--eval-report", type=str, default=None,
                        help="Path to LLM‑judge output json; defaults to reports/eval_report.json")
    args = parser.parse_args()

    rubric = ek.load_rubric(args.rubric)
    human_anno_path = os.path.join(BASE, "data/human_annotations.json")

    # Resolve eval‑report path
    if args.eval_report is not None:
        eval_report_path = args.eval_report
    else:
        eval_report_path = os.path.join(BASE, "reports/eval_report.json")

    if not os.path.exists(human_anno_path):
        raise SystemExit(f"[ERROR] Annotation file not found: {human_anno_path}\nPlease prepare data/human_annotations.json")
    with open(human_anno_path, encoding="utf-8") as f:
        human_raw = json.load(f)

    # ========== Two input‑mode compatibility ==========
    if args.multi_anno_list:
        # New mode: input is merged list file, filter by rubric_type
        if not isinstance(human_raw, list):
            raise SystemExit("[ERROR] --multi‑anno‑list expects human_annotations.json as list, check your input file.")
        current_rubric_type = rubric.get("rubric_type")
        if current_rubric_type is None:
            raise SystemExit("[ERROR] rubric json must contain rubric_type field when --multi‑anno‑list is enabled.")
        annotator_a_dict = {}
        annotator_b_dict = {}
        for rec in human_raw:
            if rec["rubric_type"] != current_rubric_type:
                continue
            cid = rec["case_id"]
            aid = rec["annotator_id"]
            dimscore = rec["dim_scores"]
            if aid == "annotator_a":
                annotator_a_dict[cid] = dimscore
            elif aid == "annotator_b":
                annotator_b_dict[cid] = dimscore
        human = {"annotator_a": annotator_a_dict, "annotator_b": annotator_b_dict}
        print(f"[INFO] multi‑anno‑list mode, rubric_type={current_rubric_type}, A samples:{len(annotator_a_dict)}, B samples:{len(annotator_b_dict)}")
        if len(annotator_a_dict) == 0 or len(annotator_b_dict) == 0:
            raise SystemExit(f"[ERROR] No complete annotator_a / annotator_b annotations found for {current_rubric_type}!")
    else:
        # Legacy default mode: dict‑format output from preprocess_human.py, backward‑compatible
        if not isinstance(human_raw, dict):
            raise SystemExit("[ERROR] human_annotations.json should be dict format; if you have merged‑list file, add --multi‑anno‑list argument.")
        human = human_raw
    # ========== End compatibility ==========

    have_judge_data = os.path.exists(eval_report_path)
    judge = None
    if have_judge_data:
        with open(eval_report_path, encoding="utf-8") as f:
            evals = json.load(f)
        judge = {r["task_id"]: r["dims"] for r in evals["results"]}
        print(f"[INFO] Loaded evaluation report: {eval_report_path}, will compute judge‑vs‑human agreement.")
    else:
        print(f"[WARNING] {eval_report_path} not found; skip judge‑vs‑human comparison, only compute human‑human agreement.")

    name_map = {d["id"]: d["name"] for d in rubric["dimensions"]}
    dims = [d["id"] for d in rubric["dimensions"]]
    a = human["annotator_a"]
    b = human["annotator_b"]
    pa, pb = collect(a), collect(b)

    md_lines = []

    def add(s):
        md_lines.append(s)

    add("# Inter‑Annotator Agreement Report (with bootstrap 95%CI)")
    add("")
    if args.multi_anno_list:
        add(f"- rubric_type: **{rubric['rubric_type']}**")
    add(f"- Sample size: {len(a)} cases × {len(dims)} dimensions")
    add(f"- Bootstrap resample count: {BOOTSTRAP_N}, random seed: {RANDOM_SEED}")
    add(f"- Threshold rules: kappa ≥ {THRESHOLD_OK} → safe for scaling; {THRESHOLD_FIX}~{THRESHOLD_OK} → calibration meeting required; < {THRESHOLD_FIX} → revise rubric wording.")
    add("")
    add("## 1. Inter‑annotator Agreement Annotator A vs Annotator B (Quadratic‑weighted κw)")
    add("")
    add("| Dimension | Name | κw(95%CI) | Verdict |")
    add("|---|---|---|---|")
    table2_rows = []
    overall_a, overall_b = [], []
    need_fix, calib = [], []
    for d in dims:
        xs, ys = pa[d], pb[d]
        overall_a += xs
        overall_b += ys
        k_pt, k_low, k_high = bootstrap_kappa_ci(xs, ys)
        ci_str = f"{k_pt:.2f}({k_low:.2f}–{k_high:.2f})"
        if k_pt >= THRESHOLD_OK:
            verdict = "Pass, scaling is acceptable"
        elif k_pt >= THRESHOLD_FIX:
            verdict = "Calibration meeting required"
            calib.append(d)
        else:
            verdict = "Fail: rubric wording revision required"
            need_fix.append(d)
        add(f"| {d} | {name_map[d]} | {ci_str} | {verdict} |")
        table2_rows.append([d, name_map[d], ci_str])
    add("")
    o_pt, o_low, o_high = bootstrap_kappa_ci(overall_a, overall_b)
    add(f"Aggregate κw: **{o_pt:.2f}({o_low:.2f}–{o_high:.2f})**")
    add("")

    # judge vs human‑A
    judge_dim_ci = {}
    if have_judge_data and judge is not None:
        add("## 2. Judge compared against senior annotator A (Quadratic‑weighted κw)")
        add("")
        add("| Dimension | κw(95%CI) | Note |")
        add("|---|---|---|")
        jd = collect(judge)
        for d in dims:
            xs, ys = pa[d], jd[d]
            k_pt, k_low, k_high = bootstrap_kappa_ci(xs, ys)
            ci_str = f"{k_pt:.2f}({k_low:.2f}–{k_high:.2f})"
            judge_dim_ci[d] = (k_pt, k_low, k_high)
            note = "Reliable" if k_pt >= 0.6 else "Judge scoring logic needs review"
            add(f"| {d} | {ci_str} | {note} |")
        add("")
    else:
        add("## 2. Judge compared against senior annotator A")
        add("")
        add(f"> Skipped: evaluation report file `{eval_report_path}` is missing, judge scoring data not loaded.")
        add("")

    add("## 3. Disagreement case details (A≠B)")
    add("")
    add("| case | Dimension | A score | B score | Disagreement type |")
    add("|---|---|---|---|---|")
    for cid in a:
        for d in dims:
            if a[cid][d] != b[cid][d]:
                diff_type = "Boundary‑bin judgement discrepancy" if abs(a[cid][d] - b[cid][d]) == 1 else "Qualitative interpretation divergence"
                add(f"| {cid} | {d} {name_map[d]} | {a[cid][d]} | {b[cid][d]} | {diff_type} |")
    add("")

    add("## 4. Recommended actionable remediation steps")
    add("")
    if need_fix:
        add(f"Dimensions with kappa < {THRESHOLD_FIX}: prohibit scaling; revise rubric: " + ", ".join(f"{d} {name_map[d]}" for d in need_fix))
    if calib:
        add(f"Dimensions with kappa within {THRESHOLD_FIX}~{THRESHOLD_OK}: hold annotator calibration meetings before scaling: " + ", ".join(f"{d} {name_map[d]}" for d in calib))
    add("")
    add("1. Rewrite wording: replace vague descriptions with observable evidence‑based conditions;")
    add("2. Supplement positive / negative trace examples for each anchor, reuse samples from data/cases.json;")
    add("3. Triple‑sample calibration: pick 10 cases; two annotators plus one engineer score independently, resolve divergence before retesting kappa;")
    add("4. External expert annotation can only start after overall kappa ≥0.6; otherwise noise will keep amplifying.")
    add("")
    add("> Note: D5 self‑verification and D6 change‑quality are common sources of disagreement, prioritize refinement for those dimensions.")

    # Paper Table 2 copy snippet
    add("")
    add("---")
    add("# 【Paper Table 2 copy snippet】Inter‑annotator agreement under three rubric variants (current rubric only)")
    add("|Dimension|This rubric|")
    add("|---|---|")
    for dname, fullname, ci in table2_rows:
        add(f"|{dname} {fullname}|{ci}|")
    add("> Note: This output corresponds only to the rubric specified via --rubric. Run baseline / weight‑perturb / wording‑perturb separately and concatenate for full Table 2.")

    out_text = "\n".join(md_lines) + "\n"
    os.makedirs(os.path.join(BASE, "reports"), exist_ok=True)
    out_md = os.path.join(BASE, "reports/agreement_report.md")
    with open(out_md, "w", encoding="utf-8") as f:
        f.write(out_text)
    print(f"\nAgreement report written to: {out_md}")


if __name__ == "__main__":
    main()

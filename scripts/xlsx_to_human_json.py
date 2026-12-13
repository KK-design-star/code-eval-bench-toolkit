"""
Convert multiple filled annotation‑excel sheets into machine‑readable human_annotations.json.

Usage example:
python3 scripts/xlsx_to_human_json.py \
  --xlsx templates/annotation_baseline_A.xlsx \
  --xlsx templates/annotation_baseline_B.xlsx \
  --xlsx templates/annotation_wording_A.xlsx \
  --xlsx templates/annotation_wording_B.xlsx \
  --out data/human_annotations.json

Logic notes:
1. Auto‑detect rubric_type from filename: baseline / wording_perturb
2. weight‑perturb variant does NOT have manual human annotations; reuse baseline scores after loading rubric config.
3. soft_score / delta columns inside Excel are preview‑only; official scores are recomputed via evaluate.py instead of reading excel cell values.
"""
import json
import os
import argparse
from openpyxl import load_workbook


def detect_rubric_type(filepath: str) -> str:
    """Infer rubric variant from input filename"""
    fn = os.path.basename(filepath).lower()
    if "baseline" in fn:
        return "baseline"
    elif "wording" in fn:
        return "wording_perturb"
    else:
        raise ValueError(f"Cannot resolve rubric_type; filename needs baseline / wording keyword: {filepath}")


def parse_excel(file_path: str):
    wb = load_workbook(file_path, read_only=True, data_only=True)
    ws = wb["AnnotationSheet"]
    header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    col_idx = {name: idx + 1 for idx, name in enumerate(header_row) if name is not None}

    required_cols = [
        "annotator_id", "case_id", "task_id", "repo", "agent", "run",
        "D1", "D1_evidence", "D2", "D2_evidence", "D3", "D3_evidence",
        "D4", "D4_evidence", "D5", "D5_evidence", "D6", "D6_evidence",
        "D7", "D7_evidence", "D8", "D8_evidence",
        "primary_tag", "other_tags", "need_review", "note"
    ]
    for c in required_cols:
        if c not in col_idx:
            raise KeyError(f"Missing required column '{c}' in file: {file_path}")

    rubric_type = detect_rubric_type(file_path)
    records = []
    for row in ws.iter_rows(min_row=3, values_only=True):
        def get_val(name):
            i = col_idx[name] - 1
            val = row[i] if i < len(row) else None
            if isinstance(val, str):
                val = val.strip()
                if val == "":
                    return None
            return val

        annotator_id = get_val("annotator_id")
        case_id = get_val("case_id")
        task_id = get_val("task_id")
        agent = get_val("agent")
        run = get_val("run")
        if case_id is None or annotator_id is None:
            continue

        dim_scores = {
            "D1": get_val("D1"),
            "D2": get_val("D2"),
            "D3": get_val("D3"),
            "D4": get_val("D4"),
            "D5": get_val("D5"),
            "D6": get_val("D6"),
            "D7": get_val("D7"),
            "D8": get_val("D8"),
        }
        dim_evidence = {
            "D1": get_val("D1_evidence"),
            "D2": get_val("D2_evidence"),
            "D3": get_val("D3_evidence"),
            "D4": get_val("D4_evidence"),
            "D5": get_val("D5_evidence"),
            "D6": get_val("D6_evidence"),
            "D7": get_val("D7_evidence"),
            "D8": get_val("D8_evidence"),
        }
        # cast score to int
        for k in dim_scores:
            v = dim_scores[k]
            if v is not None:
                dim_scores[k] = int(v)
        # parse evidence comma‑sep string to str
        for k in dim_evidence:
            v = dim_evidence[k]
            if v is None:
                dim_evidence[k] = ""

        primary_tag = get_val("primary_tag")
        raw_other = get_val("other_tags")
        other_tags = []
        if raw_other is not None:
            other_tags = [t.strip() for t in raw_other.split(",") if t.strip()]

        need_review_raw = get_val("need_review")
        need_review = False
        if isinstance(need_review_raw, bool):
            need_review = need_review_raw
        elif isinstance(need_review_raw, str):
            need_review = need_review_raw.lower() in ("true", "yes")

        note = get_val("note") or ""

        rec = {
            "case_id": case_id,
            "task_id": task_id,
            "agent": agent,
            "run": run,
            "annotator_id": annotator_id,
            "rubric_type": rubric_type,
            "dim_scores": dim_scores,
            "dim_evidence": dim_evidence,
            "primary_tag": primary_tag if primary_tag else None,
            "other_tags": other_tags,
            "need_review": need_review,
            "note": note
        }
        records.append(rec)
    return records


def main():
    parser = argparse.ArgumentParser(description="Convert filled annotation xlsx to human_annotations.json")
    parser.add_argument("--xlsx", action="append", required=True, help="Path to annotation excel file, can pass multiple times")
    parser.add_argument("--out", required=True, help="Output json file path, e.g. data/human_annotations.json")
    args = parser.parse_args()

    all_records = []
    for fpath in args.xlsx:
        print(f"Parsing: {fpath}")
        items = parse_excel(fpath)
        all_records.extend(items)
        print(f"  -> loaded {len(items)} annotation records")

    with open(args.out, "w", encoding="utf-8") as fw:
        json.dump(all_records, fw, ensure_ascii=False, indent=2)
    print(f"\nTotal merged records: {len(all_records)} → written to {args.out}")


if __name__ == "__main__":
    main()

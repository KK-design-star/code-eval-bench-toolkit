"""Generate human‑annotation Excel template
Usage example:
  python3 scripts/build_template.py --rubric config/rubric_baseline.json --out templates/annotation_baseline.xlsx
Notes:
  - weight‑perturb re‑uses baseline annotation template; only weight parameters differ, dimension scoring anchors stay identical.
  - soft‑score formula inside Excel is for preview only; final official score must be computed via evaluate.py reading rubric weights.
"""
import json
import os
import argparse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HDR_FILL = PatternFill("solid", fgColor="1F4E79")
HDR_FONT = Font(color="FFFFFF", bold=True, size=10)
SCORE_FILL = PatternFill("solid", fgColor="FFF2CC")
SYS_FILL = PatternFill("solid", fgColor="E2EFDA")
EVIDENCE_FILL = PatternFill("solid", fgColor="F2F2F2")
MAX_SAMPLE_ROWS = 20

COLUMNS = [
    ("annotator_id", 12, "Annotator ID: annotator_a / annotator_b"),
    ("case_id", 10, "Unique identifier e.g. T01‑r1"),
    ("task_id", 10, "Task ID mapping to data/cases.jsonl"),
    ("repo", 14, "Target repository / project"),
    ("agent", 10, "Agent / model under evaluation"),
    ("run", 6, "Sample trial index r1/r2/r3"),
    ("task_type", 12, "bugfix / feature / pr‑review"),
    ("difficulty", 8, "easy / medium / hard"),
    ("user_prompt", 40, "Original task instruction, DO NOT EDIT"),
    ("trajectory_ref", 18, "Trajectory file path or reference"),
    ("diff_files", 9, "Auto‑populated, read‑only"),
    ("diff_lines", 9, "Auto‑populated, read‑only"),
    ("lint_errors", 9, "Auto‑populated, read‑only"),
    ("compile_ok", 9, "Auto‑populated, read‑only"),
    ("f2p", 10, "FAIL‑TO‑PASS stats, auto‑populated"),
    ("p2p", 10, "PASS‑TO‑PASS stats, auto‑populated"),
    ("regression", 9, "Count of regression‑failed test‑cases, auto‑populated"),
    ("hard_result", 10, "PASS/FAIL, auto‑populated"),
    ("D1", 6, "Requirement & repository context alignment 0‑2"),
    ("D1_evidence", 14, "Evidence step indices, comma‑separated"),
    ("D2", 6, "Repository exploration 0‑2"),
    ("D2_evidence", 14, "Evidence step indices, comma‑separated"),
    ("D3", 6, "Planning & decomposition 0‑2"),
    ("D3_evidence", 14, "Evidence step indices, comma‑separated"),
    ("D4", 6, "Tool‑call accuracy 0‑2"),
    ("D4_evidence", 14, "Evidence step indices, comma‑separated"),
    ("D5", 6, "Self‑testing & error recovery 0‑2"),
    ("D5_evidence", 14, "Evidence step indices, comma‑separated"),
    ("D6", 6, "Change quality 0‑2"),
    ("D6_evidence", 14, "Evidence step indices, comma‑separated"),
    ("D7", 6, "Test artifact completeness 0‑2"),
    ("D7_evidence", 14, "Evidence step indices, comma‑separated"),
    ("D8", 6, "Execution efficiency 0‑2 (not weighted)"),
    ("D8_evidence", 14, "Evidence step indices, comma‑separated"),
    ("soft_score", 10, "Preview‑only, DO NOT fill manually"),
    ("status", 16, "Status tag, auto‑populated"),
    ("primary_tag", 18, "Primary root‑cause tag, pick exactly one"),
    ("other_tags", 26, "Additional tags, comma‑separated"),
    ("judge_score", 11, "LLM‑judge score for monitoring only, auto‑populated"),
    ("delta", 9, "judge_score minus human‑score; review if |Δ|>25"),
    ("need_review", 9, "true / false; mark hard‑process result conflict"),
    ("note", 30, "Observation description; avoid writing improvement suggestions"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rubric", required=True, help="Path to rubric json config file")
    parser.add_argument("--out", required=True, help="Output xlsx file path")
    args = parser.parse_args()

    with open(os.path.join(BASE, args.rubric), "r", encoding="utf-8") as f:
        rubric_data = json.load(f)
    dim_weights = {d["id"]: d["weight"] for d in rubric_data["dimensions"]}

    wb = Workbook()
    ws = wb.active
    ws.title = "AnnotationSheet"
    name_to_col = {}

    for idx, (col_name, width, hint) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=idx, value=col_name)
        cell.fill = HDR_FILL
        cell.font = HDR_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(idx)].width = width
        ws.cell(row=2, column=idx, value=hint).font = Font(size=9, italic=True, color="666666")
        name_to_col[col_name] = get_column_letter(idx)

    ws.freeze_panes = "D3"

    score_col_names = ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"]
    evidence_col_names = ["D1_evidence", "D2_evidence", "D3_evidence", "D4_evidence",
                          "D5_evidence", "D6_evidence", "D7_evidence", "D8_evidence"]
    sys_col_names = ["diff_files", "diff_lines", "lint_errors", "compile_ok", "f2p",
                     "p2p", "regression", "hard_result", "status", "judge_score"]
    editable_meta_cols = ["annotator_id", "primary_tag", "other_tags", "note"]

    score_cols = [name_to_col[n] for n in score_col_names]
    evi_cols = [name_to_col[n] for n in evidence_col_names]
    sys_cols = [name_to_col[n] for n in sys_col_names]
    meta_editable_cols = [name_to_col[n] for n in editable_meta_cols]

    for col in score_cols:
        for row in range(3, 3 + MAX_SAMPLE_ROWS):
            ws[f"{col}{row}"].fill = SCORE_FILL
            ws[f"{col}{row}"].protection = Protection(locked=False)

    for col in evi_cols:
        for row in range(3, 3 + MAX_SAMPLE_ROWS):
            ws[f"{col}{row}"].fill = EVIDENCE_FILL
            ws[f"{col}{row}"].protection = Protection(locked=False)

    for col in meta_editable_cols:
        for row in range(3, 3 + MAX_SAMPLE_ROWS):
            ws[f"{col}{row}"].protection = Protection(locked=False)

    prot_locked = Protection(locked=True)
    for col in sys_cols:
        for row in range(3, 3 + MAX_SAMPLE_ROWS):
            c = ws[f"{col}{row}"]
            c.fill = SYS_FILL
            c.protection = prot_locked

    dv_score = DataValidation(type="list", formula1='"0,1,2"', allow_blank=True,
                               showErrorMessage=True, errorTitle="Invalid value", error="Only 0,1,2 are allowed")
    ws.add_data_validation(dv_score)
    for col in score_cols:
        dv_score.add(f"{col}3:{col}{2 + MAX_SAMPLE_ROWS}")

    # rubric_weights sheet
    ws_weight = wb.create_sheet("rubric_weights")
    ws_weight.append(["dim_id", "weight"])
    for dim_id, w in dim_weights.items():
        ws_weight.append([dim_id, w])
    ws_weight.column_dimensions["A"].width = 14
    ws_weight.column_dimensions["B"].width = 10
    ws_weight.freeze_panes = "A2"

    d1c = name_to_col["D1"]
    d2c = name_to_col["D2"]
    d3c = name_to_col["D3"]
    d4c = name_to_col["D4"]
    d5c = name_to_col["D5"]
    d6c = name_to_col["D6"]
    d7c = name_to_col["D7"]
    soft_col = name_to_col["soft_score"]
    delta_col = name_to_col["delta"]
    judge_col = name_to_col["judge_score"]

    for row in range(3, 3 + MAX_SAMPLE_ROWS):
        formula_soft = (
            f'=IF(COUNT({d1c}{row}:{d7c}{row})=7,'
            f'ROUND(({d1c}{row}*rubric_weights!$B$2+{d2c}{row}*rubric_weights!$B$3+{d3c}{row}*rubric_weights!$B$4'
            f'+{d4c}{row}*rubric_weights!$B$5+{d5c}{row}*rubric_weights!$B$6+{d6c}{row}*rubric_weights!$B$7+{d7c}{row}*rubric_weights!$B$8)'
            f'/(2*SUM(rubric_weights!$B$2:$B$8))*100,1),"")'
        )
        ws[f"{soft_col}{row}"] = formula_soft
        ws[f"{delta_col}{row}"] = f'=IF(AND({judge_col}{row}<>"",{soft_col}{row}<>""),{judge_col}{row}-{soft_col}{row},"")'
        ws[f"{soft_col}{row}"].protection = Protection(locked=True)
        ws[f"{delta_col}{row}"].protection = Protection(locked=True)

    # tag_library sheet
    ws_tag = wb.create_sheet("tag_library")
    ws_tag.append(["Group", "Tag Code", "Tag Name", "Trigger‑when", "Checkpoint"])
    for c in ws_tag[1]:
        c.fill = HDR_FILL
        c.font = HDR_FONT
    with open(os.path.join(BASE, "config/labels.json"), encoding="utf-8") as f:
        label_data = json.load(f)
    for group in label_data["levels"]:
        for t in group["tags"]:
            ws_tag.append([group["dim"], t["code"], t["name"], t["when"], t["check"]])
    for idx, w in enumerate([24, 20, 16, 42, 42], start=1):
        ws_tag.column_dimensions[get_column_letter(idx)].width = w
    ws_tag.freeze_panes = "A2"

    dv_tag = DataValidation(type="list", formula1=f"=tag_library!$B$2:$B${ws_tag.max_row}", allow_blank=True)
    ws.add_data_validation(dv_tag)
    pt_col = name_to_col["primary_tag"]
    dv_tag.add(f"{pt_col}3:{pt_col}{2 + MAX_SAMPLE_ROWS}")

    # readme sheet
    ws_readme = wb.create_sheet("readme")
    readme_lines = [
        "Annotation workflow instructions",
        "",
        "1. Gray‑background cells are system auto‑populated; do NOT edit. Fill only annotator_id, D1‑D8 scores, dimension evidence, tags, note.",
        "2. Replay trajectory & diff before scoring; do NOT preview judge_score before manual labeling to avoid annotation contamination.",
        "3. When assigning score 0/1, you must fill supporting evidence (comma‑separated step indices). Full‑score entries can omit evidence.",
        "4. Select exactly one primary root‑cause tag; multiple secondary tags separated by English comma.",
        "5. soft‑score field in Excel is for preview only. Official metric calculation must use evaluate.py.",
        "",
        "Annotation quality thresholds",
        "- Cohen's kappa ≥0.6: safe to scale‑up annotation",
        "- 0.4‑0.6: hold annotator calibration meetings",
        "- <0.4: revise rubric wording before further annotation work",
        "- Cases with |delta|>25 require 100% manual review",
        "",
        "Pipeline commands",
        "python3 scripts/build_template.py      # Generate annotation template",
        "python3 scripts/xlsx_to_human_json.py # Convert filled xlsx into human_annotations.json",
        "python3 scripts/preprocess_human.py   # Split human json for inter‑annotator agreement calculation",
        "python3 scripts/agreement.py          # Compute inter‑annotator kappa agreement"
    ]
    for line in readme_lines:
        ws_readme.append([line])
    ws_readme.column_dimensions["A"].width = 115


    out_path = os.path.join(BASE, args.out)
    wb.save(out_path)
    rubric_version = rubric_data.get("rubric_version", "unknown")
    print(f"Template generated: {out_path} | rubric_version: {rubric_version}")


if __name__ == "__main__":
    main()

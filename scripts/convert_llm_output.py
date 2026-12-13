"""
把llm_judge.py输出 llm_xxx.json（dim_scores嵌套）
转换成agreement.py可读取格式（扁平dims）
输出 converted_llm_xxx.json，用于--eval‑report
"""
import json
import sys

def convert(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    results_out = []
    for item in data["results"]:
        dims_flat = {}
        for dname, dval in item["dim_scores"].items():
            dims_flat[dname] = dval["score"]
        res_item = {
            "task_id": item["task_id"],
            "agent": item.get("agent", ""),
            "dims": dims_flat
        }
        results_out.append(res_item)
    out_payload = {
        "rubric_version": data["rubric_version"],
        "judge_mode": "llm_as_judge_converted",
        "results": results_out
    }
    with open(out_path, "w", encoding="utf-8") as fw:
        json.dump(out_payload, fw, ensure_ascii=False, indent=2)
    print(f"convert done: {in_path} → {out_path}")

if __name__ == "__main__":
    if len(sys.argv) !=3:
        print("usage: python scripts/convert_llm_output.py in_llm.json out_converted.json")
        sys.exit(1)
    convert(sys.argv[1], sys.argv[2])

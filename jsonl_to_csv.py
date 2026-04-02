#!/usr/bin/env python3
"""Convert HW1/HW2/HW3 JSONL files to a single CSV file.

Output columns:
- 學號（英文字母大寫）
- 姓名
- 這是作業幾（請填寫半形阿拉伯數字 1-9）
- LLMs 的評分
- 使用的llm名稱
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

EXPECTED_COUNTS = {
    "HW1": 58,
    "HW2": 61,
    "HW3": 61,
}


def extract_hw_number(hw_series: pd.Series, fallback_hw: str) -> pd.Series:
    """Extract numeric homework index, e.g. HW3 -> 3."""
    extracted = hw_series.astype(str).str.extract(r"(\d+)", expand=False)
    fallback = "".join(ch for ch in fallback_hw if ch.isdigit())
    return extracted.fillna(fallback)


def load_one_jsonl(path: Path, hw_name: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    df = pd.read_json(path, lines=True)

    required_columns = {"student_id", "name", "score", "model"}
    missing_columns = required_columns - set(df.columns)
    if missing_columns:
        raise ValueError(f"{path.name} is missing columns: {sorted(missing_columns)}")

    if "hw" not in df.columns:
        df["hw"] = hw_name

    out = pd.DataFrame(
        {
            "學號（英文字母大寫）": df["student_id"].astype(str).str.upper(),
            "姓名": df["name"],
            "這是作業幾（請填寫半形阿拉伯數字 1-9）": extract_hw_number(df["hw"], hw_name),
            "LLMs 的評分": df["score"],
            "使用的llm名稱": df["model"],
        }
    )

    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert HW JSONL files to one CSV")
    parser.add_argument(
        "--base-dir",
        default=".",
        help="Directory containing HW1.jsonl/HW2.jsonl/HW3.jsonl (default: current directory)",
    )
    parser.add_argument(
        "--output",
        default="all_hw_scores.csv",
        help="Output CSV filename (default: all_hw_scores.csv)",
    )
    args = parser.parse_args()

    base_dir = Path(args.base_dir).resolve()
    frames: list[pd.DataFrame] = []

    print(f"Reading from: {base_dir}")

    for hw_name, expected_count in EXPECTED_COUNTS.items():
        jsonl_path = base_dir / f"{hw_name}.jsonl"
        hw_df = load_one_jsonl(jsonl_path, hw_name)
        actual_count = len(hw_df)
        marker = "OK" if actual_count == expected_count else "WARN"
        print(f"[{marker}] {hw_name}: {actual_count} rows (expected {expected_count})")
        frames.append(hw_df)

    final_df = pd.concat(frames, ignore_index=True)

    expected_total = sum(EXPECTED_COUNTS.values())
    actual_total = len(final_df)
    total_marker = "OK" if actual_total == expected_total else "WARN"
    print(f"[{total_marker}] Total: {actual_total} rows (expected {expected_total})")

    output_path = (base_dir / args.output).resolve()
    final_df.to_csv(output_path, index=False, encoding="utf-8-sig")

    print(f"CSV written to: {output_path}")


if __name__ == "__main__":
    main()

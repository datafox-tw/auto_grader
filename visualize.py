#!/usr/bin/env python3
"""
visualize.py — 成績視覺化
用法:
    python3 visualize.py HW1          # 只畫 HW1
    python3 visualize.py HW1 HW2 HW3  # 多個一起畫（預設）
    python3 visualize.py              # 自動讀取所有有資料的 JSONL
"""

import json
import sys
import re
from pathlib import Path
from collections import defaultdict

import warnings
import logging
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)

import matplotlib
matplotlib.use("Agg")   # 無視窗模式，只存檔
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

# 確認可用的中文字體（macOS）
matplotlib.rcParams["font.family"] = ["Arial Unicode MS", "Heiti TC", "STHeiti",
                                       "Hiragino Sans", "sans-serif"]
matplotlib.rcParams["axes.unicode_minus"] = False

BASE_DIR = Path(__file__).parent
SCORE_COLORS = {0: "#EF5350", 1: "#FFA726", 2: "#66BB6A"}   # 紅/橙/綠
GRADE_COLORS  = ["#5C6BC0", "#26C6DA", "#AB47BC", "#EC407A"]  # 藍/青/紫/粉
GRADE_ORDER   = ["b11", "b12", "b13", "b14", "r13"]


# ── 資料讀取 ────────────────────────────────────────────────────────────────

def load_jsonl(hw_name: str) -> list[dict]:
    path = BASE_DIR / f"{hw_name}.jsonl"
    if not path.exists() or path.stat().st_size == 0:
        print(f"[SKIP] {hw_name}.jsonl 不存在或是空的")
        return []
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                if r.get("score", -1) >= 0:   # 只計入有效評分
                    # 對舊資料相容：若沒有 hw/model 欄位就用預設值
                    r.setdefault("hw", hw_name)
                    r.setdefault("model", "unknown")
                    records.append(r)
            except json.JSONDecodeError:
                pass
    return records


def grade_group(student_id: str) -> str:
    """從學號前三碼判斷年級: b11xxx → b11"""
    m = re.match(r'^([a-zA-Z]\d{2})', student_id)
    return m.group(1).lower() if m else "other"


# ── 圖表函式 ────────────────────────────────────────────────────────────────

def plot_pie(ax, records: list[dict], title: str):
    """圓餅圖：0/1/2 分數分佈"""
    counts = {0: 0, 1: 0, 2: 0}
    for r in records:
        s = r["score"]
        if s in counts:
            counts[s] += 1

    total = sum(counts.values())
    if total == 0:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", fontsize=12)
        ax.set_title(title, fontsize=13, fontweight="bold", pad=12)
        return

    labels  = [f"Score {s}\n({counts[s]} 人)" for s in [0, 1, 2]]
    sizes   = [counts[s] for s in [0, 1, 2]]
    colors  = [SCORE_COLORS[s] for s in [0, 1, 2]]
    explode = [0.04, 0.04, 0.04]

    wedges, texts, autotexts = ax.pie(
        sizes,
        labels=labels,
        colors=colors,
        explode=explode,
        autopct=lambda p: f"{p:.1f}%" if p > 0 else "",
        startangle=120,
        textprops={"fontsize": 10},
        wedgeprops={"linewidth": 1.5, "edgecolor": "white"},
    )
    for at in autotexts:
        at.set_fontsize(10)
        at.set_fontweight("bold")
        at.set_color("white")

    ax.set_title(f"{title}\n(n={total})", fontsize=13, fontweight="bold", pad=14)


def plot_grade_bar(ax, records: list[dict], title: str):
    """長條圖：各年級平均分 ± std + 樣本數"""
    grade_scores = defaultdict(list)
    for r in records:
        g = grade_group(r["student_id"])
        grade_scores[g].append(r["score"])

    grades   = [g for g in GRADE_ORDER if g in grade_scores]
    if not grades:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", fontsize=12)
        ax.set_title(title, fontsize=13, fontweight="bold")
        return

    means = [np.mean(grade_scores[g]) for g in grades]
    stds  = [np.std(grade_scores[g])  for g in grades]
    ns    = [len(grade_scores[g])      for g in grades]

    x      = np.arange(len(grades))
    colors = GRADE_COLORS[: len(grades)]

    bars = ax.bar(x, means, yerr=stds, capsize=6, color=colors,
                  alpha=0.85, width=0.55,
                  error_kw={"elinewidth": 1.8, "ecolor": "#444", "capthick": 1.8},
                  edgecolor="white", linewidth=1.2)

    # 在每個柱子上方標示平均分 + 人數
    for bar, m, n in zip(bars, means, ns):
        ax.text(bar.get_x() + bar.get_width() / 2,
                bar.get_height() + max(stds) * 0.15 + 0.05,
                f"{m:.2f}\n(n={n})",
                ha="center", va="bottom", fontsize=9.5, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([g.upper() for g in grades], fontsize=11)
    ax.set_ylim(0, 2.6)
    ax.set_ylabel("平均分數", fontsize=11)
    ax.set_title(title, fontsize=13, fontweight="bold", pad=10)
    ax.axhline(np.mean([r["score"] for r in records]), color="gray",
               linestyle="--", linewidth=1.2, alpha=0.7, label="全體平均")
    ax.legend(fontsize=9, loc="upper right")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.yaxis.set_major_locator(plt.MultipleLocator(0.5))


def plot_grade_stacked(ax, records: list[dict], title: str):
    """堆疊長條圖：各年級的 0/1/2 人數比例"""
    grade_counts = defaultdict(lambda: {0: 0, 1: 0, 2: 0})
    for r in records:
        g = grade_group(r["student_id"])
        grade_counts[g][r["score"]] += 1

    grades = [g for g in GRADE_ORDER if g in grade_counts]
    if not grades:
        return

    x = np.arange(len(grades))
    bar_w = 0.5

    bottom = np.zeros(len(grades))
    for score in [0, 1, 2]:
        vals = np.array([grade_counts[g][score] for g in grades], dtype=float)
        totals = np.array([sum(grade_counts[g].values()) for g in grades], dtype=float)
        pcts = np.where(totals > 0, vals / totals * 100, 0)
        bars = ax.bar(x, pcts, bar_w, bottom=bottom,
                      color=SCORE_COLORS[score], label=f"Score {score}",
                      edgecolor="white", linewidth=1)
        # 標百分比（>8% 才顯示）
        for xi, (b, p) in enumerate(zip(bottom, pcts)):
            if p > 8:
                ax.text(xi, b + p / 2, f"{p:.0f}%",
                        ha="center", va="center", fontsize=8.5,
                        color="white", fontweight="bold")
        bottom += pcts

    ax.set_xticks(x)
    ax.set_xticklabels([g.upper() for g in grades], fontsize=11)
    ax.set_ylim(0, 112)
    ax.set_ylabel("百分比 (%)", fontsize=11)
    ax.set_title(title, fontsize=13, fontweight="bold", pad=10)
    ax.legend(loc="upper right", fontsize=9,
              handles=[mpatches.Patch(color=SCORE_COLORS[s], label=f"Score {s}") for s in [2,1,0]])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


# ── 主流程 ──────────────────────────────────────────────────────────────────

def draw(hw_names: list[str]):
    datasets = {hw: load_jsonl(hw) for hw in hw_names}
    datasets = {k: v for k, v in datasets.items() if v}  # 移除空的

    if not datasets:
        print("沒有資料可以畫圖。")
        return

    # 收集各 HW 使用的模型（可能多種）
    def hw_models(records):
        models = sorted(set(r["model"] for r in records))
        return ", ".join(models)

    n_hw  = len(datasets)
    # 每個 HW 佔一列，每列 3 個子圖：圓餅 | 平均分柱狀 | 堆疊比例
    fig, axes = plt.subplots(n_hw, 3,
                             figsize=(16, 5.5 * n_hw),
                             constrained_layout=True)

    if n_hw == 1:
        axes = [axes]   # 確保 axes 是二維

    fig.suptitle("作業成績分析 — 去歧異性評分", fontsize=16, fontweight="bold", y=1.01)

    # 收集所有 HW 和 model，用於檔名
    all_hw_labels = "_".join(datasets.keys())
    all_models = sorted(set(r["model"] for recs in datasets.values() for r in recs))
    model_tag = "_".join(all_models)

    for row, (hw_name, records) in enumerate(datasets.items()):
        model_str = hw_models(records)
        row_label = f"{hw_name}  [評分模型: {model_str}]"
        plot_pie(          axes[row][0], records, f"{row_label}\n分數分佈")
        plot_grade_bar(    axes[row][1], records, f"{row_label}\n各年級平均分")
        plot_grade_stacked(axes[row][2], records, f"{row_label}\n各年級分數比例")

    # 檔名： score_analysis_HW1_gemini-2.5-flash.png
    out_name = f"score_analysis_{all_hw_labels}_{model_tag}.png"
    out_path = BASE_DIR / out_name
    fig.savefig(out_path, dpi=150, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    print(f"✓ 圖表已儲存至：{out_path}")
    # 只在有 display 時才 show
    import warnings as _w
    with _w.catch_warnings():
        _w.simplefilter("ignore")
        plt.show()


if __name__ == "__main__":
    targets = sys.argv[1:] if sys.argv[1:] else ["HW1", "HW2", "HW3"]
    draw(targets)

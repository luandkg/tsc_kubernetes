import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
STRATEGIES = (
    ("greedy", "KSE-GreedyLB", "#3366a3"),
    ("refine", "KSE-RefineLB", "#e28e2c"),
    ("keda", "KEDA", "#4b8b5a"),
)
DATASETS = (
    (
        "Viral (T1)\nperfil médio, n=10",
        ROOT / "04_resultado/reports/t1-robustez-20261204T1657Z/resumo.csv",
        "medium",
        "padrao",
    ),
    (
        "Bacteriana (T5)\n40 kbp, n=5",
        ROOT / "04_resultado/reports/t5-bacterias-20261204T1717Z/resumo.csv",
        "low-bacteria",
        "bacteria",
    ),
)


def read_group(path, profile, scenario):
    with path.open(newline="", encoding="utf-8") as source:
        rows = [
            row
            for row in csv.DictReader(source)
            if row["perfil"] == profile and row["cenario"] == scenario
        ]
    indexed = {row["estrategia"]: row for row in rows}
    if set(indexed) != {strategy[0] for strategy in STRATEGIES}:
        raise ValueError(f"Expected all three strategies in {path}")
    return indexed


def draw_metric(axis, groups, mean_column, low_column, high_column, ylabel):
    bar_width = 0.23
    centers = np.arange(len(DATASETS))
    for index, (strategy_key, label, color) in enumerate(STRATEGIES):
        means = []
        errors = [[], []]
        for rows in groups:
            row = rows[strategy_key]
            mean = float(row[mean_column])
            low = float(row[low_column])
            high = float(row[high_column])
            means.append(mean)
            errors[0].append(mean - low)
            errors[1].append(high - mean)
        positions = centers + (index - 1) * bar_width
        axis.bar(
            positions,
            means,
            bar_width,
            yerr=np.array(errors),
            capsize=2,
            color=color,
            edgecolor="black",
            linewidth=0.45,
            label=label,
        )
    axis.set_xticks(centers)
    axis.set_xticklabels([dataset[0] for dataset in DATASETS])
    axis.set_ylabel(ylabel)
    axis.grid(axis="y", alpha=0.25, linewidth=0.6)
    axis.set_axisbelow(True)


def main():
    groups = [
        read_group(path, profile, scenario)
        for _, path, profile, scenario in DATASETS
    ]
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "legend.fontsize": 7,
        }
    )
    figure, axes = plt.subplots(1, 2, figsize=(7.1, 3.0))
    draw_metric(
        axes[0],
        groups,
        "throughput_media",
        "throughput_ic95_inf",
        "throughput_ic95_sup",
        "Comparações por segundo",
    )
    axes[0].set_title("(a) Vazão do lote")
    draw_metric(
        axes[1],
        groups,
        "p95_latency_seconds_media",
        "p95_latency_seconds_ic95_inf",
        "p95_latency_seconds_ic95_sup",
        "Segundos",
    )
    axes[1].set_title("(b) p95 médio por execução")
    axes[1].legend(loc="upper center", bbox_to_anchor=(0.5, 1.28), ncol=3, frameon=False)
    figure.tight_layout(rect=(0, 0, 1, 0.9), w_pad=1.5)
    output = Path(__file__).with_name("resultados.png")
    figure.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(figure)


if __name__ == "__main__":
    main()

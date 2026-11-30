"""
Dataset distribution report for the Green Priority Score training data.

Loads data/synthetic_training.csv and writes a compact but complete report
(summary stats table + 2 figures) to reports/dataset/ so the dataset can be
audited before/after retraining without re-running training itself.

Usage:
  python3 training/analyze_dataset.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

DATA_PATH = Path(__file__).parent.parent / "data" / "synthetic_training.csv"
REPORT_DIR = Path(__file__).parent.parent / "reports" / "dataset"

NUMERIC_FEATURES = [
    "pm25_avg", "pm25_max", "pm25_min", "pm25_std",
    "ndvi_value", "ndvi_trend",
    "hour_of_day", "day_of_week", "reading_count_24h",
]
AREA_COLS = ["area_type_urban", "area_type_pantai", "area_type_desa", "area_type_hotel", "area_type_hutan"]
STATUS_ORDER = ["Rendah", "Sedang", "Tinggi"]


def _area_type_series(df: pd.DataFrame) -> pd.Series:
    def resolve(row):
        for col in AREA_COLS:
            if row[col] == 1:
                return col.replace("area_type_", "")
        return "unknown"
    return df.apply(resolve, axis=1)


def build_summary_table(df: pd.DataFrame) -> pd.DataFrame:
    stats = df[NUMERIC_FEATURES + ["score"]].describe().T
    stats["skew"] = df[NUMERIC_FEATURES + ["score"]].skew()
    stats["missing"] = df[NUMERIC_FEATURES + ["score"]].isna().sum()
    return stats.round(3)


def plot_distributions(df: pd.DataFrame, area_type: pd.Series, out_path: Path) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(14, 8))

    axes[0, 0].hist(df["pm25_avg"], bins=40, color="#4C6EF5", edgecolor="white")
    axes[0, 0].set_title("PM2.5 rata-rata (µg/m³)")

    axes[0, 1].hist(df["ndvi_value"], bins=40, color="#2F9E44", edgecolor="white")
    axes[0, 1].set_title("NDVI")

    axes[0, 2].hist(df["score"], bins=40, color="#F08C00", edgecolor="white")
    axes[0, 2].set_title("Green Priority Score")

    axes[1, 0].hist(df["hour_of_day"], bins=24, color="#7048E8", edgecolor="white")
    axes[1, 0].set_title("Jam pembacaan sensor (0-23)")

    status_counts = df["status"].value_counts().reindex(STATUS_ORDER)
    axes[1, 1].bar(status_counts.index, status_counts.values, color=["#37B24D", "#F59F00", "#E03131"])
    axes[1, 1].set_title("Distribusi status")
    for i, v in enumerate(status_counts.values):
        axes[1, 1].text(i, v, f"{v/len(df):.0%}", ha="center", va="bottom")

    area_counts = area_type.value_counts()
    axes[1, 2].bar(area_counts.index, area_counts.values, color="#1098AD")
    axes[1, 2].set_title("Distribusi area_type")
    axes[1, 2].tick_params(axis="x", rotation=30)

    fig.suptitle("Distribusi fitur & target — synthetic_training.csv", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(out_path, dpi=130)
    plt.close(fig)


def plot_correlation_matrix(df: pd.DataFrame, out_path: Path) -> None:
    corr_cols = NUMERIC_FEATURES + AREA_COLS + ["score"]
    corr = df[corr_cols].corr()

    fig, ax = plt.subplots(figsize=(9, 8))
    im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr_cols)))
    ax.set_yticks(range(len(corr_cols)))
    ax.set_xticklabels(corr_cols, rotation=60, ha="right", fontsize=8)
    ax.set_yticklabels(corr_cols, fontsize=8)
    for i in range(len(corr_cols)):
        for j in range(len(corr_cols)):
            ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center", fontsize=6.5,
                     color="white" if abs(corr.iloc[i, j]) > 0.5 else "black")
    fig.colorbar(im, ax=ax, shrink=0.8, label="Korelasi Pearson")
    ax.set_title("Correlation matrix — fitur vs score", fontsize=12)
    fig.tight_layout()
    fig.savefig(out_path, dpi=130)
    plt.close(fig)


def write_markdown_report(df: pd.DataFrame, summary: pd.DataFrame, area_type: pd.Series, report_dir: Path) -> Path:
    status_counts = df["status"].value_counts().reindex(STATUS_ORDER)
    area_counts = area_type.value_counts()
    score_corr = df[NUMERIC_FEATURES + AREA_COLS].corrwith(df["score"]).sort_values(key=abs, ascending=False)

    lines = [
        "# Laporan Distribusi Dataset — Green Priority Score",
        "",
        f"Sumber: `data/synthetic_training.csv` ({len(df):,} baris, {df.shape[1]} kolom)",
        "",
        "## Ringkasan statistik",
        "",
        summary.to_markdown(),
        "",
        "## Distribusi status",
        "",
        "| Status | Jumlah | Persentase |",
        "|---|---|---|",
    ]
    for name, count in status_counts.items():
        lines.append(f"| {name} | {count:,} | {count/len(df):.1%} |")

    lines += [
        "",
        "## Distribusi area_type",
        "",
        "| Area | Jumlah | Persentase |",
        "|---|---|---|",
    ]
    for name, count in area_counts.items():
        lines.append(f"| {name} | {count:,} | {count/len(df):.1%} |")

    lines += [
        "",
        "## Korelasi tiap fitur terhadap score (diurutkan)",
        "",
        "| Fitur | Korelasi |",
        "|---|---|",
    ]
    for name, value in score_corr.items():
        lines.append(f"| {name} | {value:.3f} |")

    lines += [
        "",
        "## Figur",
        "",
        "![Distribusi fitur & target](distributions.png)",
        "",
        "![Correlation matrix](correlation_matrix.png)",
        "",
    ]

    out_path = report_dir / "REPORT.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def main():
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Dataset tidak ditemukan: {DATA_PATH}. Jalankan training/generate_data.py dulu.")

    df = pd.read_csv(DATA_PATH)
    area_type = _area_type_series(df)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    summary = build_summary_table(df)
    summary.to_csv(REPORT_DIR / "summary_stats.csv")

    plot_distributions(df, area_type, REPORT_DIR / "distributions.png")
    plot_correlation_matrix(df, REPORT_DIR / "correlation_matrix.png")
    report_path = write_markdown_report(df, summary, area_type, REPORT_DIR)

    print(f"Dataset: {len(df):,} baris, {df.shape[1]} kolom")
    print(f"Report tersimpan di: {REPORT_DIR}")
    print(f"  - {report_path.name}")
    print("  - summary_stats.csv")
    print("  - distributions.png")
    print("  - correlation_matrix.png")


if __name__ == "__main__":
    main()

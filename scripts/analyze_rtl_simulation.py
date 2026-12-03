
from pathlib import Path
import re

import pandas as pd
import matplotlib.pyplot as plt

# Define project directories
ROOT = Path(__file__).resolve().parents[1]
SIM_DIR = ROOT / "results" / "rtl_simulation"
OUTPUT_DIR = ROOT / "results" / "rtl_analysis"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Define completed RTL simulation experiments
experiments = [
    {
        "experiment": "8x8_single",
        "directory": "ugv_cnn",
        "rows": 8,
        "cols": 8,
        "images": 1,
    },
    {
        "experiment": "8x8_extended",
        "directory": "ugv_cnn_5images",
        "rows": 8,
        "cols": 8,
        "images": 5,
    },
    {
        "experiment": "4x4_extended",
        "directory": "ugv_cnn_4x4_5images",
        "rows": 4,
        "cols": 4,
        "images": 5,
    },
]

# Extract numerical results from saved simulation logs
def extract_value(text, patterns):
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return int(match.group(1).replace(",", ""))

    raise ValueError(f"Missing metric: {patterns}")


records = []

for exp in experiments:
    log_path = (
        SIM_DIR
        / exp["directory"]
        / "rtl_simulation_result.txt"
    )

    text = log_path.read_text(encoding="utf-8-sig")

    input_words = extract_value(text, [
        r"Input words:\s*([\d,]+)",
        r"([\d,]+)\s+in words",
    ])

    output_words = extract_value(text, [
        r"(?:Verified )?Output words:\s*([\d,]+)",
        r"([\d,]+)\s+out words",
    ])

    cycles = extract_value(text, [
        r"(?:Total simulation |Total execution )?Cycles:\s*([\d,]+)",
        r"([\d,]+)\s+cycles",
    ])

    status = (
        "PASS"
        if re.search(
            r"PASS\s+\d+x\d+|(?:Verification status|Status):\s*PASS",
            text,
            re.IGNORECASE,
        )
        else "UNCONFIRMED"
    )

    records.append({
        "experiment": exp["experiment"],
        "array": f'{exp["rows"]}x{exp["cols"]}',
        "rows": exp["rows"],
        "cols": exp["cols"],
        "processing_elements": exp["rows"] * exp["cols"],
        "images": exp["images"],
        "input_words": input_words,
        "verified_output_words": output_words,
        "total_cycles": cycles,
        "average_cycles_per_image": cycles / exp["images"],
        "simulated_time_ms": cycles * 10 / 1e6,
        "verification_status": status,
    })

# Save consolidated RTL simulation results
df = pd.DataFrame(records)

df.to_csv(
    OUTPUT_DIR / "rtl_simulation_summary.csv",
    index=False,
)

print("\nRTL Simulation Summary")
print(df.to_string(index=False))

# Select equivalent five-image workloads
comparison = (
    df[df["images"] == 5]
    .sort_values("processing_elements")
    .copy()
)

if len(comparison) != 2:
    raise ValueError("Expected two five-image experiments.")

if not comparison["verification_status"].eq("PASS").all():
    raise ValueError("Both experiments must have PASS status.")

cycles_4x4 = comparison.iloc[0]["total_cycles"]
cycles_8x8 = comparison.iloc[1]["total_cycles"]

speedup = cycles_4x4 / cycles_8x8
cycles_saved = cycles_4x4 - cycles_8x8
cycle_reduction = cycles_saved / cycles_4x4 * 100

metrics = pd.DataFrame([{
    "baseline": "4x4",
    "comparison": "8x8",
    "cycles_saved": cycles_saved,
    "cycle_reduction_percent": cycle_reduction,
    "relative_cycle_speedup": speedup,
}])

metrics.to_csv(
    OUTPUT_DIR / "architecture_comparison.csv",
    index=False,
)

print("\nArchitectural Comparison")
print(f"Cycles saved: {cycles_saved:,}")
print(f"Cycle reduction: {cycle_reduction:.2f}%")
print(f"Relative cycle speedup: {speedup:.4f}x")

# Configure publication-style visualizations
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

colors = ["#94A3B8", "#2563EB"]


def plot_comparison(column, ylabel, title, filename):
    fig, ax = plt.subplots(figsize=(7, 5))

    bars = ax.bar(
        comparison["array"],
        comparison[column],
        color=colors,
        width=0.5,
    )

    ax.bar_label(
        bars,
        labels=[
            f"{value:,.0f}"
            for value in comparison[column]
        ],
        padding=5,
    )

    ax.set_xlabel("Systolic Array Configuration")
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontweight="bold")
    ax.set_ylim(0, comparison[column].max() * 1.2)
    ax.ticklabel_format(style="plain", axis="y")
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    ax.set_axisbelow(True)

    fig.tight_layout()

    fig.savefig(
        OUTPUT_DIR / f"{filename}.png",
        dpi=300,
        bbox_inches="tight",
    )

    fig.savefig(
        OUTPUT_DIR / f"{filename}.pdf",
        bbox_inches="tight",
    )

    plt.close(fig)


# Figure 1: Total RTL execution cycles
plot_comparison(
    "total_cycles",
    "Total Execution Cycles",
    "RTL Execution Cycle Comparison",
    "total_execution_cycles",
)

# Figure 2: Average execution cycles per image
plot_comparison(
    "average_cycles_per_image",
    "Average Cycles per Image",
    "Average Execution Cycles per Image",
    "average_cycles_per_image",
)

# Figure 3: Number of processing elements
plot_comparison(
    "processing_elements",
    "Number of Processing Elements",
    "Systolic Array Processing Elements",
    "processing_elements",
)

print(f"\nResults saved to: {OUTPUT_DIR}")

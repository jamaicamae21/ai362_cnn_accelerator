
"""
Physical FPGA Performance Analysis for UGV CNN Classification.

This script analyzes actual physical FPGA inference reports
for the 4x4 and 8x8 systolic array architectures.

Outputs:
    - Experiment-level performance metrics
    - Layer-wise performance metrics
    - Architectural speedup comparison
    - Batch processing efficiency
    - Classification accuracy comparison
    - Publication-quality PNG and PDF figures
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


# Project paths
ROOT = Path(__file__).resolve().parents[1]

INPUT_DIR = ROOT / "results" / "physical_fpga"
OUTPUT_DIR = ROOT / "results" / "physical_fpga_analysis"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# Expected experimental workloads
WORKLOADS = {
    "single": 1,
    "5images": 5,
    "validation": 275,
    "test": 263,
}

WORKLOAD_LABELS = {
    "single": "Single Image",
    "5images": "Five Images",
    "validation": "Validation",
    "test": "Test",
}

ARCHITECTURES = ["4x4", "8x8"]

LAYER_ORDER = ["conv1", "conv2", "conv3", "fc1", "fc2"]

COLORS = {
    "4x4": "#4472C4",
    "8x8": "#ED7D31",
}


# Configure publication-quality plots
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.titlesize": 13,
    "axes.labelsize": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.fontsize": 10,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "pdf.fonttype": 42,
})


def save_figure(fig, filename):
    """Save each figure in PNG and PDF formats."""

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


def safe_divide(numerator, denominator):
    """Prevent division-by-zero errors."""

    return numerator / denominator if denominator > 0 else np.nan


def calculate_utilization(macs, busy_cycles, pes):
    """Calculate busy-cycle-weighted MAC utilization."""

    return 100 * safe_divide(macs, busy_cycles * pes)


def load_reports():
    """Load and validate all eight physical FPGA reports."""

    experiment_records = []
    layer_records = []

    for architecture in ARCHITECTURES:

        for workload, expected_images in WORKLOADS.items():

            experiment = f"{architecture}_{workload}"

            report_path = (
                INPUT_DIR / experiment / "report.json"
            )

            if not report_path.exists():
                raise FileNotFoundError(report_path)

            with report_path.open(
                "r", encoding="utf-8"
            ) as file:
                report = json.load(file)

            build = report["build"]

            rows = build["rows"]
            cols = build["cols"]
            pes = rows * cols
            clock_hz = build["clk_hz"]

            images = report["images"]
            starts = pd.DataFrame(report["starts"])

            # Verify report correctness and configuration
            assert f"{rows}x{cols}" == architecture
            assert images == expected_images
            assert report["exit_code"] == 0
            assert report["bit_exact"] is True
            assert report["first_mismatch"] is None
            assert report["mode"] == "chained"
            assert report["wall_s"] > 0
            assert not starts.empty

            expected_clock = {
                "4x4": 47_619_047,
                "8x8": 25_000_000,
            }[architecture]

            assert clock_hz == expected_clock

            # Aggregate accelerator execution records
            total_macs = int(starts["macs"].sum())

            busy_cycles = int(
                starts["busy_cycles"].sum()
            )

            active_cycles = int(
                starts["active_cycles"].sum()
            )

            busy_ms = starts["busy_ms"].sum()
            active_ms = starts["active_ms"].sum()

            wall_s = report["wall_s"]
            wall_ms = wall_s * 1000

            latency_ms = wall_ms / images
            throughput = images / wall_s

            # Verify reported latency and counter conversions
            assert np.isclose(
                latency_ms,
                report["ms_per_image"],
            )

            assert np.isclose(
                busy_ms,
                busy_cycles / clock_hz * 1000,
            )

            assert np.isclose(
                active_ms,
                active_cycles / clock_hz * 1000,
            )

            # Overall weighted MAC utilization
            utilization = calculate_utilization(
                total_macs,
                busy_cycles,
                pes,
            )

            # Theoretical peak: one MAC per PE per cycle
            peak_gmacs = pes * clock_hz / 1e9

            # Effective performance based on busy time
            busy_gmacs = safe_divide(
                total_macs,
                busy_ms * 1e6,
            )

            # Effective performance based on wall-clock time
            wall_gmacs = safe_divide(
                total_macs,
                wall_s * 1e9,
            )

            experiment_records.append({
                "experiment": experiment,
                "architecture": architecture,
                "workload": workload,
                "images": images,
                "rows": rows,
                "cols": cols,
                "processing_elements": pes,
                "clock_mhz": clock_hz / 1e6,
                "batch_capacity": report["plan"]["B"],
                "starts": len(starts),
                "total_macs": total_macs,
                "macs_per_image": total_macs / images,
                "wall_s": wall_s,
                "wall_ms": wall_ms,
                "latency_ms_per_image": latency_ms,
                "throughput_images_s": throughput,
                "busy_cycles": busy_cycles,
                "active_cycles": active_cycles,
                "busy_ms": busy_ms,
                "active_ms": active_ms,
                "busy_ms_per_image": busy_ms / images,
                "active_ms_per_image": active_ms / images,
                "host_ops_ms": report["host_ops_s"] * 1000,
                "link_ms": report["link_s"] * 1000,
                "mac_utilization_pct": utilization,
                "peak_gmacs": peak_gmacs,
                "busy_gmacs": busy_gmacs,
                "wall_gmacs": wall_gmacs,
                "accuracy_pct": report["accuracy"] * 100,
                "bit_exact": report["bit_exact"],
                "exit_code": report["exit_code"],
                "mode": report["mode"],
            })

            # Aggregate START records by CNN layer
            for layer, group in starts.groupby("layer"):

                layer_macs = int(group["macs"].sum())

                layer_busy_cycles = int(
                    group["busy_cycles"].sum()
                )

                layer_active_cycles = int(
                    group["active_cycles"].sum()
                )

                layer_busy_ms = group["busy_ms"].sum()
                layer_active_ms = group["active_ms"].sum()

                layer_records.append({
                    "experiment": experiment,
                    "architecture": architecture,
                    "workload": workload,
                    "images": images,
                    "layer": layer,
                    "starts": len(group),
                    "total_macs": layer_macs,
                    "busy_cycles": layer_busy_cycles,
                    "active_cycles": layer_active_cycles,
                    "busy_ms": layer_busy_ms,
                    "active_ms": layer_active_ms,
                    "busy_ms_per_image": (
                        layer_busy_ms / images
                    ),
                    "active_ms_per_image": (
                        layer_active_ms / images
                    ),
                    "busy_time_share_pct": (
                        100 * safe_divide(
                            layer_busy_ms,
                            busy_ms,
                        )
                    ),
                    "mac_utilization_pct": (
                        calculate_utilization(
                            layer_macs,
                            layer_busy_cycles,
                            pes,
                        )
                    ),
                    "busy_gmacs": safe_divide(
                        layer_macs,
                        layer_busy_ms * 1e6,
                    ),
                })

            print(f"[PASS] Loaded {experiment}")

    experiments = pd.DataFrame(experiment_records)
    layers = pd.DataFrame(layer_records)

    return experiments, layers


def compare_architectures(experiments):
    """Compare architectures using identical workloads."""

    records = []

    for workload in WORKLOADS:

        a = experiments[
            (experiments["architecture"] == "4x4")
            & (experiments["workload"] == workload)
        ].iloc[0]

        b = experiments[
            (experiments["architecture"] == "8x8")
            & (experiments["workload"] == workload)
        ].iloc[0]

        # Ensure both architectures execute equal workloads
        assert a["images"] == b["images"]
        assert a["total_macs"] == b["total_macs"]

        records.append({
            "workload": workload,
            "images": a["images"],
            "wall_ms_4x4": a["wall_ms"],
            "wall_ms_8x8": b["wall_ms"],
            "latency_ms_4x4": a["latency_ms_per_image"],
            "latency_ms_8x8": b["latency_ms_per_image"],
            "throughput_4x4": a["throughput_images_s"],
            "throughput_8x8": b["throughput_images_s"],
            "busy_cycles_4x4": a["busy_cycles"],
            "busy_cycles_8x8": b["busy_cycles"],
            "busy_ms_4x4": a["busy_ms"],
            "busy_ms_8x8": b["busy_ms"],
            "wall_speedup_4x4_over_8x8": (
                b["wall_s"] / a["wall_s"]
            ),
            "wall_speedup_8x8_over_4x4": (
                a["wall_s"] / b["wall_s"]
            ),
            "busy_speedup_4x4_over_8x8": (
                safe_divide(b["busy_ms"], a["busy_ms"])
            ),
            "busy_cycle_reduction_8x8_pct": (
                100 * (
                    1 - b["busy_cycles"] / a["busy_cycles"]
                )
            ),
            "wall_time_reduction_4x4_pct": (
                100 * (1 - a["wall_s"] / b["wall_s"])
            ),
            "utilization_4x4_pct": a["mac_utilization_pct"],
            "utilization_8x8_pct": b["mac_utilization_pct"],
            "accuracy_4x4_pct": a["accuracy_pct"],
            "accuracy_8x8_pct": b["accuracy_pct"],
        })

    return pd.DataFrame(records)


def calculate_batch_efficiency(experiments):
    """Measure throughput improvement over single-image runs."""

    records = []

    for architecture in ARCHITECTURES:

        subset = experiments[
            experiments["architecture"] == architecture
        ]

        baseline = subset[
            subset["workload"] == "single"
        ].iloc[0]

        for _, row in subset.iterrows():

            records.append({
                "architecture": architecture,
                "workload": row["workload"],
                "images": row["images"],
                "latency_ms_per_image": (
                    row["latency_ms_per_image"]
                ),
                "throughput_images_s": (
                    row["throughput_images_s"]
                ),
                "throughput_gain_over_single": (
                    row["throughput_images_s"]
                    / baseline["throughput_images_s"]
                ),
                "per_image_latency_reduction_pct": (
                    100 * (
                        1
                        - row["latency_ms_per_image"]
                        / baseline["latency_ms_per_image"]
                    )
                ),
            })

    return pd.DataFrame(records)


def plot_comparison(
    experiments,
    metric,
    ylabel,
    title,
    filename,
    decimals=2,
    ylim=None,
):
    """Generate grouped architecture comparison plots."""

    fig, ax = plt.subplots(figsize=(9, 5))

    x = np.arange(len(WORKLOADS))
    width = 0.35

    for index, architecture in enumerate(ARCHITECTURES):

        subset = experiments[
            experiments["architecture"] == architecture
        ].set_index("workload").loc[list(WORKLOADS)]

        offset = (index - 0.5) * width

        bars = ax.bar(
            x + offset,
            subset[metric],
            width,
            label=architecture.replace("x", "×"),
            color=COLORS[architecture],
        )

        ax.bar_label(
            bars,
            fmt=f"%.{decimals}f",
            padding=3,
            fontsize=9,
        )

    ax.set_xticks(x)
    ax.set_xticklabels(list(WORKLOAD_LABELS.values()))
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)

    if ylim is not None:
        ax.set_ylim(*ylim)
    else:
        ax.set_ylim(0, ax.get_ylim()[1] * 1.15)

    save_figure(fig, filename)


def plot_speedup(comparison):
    """Plot 4x4 wall-clock speedup relative to 8x8."""

    fig, ax = plt.subplots(figsize=(8, 5))

    values = comparison["wall_speedup_4x4_over_8x8"]

    bars = ax.bar(
        list(WORKLOAD_LABELS.values()),
        values,
        color=COLORS["4x4"],
        width=0.55,
    )

    ax.axhline(
        1.0,
        color="gray",
        linestyle="--",
        label="Equal performance",
    )

    ax.bar_label(bars, fmt="%.2fx", padding=4)

    ax.set_ylabel("Speedup (×)")
    ax.set_title("4×4 Wall-Clock Speedup Relative to 8×8")
    ax.set_ylim(0, max(1.0, values.max()) * 1.25)
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)

    save_figure(fig, "architectural_speedup")


def plot_layer_comparison(layers, metric, ylabel, filename):
    """Compare CNN layers using the full validation workload."""

    fig, ax = plt.subplots(figsize=(9, 5))

    x = np.arange(len(LAYER_ORDER))
    width = 0.35

    for index, architecture in enumerate(ARCHITECTURES):

        subset = layers[
            (layers["architecture"] == architecture)
            & (layers["workload"] == "validation")
        ].set_index("layer").loc[LAYER_ORDER]

        bars = ax.bar(
            x + (index - 0.5) * width,
            subset[metric],
            width,
            label=architecture.replace("x", "×"),
            color=COLORS[architecture],
        )

        ax.bar_label(
            bars,
            fmt="%.3f",
            padding=3,
            fontsize=8,
        )

    ax.set_xticks(x)
    ax.set_xticklabels(
        [layer.upper() for layer in LAYER_ORDER]
    )

    ax.set_ylabel(ylabel)
    ax.set_title(f"{ylabel} by Layer — Validation Set")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)
    ax.set_ylim(0, ax.get_ylim()[1] * 1.20)

    save_figure(fig, filename)


def main():

    print("Physical FPGA Performance Analysis")
    print(f"Input:  {INPUT_DIR}")
    print(f"Output: {OUTPUT_DIR}\n")

    experiments, layers = load_reports()

    comparison = compare_architectures(experiments)

    batch_efficiency = calculate_batch_efficiency(
        experiments
    )

    # Save detailed numerical results
    experiments.to_csv(
        OUTPUT_DIR / "performance_summary.csv",
        index=False,
    )

    layers.to_csv(
        OUTPUT_DIR / "layer_performance.csv",
        index=False,
    )

    comparison.to_csv(
        OUTPUT_DIR / "architecture_comparison.csv",
        index=False,
    )

    batch_efficiency.to_csv(
        OUTPUT_DIR / "batch_efficiency.csv",
        index=False,
    )

    # Save classification correctness results separately
    experiments[[
        "architecture",
        "workload",
        "images",
        "accuracy_pct",
        "bit_exact",
        "exit_code",
    ]].to_csv(
        OUTPUT_DIR / "inference_correctness.csv",
        index=False,
    )

    # Generate experiment-level visualizations
    plot_comparison(
        experiments,
        "wall_s",
        "Execution Time (s)",
        "Physical FPGA Execution Time",
        "execution_time",
        decimals=3,
    )

    plot_comparison(
        experiments,
        "latency_ms_per_image",
        "Latency (ms/image)",
        "Average Inference Latency",
        "inference_latency",
    )

    plot_comparison(
        experiments,
        "throughput_images_s",
        "Throughput (images/s)",
        "Physical FPGA Inference Throughput",
        "inference_throughput",
    )

    plot_comparison(
        experiments,
        "busy_ms_per_image",
        "Busy Time (ms/image)",
        "Accelerator Busy Time per Image",
        "accelerator_busy_time",
        decimals=3,
    )

    plot_comparison(
        experiments,
        "mac_utilization_pct",
        "MAC Utilization (%)",
        "Weighted MAC Utilization",
        "mac_utilization",
        ylim=(0, 115),
    )

    plot_comparison(
        experiments,
        "busy_gmacs",
        "Performance (GMAC/s)",
        "Busy-Time-Based Computational Performance",
        "computational_performance",
    )

    plot_comparison(
        experiments,
        "accuracy_pct",
        "Accuracy (%)",
        "Physical FPGA Classification Accuracy",
        "classification_accuracy",
        ylim=(0, 115),
    )

    plot_comparison(
        batch_efficiency,
        "throughput_gain_over_single",
        "Throughput Gain (×)",
        "Throughput Gain over Single-Image Inference",
        "batch_efficiency",
    )

    plot_speedup(comparison)

    plot_layer_comparison(
        layers,
        "busy_ms_per_image",
        "Busy Time (ms/image)",
        "layer_busy_time",
    )

    plot_layer_comparison(
        layers,
        "mac_utilization_pct",
        "MAC Utilization (%)",
        "layer_mac_utilization",
    )

    # Display key results in the terminal
    display_columns = [
        "experiment",
        "images",
        "clock_mhz",
        "starts",
        "wall_s",
        "latency_ms_per_image",
        "throughput_images_s",
        "busy_ms_per_image",
        "mac_utilization_pct",
        "busy_gmacs",
        "accuracy_pct",
        "bit_exact",
    ]

    print("\nPHYSICAL FPGA PERFORMANCE SUMMARY\n")

    print(
        experiments[display_columns]
        .round(4)
        .to_string(index=False)
    )

    print("\nARCHITECTURAL COMPARISON\n")

    print(
        comparison[[
            "workload",
            "wall_speedup_4x4_over_8x8",
            "busy_speedup_4x4_over_8x8",
            "busy_cycle_reduction_8x8_pct",
            "wall_time_reduction_4x4_pct",
        ]].round(4).to_string(index=False)
    )

    print("\nBATCH PROCESSING EFFICIENCY\n")

    print(
        batch_efficiency.round(4)
        .to_string(index=False)
    )

    print("\nAnalysis completed successfully.")
    print(f"Results saved to: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()

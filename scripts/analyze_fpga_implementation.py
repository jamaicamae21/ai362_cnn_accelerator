"""
FPGA Implementation Analysis

Project:
FPGA-Based Acceleration of a Lightweight CNN
for UGV Classification in Aerial Images

Purpose:
Compare the post-implementation results of the
4x4 and 8x8 systolic array architectures.

The results represent Vivado post-route analysis,
not measured physical FPGA inference performance.
"""

import re
from pathlib import Path

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt


# Project directories

ROOT = Path(__file__).resolve().parents[1]
HARDWARE_DIR = ROOT / "hardware"
OUTPUT_DIR = ROOT / "results" / "hardware_analysis"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# FPGA architecture configurations

CONFIGS = {
    "4x4": {
        "report_dir": HARDWARE_DIR / "build_4x4" / "build",
        "rows": 4,
        "cols": 4,
        "clock_divider": 21,
        "address_width": 14,
    },
    "8x8": {
        "report_dir": HARDWARE_DIR / "build_8x8" / "build",
        "rows": 8,
        "cols": 8,
        "clock_divider": 40,
        "address_width": 14,
    },
}

INITIAL_8X8_DIR = (
    HARDWARE_DIR / "build_8x8" / "build_div36"
)


# Visualization settings

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.titlesize": 14,
    "axes.labelsize": 12,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 150,
    "savefig.dpi": 300,
})

COLORS = {
    "4x4": "#4472C4",
    "8x8": "#ED7D31",
}

NUMBER = r"[-+]?\d[\d,]*(?:\.\d+)?"


# Utility functions

def read_report(path):
    """Read a Vivado report and check its existence."""

    if not path.is_file():
        raise FileNotFoundError(
            f"Required report not found: {path}"
        )

    return path.read_text(
        encoding="utf-8",
        errors="replace",
    )


def to_number(value):
    """Convert report values into numeric values."""

    return float(value.replace(",", ""))


def save_table(df, filename):
    """Save a DataFrame as a CSV file."""

    path = OUTPUT_DIR / filename
    df.to_csv(path, index=False)

    print(f"Saved: {path.name}")


def save_figure(fig, filename):
    """Save figures in PNG and vector PDF formats."""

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

    print(f"Saved: {filename}.png")
    print(f"Saved: {filename}.pdf")


# Resource utilization extraction

def extract_resource(text, aliases):
    """
    Extract used resources, available resources,
    and utilization percentage from a Vivado table.
    """

    for line in text.splitlines():

        if not line.strip().startswith("|"):
            continue

        cells = [
            cell.strip()
            for cell in line.strip().strip("|").split("|")
        ]

        if len(cells) < 5:
            continue

        resource_name = cells[0].replace("*", "").strip()

        if resource_name not in aliases:
            continue

        try:
            used = to_number(cells[1])
            available = to_number(cells[-2])
            utilization = to_number(cells[-1])

            return {
                "used": used,
                "available": available,
                "utilization_percent": utilization,
            }

        except ValueError:
            continue

    raise ValueError(
        f"Resource not found in utilization report: {aliases}"
    )


def parse_utilization(report_dir, architecture):
    """Extract primary FPGA resource utilization."""

    text = read_report(report_dir / "util.rpt")

    resources = {
        "LUT": ["Slice LUTs", "CLB LUTs"],
        "FF": ["Slice Registers", "CLB Registers"],
        "BRAM": ["Block RAM Tile"],
        "DSP": ["DSPs"],
        "Slice": ["Slice", "Slices"],
    }

    records = []

    for resource, aliases in resources.items():

        values = extract_resource(text, aliases)

        records.append({
            "architecture": architecture,
            "resource": resource,
            **values,
        })

    return records


# Timing report extraction

def extract_numeric_row(text, header_pattern, count):
    """
    Find a numeric table row following a report header.
    """

    lines = text.splitlines()

    for index, line in enumerate(lines):

        if not re.search(
            header_pattern,
            line,
            flags=re.IGNORECASE,
        ):
            continue

        for candidate in lines[index + 1:index + 12]:

            tokens = candidate.strip().split()

            if len(tokens) < count:
                continue

            if all(
                re.fullmatch(NUMBER, token)
                for token in tokens[:count]
            ):
                return [
                    to_number(token)
                    for token in tokens[:count]
                ]

    raise ValueError(
        f"Could not locate numeric row: {header_pattern}"
    )


def parse_timing(report_dir, architecture, clock_divider):
    """Extract overall and accelerator-domain timing."""

    text = read_report(
        report_dir / "timing_summary.rpt"
    )

    values = extract_numeric_row(
        text,
        r"WNS\(ns\).*TNS\(ns\).*WHS\(ns\)",
        12,
    )

    (
        wns,
        tns,
        setup_fail,
        setup_total,
        whs,
        ths,
        hold_fail,
        hold_total,
        wpws,
        tpws,
        pulse_fail,
        pulse_total,
    ) = values

    accelerator_wns = None
    accelerator_whs = None

    # Search the intra-clock timing summary.
    # Restrict the search to this section to avoid
    # confusing it with the clock definition table.

    section = re.search(
        r"Intra Clock Table(.*?)(?:Inter Clock Table)",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )

    if section:

        for line in section.group(1).splitlines():

            if not re.match(
                r"^\s*clk_acc_unbuf\s+",
                line,
            ):
                continue

            tokens = line.strip().split()[1:]

            if len(tokens) >= 8:
                accelerator_wns = to_number(tokens[0])
                accelerator_whs = to_number(tokens[4])
                break

    if accelerator_wns is None:
        raise ValueError(
            f"Accelerator timing row not found: {architecture}"
        )

    # Verify the clock period and frequency using
    # the Vivado Clock Summary table.

    clock_match = re.search(
        rf"^\s*clk_acc_unbuf\s+"
        rf"\{{[^}}]+\}}\s+"
        rf"({NUMBER})\s+({NUMBER})",
        text,
        flags=re.MULTILINE,
    )

    if not clock_match:
        raise ValueError(
            f"Accelerator clock not found: {architecture}"
        )

    clock_period = to_number(clock_match.group(1))
    clock_frequency = to_number(clock_match.group(2))

    if not np.isclose(clock_period, clock_divider):
        raise ValueError(
            f"Clock period mismatch for {architecture}: "
            f"expected {clock_divider} ns, "
            f"found {clock_period} ns"
        )

    timing_met = (
        wns >= 0
        and whs >= 0
        and wpws >= 0
        and setup_fail == 0
        and hold_fail == 0
        and pulse_fail == 0
    )

    return {
        "architecture": architecture,
        "clock_divider": clock_divider,
        "clock_period_ns": clock_period,
        "clock_frequency_mhz": clock_frequency,
        "wns_ns": wns,
        "tns_ns": tns,
        "whs_ns": whs,
        "ths_ns": ths,
        "wpws_ns": wpws,
        "tpws_ns": tpws,
        "setup_failing_endpoints": int(setup_fail),
        "setup_total_endpoints": int(setup_total),
        "hold_failing_endpoints": int(hold_fail),
        "hold_total_endpoints": int(hold_total),
        "pulse_width_failing_endpoints": int(pulse_fail),
        "pulse_width_total_endpoints": int(pulse_total),
        "accelerator_wns_ns": accelerator_wns,
        "accelerator_whs_ns": accelerator_whs,
        "timing_status": "PASS" if timing_met else "FAIL",
    }


# Routing report extraction

def extract_net_count(text, label):
    """Extract a net count from a routing report."""

    match = re.search(
        rf"# of {re.escape(label)}\.*\s*:\s*([\d,]+)",
        text,
        flags=re.IGNORECASE,
    )

    if not match:
        raise ValueError(
            f"Routing metric not found: {label}"
        )

    return int(match.group(1).replace(",", ""))


def parse_routing(report_dir, architecture):
    """Extract routing completion and net counts."""

    text = read_report(
        report_dir / "route_status.rpt"
    )

    logical = extract_net_count(text, "logical nets")

    not_required = extract_net_count(
        text,
        "nets not needing routing",
    )

    internal = extract_net_count(
        text,
        "internally routed nets",
    )

    no_loads = extract_net_count(
        text,
        "nets with no loads",
    )

    routable = extract_net_count(text, "routable nets")
    routed = extract_net_count(text, "fully routed nets")

    errors = extract_net_count(
        text,
        "nets with routing errors",
    )

    completion = (
        routed / routable * 100
        if routable > 0
        else 100.0
    )

    return {
        "architecture": architecture,
        "logical_nets": logical,
        "nets_not_needing_routing": not_required,
        "internally_routed_nets": internal,
        "nets_with_no_loads": no_loads,
        "routable_nets": routable,
        "fully_routed_nets": routed,
        "unrouted_nets": routable - routed,
        "routing_errors": errors,
        "routing_completion_percent": completion,
        "routing_status": (
            "PASS"
            if routed == routable and errors == 0
            else "FAIL"
        ),
    }


# Bus skew report extraction

def parse_bus_skew(report_dir, architecture):
    """Extract bus skew metrics from the summary table."""

    text = read_report(
        report_dir / "bus_skew.rpt"
    )

    section = re.search(
        r"1\.\s+Bus Skew Report Summary\s*\n"
        r"-+\s*\n"
        r"(.*?)"
        r"2\.\s+Bus Skew Report Per Constraint",
        text,
        flags=re.DOTALL,
    )

    if not section:
        raise ValueError(
            f"Bus skew summary not found: {architecture}"
        )

    matches = re.findall(
        rf"\b(?:Slow|Fast)\s+"
        rf"({NUMBER})\s+"
        rf"({NUMBER})\s+"
        rf"({NUMBER})",
        section.group(1),
    )

    if not matches:
        raise ValueError(
            f"No bus skew constraints found: {architecture}"
        )

    values = [
        tuple(to_number(value) for value in row)
        for row in matches
    ]

    requirements = [row[0] for row in values]
    actual_skews = [row[1] for row in values]
    slacks = [row[2] for row in values]

    violations = sum(slack < 0 for slack in slacks)

    return {
        "architecture": architecture,
        "constraints": len(values),
        "minimum_requirement_ns": min(requirements),
        "maximum_actual_skew_ns": max(actual_skews),
        "worst_bus_skew_slack_ns": min(slacks),
        "violated_constraints": violations,
        "bus_skew_status": (
            "PASS" if violations == 0 else "FAIL"
        ),
    }


# CDC report extraction

def parse_cdc(report_dir, architecture):
    """
    Extract CDC waiver counts and endpoint classifications
    from the Vivado CDC summary report.

    Waived endpoints are reported separately from
    non-waived endpoint classifications.
    """

    text = read_report(report_dir / "cdc.rpt")

    # Extract the waiver summary table.

    waiver_section = re.search(
        r"ID\s+Waived Endpoints\s*\n"
        r"[-\s]+\n"
        r"(.*?)"
        r"(?=^\s*Severity\b)",
        text,
        flags=re.MULTILINE | re.DOTALL,
    )

    if not waiver_section:
        raise ValueError(
            f"CDC waiver table not found: {architecture}"
        )

    # Extract each CDC rule and its waived endpoint count.

    waiver_matches = re.findall(
        r"^\s*(CDC-\d+)\s+([\d,]+)\s*$",
        waiver_section.group(1),
        flags=re.MULTILINE,
    )

    if not waiver_matches:
        raise ValueError(
            f"No CDC waiver entries found: {architecture}"
        )

    waiver_counts = {
        rule: int(count.replace(",", ""))
        for rule, count in waiver_matches
    }

    waived_cdc1 = waiver_counts.get("CDC-1", 0)
    waived_cdc13 = waiver_counts.get("CDC-13", 0)

    total_waived = sum(waiver_counts.values())

    # Initialize non-waived endpoint counters.

    total_endpoints = 0
    safe_endpoints = 0
    unsafe_endpoints = 0
    unknown_endpoints = 0
    no_async_reg = 0

    warning_rows = 0
    info_rows = 0
    critical_rows = 0
    parsed_rows = 0

    # Extract the last five numeric columns from
    # each CDC clock-crossing summary row.
    #
    # Columns:
    # Endpoints, Safe, Unsafe, Unknown, No ASYNC_REG

    for line in text.splitlines():

        severity_match = re.match(
            r"^\s*(Critical|Warning|Info)\s+",
            line,
        )

        if not severity_match:
            continue

        values = re.search(
            r"([\d,]+)\s+"
            r"([\d,]+)\s+"
            r"([\d,]+)\s+"
            r"([\d,]+)\s+"
            r"([\d,]+)\s*$",
            line,
        )

        if not values:
            raise ValueError(
                f"Unable to parse CDC row: {line}"
            )

        (
            endpoints,
            safe,
            unsafe,
            unknown,
            missing_async,
        ) = [
            int(value.replace(",", ""))
            for value in values.groups()
        ]

        total_endpoints += endpoints
        safe_endpoints += safe
        unsafe_endpoints += unsafe
        unknown_endpoints += unknown
        no_async_reg += missing_async

        parsed_rows += 1

        severity = severity_match.group(1)

        if severity == "Critical":
            critical_rows += 1

        elif severity == "Warning":
            warning_rows += 1

        elif severity == "Info":
            info_rows += 1

    # Prevent empty or incomplete tables from being
    # incorrectly interpreted as successful verification.

    if parsed_rows == 0:
        raise ValueError(
            f"No CDC crossing rows found: {architecture}"
        )

    # Check endpoint classification consistency.

    if total_endpoints != (
        safe_endpoints
        + unsafe_endpoints
        + unknown_endpoints
    ):
        raise ValueError(
            f"CDC endpoint count mismatch: {architecture}"
        )

    # Assess the reported non-waived endpoints only.
    # This does not independently validate waived paths.

    cdc_status = (
        "PASS_NON_WAIVED"
        if (
            unsafe_endpoints == 0
            and unknown_endpoints == 0
            and no_async_reg == 0
            and critical_rows == 0
        )
        else "REVIEW_REQUIRED"
    )

    return {
        "architecture": architecture,
        "waived_cdc1_endpoints": waived_cdc1,
        "waived_cdc13_endpoints": waived_cdc13,
        "total_waived_endpoints": total_waived,
        "non_waived_endpoints": total_endpoints,
        "safe_endpoints": safe_endpoints,
        "unsafe_endpoints": unsafe_endpoints,
        "unknown_endpoints": unknown_endpoints,
        "no_async_reg_endpoints": no_async_reg,
        "critical_crossing_rows": critical_rows,
        "warning_crossing_rows": warning_rows,
        "info_crossing_rows": info_rows,
        "cdc_status": cdc_status,
        "extraction_status": "EXTRACTED",
    }


# Visualization functions

def plot_resource_utilization(df):
    """Compare FPGA resource utilization percentages."""

    resources = ["LUT", "FF", "BRAM", "DSP", "Slice"]

    pivot = df.pivot(
        index="resource",
        columns="architecture",
        values="utilization_percent",
    ).reindex(resources)

    x = np.arange(len(resources))
    width = 0.35

    fig, ax = plt.subplots(figsize=(10, 5.5))

    for index, architecture in enumerate(CONFIGS):

        offset = (index - 0.5) * width

        bars = ax.bar(
            x + offset,
            pivot[architecture],
            width,
            label=architecture,
            color=COLORS[architecture],
        )

        ax.bar_label(
            bars,
            fmt="%.2f%%",
            padding=3,
            fontsize=9,
        )

    ax.set_title("FPGA Resource Utilization")
    ax.set_ylabel("Device utilization (%)")
    ax.set_xticks(x, resources)
    ax.set_ylim(0, 110)

    ax.axhline(
        100,
        color="gray",
        linestyle="--",
        linewidth=1,
        label="Device capacity",
    )

    ax.legend()
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    save_figure(fig, "resource_utilization")


def plot_clock_frequency(df):
    """Compare final timing-closed clock frequencies."""

    fig, ax = plt.subplots(figsize=(6.5, 5))

    bars = ax.bar(
        df["architecture"],
        df["clock_frequency_mhz"],
        color=[
            COLORS[name]
            for name in df["architecture"]
        ],
        width=0.5,
    )

    ax.bar_label(
        bars,
        fmt="%.2f MHz",
        padding=5,
    )

    ax.set_title("Accelerator Clock Frequency")
    ax.set_ylabel("Frequency (MHz)")
    ax.set_xlabel("Systolic array architecture")
    ax.set_ylim(
        0,
        df["clock_frequency_mhz"].max() * 1.2,
    )

    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    save_figure(fig, "clock_frequency")


def plot_timing_slack(df):
    """Compare overall and accelerator timing slack."""

    metrics = [
        "wns_ns",
        "accelerator_wns_ns",
        "whs_ns",
    ]

    labels = [
        "Overall WNS",
        "Accelerator WNS",
        "Overall WHS",
    ]

    x = np.arange(len(metrics))
    width = 0.35

    fig, ax = plt.subplots(figsize=(9, 5))

    for index, architecture in enumerate(CONFIGS):

        row = df.loc[
            df["architecture"] == architecture
        ].iloc[0]

        values = [
            row[metric] for metric in metrics
        ]

        bars = ax.bar(
            x + (index - 0.5) * width,
            values,
            width,
            color=COLORS[architecture],
            label=architecture,
        )

        ax.bar_label(
            bars,
            fmt="%.3f",
            padding=4,
        )

    ax.axhline(0, color="black", linewidth=1)
    ax.set_xticks(x, labels)
    ax.set_title("Post-Route Timing Slack")
    ax.set_ylabel("Slack (ns)")
    ax.set_ylim(
        0,
        df[metrics].max().max() * 1.25,
    )

    ax.legend()
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    save_figure(fig, "timing_slack")


def plot_routing_complexity(df):
    """Compare logical net distributions."""

    fig, ax = plt.subplots(figsize=(8, 5))

    categories = [
        (
            "fully_routed_nets",
            "Fully routed",
            "#4472C4",
        ),
        (
            "internally_routed_nets",
            "Internally routed",
            "#70AD47",
        ),
        (
            "nets_with_no_loads",
            "No loads",
            "#FFC000",
        ),
    ]

    bottom = np.zeros(len(df))

    for column, label, color in categories:

        values = df[column].to_numpy()

        ax.bar(
            df["architecture"],
            values,
            bottom=bottom,
            label=label,
            color=color,
            width=0.5,
        )

        bottom += values

    for index, total in enumerate(bottom):

        ax.text(
            index,
            total + 700,
            f"{int(total):,}",
            ha="center",
        )

    ax.set_title("FPGA Routing Complexity")
    ax.set_ylabel("Number of logical nets")
    ax.set_ylim(0, max(bottom) * 1.2)
    ax.legend()
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    save_figure(fig, "routing_complexity")


def plot_bus_skew(df):
    """Compare actual bus skew against its constraint."""

    fig, ax = plt.subplots(figsize=(7, 5))

    bars = ax.bar(
        df["architecture"],
        df["maximum_actual_skew_ns"],
        color=[
            COLORS[name]
            for name in df["architecture"]
        ],
        width=0.5,
    )

    ax.bar_label(
        bars,
        fmt="%.3f ns",
        padding=5,
    )

    limit = df["minimum_requirement_ns"].min()

    ax.axhline(
        limit,
        color="#C00000",
        linestyle="--",
        label=f"Constraint: {limit:.3f} ns",
    )

    ax.set_title("Maximum Bus Skew")
    ax.set_ylabel("Bus skew (ns)")
    ax.set_ylim(0, limit * 1.2)
    ax.legend()
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    save_figure(fig, "bus_skew_comparison")


def plot_timing_closure(df):
    """Show the 8x8 timing improvement after clock adjustment."""

    fig, ax = plt.subplots(figsize=(7.5, 5))

    labels = [
        f"Divider {row.clock_divider}\n"
        f"({row.clock_frequency_mhz:.2f} MHz)"
        for row in df.itertuples()
    ]

    values = df["accelerator_wns_ns"]

    colors = [
        "#C00000" if value < 0 else "#70AD47"
        for value in values
    ]

    bars = ax.bar(
        labels,
        values,
        color=colors,
        width=0.5,
    )

    ax.bar_label(
        bars,
        fmt="%+.3f ns",
        padding=5,
    )

    ax.axhline(
        0,
        color="black",
        linewidth=1,
        linestyle="--",
    )

    ax.set_title("8x8 Accelerator Timing Closure")
    ax.set_ylabel("Accelerator WNS (ns)")
    ax.set_ylim(
        min(values.min() - 0.15, -0.15),
        values.max() * 1.25,
    )

    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    save_figure(fig, "timing_closure_8x8")


# Main analysis pipeline

def main():

    print("FPGA Implementation Analysis")
    print(f"Project directory: {ROOT}")
    print(f"Output directory: {OUTPUT_DIR}")

    utilization_records = []
    timing_records = []
    routing_records = []
    bus_skew_records = []
    cdc_records = []
    configuration_records = []

    for architecture, config in CONFIGS.items():

        print(f"\nAnalyzing {architecture} architecture")

        report_dir = config["report_dir"]

        utilization_records.extend(
            parse_utilization(
                report_dir,
                architecture,
            )
        )

        timing_records.append(
            parse_timing(
                report_dir,
                architecture,
                config["clock_divider"],
            )
        )

        routing_records.append(
            parse_routing(
                report_dir,
                architecture,
            )
        )

        bus_skew_records.append(
            parse_bus_skew(
                report_dir,
                architecture,
            )
        )

        cdc_records.append(
            parse_cdc(
                report_dir,
                architecture,
            )
        )

        configuration_records.append({
            "architecture": architecture,
            "rows": config["rows"],
            "cols": config["cols"],
            "processing_elements": (
                config["rows"] * config["cols"]
            ),
            "address_width": config["address_width"],
            "bitstream_exists": (
                report_dir / "xem7320_top.bit"
            ).is_file(),
        })

    # Convert extracted records into tables.

    utilization_df = pd.DataFrame(utilization_records)
    timing_df = pd.DataFrame(timing_records)
    routing_df = pd.DataFrame(routing_records)
    bus_skew_df = pd.DataFrame(bus_skew_records)
    cdc_df = pd.DataFrame(cdc_records)
    configuration_df = pd.DataFrame(configuration_records)

    # Export individual report summaries.

    save_table(
        utilization_df,
        "resource_utilization.csv",
    )

    save_table(
        timing_df,
        "timing_comparison.csv",
    )

    save_table(
        routing_df,
        "routing_comparison.csv",
    )

    save_table(
        bus_skew_df,
        "bus_skew_comparison.csv",
    )

    save_table(
        cdc_df,
        "cdc_comparison.csv",
    )

    # Create a consolidated architecture summary.

    resource_wide = utilization_df.pivot(
        index="architecture",
        columns="resource",
        values=["used", "utilization_percent"],
    )

    resource_wide.columns = [
        f"{resource.lower()}_{metric}"
        for metric, resource in resource_wide.columns
    ]

    resource_wide = resource_wide.reset_index()

    summary_df = (
        configuration_df
        .merge(resource_wide, on="architecture")
        .merge(timing_df, on="architecture")
        .merge(routing_df, on="architecture")
        .merge(bus_skew_df, on="architecture")
        .merge(cdc_df, on="architecture")
    )

    # Explicitly distinguish implementation results
    # from physical FPGA validation.

    summary_df["physical_fpga_verified"] = False

    save_table(
        summary_df,
        "hardware_summary.csv",
    )

    # Generate architecture comparison figures.

    plot_resource_utilization(utilization_df)
    plot_clock_frequency(timing_df)
    plot_timing_slack(timing_df)
    plot_routing_complexity(routing_df)
    plot_bus_skew(bus_skew_df)

    # Compare the initial and final 8x8 timing results.

    initial_report = (
        INITIAL_8X8_DIR / "timing_summary.rpt"
    )

    if initial_report.is_file():

        initial_timing = parse_timing(
            INITIAL_8X8_DIR,
            "8x8_initial",
            36,
        )

        final_timing = timing_df.loc[
            timing_df["architecture"] == "8x8"
        ].iloc[0].to_dict()

        final_timing["architecture"] = "8x8_final"

        closure_df = pd.DataFrame([
            initial_timing,
            final_timing,
        ])

        save_table(
            closure_df,
            "timing_closure_8x8.csv",
        )

        plot_timing_closure(closure_df)

    else:

        print(
            "WARNING: Initial divider-36 timing report "
            "was not found. Timing closure comparison skipped."
        )

    # Display important results in the terminal.

    print("\nResource Utilization")
    print(utilization_df.to_string(index=False))

    print("\nTiming Comparison")

    print(
        timing_df[[
            "architecture",
            "clock_frequency_mhz",
            "wns_ns",
            "accelerator_wns_ns",
            "whs_ns",
            "timing_status",
        ]].to_string(index=False)
    )

    print("\nRouting Comparison")
    print(routing_df.to_string(index=False))

    print("\nBus Skew Comparison")
    print(bus_skew_df.to_string(index=False))

    print("\nCDC Comparison")
    print(cdc_df.to_string(index=False))

    print("\nFPGA implementation analysis completed.")
    print(f"Results saved to: {OUTPUT_DIR}")

    print(
        "\nNOTE: These results describe post-route "
        "implementation, not physical FPGA performance."
    )


if __name__ == "__main__":
    main()
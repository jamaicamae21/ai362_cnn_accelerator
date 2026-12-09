"""Consolidated B/P/H FPGA implementation analysis."""
from pathlib import Path
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "results" / "hardware_bph_analysis"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
CONFIGS = {v: dict(report_dir=ROOT / "hardware" / folder / "build", rows=n, cols=n, address_width=14, clock_divider=d) for v,folder,n,d in [("B","build_8x8",8,40),("P","build_4x4",4,21),("H","build_4x4_optimized",4,21)]}
INITIAL_8X8_DIR = ROOT / "hardware/build_8x8/build_div36"
COLORS = {"B":"#64748B", "P":"#2563EB", "H":"#16836B"}
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)"
plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":11, "axes.spines.top":False, "axes.spines.right":False, "axes.titleweight":"bold"})

def read_report(path):
    return path.read_text(encoding="utf-8", errors="replace")

def to_number(value):
    return float(value.replace(",", ""))

def save_table(df, name):
    df.to_csv(OUTPUT_DIR / name, index=False)

def save_figure(fig, name):
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / (name + ".png"), dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / (name + ".pdf"), bbox_inches="tight")
    plt.close(fig)

def extract_resource(text, aliases):
    for line in text.splitlines():
        fields = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(fields) >= 6 and fields[0] in aliases:
            return dict(used=to_number(fields[1]), available=to_number(fields[4]), utilization_percent=to_number(fields[5]))
    raise ValueError(f"Resource not found: {aliases}")

def parse_utilization(report_dir, architecture):
    text = read_report(report_dir / "util.rpt")
    resources = {"LUT":["Slice LUTs"], "FF":["Slice Registers"], "BRAM":["Block RAM Tile"], "DSP":["DSPs"], "Slice":["Slice"], "IOB":["Bonded IOB"]}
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


# Visualization functions (report extraction and calculations unchanged)
LABELS = ["B: Baseline\n8×8", "P: Parameter\n4×4", "H: RTL optimized\n4×4"]
LEGEND = ["B: Baseline (8×8)", "P: Parameter (4×4)", "H: RTL optimized (4×4)"]
INK = "#1e293b"
plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":11,
    "axes.labelcolor":INK, "text.color":INK, "xtick.color":"#334155",
    "ytick.color":"#334155", "axes.edgecolor":"#64748b", "pdf.fonttype":42,
    "axes.titleweight":"bold", "figure.facecolor":"white"})

def chart(title, subtitle, size=(8,5), axis="y"):
    fig, ax = plt.subplots(figsize=size)
    fig.suptitle(title, fontsize=17, fontweight="bold", y=.98)
    ax.set_title(subtitle, fontsize=10, fontweight="normal", color="#64748b", pad=15)
    ax.grid(axis=axis, color="#dbe2ea", linestyle="--", linewidth=.8)
    ax.set_axisbelow(True)
    return fig, ax

def ordered(df):
    return df.set_index("architecture").loc[list(CONFIGS)]

def labels(ax):
    ax.set_xticks(range(3), LABELS)

def legend(ax):
    ax.legend(loc="upper center", bbox_to_anchor=(.5,-.12), ncol=3, frameon=False, fontsize=9)

def plot_resource_utilization(df):
    resources = ["LUT", "FF", "BRAM", "DSP", "Slice", "IOB"]
    pivot = df.pivot(index="resource", columns="architecture", values="utilization_percent").loc[resources]
    fig, ax = chart("FPGA Resource Utilization", "Whole-design post-route utilization | Percentage of device capacity", (9,7), "x")
    y = np.arange(len(resources)); w=.23
    for i,v in enumerate(CONFIGS):
        bars=ax.barh(y+(i-1)*w,pivot[v],height=w*.88,color=COLORS[v],label=LEGEND[i])
        ax.bar_label(bars,fmt="%.2f%%",padding=4,fontsize=9)
    ax.set_yticks(y,resources); ax.invert_yaxis(); ax.set_xlim(0,108)
    ax.axvline(100,color="#64748b",linestyle="--",linewidth=1)
    ax.set_xlabel("Device utilization (%)"); legend(ax)
    save_figure(fig,"resource_utilization")

def plot_clock_frequency(df):
    d=ordered(df); fig,ax=chart("Accelerator Clock Frequency", "Final timing-closed operating configurations")
    bars=ax.bar(range(3),d.clock_frequency_mhz,color=list(COLORS.values()),width=.55)
    ax.bar_label(bars,fmt="%.2f MHz",padding=7,fontweight="bold")
    labels(ax); ax.set_ylabel("Frequency (MHz)"); ax.set_ylim(0,d.clock_frequency_mhz.max()*1.24)
    save_figure(fig,"clock_frequency")

def plot_timing_slack(df):
    d=ordered(df); metrics=["wns_ns","accelerator_wns_ns","whs_ns","accelerator_whs_ns"]
    fig,ax=chart("Post-Route Timing Slack", "Positive slack indicates that the reported timing constraints are met", (10,5.5))
    x=np.arange(4); w=.24
    for i,v in enumerate(CONFIGS):
        bars=ax.bar(x+(i-1)*w,d.loc[v,metrics].astype(float),width=w*.9,color=COLORS[v],label=LEGEND[i])
        ax.bar_label(bars,fmt="%.3f",padding=4,fontsize=9)
    ax.set_xticks(x,["Overall WNS","Accelerator WNS","Overall WHS","Accelerator WHS"])
    ax.set_ylabel("Slack (ns)"); ax.set_ylim(min(0,d[metrics].min().min()*1.2),d[metrics].max().max()*1.28); legend(ax)
    save_figure(fig,"timing_slack")

def plot_routing_complexity(df):
    d=ordered(df); fig,ax=chart("FPGA Routing Complexity", f"Routing errors: {d.routing_errors.sum()} across all three implementations")
    bottom=np.zeros(3)
    for col,label,color in [("fully_routed_nets","Fully routed","#2563eb"),("internally_routed_nets","Internally routed","#94a3b8"),("nets_with_no_loads","No loads","#eab308")]:
        vals=d[col].to_numpy(); ax.bar(range(3),vals,bottom=bottom,width=.55,label=label,color=color); bottom+=vals
    for i,total in enumerate(bottom): ax.annotate(f"{int(total):,}",(i,total),xytext=(0,6),textcoords="offset points",ha="center",fontweight="bold")
    labels(ax); ax.set_ylabel("Number of logical nets"); ax.set_ylim(0,max(bottom)*1.22); legend(ax)
    save_figure(fig,"routing_complexity")

def plot_bus_skew(df):
    d=ordered(df); limit=d.minimum_requirement_ns.min()
    fig,ax=chart("Maximum Bus Skew", f"Violated constraints: {d.violated_constraints.sum()} across all three implementations")
    bars=ax.bar(range(3),d.maximum_actual_skew_ns,width=.55,color=list(COLORS.values()))
    ax.bar_label(bars,fmt="%.3f ns",padding=6,fontweight="bold")
    ax.axhline(limit,color="#b45309",linestyle="--"); ax.text(2.4,limit+.2,f"Constraint: {limit:.3f} ns",ha="right",color="#92400e")
    labels(ax); ax.set_ylabel("Bus skew (ns)"); ax.set_ylim(0,limit*1.18)
    save_figure(fig,"bus_skew_comparison")

def plot_timing_closure(df):
    fig,ax=chart("8×8 Accelerator Timing Closure", "Initial timing failure and final clock-divider adjustment")
    vals=df.accelerator_wns_ns.to_numpy(); x=np.arange(len(df))
    bars=ax.bar(x,vals,width=.5,color=["#b91c1c" if v<0 else COLORS["B"] for v in vals])
    ax.bar_label(bars,fmt="%+.3f ns",padding=6,fontweight="bold")
    ax.set_xticks(x,[f"Divider {r.clock_divider}\n({r.clock_frequency_mhz:.2f} MHz)" for r in df.itertuples()]); ax.axhline(0,color=INK,linestyle="--")
    ax.set_ylabel("Accelerator WNS (ns)"); ax.set_ylim(min(-.17,vals.min()-.15),max(vals)*1.25)
    save_figure(fig,"timing_closure_8x8")

def plot_extra(util, summary):
    wide=util.pivot(index="resource",columns="architecture",values="used")
    overhead=pd.DataFrame({"P_used":wide.P,"H_used":wide.H})
    overhead["absolute_change"]=wide.H-wide.P
    overhead["relative_change_pct"]=100*(wide.H/wide.P-1)
    overhead.to_csv(OUTPUT_DIR/"rtl_resource_overhead.csv")
    d=overhead.loc[["LUT","FF","BRAM","DSP","Slice","IOB"]]
    fig,ax=chart("RTL Resource Overhead (P → H)", "Relative change in whole-design resource counts | Same array size and clock")
    bars=ax.bar(d.index,d.relative_change_pct,color=COLORS["H"],width=.55)
    ax.bar_label(bars,labels=[f"{v:+.2f}%" if v else "0.00%" for v in d.relative_change_pct],padding=5,fontweight="bold")
    ax.axhline(0,color=INK,linewidth=.8); ax.set_ylim(-2,1); ax.set_ylabel("Change in resource count (%)")
    save_figure(fig,"rtl_resource_overhead")
    fig,ax=chart("Performance–Resource Trade-off", "Physical benchmark: 10 runs per configuration | 275 images per run", (8,5.5), "both")
    for r in summary.itertuples():
        ax.scatter(r.lut_used,r.throughput_from_mean_wall,color=COLORS[r.architecture],s=115,zorder=3)
        ax.annotate(f"{r.architecture}: {r.throughput_from_mean_wall:.2f} images/s\n{r.lut_used:,.0f} LUTs",(r.lut_used,r.throughput_from_mean_wall),xytext=((-12,10) if r.architecture=="B" else (12,7)),textcoords="offset points",ha="right" if r.architecture=="B" else "left",fontsize=10,fontweight="bold")
    ax.set_xlabel("Whole-design LUT count"); ax.set_ylabel("Aggregate throughput (images/s)"); ax.margins(.22)
    save_figure(fig,"performance_resource_tradeoff")
    d=ordered(summary); fig,ax=chart("CDC Endpoint Classifications", f"Non-waived unsafe: {d.unsafe_endpoints.sum()} | Unknown: {d.unknown_endpoints.sum()} | Waivers not independently validated", (9,5.5))
    x=np.arange(3)
    for i,(col,label,color) in enumerate([("safe_endpoints","Safe non-waived","#64748b"),("total_waived_endpoints","Waived","#94a3b8")]):
        bars=ax.bar(x+(i-.5)*.3,d[col],.28,label=label,color=color); ax.bar_label(bars,padding=5,fontweight="bold")
    labels(ax); ax.set_ylim(0,max(d.safe_endpoints.max(),d.total_waived_endpoints.max())*1.22); ax.set_ylabel("Reported endpoints"); legend(ax)
    save_figure(fig,"cdc_comparison")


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

    # Join validated physical benchmark summary, without inferring correctness from timing.
    benchmark = pd.read_csv(ROOT / "results/bph_analysis/summary.csv").rename(columns={"version":"architecture"})
    raw = pd.read_csv(ROOT / "results/bph_analysis/raw_runs.csv")
    for v in CONFIGS:
        runs = raw.loc[raw.version == v]
        assert len(runs) == 10 and runs.bit_exact.astype(str).str.lower().eq("true").all()
    summary_df = summary_df.merge(benchmark[["architecture", "wall_s_mean", "wall_s_std", "busy_ms_per_image_mean", "mac_utilization_pct_mean", "throughput_from_mean_wall"]], on="architecture", validate="one_to_one")
    summary_df["physical_fpga_verified"] = True
    plot_extra(utilization_df, summary_df)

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
            timing_df["architecture"] == "B"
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
        "implementation; physical benchmark metrics are joined separately."
    )


if __name__ == "__main__":
    main()
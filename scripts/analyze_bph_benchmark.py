
"""Analyze repeated physical FPGA benchmarks.
Run from the project root.
"""

from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import ttest_ind


# Benchmark input and output directories
root = Path('results/benchmark_bph_20261210_012032')
out = Path('results/bph_analysis')
out.mkdir(parents=True, exist_ok=True)

versions = ['B', 'P', 'H']

rows = []
layers = []


# Load and validate all physical FPGA benchmark reports
for v in versions:

    files = sorted((root / v).glob('run_*/report.json'))

    assert len(files) == 10, (v, len(files))

    for f in files:

        r = json.loads(f.read_text())

        # Verify inference correctness and experimental settings
        assert r['bit_exact'] and r['exit_code'] == 0
        assert r['images'] == 275 and r['mode'] == 'chained'
        assert r['plan']['B'] == 275
        assert len(r['starts']) == 931

        b = r['build']
        n = r['images']
        starts = r['starts']

        # Verify the hardware configuration
        expected_build = (
            (8, 8, 25000000)
            if v == 'B'
            else (4, 4, 47619047)
        )

        assert (
            b['rows'],
            b['cols'],
            b['clk_hz']
        ) == expected_build

        macs = sum(a['macs'] for a in starts)
        cycles = sum(a['busy_cycles'] for a in starts)

        assert macs == 2687040 * n

        busy = sum(a['busy_ms'] for a in starts)

        # Collect overall inference performance
        rows.append(dict(
            version=v,
            run=f.parent.name,
            images=n,
            wall_s=r['wall_s'],
            wall_ms_per_image=1000 * r['wall_s'] / n,
            throughput=n / r['wall_s'],
            busy_ms_per_image=busy / n,
            host_ms=r['host_ops_s'] * 1000,
            link_ms=r['link_s'] * 1000,
            busy_cycles=cycles,
            mac_utilization_pct=(
                100 * macs /
                (cycles * b['rows'] * b['cols'])
            ),
            accuracy_pct=100 * r['accuracy'],
            bit_exact=r['bit_exact']
        ))

        # Collect layer-specific accelerator performance
        for layer in sorted(
            {a['layer'] for a in starts},
            key=str
        ):

            group = [
                a for a in starts
                if a['layer'] == layer
            ]

            layers.append(dict(
                version=v,
                run=f.parent.name,
                layer=layer,
                busy_ms_per_image=(
                    sum(a['busy_ms'] for a in group) / n
                ),
                mac_utilization_pct=(
                    100 * sum(a['macs'] for a in group) /
                    (
                        sum(a['busy_cycles'] for a in group)
                        * b['rows'] * b['cols']
                    )
                )
            ))


# Verify classification accuracy across all hardware versions
df = pd.DataFrame(rows)

assert df.accuracy_pct.nunique() == 1
assert np.isclose(
    df.accuracy_pct.iloc[0],
    100 * 257 / 275
)

df.to_csv(out / 'raw_runs.csv', index=False)


# Calculate descriptive statistics
metrics = [
    'wall_s',
    'wall_ms_per_image',
    'throughput',
    'busy_ms_per_image',
    'host_ms',
    'link_ms',
    'busy_cycles',
    'mac_utilization_pct',
    'accuracy_pct'
]

summary = df.groupby('version')[metrics].agg(
    ['mean', 'std', 'median', 'min', 'max']
)

summary.columns = [
    '_'.join(c) for c in summary.columns
]

summary = summary.reindex(versions)

summary['wall_cv_pct'] = (
    100 * summary.wall_s_std / summary.wall_s_mean
)

summary['throughput_from_mean_wall'] = (
    275 / summary.wall_s_mean
)

summary.to_csv(out / 'summary.csv')


# Save layer-level performance statistics
ld = pd.DataFrame(layers)

ld.to_csv(
    out / 'layer_runs.csv',
    index=False
)

ld.groupby(
    ['version', 'layer']
)[
    ['busy_ms_per_image', 'mac_utilization_pct']
].agg(
    ['mean', 'std']
).to_csv(
    out / 'layer_summary.csv'
)


# Perform statistical comparisons using Welch's t-test
comparisons = []

for a, b in [('B', 'P'), ('P', 'H'), ('B', 'H')]:

    x = df.loc[df.version == a, 'wall_s']
    y = df.loc[df.version == b, 'wall_s']

    t = ttest_ind(x, y, equal_var=False)
    ci = t.confidence_interval()

    comparisons.append(dict(
        comparison=f'{a} to {b}',
        mean_reduction_s=x.mean() - y.mean(),
        wall_speedup=x.mean() / y.mean(),
        wall_reduction_pct=100 * (1 - y.mean() / x.mean()),
        busy_speedup=(
            summary.loc[a, 'busy_ms_per_image_mean'] /
            summary.loc[b, 'busy_ms_per_image_mean']
        ),
        t_statistic=t.statistic,
        p_value=t.pvalue,
        p_bonferroni=min(1, 3 * t.pvalue),
        ci_low=ci.low,
        ci_high=ci.high
    ))

comp = pd.DataFrame(comparisons)

comp.to_csv(
    out / 'comparisons.csv',
    index=False
)


# Configure publication-quality visualization settings
plt.rcParams.update({
    'font.family': 'DejaVu Sans',
    'font.size': 11,
    'axes.titlesize': 15,
    'axes.titleweight': 'bold',
    'axes.labelsize': 11,
    'xtick.labelsize': 10,
    'ytick.labelsize': 10,
    'legend.fontsize': 10,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.edgecolor': '#64748B',
    'axes.labelcolor': '#1E293B',
    'xtick.color': '#334155',
    'ytick.color': '#334155',
    'text.color': '#1E293B',
    'figure.facecolor': 'white',
    'axes.facecolor': 'white',
    'pdf.fonttype': 42,
    'ps.fonttype': 42,
    'savefig.facecolor': 'white'
})


# Consistent colors for all hardware versions
colors = {
    'B': '#64748B',
    'P': '#2563EB',
    'H': '#16836B'
}

labels = {
    'B': 'B: Baseline\n8×8',
    'P': 'P: Parameter\n4×4',
    'H': 'H: Hardware\nOptimized 4×4'
}

markers = {
    'B': 'o',
    'P': 's',
    'H': '^'
}


# Save each figure as a high-resolution PNG and vector PDF
def save(fig, name):

    fig.tight_layout(pad=1.5)

    fig.savefig(
        out / (name + '.png'),
        dpi=300,
        bbox_inches='tight',
        facecolor='white'
    )

    fig.savefig(
        out / (name + '.pdf'),
        bbox_inches='tight',
        facecolor='white'
    )

    plt.close(fig)


# Apply a consistent grid style
def style_grid(ax, axis='y'):

    ax.set_axisbelow(True)

    ax.grid(
        axis=axis,
        linestyle='--',
        linewidth=0.7,
        color='#CBD5E1',
        alpha=0.65
    )

    ax.tick_params(length=4, width=0.8)


# Generate annotated performance bar charts
def plot_metric(
    metric,
    ylabel,
    title,
    unit='',
    decimals=2,
    percentage=False
):

    fig, ax = plt.subplots(figsize=(7.5, 5))

    x = np.arange(len(versions))

    means = summary.loc[
        versions, metric + '_mean'
    ].to_numpy()

    stds = summary.loc[
        versions, metric + '_std'
    ].to_numpy()

    bars = ax.bar(
        x,
        means,
        width=0.56,
        color=[colors[v] for v in versions],
        yerr=stds,
        capsize=5,
        error_kw={
            'ecolor': '#1E293B',
            'elinewidth': 1.4,
            'capthick': 1.4
        },
        zorder=3
    )

    ax.set_xticks(x)

    ax.set_xticklabels(
        [labels[v] for v in versions]
    )

    ax.set_ylabel(ylabel)
    ax.set_xlabel('Hardware configuration', labelpad=10)

    ax.set_title(
        title,
        pad=30
    )

    ax.text(
        0.5,
        1.025,
        'Mean ± SD | 10 runs per version | 275 images per run',
        transform=ax.transAxes,
        ha='center',
        va='bottom',
        fontsize=9,
        color='#64748B'
    )

    if percentage:

        ax.set_ylim(0, 100)
        ax.set_yticks(np.arange(0, 101, 20))

    else:

        ax.set_ylim(
            0,
            max(means + stds) * 1.23
        )

    offset = ax.get_ylim()[1] * 0.025

    # Annotate the exact mean above each error bar
    for bar, mean, sd in zip(bars, means, stds):

        ax.text(
            bar.get_x() + bar.get_width() / 2,
            mean + sd + offset,
            f'{mean:.{decimals}f}{unit}',
            ha='center',
            va='bottom',
            fontsize=11,
            fontweight='bold'
        )

    style_grid(ax)

    save(fig, metric)


# Figure 1: End-to-end execution time
plot_metric(
    metric='wall_s',
    ylabel='End-to-end execution time (s)',
    title='End-to-End Inference Performance',
    unit=' s',
    decimals=3
)


# Figure 2: Accelerator busy time
plot_metric(
    metric='busy_ms_per_image',
    ylabel='Accelerator busy time per image (ms)',
    title='Accelerator Computation Time',
    unit=' ms',
    decimals=3
)


# Figure 3: Mean per-run throughput
plot_metric(
    metric='throughput',
    ylabel='Throughput (images/s)',
    title='End-to-End Inference Throughput',
    decimals=2
)


# Figure 4: MAC utilization
plot_metric(
    metric='mac_utilization_pct',
    ylabel='MAC utilization (%)',
    title='Systolic Array MAC Utilization',
    unit='%',
    decimals=2,
    percentage=True
)


# Figure 5: Execution time across repeated runs
fig, ax = plt.subplots(figsize=(8.5, 5))

for v in versions:

    runs = df.loc[
        df.version == v
    ].sort_values('run')

    ax.plot(
        np.arange(1, 11),
        runs['wall_s'],
        color=colors[v],
        marker=markers[v],
        markersize=6,
        linewidth=2,
        markeredgecolor='white',
        markeredgewidth=0.7,
        label={
            'B': 'B: Baseline',
            'P': 'P: Parameter',
            'H': 'H: Hardware'
        }[v],
        zorder=3
    )

ax.set_title(
    'End-to-End Performance Across Repeated Runs',
    pad=30
)

ax.text(
    0.5,
    1.025,
    '10 measured runs per configuration | 275 images per run',
    transform=ax.transAxes,
    ha='center',
    fontsize=9,
    color='#64748B'
)

ax.set_xlabel('Run number within hardware version')
ax.set_ylabel('End-to-end execution time (s)')

ax.set_xticks(np.arange(1, 11))
ax.set_xlim(0.7, 10.3)

ax.legend(
    loc='upper center',
    bbox_to_anchor=(0.5, -0.15),
    ncol=3,
    frameon=False
)

style_grid(ax)

save(fig, 'individual_runs')


# Figure 6: Mean differences and confidence intervals
fig, ax = plt.subplots(figsize=(8.5, 4.5))

comparison_colors = {
    'B to P': colors['P'],
    'P to H': colors['H'],
    'B to H': colors['H']
}

comparison_labels = {
    'B to P': 'B → P\nParameter optimization',
    'P to H': 'P → H\nRTL optimization',
    'B to H': 'B → H\nOverall optimization'
}

positions = np.arange(len(comp))

for i, row in comp.iterrows():

    color = comparison_colors[row['comparison']]

    mean = row['mean_reduction_s']
    low = row['ci_low']
    high = row['ci_high']

    ax.errorbar(
        mean,
        i,
        xerr=np.array([
            [mean - low],
            [high - mean]
        ]),
        fmt='o',
        color=color,
        markersize=8,
        elinewidth=2.2,
        capsize=6,
        capthick=1.6,
        zorder=3
    )

    ax.annotate(
        f'{mean:.3f} s\n[{low:.3f}, {high:.3f}]',
        xy=(mean, i),
        xytext=(0, 15),
        textcoords='offset points',
        ha='center',
        va='bottom',
        fontsize=9,
        color=color,
        fontweight='normal'
    )

# Zero indicates no mean execution time reduction
ax.axvline(
    0,
    color='#64748B',
    linestyle='--',
    linewidth=1.4,
    zorder=2
)

ax.set_yticks(positions)

ax.set_yticklabels([
    comparison_labels[c]
    for c in comp['comparison']
])

ax.set_ylim(-0.5, len(comp) - 0.35)
ax.invert_yaxis()

ax.set_xlim(
    min(-0.15, comp['ci_low'].min() - 0.15),
    comp['ci_high'].max() + 0.25
)

ax.set_xlabel(
    'Mean execution time reduction (s)'
)

ax.set_title(
    'Statistical Evidence of Performance Improvement',
    pad=30
)

ax.text(
    0.5,
    1.025,
    'Welch’s t-test | Individual 95% confidence intervals',
    transform=ax.transAxes,
    ha='center',
    fontsize=9,
    color='#64748B'
)

style_grid(ax, axis='x')

save(fig, 'confidence_intervals')


# Display the final benchmark summary
print('\nB/P/H PERFORMANCE SUMMARY\n')

print(
    summary[[
        'wall_s_mean',
        'wall_s_std',
        'busy_ms_per_image_mean',
        'mac_utilization_pct_mean',
        'throughput_mean',
        'throughput_from_mean_wall'
    ]].to_string()
)

print('\nSTATISTICAL COMPARISONS\n')

print(comp.to_string(index=False))

print('\nAll benchmark reports passed validation.')
print('Total measured runs:', len(df))
print('Total measured image inferences:', df.images.sum())
print('All figures and tables saved to:', out.resolve())

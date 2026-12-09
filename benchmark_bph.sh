#!/bin/bash
set -euo pipefail
ROOT="$HOME/ugv_fpga_deployment"
PYTHON=/opt/ai362/venv/bin/python
HOST="$ROOT/tools/ai362host.pyz"
MODEL="$ROOT/model"
RESULTS="$ROOT/results/benchmark_bph_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$RESULTS"
for VERSION in B P H; do
    case "$VERSION" in
        B) BIT="$ROOT/bitstreams/ugv_8x8_div40.bit" ;;
        P) BIT="$ROOT/bitstreams/ugv_4x4_div21.bit" ;;
        H) BIT="$ROOT/bitstreams/ugv_4x4_optimized_div21.bit" ;;
    esac
    mkdir -p "$RESULTS/$VERSION"
    echo "Programming Version $VERSION"
    "$PYTHON" "$HOST" program --bit "$BIT" | tee "$RESULTS/$VERSION/program.log"
    "$PYTHON" "$HOST" smoke | tee "$RESULTS/$VERSION/smoke.log"
    echo "Warm-up: Version $VERSION"
    "$PYTHON" "$HOST" run "$MODEL" --mode chained --batch 275 --images 275 --out "$RESULTS/$VERSION/warmup" | tee "$RESULTS/$VERSION/warmup.log"
    for RUN in $(seq -w 1 10); do
        echo "Version $VERSION - Run $RUN of 10"
        "$PYTHON" "$HOST" run "$MODEL" --mode chained --batch 275 --images 275 --out "$RESULTS/$VERSION/run_$RUN" | tee "$RESULTS/$VERSION/run_$RUN.log"
    done
done
echo "Benchmarking completed."
echo "Results saved to: $RESULTS"

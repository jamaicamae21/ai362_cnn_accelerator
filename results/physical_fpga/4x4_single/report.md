# AI362 run report: PASS

Exit code 0: pass.

Exit codes: 0 pass; 1 checker refused; 2 not bit-exact; 3 board/link error.

## Build (as read from the board)

| Parameter | Value |
| --- | --- |
| ROWS | 4 |
| COLS | 4 |
| OUT_PORTS | 1 |
| ADDR_WIDTH | 14 |
| M0_WIDTH | 31 |
| MEM_AW | 28 |
| BLOCK_WORDS | 256 |
| CLK_HZ | 47619047 |
| VERSION | 65537 |
| WIREOUTS | True |

## Plan

B (images per transfer): 1; images: 1; mode: chained.

Chunks are (image offset, n, kc); STARTs are per full B-image batch.

| HW layer | Chunk | kc | STARTs / batch | n limit | kc limit |
| --- | --- | --- | --- | --- | --- |
| conv1 | (0, 1, 4) | 4 | 2 | remaining images + FEAT | OUT |
| conv2 | (0, 1, 16) | 16 | 1 | remaining images | K + OUT |
| conv3 | (0, 1, 16) | 16 | 1 | remaining images | K |
| fc1 | (0, 1, 16) | 16 | 2 | remaining images | FILT |
| fc2 | (0, 1, 2) | 2 | 1 | remaining images | K |

The timing summary includes every batch, including the final partial batch.

## Per-layer summary

| Layer | STARTs | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- |
| conv1 | 2 | 2.322558 | 4.540662 | 884736 | 50.00 |
| conv2 | 1 | 2.128959 | 4.059384 | 1179648 | 72.73 |
| conv3 | 1 | 0.919359 | 2.226210 | 589824 | 84.20 |
| fc1 | 2 | 0.176694 | 1.222830 | 32768 | 24.34 |
| fc2 | 1 | 0.001302 | 0.005481 | 64 | 6.45 |

## Host and elapsed time

| Measurement | Value |
| --- | --- |
| Host operations (ms) | 4.318716 |
| Link (ms) | 18.125211 |
| Wall (ms) | 106.285784 |
| ms/image | 106.285784 |

## Results

Bit-exact: **PASS**.

First mismatch: none recorded.

Top-1 accuracy: 0.00%.

## Appendix: per-START timing

Showing 7 of 7 rows (maximum 200). Full details are in [report.json](report.json).

| Layer | Batch offset | Split (n0,n,k0,kc) | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- | --- |
| conv1 | 0 | (0, 1, 0, 4) | 1.161279 | 2.687265 | 442368 | 50.00 |
| conv1 | 0 | (0, 1, 4, 4) | 1.161279 | 1.853397 | 442368 | 50.00 |
| conv2 | 0 | (0, 1, 0, 16) | 2.128959 | 4.059384 | 1179648 | 72.73 |
| conv3 | 0 | (0, 1, 0, 16) | 0.919359 | 2.226210 | 589824 | 84.20 |
| fc1 | 0 | (0, 1, 0, 16) | 0.088347 | 0.768075 | 16384 | 24.34 |
| fc1 | 0 | (0, 1, 16, 16) | 0.088347 | 0.454755 | 16384 | 24.34 |
| fc2 | 0 | (0, 1, 0, 2) | 0.001302 | 0.005481 | 64 | 6.45 |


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
| conv1 | 2 | 1.678152 | 4.844385 | 884736 | 69.20 |
| conv2 | 1 | 1.806756 | 3.655680 | 1179648 | 85.69 |
| conv3 | 1 | 0.839076 | 2.147229 | 589824 | 92.26 |
| fc1 | 2 | 0.174888 | 1.221822 | 32768 | 24.59 |
| fc2 | 1 | 0.001344 | 0.005859 | 64 | 6.25 |

## Host and elapsed time

| Measurement | Value |
| --- | --- |
| Host operations (ms) | 2.762240 |
| Link (ms) | 18.193871 |
| Wall (ms) | 108.992701 |
| ms/image | 108.992701 |

## Results

Bit-exact: **PASS**.

First mismatch: none recorded.

Top-1 accuracy: 0.00%.

## Appendix: per-START timing

Showing 7 of 7 rows (maximum 200). Full details are in [report.json](report.json).

| Layer | Batch offset | Split (n0,n,k0,kc) | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- | --- |
| conv1 | 0 | (0, 1, 0, 4) | 0.839076 | 3.313170 | 442368 | 69.20 |
| conv1 | 0 | (0, 1, 4, 4) | 0.839076 | 1.531215 | 442368 | 69.20 |
| conv2 | 0 | (0, 1, 0, 16) | 1.806756 | 3.655680 | 1179648 | 85.69 |
| conv3 | 0 | (0, 1, 0, 16) | 0.839076 | 2.147229 | 589824 | 92.26 |
| fc1 | 0 | (0, 1, 0, 16) | 0.087444 | 0.767802 | 16384 | 24.59 |
| fc1 | 0 | (0, 1, 16, 16) | 0.087444 | 0.454020 | 16384 | 24.59 |
| fc2 | 0 | (0, 1, 0, 2) | 0.001344 | 0.005859 | 64 | 6.25 |


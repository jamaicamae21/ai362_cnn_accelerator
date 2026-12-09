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

B (images per transfer): 5; images: 5; mode: chained.

Chunks are (image offset, n, kc); STARTs are per full B-image batch.

| HW layer | Chunk | kc | STARTs / batch | n limit | kc limit |
| --- | --- | --- | --- | --- | --- |
| conv1 | (0, 1, 4) | 4 | 10 | FEAT | OUT |
| conv1 | (1, 1, 4) | 4 | 10 | FEAT | OUT |
| conv1 | (2, 1, 4) | 4 | 10 | FEAT | OUT |
| conv1 | (3, 1, 4) | 4 | 10 | FEAT | OUT |
| conv1 | (4, 1, 4) | 4 | 10 | remaining images + FEAT | OUT |
| conv2 | (0, 2, 8) | 8 | 5 | FEAT | OUT |
| conv2 | (2, 2, 8) | 8 | 5 | FEAT | OUT |
| conv2 | (4, 1, 16) | 16 | 5 | remaining images | K + OUT |
| conv3 | (0, 4, 16) | 16 | 2 | FEAT | K + OUT |
| conv3 | (4, 1, 16) | 16 | 2 | remaining images | K |
| fc1 | (0, 5, 16) | 16 | 2 | remaining images | FILT |
| fc2 | (0, 5, 2) | 2 | 1 | remaining images | K |

The timing summary includes every batch, including the final partial batch.

## Per-layer summary

| Layer | STARTs | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- |
| conv1 | 10 | 8.390760 | 18.351144 | 4423680 | 69.20 |
| conv2 | 5 | 9.033780 | 18.220608 | 5898240 | 85.69 |
| conv3 | 2 | 4.194120 | 8.507268 | 2949120 | 92.29 |
| fc1 | 2 | 0.348936 | 1.997898 | 163840 | 61.63 |
| fc2 | 1 | 0.002268 | 0.012243 | 320 | 18.52 |

## Host and elapsed time

| Measurement | Value |
| --- | --- |
| Host operations (ms) | 3.352410 |
| Link (ms) | 57.384070 |
| Wall (ms) | 143.971320 |
| ms/image | 28.794264 |

## Results

Bit-exact: **PASS**.

First mismatch: none recorded.

Top-1 accuracy: 80.00%.

## Appendix: per-START timing

Showing 20 of 20 rows (maximum 200). Full details are in [report.json](report.json).

| Layer | Batch offset | Split (n0,n,k0,kc) | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- | --- |
| conv1 | 0 | (0, 1, 0, 4) | 0.839076 | 3.478944 | 442368 | 69.20 |
| conv1 | 0 | (0, 1, 4, 4) | 0.839076 | 1.530963 | 442368 | 69.20 |
| conv1 | 0 | (1, 1, 0, 4) | 0.839076 | 1.804047 | 442368 | 69.20 |
| conv1 | 0 | (1, 1, 4, 4) | 0.839076 | 1.531215 | 442368 | 69.20 |
| conv1 | 0 | (2, 1, 0, 4) | 0.839076 | 1.804635 | 442368 | 69.20 |
| conv1 | 0 | (2, 1, 4, 4) | 0.839076 | 1.531215 | 442368 | 69.20 |
| conv1 | 0 | (3, 1, 0, 4) | 0.839076 | 1.804341 | 442368 | 69.20 |
| conv1 | 0 | (3, 1, 4, 4) | 0.839076 | 1.530963 | 442368 | 69.20 |
| conv1 | 0 | (4, 1, 0, 4) | 0.839076 | 1.803900 | 442368 | 69.20 |
| conv1 | 0 | (4, 1, 4, 4) | 0.839076 | 1.530921 | 442368 | 69.20 |
| conv2 | 0 | (0, 2, 0, 8) | 1.806756 | 7.623378 | 1179648 | 85.69 |
| conv2 | 0 | (0, 2, 8, 8) | 1.806756 | 2.509458 | 1179648 | 85.69 |
| conv2 | 0 | (2, 2, 0, 8) | 1.806756 | 2.873136 | 1179648 | 85.69 |
| conv2 | 0 | (2, 2, 8, 8) | 1.806756 | 2.509374 | 1179648 | 85.69 |
| conv2 | 0 | (4, 1, 0, 16) | 1.806756 | 2.705262 | 1179648 | 85.69 |
| conv3 | 0 | (0, 4, 0, 16) | 3.355044 | 6.835269 | 2359296 | 92.30 |
| conv3 | 0 | (4, 1, 0, 16) | 0.839076 | 1.671999 | 589824 | 92.26 |
| fc1 | 0 | (0, 5, 0, 16) | 0.174468 | 1.454103 | 81920 | 61.63 |
| fc1 | 0 | (0, 5, 16, 16) | 0.174468 | 0.543795 | 81920 | 61.63 |
| fc2 | 0 | (0, 5, 0, 2) | 0.002268 | 0.012243 | 320 | 18.52 |


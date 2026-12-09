# AI362 run report: PASS

Exit code 0: pass.

Exit codes: 0 pass; 1 checker refused; 2 not bit-exact; 3 board/link error.

## Checker findings

- WARNING BUILD [build]: 4x4 meets timing at CLK_ACC_DIVIDE 21; 8x8 needed 36 (it failed at 32). Fix: check WNS >= 0 in timing.txt and raise CLK_ACC_DIVIDE if it is negative

## Build (as read from the board)

| Parameter | Value |
| --- | --- |
| ROWS | 8 |
| COLS | 8 |
| OUT_PORTS | 1 |
| ADDR_WIDTH | 14 |
| M0_WIDTH | 31 |
| MEM_AW | 28 |
| BLOCK_WORDS | 256 |
| CLK_HZ | 25000000 |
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
| conv1 | 2 | 4.505840 | 8.288000 | 884736 | 12.27 |
| conv2 | 1 | 1.587320 | 22.749800 | 1179648 | 46.45 |
| conv3 | 1 | 0.581240 | 25.244400 | 589824 | 63.42 |
| fc1 | 2 | 0.177360 | 2.088200 | 32768 | 11.55 |
| fc2 | 1 | 0.004720 | 0.011960 | 64 | 0.85 |

## Host and elapsed time

| Measurement | Value |
| --- | --- |
| Host operations (ms) | 3.457091 |
| Link (ms) | 89.632039 |
| Wall (ms) | 175.305386 |
| ms/image | 175.305386 |

## Results

Bit-exact: **PASS**.

First mismatch: none recorded.

Top-1 accuracy: 0.00%.

## Appendix: per-START timing

Showing 7 of 7 rows (maximum 200). Full details are in [report.json](report.json).

| Layer | Batch offset | Split (n0,n,k0,kc) | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- | --- |
| conv1 | 0 | (0, 1, 0, 4) | 2.252920 | 4.717800 | 442368 | 12.27 |
| conv1 | 0 | (0, 1, 4, 4) | 2.252920 | 3.570200 | 442368 | 12.27 |
| conv2 | 0 | (0, 1, 0, 16) | 1.587320 | 22.749800 | 1179648 | 46.45 |
| conv3 | 0 | (0, 1, 0, 16) | 0.581240 | 25.244400 | 589824 | 63.42 |
| fc1 | 0 | (0, 1, 0, 16) | 0.088680 | 1.332640 | 16384 | 11.55 |
| fc1 | 0 | (0, 1, 16, 16) | 0.088680 | 0.755560 | 16384 | 11.55 |
| fc2 | 0 | (0, 1, 0, 2) | 0.004720 | 0.011960 | 64 | 0.85 |


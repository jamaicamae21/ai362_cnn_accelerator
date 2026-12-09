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
| conv1 | 10 | 22.529200 | 40.803200 | 4423680 | 12.27 |
| conv2 | 5 | 7.936600 | 24.597600 | 5898240 | 46.45 |
| conv3 | 2 | 2.905840 | 19.739040 | 2949120 | 63.43 |
| fc1 | 2 | 0.177360 | 22.822440 | 163840 | 57.74 |
| fc2 | 1 | 0.004720 | 0.022480 | 320 | 4.24 |

## Host and elapsed time

| Measurement | Value |
| --- | --- |
| Host operations (ms) | 3.409127 |
| Link (ms) | 143.209430 |
| Wall (ms) | 229.735205 |
| ms/image | 45.947041 |

## Results

Bit-exact: **PASS**.

First mismatch: none recorded.

Top-1 accuracy: 80.00%.

## Appendix: per-START timing

Showing 20 of 20 rows (maximum 200). Full details are in [report.json](report.json).

| Layer | Batch offset | Split (n0,n,k0,kc) | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- | --- |
| conv1 | 0 | (0, 1, 0, 4) | 2.252920 | 6.684120 | 442368 | 12.27 |
| conv1 | 0 | (0, 1, 4, 4) | 2.252920 | 3.570160 | 442368 | 12.27 |
| conv1 | 0 | (1, 1, 0, 4) | 2.252920 | 4.067200 | 442368 | 12.27 |
| conv1 | 0 | (1, 1, 4, 4) | 2.252920 | 3.570160 | 442368 | 12.27 |
| conv1 | 0 | (2, 1, 0, 4) | 2.252920 | 4.067200 | 442368 | 12.27 |
| conv1 | 0 | (2, 1, 4, 4) | 2.252920 | 3.570200 | 442368 | 12.27 |
| conv1 | 0 | (3, 1, 0, 4) | 2.252920 | 4.067000 | 442368 | 12.27 |
| conv1 | 0 | (3, 1, 4, 4) | 2.252920 | 3.570000 | 442368 | 12.27 |
| conv1 | 0 | (4, 1, 0, 4) | 2.252920 | 4.067280 | 442368 | 12.27 |
| conv1 | 0 | (4, 1, 4, 4) | 2.252920 | 3.569880 | 442368 | 12.27 |
| conv2 | 0 | (0, 2, 0, 8) | 1.587320 | 11.882400 | 1179648 | 46.45 |
| conv2 | 0 | (0, 2, 8, 8) | 1.587320 | 2.923920 | 1179648 | 46.45 |
| conv2 | 0 | (2, 2, 0, 8) | 1.587320 | 3.586520 | 1179648 | 46.45 |
| conv2 | 0 | (2, 2, 8, 8) | 1.587320 | 2.923960 | 1179648 | 46.45 |
| conv2 | 0 | (4, 1, 0, 16) | 1.587320 | 3.280800 | 1179648 | 46.45 |
| conv3 | 0 | (0, 4, 0, 16) | 2.324600 | 17.583560 | 2359296 | 63.43 |
| conv3 | 0 | (4, 1, 0, 16) | 0.581240 | 2.155480 | 589824 | 63.42 |
| fc1 | 0 | (0, 5, 0, 16) | 0.088680 | 22.061840 | 81920 | 57.74 |
| fc1 | 0 | (0, 5, 16, 16) | 0.088680 | 0.760600 | 81920 | 57.74 |
| fc2 | 0 | (0, 5, 0, 2) | 0.004720 | 0.022480 | 320 | 4.24 |


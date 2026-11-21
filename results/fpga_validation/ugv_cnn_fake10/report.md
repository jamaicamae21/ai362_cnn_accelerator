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
| CLK_HZ | 47619047 |
| VERSION | 65537 |
| WIREOUTS | True |

## Plan

B (images per transfer): 10; images: 10; mode: chained.

Chunks are (image offset, n, kc); STARTs are per full B-image batch.

| HW layer | Chunk | kc | STARTs / batch | n limit | kc limit |
| --- | --- | --- | --- | --- | --- |
| conv1 | (0, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (1, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (2, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (3, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (4, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (5, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (6, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (7, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (8, 1, 4) | 4 | 20 | FEAT | OUT |
| conv1 | (9, 1, 4) | 4 | 20 | remaining images + FEAT | OUT |
| conv2 | (0, 2, 8) | 8 | 10 | FEAT | OUT |
| conv2 | (2, 2, 8) | 8 | 10 | FEAT | OUT |
| conv2 | (4, 2, 8) | 8 | 10 | FEAT | OUT |
| conv2 | (6, 2, 8) | 8 | 10 | FEAT | OUT |
| conv2 | (8, 2, 8) | 8 | 10 | remaining images + FEAT | OUT |
| conv3 | (0, 4, 16) | 16 | 3 | FEAT | K + OUT |
| conv3 | (4, 4, 16) | 16 | 3 | FEAT | K + OUT |
| conv3 | (8, 2, 16) | 16 | 3 | remaining images | K |
| fc1 | (0, 10, 16) | 16 | 2 | remaining images | FILT |
| fc2 | (0, 10, 2) | 2 | 1 | remaining images | K |

The timing summary includes every batch, including the final partial batch.

## Per-layer summary

| Layer | STARTs | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- |
| conv1 | 20 | 6.881700 | 6.881700 | 8847360 | 42.18 |
| conv2 | 10 | 3.440850 | 3.440850 | 11796480 | 112.49 |
| conv3 | 3 | 0.860223 | 0.860223 | 5898240 | 224.98 |
| fc1 | 2 | 0.006762 | 0.006762 | 327680 | 1590.06 |
| fc2 | 1 | 0.000441 | 0.000441 | 640 | 47.62 |

## Host and elapsed time

| Measurement | Value |
| --- | --- |
| Host operations (ms) | 6.886900 |
| Link (ms) | 2283.110600 |
| Wall (ms) | 2615.288700 |
| ms/image | 261.528870 |

## Results

Bit-exact: **PASS**.

First mismatch: none recorded.

Top-1 accuracy: 90.00%.

## Appendix: per-START timing

Showing 36 of 36 rows (maximum 200). Full details are in [report.json](report.json).

| Layer | Batch offset | Split (n0,n,k0,kc) | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- | --- |
| conv1 | 0 | (0, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (0, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (1, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (1, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (2, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (2, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (3, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (3, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (4, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (4, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (5, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (5, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (6, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (6, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (7, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (7, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (8, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (8, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (9, 1, 0, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv1 | 0 | (9, 1, 4, 4) | 0.344085 | 0.344085 | 442368 | 42.18 |
| conv2 | 0 | (0, 2, 0, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (0, 2, 8, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (2, 2, 0, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (2, 2, 8, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (4, 2, 0, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (4, 2, 8, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (6, 2, 0, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (6, 2, 8, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (8, 2, 0, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv2 | 0 | (8, 2, 8, 8) | 0.344085 | 0.344085 | 1179648 | 112.49 |
| conv3 | 0 | (0, 4, 0, 16) | 0.344085 | 0.344085 | 2359296 | 224.99 |
| conv3 | 0 | (4, 4, 0, 16) | 0.344085 | 0.344085 | 2359296 | 224.99 |
| conv3 | 0 | (8, 2, 0, 16) | 0.172053 | 0.172053 | 1179648 | 224.97 |
| fc1 | 0 | (0, 10, 0, 16) | 0.003381 | 0.003381 | 163840 | 1590.06 |
| fc1 | 0 | (0, 10, 16, 16) | 0.003381 | 0.003381 | 163840 | 1590.06 |
| fc2 | 0 | (0, 10, 0, 2) | 0.000441 | 0.000441 | 640 | 47.62 |


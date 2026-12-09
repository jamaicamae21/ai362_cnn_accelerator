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
| conv1 | 10 | 11.612790 | 21.658392 | 4423680 | 50.00 |
| conv2 | 5 | 10.644795 | 19.868520 | 5898240 | 72.73 |
| conv3 | 2 | 4.596606 | 8.961309 | 2949120 | 84.21 |
| fc1 | 2 | 0.353262 | 1.966524 | 163840 | 60.87 |
| fc2 | 1 | 0.002541 | 0.012537 | 320 | 16.53 |

## Host and elapsed time

| Measurement | Value |
| --- | --- |
| Host operations (ms) | 4.229673 |
| Link (ms) | 62.397109 |
| Wall (ms) | 152.240519 |
| ms/image | 30.448104 |

## Results

Bit-exact: **PASS**.

First mismatch: none recorded.

Top-1 accuracy: 80.00%.

## Appendix: per-START timing

Showing 20 of 20 rows (maximum 200). Full details are in [report.json](report.json).

| Layer | Batch offset | Split (n0,n,k0,kc) | Busy ms | Active ms | MACs | Utilization % |
| --- | --- | --- | --- | --- | --- | --- |
| conv1 | 0 | (0, 1, 0, 4) | 1.161279 | 3.888213 | 442368 | 50.00 |
| conv1 | 0 | (0, 1, 4, 4) | 1.161279 | 1.853124 | 442368 | 50.00 |
| conv1 | 0 | (1, 1, 0, 4) | 1.161279 | 2.125830 | 442368 | 50.00 |
| conv1 | 0 | (1, 1, 4, 4) | 1.161279 | 1.853418 | 442368 | 50.00 |
| conv1 | 0 | (2, 1, 0, 4) | 1.161279 | 2.126103 | 442368 | 50.00 |
| conv1 | 0 | (2, 1, 4, 4) | 1.161279 | 1.853187 | 442368 | 50.00 |
| conv1 | 0 | (3, 1, 0, 4) | 1.161279 | 2.125998 | 442368 | 50.00 |
| conv1 | 0 | (3, 1, 4, 4) | 1.161279 | 1.853103 | 442368 | 50.00 |
| conv1 | 0 | (4, 1, 0, 4) | 1.161279 | 2.126334 | 442368 | 50.00 |
| conv1 | 0 | (4, 1, 4, 4) | 1.161279 | 1.853082 | 442368 | 50.00 |
| conv2 | 0 | (0, 2, 0, 8) | 2.128959 | 7.982604 | 1179648 | 72.73 |
| conv2 | 0 | (0, 2, 8, 8) | 2.128959 | 2.831640 | 1179648 | 72.73 |
| conv2 | 0 | (2, 2, 0, 8) | 2.128959 | 3.195066 | 1179648 | 72.73 |
| conv2 | 0 | (2, 2, 8, 8) | 2.128959 | 2.831430 | 1179648 | 72.73 |
| conv2 | 0 | (4, 1, 0, 16) | 2.128959 | 3.027780 | 1179648 | 72.73 |
| conv3 | 0 | (0, 4, 0, 16) | 3.677247 | 7.208628 | 2359296 | 84.21 |
| conv3 | 0 | (4, 1, 0, 16) | 0.919359 | 1.752681 | 589824 | 84.20 |
| fc1 | 0 | (0, 5, 0, 16) | 0.176631 | 1.421259 | 81920 | 60.87 |
| fc1 | 0 | (0, 5, 16, 16) | 0.176631 | 0.545265 | 81920 | 60.87 |
| fc2 | 0 | (0, 5, 0, 2) | 0.002541 | 0.012537 | 320 | 16.53 |


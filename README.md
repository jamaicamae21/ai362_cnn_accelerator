# FPGA-Based Acceleration of a Lightweight CNN for UGV Classification in Aerial Images

**AI 362 — Hardware for Artificial Intelligence | Final Project**  
University of the Philippines Diliman

**Authors:** Jamaica Mae L. Pepito and Rochelle F. Madulara

## 1. Overview

This project implements and optimizes an INT8 convolutional neural network (CNN) for binary unmanned ground vehicle (UGV) presence classification in aerial images. It extends the course-provided FPGA CNN accelerator to execute a model with a different layer sequence from LeNet-5, evaluates hardware configuration parameters, and introduces an RTL-level optimization that overlaps computation and output draining.

The task is image-level classification (UGV present or absent), not object localization or segmentation. All three final implementations were deployed on a physical FPGA and verified against the integer software reference.

### Key results

- **1.369×** overall complete-run speedup (B → H).
- **26.94%** reduction in mean complete-run execution time.
- **80.75%** accelerator MAC utilization in the optimized design.
- **38.65%** fewer whole-design LUTs than the baseline.
- **30/30** measured physical benchmark runs passed bit-exact verification.
- **93.45%** validation accuracy and **88.21%** test accuracy, unchanged across hardware versions. Test balanced accuracy is only 50%; see Limitations.

## 2. Dataset and task

The aerial UGV dataset originates from the study *Visual Servoing Drone Utilizing Ground Robot Detection Model for UAV-UGV Alignment for Retrieval Operations*. The project uses image-level binary labels derived from the dataset annotations and label review.

- Dataset: [Aerial Ground Robot Vision (AGRV) Dataset](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/4SJUJN)
- Class 0: UGV absent
- Class 1: UGV present
- Input: RGB images resized to 64 × 64 pixels
- Splitting strategy: video-group-disjoint partitioning to reduce leakage between neighboring video frames

| Split | Images | UGV absent | UGV present | Environment |
|---|---:|---:|---:|---|
| Training | 1,784 | 209 | 1,575 | Grass and sand |
| Validation | 275 | 28 | 247 | Grass |
| Test | 263 | 31 | 232 | Sand |
| Total | 2,322 | 268 | 2,054 | — |

The final split is defined by `results/dataset_analysis/ugv_grouped_split_manifest.csv`, not by the original dataset's train/validation/test folders. Preserve the manifest and reviewed labels when reproducing the experiments.

### Dataset access

1. Open the [Aerial Ground Robot Vision (AGRV) Dataset on Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/4SJUJN).
2. Download the required dataset files from the V1 (2025) release, following the repository's access and licensing terms.
3. Extract the downloaded files locally and organize the images according to the project manifest.

Place the images in the locations expected by the manifest and `src/data/ugv_dataset.py`. If paths are machine-specific, update the path roots without changing the split membership or labels. Verify that all 2,322 manifest entries resolve to the intended images before training or exporting inputs.

## 3. CNN architecture

The custom CNN contains three convolutional blocks and two fully connected layers, with 36,578 trainable parameters.

| Operation | Configuration | Output shape (excluding batch) |
|---|---|---|
| Input | RGB | 3 × 64 × 64 |
| Conv1 + ReLU | 3 → 8, 3 × 3, padding 1 | 8 × 64 × 64 |
| MaxPool1 | 2 × 2, stride 2 | 8 × 32 × 32 |
| Conv2 + ReLU | 8 → 16, 3 × 3, padding 1 | 16 × 32 × 32 |
| MaxPool2 | 2 × 2, stride 2 | 16 × 16 × 16 |
| Conv3 + ReLU | 16 → 16, 3 × 3, padding 1 | 16 × 16 × 16 |
| MaxPool3 | 2 × 2, stride 2 | 16 × 8 × 8 |
| Flatten | — | 1,024 |
| FC1 + ReLU | 1,024 → 32 | 32 |
| FC2 | 32 → 2 | 2 |
| Argmax | Binary prediction | 1 |

Conceptual comparison with the supplied LeNet-5 sequence (activation details omitted):

```text
LeNet-5: Conv → Pool → Conv → Pool → FC → FC → FC
UGV CNN: Conv → Pool → Conv → Pool → Conv → Pool → FC → FC
```

The additional convolution/pooling block and reduced fully connected depth constitute a changed layer sequence, rather than only changed channel counts or weights. The course reference uses a 1 × 28 × 28 input and a 120 → 84 → 10 fully connected head; the proposed model uses RGB inputs and a 32 → 2 head.

The model requires 2,687,040 convolution and fully connected MACs per image, excluding pooling and other host operations.

### Training configuration

| Setting | Value |
|---|---|
| Framework / device | PyTorch / CPU (4 threads) |
| Optimizer / learning rate | Adam / 0.001 |
| Batch size | 32 |
| Epochs configured / completed | 20 / 20 |
| Early-stopping patience | 5 |
| Seed | 42 |
| Loss | Weighted cross-entropy |
| Selected checkpoint | Epoch 15, validation balanced accuracy 94.98% |

Images are converted to RGB, resized with bilinear interpolation, divided by 255, and converted to CHW FP32 tensors. Class weights are computed from the training split using N/(2Nc), approximately 4.268 for Absent and 0.566 for Present. The selected checkpoint is based on validation balanced accuracy, not final-epoch accuracy.

## 4. Numeric representation and execution flow

The trained FP32 checkpoint is `models/ugv_cnn_fp32.pth`. The FPGA executes the exported INT8 model using integer accumulation and the course accelerator's fixed-point requantization scheme. All B/P/H experiments use the same frozen weights, input tensors, layer description, and numeric representation.

| Artifact | Location |
|---|---|
| Model description | `results/fpga_export/ugv_cnn/net.json` |
| Exported weights | `results/fpga_export/ugv_cnn/weights.npz` |
| Validation inputs | `results/fpga_export/ugv_cnn/inputs.npz` |
| Test inputs | `results/fpga_export/ugv_cnn_test/inputs.npz` |

### Post-training quantization

Symmetric post-training quantization (PTQ) preserves the network topology without retraining. Conv1–Conv3 and FC1 use per-output-channel weight scales; FC2 uses a shared weight scale. Weight quantization uses `scale = max(abs(W))/127` and `clip(rint(W/scale), -127, 127)`, with ties-to-even rounding. Biases are INT32, scaled by the product of input and weight scales. The real requantization multiplier is `input_scale * weight_scale / output_scale`, represented by fixed-point multiplier `m0` and shift `sh`.

| Tensor | Recorded maximum | Output scale |
|---|---:|---:|
| Input | 1 | 0.007874016 |
| Pool1 | 1.019967 | 0.008031239 |
| Pool2 | 1.256768 | 0.009895810 |
| Pool3 | 6.353151 | 0.050024810 |
| FC1 ReLU | 13.685506 | 0.107759889 |
| FC2 RAW32 logits | 15.593032 | 0.0002519164 |

The PE multiplies signed INT8 operands and accumulates in signed INT32. The output stage adds bias, applies fixed-point multiplication and arithmetic shifting with round-half-up behavior, and saturates to [-128, 127] (or [0, 127] with ReLU). FC2 uses RAW32 with a shared positive logit scale, allowing direct integer argmax. The calibration script `scripts/calibrate_ugv_int8.py` processes the entire training split (1,784 images, 56 batches of 32), without shuffling or subsampling, on CPU in evaluation mode with gradients disabled. Forward hooks collect global minima and maxima after Pool1–Pool3, FC1 ReLU and FC2 logits. The ranges are saved to `results/fpga_export/ugv_cnn/post_activation_ranges.json`. Validation and test images are excluded by the script. The historical calibration execution log was not independently verified.

The export and planner use `M0_WIDTH=31` (multiplier width, not accumulator width). An address width of 14 provides 16,384 addressable locations, accommodating the 12,288-element Conv1 input and 8,192-element Conv2 input; the host planner additionally checks supported operations, tiling and memory requirements.

```text
Aerial image → host preprocessing / INT8 input
             → FPGA convolution, bias, requantization, ReLU
             → host pooling and intermediate tensor handling
             → subsequent FPGA convolution and FC operations
             → host argmax and integer-reference verification
```

The host tool orchestrates the layer sequence in chained mode, including memory transfers, supported host operations and accelerator launches. Most arithmetic computation executes on the FPGA. Hardware pooling was not implemented; pooling remains on the host in all three versions.

### Model quality

| Metric | FP32 | INT8 |
|---|---:|---:|
| Validation accuracy | 93.82% | 93.45% |
| Validation balanced accuracy | 94.98% | 94.77% |
| Validation macro F1 | 86.25% | 85.62% |
| Test accuracy | 88.21% | 88.21% |
| Test balanced accuracy | 50.00% | 50.00% |

Validation confusion matrices (rows actual, columns predicted; class order Absent, Present):

| Model | TN | FP | FN | TP |
|---|---:|---:|---:|---:|
| FP32 | 27 | 1 | 16 | 231 |
| INT8 | 27 | 1 | 17 | 230 |
| Both, held-out test | 0 | 31 | 0 | 232 |

FP32 and INT8 predictions agree on 274/275 validation images and all 263 test images. Quantization is therefore not the explanation for the observed test-set minority-class failure.

## 5. Hardware implementations

Target: Opal Kelly XEM7320, Xilinx Artix-7 `xc7a75tfgg484-1`. Toolchain: Vivado 2026.1, Icarus Verilog 13 for RTL simulation, and the AI362 course host tool.

| Configuration | B: Baseline | P: Parameter optimized | H: RTL optimized |
|---|---:|---:|---:|
| ROWS × COLS | 8 × 8 | 4 × 4 | 4 × 4 |
| Processing elements | 64 | 16 | 16 |
| CLK_ACC_DIVIDE | 40 | 21 | 21 |
| Accelerator frequency | 25.00 MHz | 47.62 MHz | 47.62 MHz |
| ADDR_WIDTH | 14 | 14 | 14 |
| OUT_PORTS | 1 | 1 | 1 |
| M0_WIDTH | 31 | 31 | 31 |
| MEM_AW (board) | 28 | 28 | 28 |
| BLOCK_WORDS | 256 | 256 | 256 |
| Controller | Sequential | Sequential | Pipelined |

### 5.1 Parameter optimization (B → P)

The array is reduced from 8 × 8 to 4 × 4, and the clock divider is adjusted to operate at a higher timing-compliant frequency. The smaller array is better utilized for this lightweight CNN. The original 8 × 8 configuration at divider 36 (27.78 MHz) failed setup timing with WNS = −0.009 ns; divider 40 achieved timing closure.

The B-to-P comparison measures the combined array-size and clock-configuration effect, not an isolated array-size effect.

### 5.2 Additional RTL optimization (P → H)

The original controller executes computation and output draining sequentially. The optimized controller exploits the independent PE accumulator and shift registers to drain one tile while feeding and computing the next tile.

```text
P: Compute tile 1 → Drain tile 1 → Compute tile 2 → Drain tile 2
H: Compute tile 1 → Compute tile 2 → ...
                    Drain tile 1   → Drain tile 2 → ...
```

The diagram is conceptual, not a cycle-accurate waveform. The PE datapath and its existing `reg_accu` and `reg_shift` registers are unchanged. The controller tracks `drain_active`, `drain_k0`, `pending_router` and `pending_new_ch`; `S_WAIT` prevents overwriting a draining tile and `S_FINISH` waits for the final drain before completion. The implementation retains synchronization at tile boundaries and waits for outstanding draining before loading new results or completing execution.

Modified files in `hardware/build_4x4_optimized/src/`:

- `accel/accel_ctrl.sv`: independent drain state, channel tracking, and computation/drain scheduling.
- `accel_top.sv`: independent output-router and feeder control strobes to preserve output addressing during overlap.

P and H use the same array size, clock, precision, and model. This is an RTL change beyond parameter selection or host-only optimization.

## 6. RTL simulation

Host-driven RTL simulation checks accelerator segment outputs against the integer reference. The five-image tests use the same workload and 10 ns testbench clock.

| Configuration | Images | Total testbench cycles | Result |
|---|---:|---:|---|
| B: 8 × 8 | 5 | 2,896,316 | PASS |
| P: 4 × 4 | 5 | 3,353,610 | PASS |
| H: 4 × 4 optimized | 5 | 3,103,323 | PASS |

H reduces simulated total cycles by 7.46% relative to P (1.081× cycle-count speedup). These are testbench results, not physical inference latency or accelerator-only busy cycles. The B simulation used divider 36 before the final board timing adjustment to divider 40.

## 7. Physical FPGA evaluation

The benchmark uses 275 validation images, batch setting 275, chained execution, one warm-up and ten measured runs per version. Each version executes 931 accelerator START operations per measured run. All 30 measured runs passed bit-exact verification with 257/275 correct predictions per run. The 263-image test accuracy below comes from separate physical evaluations, not the repeated validation benchmark.

| Metric | B | P | H |
|---|---:|---:|---:|
| Mean complete-run time (s) | 6.9815 | 5.4052 | 5.1007 |
| Standard deviation (s) | 0.1898 | 0.1588 | 0.2607 |
| Minimum (s) | 6.5196 | 5.0798 | 4.7852 |
| Maximum (s) | 7.1608 | 5.5538 | 5.3909 |
| Mean wall time/image (ms, amortized) | 25.387 | 19.655 | 18.548 |
| Aggregate throughput (images/s) | 39.39 | 50.88 | 53.91 |
| Accelerator busy time/image (ms) | 6.6975 | 5.4155 | 4.3676 |
| MAC utilization (%) | 25.08 | 65.12 | 80.75 |
| Validation accuracy (%) | 93.45 | 93.45 | 93.45 |
| Test accuracy (%) | 88.21 | 88.21 | 88.21 |

![Complete inference time](results/bph_analysis/wall_s.png)

![Accelerator MAC utilization](results/bph_analysis/mac_utilization_pct.png)

### Speedup and variability

Speedup is the ratio of mean complete-run times before and after optimization.

| Comparison | Speedup | Time reduction | 95% Welch CI for mean time saved (s) | Bonferroni-adjusted p |
|---|---:|---:|---|---:|
| B → P | 1.2916× | 22.58% | [1.411, 1.741] | 4.73e-13 |
| P → H | 1.0597× | 5.64% | [0.099, 0.511] | 0.01979 |
| B → H | 1.3687× | 26.94% | [1.665, 2.097] | 6.12e-12 |

![Confidence intervals](results/bph_analysis/confidence_intervals.png)

The confidence intervals are individual, unadjusted 95% intervals; p-values are adjusted for three comparisons. The results support measurable speedups under the tested conditions, subject to possible execution-order effects because runs were grouped B, P, H rather than randomized.

### Timing definitions

- Complete-run time: host tool `wall_s`, including host-side inference work, transfers and FPGA execution within its reported timing boundary. Programming, smoke tests and warm-up runs are outside the measured runs.
- Accelerator busy time: sum of reported START `busy_ms`, divided by the number of images when reporting per-image values.
- Aggregate throughput: total measured images divided by total reported wall time.
- MAC utilization: total reported MACs divided by total accelerator busy cycles × number of PEs.

Per-image wall time is batch-amortized, not single-request response latency. Host/link/accelerator counters should not be assumed to form a mutually exclusive timing decomposition. Exact inclusion of setup and reference-verification operations within `wall_s` remains to be confirmed against the supplied host tool implementation. All configurations use the same reporting procedure.

## 8. FPGA implementation cost

Whole-design post-route utilization (includes board interfaces and memory infrastructure):

| Resource | B | P | H |
|---|---:|---:|---:|
| LUTs | 20,380 (43.18%) | 12,446 (26.37%) | 12,504 (26.49%) |
| FFs | 15,074 (15.97%) | 9,603 (10.17%) | 9,622 (10.19%) |
| BRAM tiles | 85.5 (81.43%) | 53.5 (50.95%) | 53.5 (50.95%) |
| DSPs | 28 (15.56%) | 16 (8.89%) | 16 (8.89%) |
| Slices | 6,787 | 4,463 | 4,401 |
| IOBs | 122 | 122 | 122 |
| Overall WNS (ns) | +0.208 | +0.208 | +0.208 |
| Accelerator WNS (ns) | +1.128 | +0.681 | +0.978 |
| Overall WHS (ns) | +0.051 | +0.050 | +0.056 |
| Accelerator WHS (ns) | +0.051 | +0.053 | +0.059 |
| Routing errors | 0 | 0 | 0 |
| Maximum bus skew (ns) | 1.465 | 1.392 | 1.277 |

![Resource utilization](results/hardware_bph_analysis/resource_utilization.png)

![Performance-resource trade-off](results/hardware_bph_analysis/performance_resource_tradeoff.png)

All three final designs meet the reported timing constraints. H adds only 58 LUTs (+0.47%) and 19 FFs (+0.20%) relative to P, with unchanged BRAM and DSP counts. All six bus-skew constraints meet the 9.920 ns requirement. CDC reports show 619 safe non-waived endpoints per design, zero unsafe or unknown non-waived endpoints, and 542/478/478 waived endpoints for B/P/H. Waivers have not been independently validated; this is not a blanket CDC safety certification.

## 9. Repository organization

Key project paths (generated outputs and course-provided dependencies may require separate authorized distribution):

```text
ai362_cnn_accelerator/
├── README.md
├── requirements.txt
├── benchmark_bph.sh
├── models/ugv_cnn_fp32.pth
├── src/data/ugv_dataset.py
├── scripts/
├── tools/ai362host.pyz            # course dependency; not tracked
├── Vivado_Archives/              # three archived projects
├── bitstreams/                   # three final board bitstreams
├── Vivado_Reports/               # ten reports per final version
├── hardware/
│   ├── build_8x8/                 # B; final divider 40
│   ├── build_4x4/                 # P; divider 21
│   └── build_4x4_optimized/       # H; divider 21, modified RTL
└── results/
    ├── dataset_analysis/
    ├── environment_analysis/
    ├── fpga_export/
    ├── rtl_simulation/
    ├── rtl_analysis/
    ├── physical_fpga/
    ├── physical_fpga_analysis/
    ├── benchmark_bph_20261210_012032/
    ├── bph_analysis/
    └── hardware_bph_analysis/
```

Each hardware build directory retains the project source and build settings. Final bitstreams and reports are distributed separately:

| Version | Archive in `Vivado_Archives/` | Bitstream in `bitstreams/` | Report directory in `Vivado_Reports/` |
|---|---|---|---|
| B | `Version_B_8x8.xpr.zip` | `ugv_8x8_div40.bit` | `Version_B_8x8/` |
| P | `Version_P_4x4.xpr.zip` | `ugv_4x4_div21.bit` | `Version_P_4x4/` |
| H | `Version_H_4x4_Optimized.xpr.zip` | `ugv_4x4_optimized_div21.bit` | `Version_H_4x4_Optimized/` |

The archives were created using Vivado Archive Project with Include run results and Include local IP cache results disabled. ZIP integrity and the presence of the `.xpr` files were checked. Each final report directory contains ten reports covering utilization, timing, routing, CDC, clock interaction and bus skew. The historical divider-36 reports are separate from these final reports and may require local access.

## 10. Reproduction instructions

### 10.1 Software environment

Clone the repository and select the branch or submitted commit containing all final B/P/H artifacts.

```bash
git clone https://github.com/jamaicamae21/ai362_cnn_accelerator.git
cd ai362_cnn_accelerator
conda create -n ai362_cnn python=3.11 -y
conda activate ai362_cnn
python -m pip install -r requirements.txt
```

The project used Python 3.11.18 and a CPU PyTorch environment for software experiments. The requirements file specifies dependency ranges rather than an exact environment lock. The board runs use the course-provided `/opt/ai362/venv/bin/python` environment and `ai362host.pyz`; obtain the authorized course tool and board support files separately. `tools/ai362host.pyz` is not tracked in this repository.

### 10.2 Prepare the model

For reproducing the hardware comparison, use the frozen `net.json`, `weights.npz` and validation/test `inputs.npz` files listed in Section 4. Do not retrain or requantize between B/P/H runs. If reproducing training from scratch, use the repository's training, preprocessing and export scripts with the reviewed grouped-split manifest. The training settings are listed in Section 3. Relevant source entry points are `scripts/train_ugv_fp32.py`, `scripts/evaluate_ugv_fp32.py`, `scripts/calibrate_ugv_int8.py`, `scripts/export_ugv_int8.py`, and `scripts/evaluate_ugv_int8.py`. Confirm their arguments and output paths against the submitted scripts before regenerating the frozen artifacts.

Check the exported model with the course host tool (`check --help` and `plan --help` describe the installed CLI). Confirm compatibility with the parameters in Section 5 before building.

### 10.3 RTL verification

The archived H RTL can be tested using the course host tool from the project root (Windows CMD):

```cmd
python tools\ai362host.pyz sim results\fpga_export\ugv_cnn\net.json --weights results\fpga_export\ugv_cnn\weights.npz --inputs results\fpga_export\ugv_cnn\inputs.npz --project hardware\build_4x4_optimized --params ROWS=4,COLS=4,ADDR_WIDTH=14,CLK_ACC_DIVIDE=21 --images 5 --out results\rtl_simulation\ugv_cnn_4x4_optimized_5images
```

Use Icarus Verilog 13 and the generated testbench, source list and memory vectors. From the generated simulation directory, the recorded H compilation and execution commands were:

```cmd
iverilog -g2012 -s tb_host_if -P tb_host_if.ROWS=4 -P tb_host_if.COLS=4 -P tb_host_if.ADDR_WIDTH=14 -P tb_host_if.M0_WIDTH=31 -P tb_host_if.OUT_PORTS=1 -P tb_host_if.MEM_AW=20 -P tb_host_if.MEM_INFLIGHT=4 -P tb_host_if.STAMP_ADDR=364402 -o tb_host_if_sim.vvp -f rtl_sources.txt
vvp -n tb_host_if_sim.vvp +tag=sim +seed=1
```

Retain the original `rtl_sources.txt` or reconstruct it from the corresponding build RTL and generated testbench. Repeat for P with its original RTL and for the historical B simulation with 8 × 8 and divider 36. The simulation memory address width is distinct from the board setting. The H reference result is PASS, 166,144 input words, 266,752 output words and 3,103,323 testbench cycles.

### 10.4 Generate the FPGA bitstreams

The supplied final bitstreams can be used directly for board evaluation; rebuilding is optional. To rebuild, extract the corresponding Vivado archive and open its `.xpr`, or use the source-based workflow below.

From the project root in Windows CMD, run the following for B, then repeat with `build_4x4` and `build_4x4_optimized` for P and H respectively:

```cmd
cd hardware\build_8x8
"D:\AMD\2026.1\Vivado\bin\vivado.bat" -mode batch -source make_project.tcl
```

Open the generated Vivado project, set the Tcl console working directory to that hardware build directory and execute:

```tcl
source build_project.tcl
```

Confirm bitstream generation, nonnegative WNS, zero failing timing endpoints and zero routing errors. Open the implemented design and generate `report_bus_skew -file build/bus_skew.rpt` if not already generated. Preserve the reports and bitstream in `build/`. Adjust the Vivado installation path for your machine.

### 10.5 Prepare physical board deployment

On the course Linux environment, create the deployment layout:

```bash
mkdir -p ~/ugv_fpga_deployment/{tools,model,bitstreams,results}
```

Transfer the following project artifacts to the deployment directory:

| Source | Destination relative to `~/ugv_fpga_deployment/` |
|---|---|
| `tools/ai362host.pyz` | `tools/ai362host.pyz` |
| `results/fpga_export/ugv_cnn/net.json` | `model/net.json` |
| `results/fpga_export/ugv_cnn/weights.npz` | `model/weights.npz` |
| `results/fpga_export/ugv_cnn/inputs.npz` | `model/inputs.npz` |
| `results/fpga_export/ugv_cnn_test/inputs.npz` | `model/inputs_test.npz` |
| `bitstreams/ugv_8x8_div40.bit` | `bitstreams/ugv_8x8_div40.bit` |
| `bitstreams/ugv_4x4_div21.bit` | `bitstreams/ugv_4x4_div21.bit` |
| `bitstreams/ugv_4x4_optimized_div21.bit` | `bitstreams/ugv_4x4_optimized_div21.bit` |
| `benchmark_bph.sh` | `benchmark_bph.sh` |

Request an FPGA worker allocation using `sfpga` in the course environment. Execute board commands on the allocated worker, not the login node.

### 10.6 Run physical inference

Example for H (substitute the appropriate bitstream and output names for B or P):

```bash
cd ~/ugv_fpga_deployment
PY=/opt/ai362/venv/bin/python
HOST=tools/ai362host.pyz

$PY "$HOST" program --bit bitstreams/ugv_4x4_optimized_div21.bit
$PY "$HOST" smoke
$PY "$HOST" run model --mode chained --batch 275 --images 275 \
  --out results/4x4_optimized_validation
$PY "$HOST" run --net model/net.json --weights model/weights.npz \
  --inputs model/inputs_test.npz --mode chained --batch 263 --images 263 \
  --out results/4x4_optimized_test
```

Check DDR calibration, smoke PASS, `Bit-exact: PASS`, and the task metric in each generated `report.md` and `report.json`. Do not use `--fake` for physical performance measurements.

### 10.7 Repeat the controlled benchmark

```bash
cd ~/ugv_fpga_deployment
bash benchmark_bph.sh
```

The script programs each version, performs a smoke test and one warm-up, and records ten measured runs using identical validation inputs and batch settings. Copy the timestamped result folder back into the project's `results/` directory.

### 10.8 Regenerate analysis

From the local repository root:

```bash
python scripts/analyze_bph_benchmark.py
python scripts/analyze_fpga_implementation.py
```

The local script filename is `scripts/analyze_fpga_implementation.py`. Its expected report paths may point to the original build directories; restore the corresponding reports from `Vivado_Reports/` into those paths or adjust the script before running. Update the benchmark input directory in the analysis scripts when analyzing a new timestamped run. The original benchmark analysis uses `results/benchmark_bph_20261210_012032/`. Preserve the raw reports; generated CSV summaries and PNG/PDF figures are derived evidence, not substitutes for raw measurements.

## 11. Limitations and unsuccessful trials

- **Domain shift and class imbalance:** The sandy test set contains 232 positive and 31 negative images. Both FP32 and INT8 predict every test image as UGV present. Test accuracy is therefore 88.21%, but absent-class recall is 0% and balanced accuracy is 50%. Only 14 sandy negative examples occur in training. Environment-associated shortcuts are a plausible explanation, not a proven causal mechanism.
- **Initial timing failure:** The 8 × 8 divider-36 build failed setup timing; divider 40 resolved the reported violation at a lower clock frequency.
- **Initial hardware optimization trials:** H was initially approximately 6.27% slower on validation and 6.43% slower on test than the corresponding P single-run measurements, despite reducing accelerator busy time. Repeated validation benchmarks subsequently showed a mean complete-run improvement of 5.64%.
- **Bottlenecks:** The 8 × 8 configuration exhibits low MAC utilization, particularly in Conv1. The pipelined controller reduces idle cycles, but host operations and transfers limit the translation of accelerator busy-time gains into end-to-end gains.
- **Benchmark order:** Runs were grouped by configuration, so temporal drift and order effects cannot be excluded. Future measurements should interleave or randomize configurations.
- **Scope:** No CPU/GPU speedup, measured power or energy-efficiency claim is made. Bit-exact agreement establishes integer execution correctness, not classification robustness.

Future work includes collecting more sandy negative examples, environment-balanced evaluation, improving data reuse and transfer efficiency, and investigating FPGA-side pooling.

## 12. Single-image demonstration

The demonstration uses Version H and three illustrative samples: a correctly classified positive, a correctly classified negative, and a false positive. All three previously measured FPGA samples passed bit-exact verification. These are examples, not an accuracy benchmark.

The tracked sample packages are `results/fpga_demo/ugv_present/`, `results/fpga_demo/ugv_absent/` and `results/fpga_demo/false_positive/`. Each contains `net.json`, `weights.npz`, `inputs.npz` and `original.jpg`. The repository also includes `scripts/prepare_fpga_demo.py` and `scripts/demo_single_image.py`. The original interactive shell and visualization scripts are not distributed in this checkout.

For a direct demonstration, transfer the three sample directories into `~/ugv_fpga_deployment/demo/` on the course environment. On the allocated FPGA worker, use the following adaptation of the physical inference workflow (confirm CLI options with the installed host tool):

```bash
cd ~/ugv_fpga_deployment
PY=/opt/ai362/venv/bin/python
HOST=tools/ai362host.pyz
$PY "$HOST" program --bit bitstreams/ugv_4x4_optimized_div21.bit
$PY "$HOST" smoke
for sample in ugv_present ugv_absent false_positive; do
  $PY "$HOST" run --net "demo/$sample/net.json" \
    --weights "demo/$sample/weights.npz" \
    --inputs "demo/$sample/inputs.npz" --mode chained --images 1 \
    --out "results/demo_$sample"
done
```

Inspect each report for bit-exact verification and classification correctness. The false-positive sample is intentionally misclassified by the model; bit-exact PASS does not imply a correct class prediction. The direct command sequence is a reproduction example, not a newly executed benchmark.

## 13. References and acknowledgments

1. *Visual Servoing Drone Utilizing Ground Robot Detection Model for UAV-UGV Alignment for Retrieval Operations*, IEEE Access, 2025, doi: 10.1109/ACCESS.2025.3578612. [IEEE Xplore document 11030613](https://ieeexplore.ieee.org/document/11030613).
2. Aerial Ground Robot Vision (AGRV) dataset, Center for Mechatronics and Robotics, MSU-IIT, Harvard Dataverse, V1 (2025), [DOI: 10.7910/DVN/4SJUJN](https://doi.org/10.7910/DVN/4SJUJN).
3. AI 362 / EE 298ZD / CoE 197ZD, *Final Project: Accelerating CNN models on the FPGA — Project specifications*, 2026.

This project builds upon the course-provided accelerator and board infrastructure. The project-specific contributions are the UGV classification model and export workflow, hardware parameter comparison, pipelined RTL controller, and controlled physical evaluation. Third-party datasets, course code and vendor IP remain subject to their respective terms; no blanket redistribution license is asserted.

# AI362 Final Project Plan

## FPGA-Based Acceleration of a Lightweight CNN for Aerial UGV Classification

**Project Members:**

- Jamaica Mae L. Pepito
- Rochelle Madulara

**Target Completion:** November 30, 2026
**Tentative Final Presentation:** December 11, 2026

## 1. Project Overview

This project investigates the FPGA-based acceleration of a lightweight Convolutional Neural Network (CNN) for binary classification of unmanned ground vehicles (UGVs) in aerial images.

The project uses a custom 64×64 RGB CNN to classify images as either **UGV Present** or **UGV Absent**. The trained FP32 model is converted into an INT8 representation and evaluated using the AI362 FPGA accelerator workflow.

The original YOLOv8n segmentation model is retained as background work and a historical baseline. The primary focus of this project is the FPGA acceleration of the custom CNN, rather than YOLO-based object detection or segmentation.

The project aims to evaluate classification performance, numerical correctness, FPGA resource utilization, timing feasibility, and hardware inference performance.

## 2. Project Objectives

1. Develop and evaluate a lightweight CNN for aerial UGV classification.
2. Convert the selected FP32 CNN into an INT8 representation compatible with the AI362 accelerator.
3. Verify integer inference against the accelerator's software reference.
4. Implement and validate the accelerator configuration using FPGA development tools.
5. Evaluate FPGA resource utilization, timing, and hardware inference latency.
6. Analyze the trade-offs between FP32 classification performance, INT8 accuracy, and hardware implementation requirements.

## 3. Current Project Status

| Component                                       | Status    |
| ----------------------------------------------- | --------- |
| Dataset preparation and video-grouped splitting | Completed |
| FP32 CNN architecture and training              | Completed |
| 32×32 CNN experiments                           | Completed |
| Selection of 64×64 CNN                          | Completed |
| INT8 calibration and weight export              | Completed |
| FPGA network definition and execution planning  | Completed |
| 10-image fake-board verification                | Passed    |
| 275-image fake-board verification               | Passed    |
| Detailed FP32 versus INT8 comparison            | Pending   |
| Vivado synthesis and timing analysis            | Pending   |
| Physical FPGA inference validation              | Pending   |
| Final report and presentation                   | Pending   |

### Current Experimental Results

| Metric                            | Result                |
| --------------------------------- | --------------------- |
| Selected model                    | 64×64 UGV-CNN         |
| Model parameters                  | 36,578                |
| FP32 validation accuracy          | 93.82%                |
| FP32 validation balanced accuracy | 94.98%                |
| INT8 validation accuracy          | 93.45%                |
| INT8 fake-board verification      | Bit-exact, 275 images |
| Hardware performance              | Not yet measured      |

The FP32 and INT8 results are based on validation data. The video-grouped test set remains reserved for final evaluation.

The successful fake-board verification establishes agreement with the integer reference, not physical FPGA execution or hardware speedup.

## 4. Division of Responsibilities

### 4.1 Jamaica Mae L. Pepito

**Primary Responsibility: CNN Development, Quantization, and Software Evaluation**

**Completed Work**

- Dataset analysis, label review, and video-grouped splitting
- Implementation and training of the lightweight CNN architectures
- FP32 model evaluation and architecture selection
- INT8 calibration and quantization
- Export of accelerator-compatible weights and validation inputs
- AI362 host compatibility checking and execution planning
- Fake-board verification on 10 and 275 images

**Remaining Tasks**

1. Implement `scripts/evaluate_ugv_int8.py`.
2. Compare FP32 and INT8 predictions using accuracy, balanced accuracy, macro F1, precision, recall, and confusion matrices.
3. Analyze misclassified samples and FP32–INT8 prediction disagreements.
4. Generate evaluation tables and figures.
5. Verify final inference results against the integer reference.
6. Support hardware validation and interpretation of experimental results.
7. Prepare the methodology and software evaluation sections of the final report.

**Expected Deliverables**

- FP32 versus INT8 evaluation script
- Classification metrics in JSON or CSV
- Confusion matrices and comparison figures
- Quantization and numerical correctness analysis
- Software methodology and evaluation documentation

### 4.2 Rochelle Madulara

**Primary Responsibility: FPGA Architecture, RTL Integration, and Hardware Evaluation**

**Initial Tasks**

1. Set up the AI362 Lab07 reference RTL and Vivado environment.
2. Review the CNN execution plan and accelerator hardware requirements.
3. Investigate the proposed accelerator configuration:
   - `ROWS = 8`
   - `COLS = 8`
   - `ADDR_WIDTH = 14`
   - `CLK_ACC_DIVIDE = 36` as an initial timing configuration
4. Run synthesis and implementation checks for the target FPGA.
5. Evaluate resource utilization, including LUTs, FFs, BRAMs, and DSPs.
6. Inspect timing reports, including worst negative slack (WNS).
7. Determine whether the proposed configuration is feasible or requires modification.

**Subsequent Tasks**

1. Prepare the FPGA implementation and bitstream if synthesis and timing requirements are satisfied.
2. Integrate the host workflow with the available physical FPGA.
3. Execute initial hardware inference tests.
4. Compare hardware outputs with the integer reference.
5. Record measured hardware latency and relevant resource utilization.
6. Document hardware limitations and implementation decisions.
7. Prepare the FPGA architecture and hardware evaluation sections of the final report.

**Expected Deliverables**

- FPGA configuration and RTL integration files
- Vivado synthesis and implementation reports
- Resource utilization and timing summary
- Hardware validation results, if physical board access is available
- Hardware architecture diagram
- FPGA methodology and evaluation documentation

### 4.3 Shared Responsibilities

Both members will be responsible for:

- Reviewing the complete software-to-hardware workflow
- Troubleshooting integration and hardware issues
- Evaluating classification and hardware performance together
- Maintaining the GitHub repository
- Preparing the final report
- Creating and reviewing presentation slides
- Rehearsing and delivering the final presentation

## 5. Development Timeline

| Dates     | Jamaica Mae Pepito                             | Rochelle Madulara                                     | Milestone                                 |
| --------- | ---------------------------------------------- | ----------------------------------------------------- | ----------------------------------------- |
| Nov 22–24 | Implement FP32–INT8 comparison                 | Set up FPGA environment and review RTL                | Evaluation and hardware setup             |
| Nov 25–27 | Analyze prediction errors and quantization     | Run synthesis, utilization, and timing checks         | Software evaluation and synthesis results |
| Nov 28–30 | Prepare hardware test cases and review results | Resolve feasibility issues and prepare implementation | Core implementation checkpoint            |
| Dec 1–3   | Assist with reference comparison               | Conduct physical FPGA tests, if feasible              | Initial hardware validation               |
| Dec 4–5   | Analyze classification and hardware results    | Document latency, timing, and utilization             | Experimental results                      |
| Dec 6–8   | Write software methodology and evaluation      | Write hardware methodology and evaluation             | Draft final report                        |
| Dec 9–10  | Finalize report and presentation               | Finalize report and presentation                      | Presentation readiness                    |
| Dec 11    | Final presentation                             | Final presentation                                    | Project delivery                          |

The timeline is a working target and may change depending on FPGA resource feasibility, board availability, and hardware debugging requirements.

## 6. Hardware Validation Strategy

Hardware validation will proceed through the following stages:

**Stage 1: Software Reference Verification**

Confirm that the exported INT8 CNN produces numerically correct outputs through the AI362 integer reference and fake-board backend.

**Stage 2: Hardware Feasibility**

Evaluate whether the selected accelerator configuration fits the FPGA and meets timing requirements. The proposed 8×8 configuration with increased scratchpad addressing must be verified through actual synthesis and implementation reports.

**Stage 3: Initial Physical FPGA Testing**

If the hardware configuration is feasible and a board is available, execute a small number of validation images and compare the results against the integer reference.

**Stage 4: Expanded Hardware Evaluation**

Increase the number of evaluated images, verify numerical correctness, and collect measured inference latency.

**Stage 5: Performance Analysis**

Analyze classification accuracy, FPGA resource utilization, timing, and hardware latency. Any claimed speedup must use measured results under a clearly defined comparison methodology.

If physical FPGA validation cannot be completed, the final report will explicitly distinguish verified software results from synthesis-only findings and unverified hardware performance.

## 7. GitHub Collaboration Workflow

The `main` branch will contain stable, reviewed project code.

Each member should work on a separate branch:

- `jamaica/int8-evaluation` — INT8 evaluation and software analysis
- `rochelle/fpga-integration` — FPGA synthesis, RTL integration, and hardware validation

**Workflow**

1. Pull the latest changes from `main`.
2. Create or switch to the assigned development branch.
3. Implement and test changes locally.
4. Commit changes with descriptive messages.
5. Push the branch to GitHub.
6. Open a pull request for review.
7. Merge reviewed changes into `main`.

Large generated files and temporary Vivado directories should remain excluded unless they are necessary for reproducibility.

## 8. Final Project Deliverables

**Software**

- Trained 64×64 FP32 UGV-CNN
- INT8 quantized weights and network definition
- Reproducible training, quantization, and evaluation scripts
- FP32 versus INT8 performance analysis

**Hardware**

- FPGA accelerator configuration and relevant RTL
- Synthesis and implementation reports
- Timing and resource utilization analysis
- Hardware inference results, if successfully validated

**Documentation**

- Updated GitHub README
- Project methodology and architecture diagrams
- Experimental results and discussion
- Final technical report
- Final presentation

## 9. Definition of Project Completion

The project will be considered ready for final presentation when:

- The selected CNN and INT8 export are reproducible.
- The FP32 versus INT8 evaluation is complete.
- The accelerator configuration has undergone synthesis and timing analysis.
- Hardware validation results are documented where available.
- Any remaining implementation limitations are explicitly reported.
- The final report and presentation accurately distinguish software verification, synthesis feasibility, and measured physical FPGA performance.

**Immediate Next Actions**

**Jamaica:** Complete the FP32 versus INT8 evaluation script and comparison figures.

**Rochelle:** Set up the AI362 RTL/Vivado environment and begin the 8×8 accelerator synthesis feasibility study.

**Both:** Confirm GitHub access, review the execution plan, and coordinate the software-to-hardware integration requirements.

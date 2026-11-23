# FP32 vs INT8 Prediction Disagreement Analysis

## Overview

The FP32 and INT8 versions of the 64×64 UGV-CNN were evaluated on 275 validation images. The FP32 model achieved 93.82% accuracy (258/275), while the INT8 model achieved 93.45% accuracy (257/275).

The models produced identical predictions on 274 images and disagreed on only one image.

## Disagreement: Image 132

- **Ground truth:** UGV Present (Class 1)
- **FP32 prediction:** UGV Present (Correct)
- **INT8 prediction:** UGV Absent (False Negative)

Visual inspection of the 64×64 image showed vegetation-dominated scenery with limited distinguishable object detail. The UGV could not be confidently identified from the resized image alone.

## Output Score Comparison

| Measurement | FP32 | INT8 |
|---|---:|---:|
| UGV Absent logit | -0.229276 | -0.191205 |
| UGV Present logit | -0.169243 | -0.241840 |
| UGV Absent softmax probability | 48.50% | 51.27% |
| UGV Present softmax probability | 51.50% | 48.73% |
| Decision margin (Present - Absent) | +0.060033 | -0.050635 |

## Interpretation

Both models produced scores close to the classification decision boundary. The FP32 model slightly favored UGV Present, while the INT8 model slightly favored UGV Absent.

The decision margin shifted by approximately -0.1107 after quantization, reversing the predicted class. This demonstrates that a relatively small change in the output scores can affect predictions for borderline examples.

The result is consistent with quantization-related numerical differences, although the contribution of individual layers has not yet been investigated. The softmax outputs should not be interpreted as calibrated confidence estimates.

## Conclusion

INT8 quantization preserved 274 of the 275 FP32 validation predictions, resulting in an accuracy reduction of only 0.36 percentage points.

The single disagreement illustrates a potential sensitivity of borderline classifications to numerical precision. Further evaluation on the reserved test set and physical FPGA hardware is needed before drawing broader conclusions about generalization and deployment performance.
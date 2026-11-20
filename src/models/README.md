
## Pretrained Model

This project uses a pretrained YOLOv8n-seg model for Unmanned Ground Vehicle (UGV) detection and segmentation.

**Model Repository:** [UGV Detection Model](https://huggingface.co/itsjamaeppto/ugv_detection_model)

**Model Checkpoint:** `best.pt`

The pretrained model is hosted separately on Hugging Face to avoid storing large model checkpoints in the GitHub repository.

### Model Access

Collaborators must have access to the Hugging Face model repository before downloading the checkpoint.

If the repository is private, request access from the repository owner. Each collaborator should authenticate using their own Hugging Face account.

### Download Instructions

**1. Navigate to the project directory**

Open Anaconda Prompt and navigate to the cloned GitHub repository:

```bat
cd /d D:\ai362\ai362_project\ai362_cnn_accelerator
```

Replace the path with the actual project directory on your computer.

**2. Activate the Python environment**

```bat
conda activate ai362_cnn
```

**3. Install Hugging Face Hub**

```bat
python -m pip install -U huggingface_hub
```

**4. Authenticate with Hugging Face**

```bat
hf auth login
```

Follow the authentication instructions and verify your account:

```bat
hf auth whoami
```

**5. Download the pretrained model**

From the project root directory, run:

```bat
hf download itsjamaeppto/ugv_detection_model best.pt --repo-type model --local-dir src/models
```

The checkpoint will be downloaded to `src/models/best.pt`.

### Expected Directory Structure

```text
ai362_cnn_accelerator/
├── configs/
├── data/
├── results/
├── scripts/
│   ├── evaluate_fp32.py
│   ├── inspect_conv_layers.py
│   ├── test_inference.py
│   ├── verify_dataset.py
│   └── verify_model.py
├── src/
│   └── models/
│       └── best.pt
└── README.md
```

### Model Verification

After downloading the checkpoint, verify that the model loads successfully:

```bat
python scripts/verify_model.py
```

The verification script should identify the model as a YOLOv8n segmentation model.

To inspect the model's convolutional layers, run:

```bat
python scripts/inspect_conv_layers.py
```

The inspected model contains 76 convolutional layers.

### Notes

- The model checkpoint is excluded from Git version control through `.gitignore`.
- The model must be downloaded before running inference, evaluation, or quantization scripts.
- The dataset is hosted separately at [UGV Dataset](https://huggingface.co/datasets/itsjamaeppto/ugv-dataset).
- If the model repository is private, authentication alone is insufficient without repository access permission.
- Do not commit `best.pt` or personal Hugging Face access tokens to GitHub.

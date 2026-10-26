# Jetson platform

Summary of the hardware this system runs on and the constraints that shaped it. The full reference, including memory budgets and project ideas, is [`docs/manuals/Jetson_AGX_Orin_Capabilities_Reference.docx`](manuals/Jetson_AGX_Orin_Capabilities_Reference.docx).

## Hardware (Jetson AGX Orin 64 GB module)

| Block | Specification |
|---|---|
| AI performance | 275 TOPS |
| GPU | NVIDIA Ampere, 2,048 CUDA cores, 64 Tensor Cores |
| CPU | 12-core Arm Cortex-A78AE v8.2, 64-bit |
| Accelerators | 2× NVDLA v2.0, 1× PVA v2 |
| Memory | 64 GB LPDDR5, 256-bit, 204.8 GB/s, shared by CPU and GPU |
| Storage | 64 GB eMMC 5.1 |
| Video | Encode up to 2× 4K60 H.265; decode up to 1× 8K30 H.265 |
| Camera | Up to 6 via 16-lane MIPI CSI-2 |
| I/O | PCIe Gen4, 1× GbE + 1× 10GbE, 3× USB 3.2 Gen2, UART, SPI, I2C, I2S, CAN |

Source: Connect Tech product page for NVIDIA module 900-13701-0050-000.

## Software (JetPack 5.1.2)

Jetson Linux 35.4.1 · Ubuntu 20.04 · CUDA 11.4 · cuDNN 8.6 · TensorRT 8.5.2 · VPI 2.3 · OpenCV 4.5.4 · system Python 3.8.

## Constraints that shaped this system

| Constraint | Consequence in this repository |
|---|---|
| Python 3.8 | Pinned dependencies (`requirements.txt`), `posthog<4` |
| No generic PyTorch GPU wheels | NVIDIA L4T wheel `torch-2.0.0+nv23.05` |
| System SQLite 3.31 | SQLite 3.45.2 built into `/opt/sqlite` for ChromaDB |
| CTranslate2 without CUDA | Whisper runs on CPU with INT8 |
| Unified 64 GB memory | 7B generator + verifier, bge-m3 and Whisper stay resident together |

## Profiling the device

```bash
bash ops/jetson_capabilities.sh            # inventory (~1 min)
bash ops/jetson_capabilities.sh --bench    # + GPU TFLOPS, memory copy, disk, LLM tokens/s
```

Output: `~/JETSON_PROFILE/<host>_<date>/REPORT.md`, `summary.json`, `raw/*.txt`, and a `.tar.gz`. Run it before and after system changes, and stop the agent first so benchmarks are not shared.

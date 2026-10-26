# Installation

Bringing the ASCL AI Assistance Tool up on a fresh or re-flashed Jetson. If the system already runs on the robot, go to [OPERATIONS.md](OPERATIONS.md).

## 1. Requirements

| Item | Requirement |
|---|---|
| Board | NVIDIA Jetson AGX Orin 64 GB Developer Kit (validated) |
| OS | JetPack 5.1.2 (L4T 35.x), Ubuntu 20.04 |
| Python | 3.8 (system constraint of JetPack 5) |
| Disk | ≥ 30 GB free (models ≈ 7 GB, venv ≈ 1.3 GB) |
| Audio | USB headset or mic + speaker (validated: Microsoft LifeChat LX-3000) |
| Network | Only for installation and first model download |

## 2. Prepare the device

```bash
sudo nvpmodel -m 0 && sudo jetson_clocks   # MAXN — the mode used for all measurements
cat /etc/nv_tegra_release                  # expect R35
python3.8 --version
df -h ~
```

## 3. Get the code

```bash
mkdir -p ~/Downloads && cd ~/Downloads
git clone https://github.com/lido1500/ASCL-Voice-Assistant-AI-Agent.git ascl-voice-agent
cd ascl-voice-agent
```

The deployed system lives in `~/Downloads/ascl-voice-agent`; the boot service and the ops scripts assume this path. To restore from a backup archive instead, see [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md).

## 4. Run the bootstrap

```bash
bash scripts/install_jetson.sh 2>&1 | tee ~/ascl_install.log
```

The script stops at the first error. It performs ten stages:

| Stage | What it does |
|---|---|
| 1 | apt packages (build tools, PortAudio, ALSA, ffmpeg, OpenBLAS) |
| 2 | Builds SQLite 3.45.2 into `/opt/sqlite` (ChromaDB needs ≥ 3.35; Ubuntu 20.04 ships 3.31) |
| 3 | Installs and starts Ollama, then runs `scripts/ollama_pull_models.sh` |
| 4–5 | Installs Piper to `/opt/piper` and the two voices |
| 6 | Creates `.venv` with Python 3.8 |
| 7 | Installs the NVIDIA L4T PyTorch wheel `torch-2.0.0+nv23.05` |
| 8 | Installs `requirements.txt` |
| 9 | Creates `.env` from `.env.example` and ingests the knowledge base |
| 10 | Installs and enables `/etc/systemd/system/ascl-voice-agent.service` |

Expected duration: 30–60 minutes.

## 5. Configure

```bash
cp .env.example .env            # if the installer did not already
python3 -c "import secrets; print(secrets.token_hex(32))"
nano .env                       # paste into ASCL_ADMIN_TOKEN
```

`.env.example` already holds the deployed configuration (Qwen2.5-7B generator and verifier, τ = 0.85, Whisper on CPU). See [CONFIGURATION.md](CONFIGURATION.md).

### Audio device indices

```bash
source activate_agent.sh
python -c "import sounddevice as sd; print(sd.query_devices())"
arecord -l; aplay -l
arecord -D plughw:0,0 -f S16_LE -r 16000 -d 4 /tmp/t.wav && aplay /tmp/t.wav
```

Set `MIC_DEVICE` / `SPEAKER_DEVICE` to the **numeric** PortAudio index. If speech peaks at full scale (clipping), lower the capture gain in `alsamixer` (F6 → device, F4 → capture).

## 6. Build the knowledge index

```bash
source activate_agent.sh
python -m ascl.rag.ingest --clear
```

Expected: 20 files (10 EN + 10 AR) → **91 chunks**. A different count means the knowledge base or chunker differs from the deployed version.

## 7. First start

```bash
./run_ascl.sh
```

Then follow the checks in [OPERATIONS.md § Verifying](OPERATIONS.md#5-verifying-a-running-system).

## Three pitfalls that silently change the system

| Pitfall | Symptom | Fix |
|---|---|---|
| Code defaults in `settings.py` name `qwen3:8b` and a 3B verifier at 0.95 | Startup log shows verifier `qwen2.5:3b`, threshold 0.95 | Always run with `.env` from `.env.example`, started via `run_ascl.sh` |
| CTranslate2 has no CUDA build on JetPack 5.1.2 | `WHISPER_DEVICE=cuda` silently falls back | Keep `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE_TYPE=int8` |
| sounddevice rejects ALSA names | Mic opens but records nothing | Use numeric indices (`0`), not `plughw:0,0` |

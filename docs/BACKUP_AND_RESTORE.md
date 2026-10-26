# Backup and restore

## What to protect

| Item | Where | Sensitivity |
|---|---|---|
| Code, kiosk, knowledge base, evaluation data | Project folder (also in this repository) | Internal |
| `.env` (admin token) | Project folder only, never committed | **Secret** |
| ChromaDB index | `data/chroma/` | Rebuildable (`ingest --clear`) |
| Python environment | `.venv/` (≈ 1.3 GB) | Rebuildable, slow |
| Models | Ollama store, Hugging Face cache, `/opt/piper` | Re-downloadable |

The project folder on the lab Jetson may also hold material unrelated to this system. Treat any archive of the **whole** folder as private.

## ops/ascl_save_final.sh

Reads the project folder (never modifies it) and writes a dated folder under `~/ASCL_FINAL_BACKUP/<YYYYMMDD-HHMM>/`:

| File | Contents | Share? |
|---|---|---|
| `PRIVATE_full_*.tar.gz` | Entire project incl. `.env` files and index (optionally `.venv`) | No — mode 600 |
| `env_*.private` | Copy of the live `.env` | No — mode 600 |
| `release_*.tar.gz` | Clean code via an allow-list: no secrets, no venv, no index, no snapshots | Yes |
| `MANIFEST_release.txt` | SHA-256 of every file in the release | Yes |
| `SYSTEM_SNAPSHOT.txt` | JetPack, pip freeze, Ollama models, power mode, `.env` key names (no values) | Internal |
| `SHA256SUMS.txt`, `RESTORE.md` | Archive checksums; restore steps | Yes |

Before accepting the release, the script extracts it to a temporary folder and rejects it (renamed `.REJECTED`) if it finds the live admin token, a GitHub token, a private key, any `.env*` file other than `.env.example`, or unrelated confidential material. It then checks that the key components are present and that every Python file parses.

```bash
bash ops/ascl_save_final.sh                                   # standard
bash ops/ascl_save_final.sh --with-venv                       # include .venv for instant restore
bash ops/ascl_save_final.sh --copy-to "/media/$USER/<DRIVE>"  # also copy to USB and verify
```

### Off-device copies

```bash
S=<YYYYMMDD-HHMM>; B=~/ASCL_FINAL_BACKUP/$S; cd ~/Downloads
# encrypted private archive (AES-256, encrypted file names)
7z a -p -mhe=on ASCL_FINAL_PRIVATE_$S.7z "$B"/PRIVATE_full_*.tar.gz "$B"/env_*.private "$B"/SHA256SUMS.txt
sha256sum ASCL_FINAL_PRIVATE_$S.7z > ASCL_FINAL_$S.sha256
```

USB drives mount under `/media/$USER/<UUID>` (the file manager shows a friendly name such as "16 GB Volume"; use `ls /media/$USER/` for the real path). Verify every copy with `sha256sum -c`.

Keep three copies: the Jetson, an external drive, and institutional storage (clean release only; the encrypted private archive only without its password).

## Restore

### Same Jetson, exact state

```bash
cd ~/Downloads
mv ascl-voice-agent ascl-voice-agent.old 2>/dev/null || true
tar -xzf ~/ASCL_FINAL_BACKUP/<S>/PRIVATE_full_ascl-voice-agent_<S>.tar.gz
cd ascl-voice-agent && ./run_ascl.sh
```

Without `--with-venv`, rebuild the environment first: `python3.8 -m venv .venv`, install the L4T torch wheel, then `pip install -r requirements.txt` (see [INSTALLATION.md](INSTALLATION.md)).

### New Jetson

Clone this repository (or extract `release_*.tar.gz`), run `scripts/install_jetson.sh`, copy the saved `.env`, pull models, ingest (expect 91 chunks), start.

## Other ops scripts

| Script | Purpose |
|---|---|
| `ops/find_ascl_on_jetson.sh` | Read-only audit: where the project is, which layers are present, `.env` values (token hidden), prerequisites |
| `ops/jetson_capabilities.sh [--bench]` | Device profile under `~/JETSON_PROFILE/` — see [JETSON_PLATFORM.md](JETSON_PLATFORM.md) |

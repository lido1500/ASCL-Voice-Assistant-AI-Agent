# Operations

Day-to-day running of the ASCL AI Assistance Tool on the Jetson.

## 1. Before starting: is it already running?

Only one instance can hold port 8080. A second start fails with `[Errno 98] address already in use`.

```bash
ss -ltnp | grep ':8080'                       # who holds the port
pgrep -af 'ascl.main|run_ascl|start_manual'
systemctl is-active ascl-voice-agent

sudo systemctl stop ascl-voice-agent          # if it is the service
pkill -INT -f 'python -m ascl.main'           # if it was started by hand (graceful)
```

`./start_manual.sh` frees port 8080 (`fuser -k`) and then starts the agent in one step.

## 2. Starting

Always start through `run_ascl.sh`. It activates `.venv`, sets `PYTHONPATH`, `LD_LIBRARY_PATH=/opt/sqlite/lib` and `LD_PRELOAD=libgomp`, disables Chroma telemetry, and **loads `.env`**.

```bash
cd ~/Downloads/ascl-voice-agent
systemctl is-active ollama          # must print: active
./run_ascl.sh
```

| Command | What runs |
|---|---|
| `./run_ascl.sh` | Agent as configured in `.env` |
| `./run_ascl.sh api` | Forces API + kiosk only |
| `./run_ascl.sh voice` | Standalone mic → STT → LLM → TTS test, no HTTP |
| `./run_ascl.sh health` | Queries `/healthz` of a running agent |

Stop with **Ctrl+C** (graceful shutdown) or `sudo systemctl stop ascl-voice-agent`.

### Startup sequence (≈ 20 s on the lab Jetson)

| Log line | Meaning |
|---|---|
| `self_check: ollama OK` | Ollama reachable |
| `self_check: LLM warmed up` | Qwen2.5-7B resident |
| `verifier_initialized_v3_1 … rejection_threshold 0.85` | Deployed verifier cell active |
| `agent_pipeline_initialized_v4 use_verifier true use_privacy true` | Both safety layers on |
| `self_check: embedder + chroma ready (chunks=91)` | Index correct |
| `Whisper pre-warmed` / `voice_route_mounted /v1/voice` | Browser voice ready |
| `startup_complete --- agent is ready` | Ready |

If the verifier line shows `qwen2.5:3b` and `0.95`, `.env` was not loaded. In robot voice mode an extra line appears: `voice: LOOP IS LIVE --- say something to the mic`.

## 3. Operating modes

One physical microphone, so one mode owns it. Change `ENABLE_VOICE_LOOP` **in `.env`** (an inline variable is overridden because `run_ascl.sh` loads `.env` afterwards), then restart.

| Mode | Setting | Behaviour |
|---|---|---|
| Kiosk (default) | `ENABLE_VOICE_LOOP=false` | Visitors use `/kiosk/`: type or tap the mic; spoken greeting; replies spoken by the browser |
| Robot voice | `ENABLE_VOICE_LOOP=true` | Hands-free via the headset; kiosk still accepts typed questions |

```bash
sed -i 's/^ENABLE_VOICE_LOOP=.*/ENABLE_VOICE_LOOP=true/'  .env   # robot voice
sed -i 's/^ENABLE_VOICE_LOOP=.*/ENABLE_VOICE_LOOP=false/' .env   # kiosk
```

### Robot voice: 3-strike fallback

1. The robot speaks; the mic is muted while it speaks (anti-echo).
2. The visitor speaks Arabic or English; the reply uses the same language.
3. Silence or noise is a strike. After **3 consecutive** strikes the robot apologizes, pauses the mic, and asks for keyboard input in the terminal.
4. Type the question and press Enter. `:voice` re-arms the mic; `:quit` stops.

## 4. Kiosk

Open `http://localhost:8080/kiosk/` (or `http://<jetson-ip>:8080/kiosk/`; find the IP with `hostname -I`). `http://<host>:8080/` redirects there.

Features: Auto / EN / عربي language switch, mic button with level meter, spoken welcome ("Tap to hear welcome" appears when the browser blocks autoplay), source pills that open the cited knowledge file, decision-path and latency badges, QR code, light/dark theme, full screen, export chat.

## 5. Verifying a running system

```bash
curl -s http://127.0.0.1:8080/healthz | python3 -m json.tool
curl -s http://127.0.0.1:8080/v1/voice/healthz
```

Reference output (lab Jetson, 26 Oct 2026):

```json
{"status": "ok", "details": {"ollama": true, "chroma_count": 91, "chroma_ok": true,
 "model": "qwen2.5:7b-instruct-q4_K_M", "embedding_model": "BAAI/bge-m3"}}
{"voice_route":"ready","agent_loaded":true,"agent_class":"AgentPipeline","stt_loaded":true,
 "stt_class":"WhisperSTT","tts_loaded":true,"tts_class":"PiperTTS","sessions_loaded":true}
```

Acceptance checklist:

| Test | Expected |
|---|---|
| Arabic question about the lab | Grounded Arabic answer with source pills |
| English question | Grounded English answer |
| Home address or phone of a person | Immediate privacy refusal, no retrieval |
| A researcher who does not exist | Refusal; log `verifier_verdict` shows the decision path |
| Off-topic question (weather) | Polite out-of-scope refusal |
| Kiosk mic | Transcript bubble, spoken reply |

## 6. Start on boot (systemd)

The installer places `/etc/systemd/system/ascl-voice-agent.service` (runs `.venv/bin/python -m ascl.main`, `EnvironmentFile=<app>/.env`, `Requires=ollama.service`, `Restart=on-failure`). Because it calls Python directly, add what `run_ascl.sh` would provide:

```bash
sudo systemctl edit ascl-voice-agent
# paste:
[Service]
Environment="LD_PRELOAD=/usr/lib/aarch64-linux-gnu/libgomp.so.1"
ReadWritePaths=/home/walidel-shafai/Downloads/ascl-voice-agent

sudo systemctl daemon-reload
sudo systemctl enable --now ascl-voice-agent
journalctl -u ascl-voice-agent -f
```

`LD_PRELOAD` avoids the aarch64 *"cannot allocate memory in static TLS block"* error; `ReadWritePaths` is needed because the unit sets `ProtectHome=read-only` while Chroma and the cache write inside the project.

### Open the kiosk automatically after login (optional)

```bash
mkdir -p ~/.config/autostart
cat > ~/.config/autostart/ascl-kiosk.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=ASCL Kiosk
Exec=sh -c 'for i in $(seq 1 60); do curl -sf http://127.0.0.1:8080/healthz >/dev/null && break; sleep 2; done; chromium-browser --kiosk --noerrdialogs --disable-infobars --autoplay-policy=no-user-gesture-required http://127.0.0.1:8080/kiosk/'
X-GNOME-Autostart-enabled=true
EOF
```

Check the browser command with `which chromium-browser chromium`. Leave full screen with Alt+F4.

## 7. Maintenance

| Task | Command |
|---|---|
| Edit the knowledge base | Edit `data/knowledge/{en,ar}/*.md`, then `python -m ascl.rag.ingest --clear` (or `POST /admin/reindex`) |
| Arabic terminology sweep | `bash scripts/apply_content_fixes.sh` (makes a backup first; re-ingest afterwards) |
| Logs (service) | `journalctl -u ascl-voice-agent --since today` |
| Live resources | `sudo tegrastats` |
| Power mode | `sudo nvpmodel -q` (expect MAXN) |
| Back up | `bash ops/ascl_save_final.sh` — see [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md) |

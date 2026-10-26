# Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `[Errno 98] … address already in use` | Another instance holds port 8080 | `ss -ltnp \| grep :8080`; stop it (`sudo systemctl stop ascl-voice-agent` or `pkill -INT -f 'python -m ascl.main'`), or use `./start_manual.sh` |
| `FATAL: Ollama unreachable` | Ollama stopped | `sudo systemctl restart ollama`; `curl -s 127.0.0.1:11434/api/tags` |
| Verifier log shows `qwen2.5:3b` / `0.95` | `.env` not loaded | Start with `./run_ascl.sh`; for the service check `EnvironmentFile=` |
| `chunks=0` at startup, `/healthz` degraded | Index missing or wrong `CHROMA_PATH` | `source activate_agent.sh && python -m ascl.rag.ingest --clear` |
| `sqlite3` / ChromaDB import error | System SQLite 3.31 loaded | `export LD_LIBRARY_PATH=/opt/sqlite/lib:$LD_LIBRARY_PATH` (done by `run_ascl.sh`) |
| `cannot allocate memory in static TLS block` | libgomp loaded late on aarch64 | `LD_PRELOAD=/usr/lib/aarch64-linux-gnu/libgomp.so.1` (done by `run_ascl.sh`; add to the service, see OPERATIONS § 6) |
| `posthog` / Python 3.9 errors | Unpinned upgrade | `pip install posthog==3.7.5` |
| Whisper slow, CUDA warnings | CTranslate2 without CUDA | `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE_TYPE=int8` |
| Every utterance counts as a strike | Wrong device index, muted or clipping mic | `sd.query_devices()`, `alsamixer`, test with `arecord` |
| Browser mic records silence | Native voice loop holds the headset | `ENABLE_VOICE_LOOP=false` in `.env`, restart |
| No sound from the robot | Wrong `SPEAKER_DEVICE` or default sink | `aplay -l`; set `SPEAKER_DEVICE`; `aplay /tmp/t.wav` |
| Welcome greeting silent | Browser autoplay policy | Tap "Tap to hear welcome", or start Chromium with `--autoplay-policy=no-user-gesture-required` |
| Arabic question, English reply | Whisper language drift | Script-based detection and server-side Arabic enforcement correct most cases; repeat more clearly |
| First answer takes 7–10 s | Cold cache | Expected; repeated questions return in milliseconds |
| `/v1/voice` returns 404 | STT/TTS failed to load at startup | Check the startup log for `loading STT` / `loading TTS`; `curl /v1/voice/healthz` |
| Service restarts in a loop | Startup > 120 s or write denied under `/home` | `journalctl -u ascl-voice-agent -n 100`; add `ReadWritePaths` (OPERATIONS § 6) |
| Kiosk shows old UI after an update | Browser cache | Hard refresh (Ctrl+Shift+R) or incognito |

Useful diagnostics:

```bash
./run_ascl.sh health
curl -s http://127.0.0.1:8080/v1/voice/healthz
journalctl -u ascl-voice-agent -f
sudo tegrastats
bash ops/find_ascl_on_jetson.sh
```

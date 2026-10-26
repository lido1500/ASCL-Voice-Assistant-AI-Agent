# HTTP API

FastAPI application created by `src/ascl/api/server.py`, served on `ASCL_HOST:ASCL_PORT` (default `0.0.0.0:8080`). Interactive OpenAPI docs: `http://<host>:8080/docs`.

| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/` | Redirects to `/kiosk/` | — |
| GET | `/kiosk/` | Kiosk web UI (static) | — |
| GET | `/info` | Service summary | — |
| GET | `/healthz` | Health of Ollama and the vector store | — |
| GET | `/livez` | Liveness (no external calls) | — |
| POST | `/v1/chat` | Text question → grounded answer | — |
| POST | `/v1/voice` | Audio question → transcript, answer and spoken reply | — |
| GET | `/v1/voice/healthz` | Whether STT, TTS, agent and sessions are wired | — |
| GET | `/v1/greeting` | Spoken welcome message | — |
| GET | `/v1/source/{name}` | Raw markdown of a knowledge-base file | — |
| POST | `/admin/ingest` | Ingest the knowledge base | `X-Admin-Token` |
| POST | `/admin/reindex` | Clear and re-ingest | `X-Admin-Token` |

The `/v1/voice`, `/v1/voice/healthz` and `/v1/greeting` routes are mounted only when STT and TTS loaded at startup (always the case with `ENABLE_API=true`).

## POST /v1/chat

Request (`application/json`):

| Field | Type | Notes |
|---|---|---|
| `message` | string, 1–4000 chars | Required |
| `session_id` | string | Optional; reuse to keep conversation context |
| `language` | `auto` \| `en` \| `ar` | Default `auto` (detected from the script of the message) |

Response:

| Field | Type | Notes |
|---|---|---|
| `session_id` | string | |
| `reply` | string | Answer, or a refusal |
| `language` | `en` \| `ar` | Language of the reply |
| `grounded` | bool | Answer is backed by retrieved passages |
| `sources` | string[] | Knowledge files used, e.g. `en/03_researchers.md` |
| `decision_path` | string | `llm_judged`, `rejection_below_threshold`, `rejection_overridden_incomplete`, `rejection_overridden_vague`, `refusal_shortcircuit`, `privacy_short_circuit`, `retrieval_below_threshold`, `cache_hit`, `disabled`, `empty`, `error`, `unparseable` |
| `latency_ms` | int | Server-side processing time |
| `cache_hit` | bool | Served from the FAQ cache |

```bash
curl -s -X POST http://127.0.0.1:8080/v1/chat -H 'Content-Type: application/json' \
  -d '{"session_id":"demo","message":"ما هي مهمة المعمل؟"}' | python3 -m json.tool
```

Errors: `400 invalid language`, `422` validation error, `500 agent error`.

## POST /v1/voice

Request (`multipart/form-data`):

| Field | Type | Notes |
|---|---|---|
| `audio` | file | WAV, PCM16; mono 16 kHz preferred (other rates/channels are converted). 200 B – 12 MB |
| `language` | form field | `auto` (default), `en`, `ar` |
| `session_id` | form field | Optional |

Response: the `/v1/chat` fields plus `transcript` (what Whisper heard), `audio_b64` (base64 WAV of the spoken reply) and `audio_mime` (`audio/wav`). Clips shorter than 0.4 s or silent return an empty result with `decision_path: "empty"`.

```bash
arecord -f S16_LE -r 16000 -c 1 -d 4 /tmp/q.wav
curl -s -X POST http://127.0.0.1:8080/v1/voice -F audio=@/tmp/q.wav -F language=auto \
  | python3 -c 'import sys,json,base64; d=json.load(sys.stdin); print(d["transcript"], "->", d["reply"]); open("/tmp/a.wav","wb").write(base64.b64decode(d["audio_b64"]))'
aplay /tmp/a.wav
```

Errors: `400 audio too short`, `413 audio too large`, `500 WAV decode failed`.

## GET /v1/greeting?lang=ar|en

Returns `{language, text, audio_b64, audio_mime}` with the bilingual welcome. `audio_b64` is empty if synthesis failed.

## GET /v1/voice/healthz

```json
{"voice_route":"ready","agent_loaded":true,"agent_class":"AgentPipeline","stt_loaded":true,
 "stt_class":"WhisperSTT","tts_loaded":true,"tts_class":"PiperTTS","sessions_loaded":true}
```

## GET /v1/source/{name}?lang=en|ar

Returns `{name, lang, content}` for a file in `KNOWLEDGE_DIR/<lang>/`, falling back to the other language. Names containing `/`, `\`, `..` or a leading dot are rejected (`400`); unknown names return `404`.

## GET /healthz

```json
{"status":"ok","details":{"ollama":true,"chroma_count":91,"chroma_ok":true,
 "model":"qwen2.5:7b-instruct-q4_K_M","embedding_model":"BAAI/bge-m3"}}
```

`status` is `degraded` when Ollama is unreachable or the collection is empty.

## Admin

```bash
curl -s -X POST "http://127.0.0.1:8080/admin/ingest?clear=true" -H "X-Admin-Token: $ASCL_ADMIN_TOKEN"
curl -s -X POST  http://127.0.0.1:8080/admin/reindex           -H "X-Admin-Token: $ASCL_ADMIN_TOKEN"
```

Response: `{files, chunks, total_in_db}`. Missing or wrong token: `401` / `422`.

## Security note

The API is intended for the lab's local network. `/v1/*` routes are unauthenticated and CORS allows any origin. Do not expose port 8080 to the internet; see [SECURITY.md](../SECURITY.md).

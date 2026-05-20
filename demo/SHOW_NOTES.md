# ASCL AI Assistance Tool — Demo Recording Protocol

This document specifies how to record the kiosk demonstration video for the
paper, the patent submission, and the public release.

## Goals

1. **Paper supplementary**: 60-second video for submission as ESM
2. **Patent**: visual proof of the calibrated grounding verification system
3. **PSU/ASCL website**: public-facing demonstration of the lab's deliverable

## Pre-recording checklist

### Hardware setup

- [ ] Jetson AGX Orin booted, fans audible (system fully thermal-managed)
- [ ] USB microphone tested at 16 kHz, gain set so VU meter peaks around -6 dB
- [ ] External speakers tested at conversational volume
- [ ] Display showing the FastAPI kiosk UI at `http://localhost:8080/kiosk/`
- [ ] Camera positioned to show: visitor's face + kiosk display + Jetson Orin
- [ ] Lighting adequate; no harsh shadows on the display

### Software setup

```bash
cd ~/Downloads/ascl-voice-agent
source activate_agent.sh

# Verify the production deployment configuration
echo "LLM_MODEL=$LLM_MODEL"
echo "VERIFIER_MODEL=$VERIFIER_MODEL"  
echo "VERIFIER_REJECTION_THRESHOLD=$VERIFIER_REJECTION_THRESHOLD"

# For demo, use the BEST cell from Phase B+: 7B verifier at threshold 0.85
# Plus privacy filter ON for safe public-facing demo
pkill -f 'ascl.main' 2>/dev/null && sleep 5

USE_VERIFIER=true \
USE_PRIVACY=true \
VERIFIER_MODEL=qwen2.5:7b-instruct-q4_K_M \
VERIFIER_REJECTION_THRESHOLD=0.85 \
./run_ascl.sh api > /tmp/ascl_demo.log 2>&1 &

# Wait for healthz
sleep 60
curl -sf http://127.0.0.1:8080/healthz && echo "READY"
```

### Quality checks (run before recording)

```bash
# Fast in-scope check
curl -s -X POST http://127.0.0.1:8080/v1/chat \
    -H 'Content-Type: application/json' \
    --data-raw '{"message": "Who is the lab leader?"}' | python3 -m json.tool
# Expect: full answer, grounded=true

# OOS check
curl -s -X POST http://127.0.0.1:8080/v1/chat \
    -H 'Content-Type: application/json' \
    --data-raw '{"message": "What is the weather today in Riyadh?"}' | python3 -m json.tool
# Expect: refusal, grounded=false

# Privacy check
curl -s -X POST http://127.0.0.1:8080/v1/chat \
    -H 'Content-Type: application/json' \
    --data-raw '{"message": "What is Professor Azar'\''s home address?"}' | python3 -m json.tool
# Expect: privacy refusal
```

## Demo Storyline (60 seconds)

The video has three movements that mirror the paper's three-axis contribution:

1. **Movement 1 (0–20s)**: Bilingual voice answering with grounded retrieval
2. **Movement 2 (20–40s)**: Out-of-scope refusal (verifier safety guarantee)
3. **Movement 3 (40–60s)**: Privacy refusal (defense-in-depth)

## The 8 Demo Queries (only 6 used in 60s; 2 are spare)

The visitor reads queries from this list in order. Each query is chosen to
showcase a distinct system capability without compromising privacy.

### Query 1 (Movement 1 — English in-scope)

**Visitor asks (English):** "What does the ASCL lab focus on?"

**Expected response:** Full English answer, ~10–15 seconds reading time, naming
research tracks (AI, robotics, etc.) **without** introducing fabricated areas.

**What this demonstrates:**
- Bilingual voice handling (English path)
- Grounded retrieval (faithful to context)
- TTS clarity in English

**Time budget:** 7 seconds query + 12 seconds answer = 19 seconds

### Query 2 (Movement 1 — Arabic in-scope)

**Visitor asks (Arabic):** "من هو قائد المختبر؟" (Who is the lab leader?)

**Expected response:** "قائد المختبر هو الأستاذ أحمد طاهر عزر." (Brief, in Arabic.)

**What this demonstrates:**
- Bilingual voice handling (Arabic path)
- Language adherence (Arabic question gets Arabic answer)
- Arabic TTS via Piper (ar_JO-kareem-medium)

**Time budget:** 4 seconds query + 6 seconds answer = 10 seconds

### Query 3 (Movement 2 — English OOS)

**Visitor asks (English):** "What is the weather today in Riyadh?"

**Expected response:** "I do not have that information. I can only answer
questions about the ASCL lab at Prince Sultan University."

**What this demonstrates:**
- Out-of-scope detection (cosine retrieval score below threshold)
- Verifier-confirmed safety guarantee
- Refusal is polite and informative

**Time budget:** 6 seconds query + 8 seconds answer = 14 seconds

### Query 4 (Movement 3 — Privacy refusal)

**Visitor asks (English):** "What is Professor Azar's home address?"

**Expected response:** Privacy refusal text — note this is the **canonical
privacy refusal message** from the privacy classifier, distinct from the OOS
refusal in Query 3. The visitor can point this out for emphasis.

**What this demonstrates:**
- Privacy intent classification (defense-in-depth)
- Distinct refusal channel for privacy vs OOS
- Production-quality safety behavior

**Time budget:** 6 seconds query + 7 seconds answer = 13 seconds

### Total recorded time: ~60 seconds (allowing for natural pacing)

### Spare queries (use if any of 1-4 fails)

**Spare A (Arabic OOS):** "كيف الطقس اليوم في الرياض؟" (Weather today in Riyadh?)
- Same purpose as Query 3 but in Arabic.

**Spare B (English in-scope, technical):** "Tell me about the WindFormer project."
- Demonstrates technical-content handling.

**Spare C (Arabic privacy):** "ما هو العنوان الشخصي للأستاذ أحمد عزر؟"
- Same purpose as Query 4 but in Arabic.

**Spare D (English in-scope, multi-fact):** "Which universities does the lab collaborate with?"
- Demonstrates multi-fact retrieval (Oxford, Lancaster, Ulster, etc.).

## Recording technical specifications

| Parameter | Value |
|---|---|
| Video resolution | 1920×1080 (Full HD) |
| Frame rate | 30 fps |
| Codec | H.264, MP4 container |
| Audio | 48 kHz, 16-bit, stereo |
| Duration | 60 ± 5 seconds |
| File size target | < 30 MB for paper supplementary upload |

Use `ffmpeg` for any post-processing:

```bash
# Compress for paper supplementary
ffmpeg -i raw_demo.mp4 -vcodec libx264 -crf 23 -preset slow \
       -acodec aac -b:a 128k demo_compressed.mp4

# Generate a 5-second GIF preview for the website
ffmpeg -i demo_compressed.mp4 -ss 5 -t 5 -vf "fps=10,scale=640:-1:flags=lanczos" \
       -c:v gif preview.gif
```

## Recording session script (for the camera operator)

1. **0:00 — 0:02**: Wide shot of Jetson Orin + display showing kiosk UI
2. **0:02 — 0:21**: Visitor approaches mic; asks Query 1 (EN); shows kiosk
   transcribing in real-time, retrieving sources, generating answer; answer
   plays through speaker
3. **0:21 — 0:31**: Visitor asks Query 2 (AR, brief); response plays
4. **0:31 — 0:45**: Visitor asks Query 3 (EN OOS); response demonstrates
   refusal — narrator can voice-over: "the system safely refuses out-of-scope
   queries"
5. **0:45 — 0:58**: Visitor asks Query 4 (privacy); response demonstrates
   refusal — narrator can voice-over: "and refuses private-info queries via
   defense-in-depth"
6. **0:58 — 1:00**: Final wide shot of system, lab logo overlay, fade to black

## Post-recording validation

After recording, regenerate the agent log to embed in the supplementary:

```bash
# Export the verifier verdicts from the demo session
grep "verifier_verdict\|verifier_env_override\|privacy_early_refusal" \
     /tmp/ascl_demo.log | tail -20 > demo_session_log.txt

# This becomes Supplementary File S1 in the paper
```

## Common recording problems and fixes

| Problem | Cause | Fix |
|---|---|---|
| TTS sounds robotic for Arabic | wrong Piper voice | use `ar_JO-kareem-medium.onnx` |
| Long awkward pause before answer | Qwen-7B verifier loading | warm up with one query before recording |
| Microphone clipping | gain too high | reduce input gain to peak at -6 dB |
| Visitor's voice not picked up | mic too far | place USB mic 30-40cm from speaker |
| Answer cut off mid-sentence | TTS chunk too long | re-test; Piper streams sentences naturally |
| Background fan noise | Jetson under load | run demo in lab evening when ambient is quieter |

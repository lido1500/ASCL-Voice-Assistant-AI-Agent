# Patent Drawings — Specifications for SAIP Filing

This document specifies the six required drawings to accompany the patent
application. SAIP requires drawings to be:

- Black and white only (no color)
- Line art with no shading
- Numbered figures with reference numerals
- Drawn at sufficient resolution to be reduced to A4 size while remaining legible

Each drawing is described here at the level of detail needed by a patent
illustrator. The user should engage a professional patent illustrator (or use
software like draw.io or Inkscape) to produce the final drawings.

---

## FIG. 1 — System Architecture Overview

**Type:** Block diagram

**Purpose:** Shows the multi-stage defense pipeline (Claim 5).

**Components to depict (with reference numerals):**

```
[100] Edge device (NVIDIA Jetson AGX Orin)
  [110] Voice input subsystem
    [111] Microphone
    [112] Voice activity detector (VAD)
    [113] Speech-to-text engine (Whisper)
  [120] Privacy intent classifier (Stage 1)
  [130] Retrieval engine (Stage 2)
    [131] Multilingual embedding model
    [132] Vector index (ChromaDB)
    [133] Retrieved-passage list
  [140] Privacy-tier filter (Stage 3)
  [150] Primary language model (Stage 4)
  [160] Calibrated grounding verifier (Stage 5)
  [170] Refusal arbitration (Stage 6)
  [180] Voice output subsystem
    [181] Text-to-speech engine (Piper)
    [182] Speaker
  [190] Local API server (FastAPI)
[200] User
```

**Flow arrows:**
- User → 111 → 112 → 113 → 120
- 120 [PRIVATE branch] → 170 → 181 → 182 → User (privacy refusal)
- 120 [non-PRIVATE] → 131 → 132 → 133 → 140
- 140 → 150 → 160
- 160 [TRUE] → 170 → 181 → 182 → User (response)
- 160 [FALSE] → 170 → 181 → 182 → User (OOS refusal)

**Key visual feature:** Show the privacy classifier (120) as a "fork" with
two outgoing paths to demonstrate defense-in-depth.

---

## FIG. 2 — Calibrated Grounding Verifier Internal Logic

**Type:** Flowchart

**Purpose:** Shows the multi-condition override logic of Claim 1.

**Components:**

```
[300] Verifier entry point
  Input: query, context, proposed answer

[310] DECISION: Is verifier disabled?
  [311] YES → return TRUE, path="disabled"
  [312] NO  → continue

[320] DECISION: Is proposed answer empty?
  [321] YES → return FALSE, path="empty"
  [322] NO  → continue

[330] DECISION: Does answer match refusal pattern?
  [331] YES → return TRUE, path="refusal_shortcircuit"
  [332] NO  → continue

[340] Verifier model invocation (LLM call)
[350] Parse JSON verdict (entailed, confidence, reason)

[360] DECISION: Is entailed=TRUE?
  [361] YES → return TRUE, path="llm_judged"
  [362] NO  → continue

[370] DECISION: Does reason match incompleteness pattern?
  [371] YES → OVERRIDE to TRUE, path="rejection_overridden_incomplete"
  [372] NO  → continue

[380] DECISION: Is reason empty?
  [381] YES → OVERRIDE to TRUE, path="rejection_overridden_vague"
  [382] NO  → continue

[390] DECISION: Is confidence < threshold τ?
  [391] YES → OVERRIDE to TRUE, path="rejection_below_threshold"
  [392] NO  → return FALSE, path="llm_judged"
```

**Key visual feature:** All four override conditions ([331], [371], [381],
[391]) are highlighted as the novelty of the invention. Use a different
hatching pattern for them.

---

## FIG. 3 — Two-Dimensional Configuration Matrix

**Type:** Tabular diagram (2×2 grid)

**Purpose:** Shows Claim 3's two-axis configuration (verifier size × threshold).

**Components:**

```
                    threshold = 0.85    threshold = 0.95
                  ┌────────────────────┬────────────────────┐
   verifier = 3B  │   Configuration A  │   Configuration B  │
                  ├────────────────────┼────────────────────┤
   verifier = 7B  │   Configuration C  │   Configuration D  │
                  └────────────────────┴────────────────────┘

[400] Configuration A: 3B verifier + threshold 0.85
[401] Configuration B: 3B verifier + threshold 0.95
[402] Configuration C: 7B verifier + threshold 0.85
[403] Configuration D: 7B verifier + threshold 0.95

[410] Empirical metric annotations on each cell:
  H = confident hallucination rate
  R = over-rejection rate
  L = median end-to-end latency
```

**Key visual feature:** Highlight Configuration C (7B + τ=0.85) with a
boundary indicating Pareto-optimal status.

---

## FIG. 4 — Privacy Tier State Machine

**Type:** State diagram

**Purpose:** Shows Claim 2's three-tier privacy classification logic.

**Components:**

```
[500] Initial state: query received
  ↓
[510] Language detection (Arabic-script ratio)
  → [511] EN (Latin-dominant)
  → [512] AR (Arabic-script-dominant)

[520] Privacy classifier (language-specific patterns)
  → [521] PUBLIC
  → [522] INTERNAL
  → [523] PRIVATE

[530] [PUBLIC] → continue to retrieval (Stage 2)
[540] [INTERNAL] → continue to retrieval, with INTERNAL flag
[550] [PRIVATE] → return canonical privacy refusal

[560] Privacy-tier filter (downstream)
  Removes passages where passage_tier > requested_tier
```

---

## FIG. 5 — VRAM-Efficient Cascaded Inference

**Type:** Sequence diagram

**Purpose:** Shows Claim 4's same-model dual-purpose architecture.

**Components:**

```
[600] Inference orchestrator
[610] Model-serving daemon (Ollama)
[620] Single loaded language-model instance (e.g., Qwen-7B q4_K_M)
[630] VRAM region containing model weights (single allocation)

Sequence:
  [600] → [610]: HTTP POST /api/generate (prompt = "answer query as ASCL guide...")
  [610] → [620]: forward to model
  [620] → [630]: read weights
  [610] → [600]: candidate response

  [600] → [610]: HTTP POST /api/generate (prompt = "judge faithfulness...")
  [610] → [620]: forward to SAME model
  [620] → [630]: read SAME weights (no reload)
  [610] → [600]: verdict JSON
```

**Key visual feature:** Annotate the second-pass to emphasize that VRAM is
not reallocated. Show "single instance, two prompts" prominently.

---

## FIG. 6 — Pareto Frontier Visualization

**Type:** 2D scatter plot (functional drawing)

**Purpose:** Visual evidence of Claim 11 — the safety/utility characterization.

**Components:**

```
X-axis: Over-rejection rate (%) — verifier false positives
Y-axis: Confident hallucination rate (%)
(Both axes have origin at lower-left; lower values = better)

[710] Point: baseline (no verifier)
       Coordinates: (0%, 4%)
       Label: "no verification"

[720] Point: strict-prompt prior art (Configuration B equivalent)
       Coordinates: (40%, 2%)
       Label: "strict prior art"

[730] Point: 3B verifier + τ=0.95 (Configuration B)
       Coordinates: (22%, 4%)

[740] Point: 3B verifier + τ=0.85 (Configuration A)
       Coordinates: (40%, 4%)

[750] Point: 7B verifier + τ=0.95 (Configuration D)
       Coordinates: (4%, 8%)

[760] Point: 7B verifier + τ=0.85 (Configuration C)  ← INVENTION
       Coordinates: (4%, 4%)
       Label: "INVENTION (Pareto-optimal)"

[770] Dashed line connecting Pareto-optimal points: 710 → 760

[780] Arrow indicating "ideal direction" toward (0, 0)
```

**Key visual feature:** Highlight point [760] as the patent's central claim.
The line [770] traces the Pareto frontier.

---

## Summary table of drawings

| Fig. | Type | Supports Claim(s) | Difficulty |
|---|---|---|---|
| 1 | Block diagram | 5 (system) | Medium |
| 2 | Flowchart | 1 (verifier logic) | High (most detail) |
| 3 | Tabular grid | 3, 11 (2D config) | Easy |
| 4 | State diagram | 2, 9, 10 (privacy) | Medium |
| 5 | Sequence diagram | 4 (cascaded inference) | Medium |
| 6 | Scatter plot | 11 (Pareto frontier) | Easy |

## Recommended tools for drawing

- **draw.io** (free, web-based) — sufficient for FIG 1, 3, 4
- **Inkscape** (free, desktop) — best for FIG 2, 5, 6
- **TikZ** (LaTeX) — best for academic-quality drawings if used for FIG 6 in
  the paper as well

If the user prefers, the patent illustrator typically charges $50-150 USD
per figure to produce SAIP-compliant drawings from these specifications.

## Next step after drawings

Once the six drawings are produced:

1. Combine PATENT.md (the claims and specification) with the six drawings
2. Convert to SAIP's required format (typically PDF)
3. Submit through https://saip.gov.sa or via authorized patent attorney
4. Initial filing fee: ~SAR 1,000 - 2,000 depending on entity type
5. Examination fee: payable separately, ~SAR 1,500 - 3,000
6. Annual maintenance fees apply once granted

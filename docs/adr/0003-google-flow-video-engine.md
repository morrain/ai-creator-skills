# 3. Google AI Flow Video Engine & Per-Unit Self-Contained Contract

Date: 2026-12-01

## Status

Accepted

## Context

The explainer video workflow (`workflow-video`) currently renders each video unit exclusively via local HyperFrames HTML/SVG/GSAP projects ([ADR-0001](0001-per-scene-hyperframes-ffmpeg-pipeline.md), [ADR-0002](0002-multi-aspect-ratio-video-pipeline.md)). While HyperFrames excels at 2D vector diagrams and crisp typography, creators also want to produce AI-generated cinematic/stylized explainer clips using **Google AI Flow** (powered by Veo + Imagen + Scenebuilder / Ingredients to Video).

Key constraints of Google AI Flow compared to HyperFrames:
1. **Web-Only Studio**: Google Flow has no official public CLI; automation requires driving the web UI via the `browser` SubAgent with human takeover support for auth/quota gates.
2. **Discrete Clip Durations**: Veo generates clips in discrete durations (up to 10s per clip), whereas Edge-TTS (`voiceover-generator`) produces continuous spoken durations $A_i$ (e.g. `6.42s`, `8.73s`).
3. **No Native DOM Subtitles**: Unlike HyperFrames (which renders HTML `#subtitles` inside the unit), Flow outputs raw video clips without Edge-TTS audio or Chinese ASS subtitles.
4. **Quota Cost per Aspect Ratio**: Generating a second aspect ratio in Flow consumes a full set of Veo generation credits.

## Decision

We extend `workflow-video` into a **Dual-Engine Architecture** (`--engine hyperframes | flow`) while keeping Step 1 (script), Step 2 (Edge-TTS voiceover), and Step 5 (`render_final_video.py` lossless concat) shared:

1. **New Atomic Skill (`skills/flow-video/`)**:
   - Owns Flow prompt/contract authoring (`FLOW_BRIEF.md`), `browser` SubAgent automation instructions for Google Flow (`Ingredients to Video` + clip download), and a unit-level FFmpeg composer script (`compose_flow_unit.py`).
2. **1-Unit = 1-Clip Duration Cap (`<= 10s`)**:
   - When `engine: flow`, `video-script-writer` constrains each unit's target duration to `<= 10s` so every unit maps 1-to-1 to a single Veo generation without relying on `Extend`.
3. **IP Consistency via Visual Ingredients**:
   - Step 3 generates a fixed character reference sheet (`assets/video/mascot_ref.png`) from `character_ip.md` via `generate_image`, staged for Flow's `Ingredients to Video` upload.
4. **Credit-Safe Two-Stage Gate & Single-Aspect Default**:
   - Step 3 saves `mascot_ref.png` and all `unit_XX/FLOW_BRIEF.md` files and pauses for human confirmation before spending Flow credits.
   - Step 4 generates `unit_01` first for style approval before batching `unit_02..N`.
   - `--engine flow` defaults to a single target aspect ratio (`9:16`, or `--aspect 16:9` if specified) and does not prompt per-unit for secondary aspect renders.
5. **Per-Unit Audio & Subtitle Baking (Zero Changes to `render_final_video.py`)**:
   - After `browser` downloads `unit_XX_raw.mp4`, `compose_flow_unit.py` aligns the raw clip duration to the exact `public/audio.mp3` duration $A_i$ (using `setpts` within ±25%, or trim / `tpad=stop_mode=clone` last-frame hold), replaces the audio with `public/audio.mp3`, normalizes resolution/fps (`30fps`, `yuv420p`), and burns unit-local `subtitles.ass`.
   - The output `unit_XX_<aspect>.mp4` satisfies the exact same self-contained unit contract as HyperFrames, allowing Step 5 (`render_final_video.py`) to remain 100% unchanged as a pure `-c copy` lossless concatenator.

## Consequences

- **Positive**:
  - Zero modifications to `render_final_video.py` and existing HyperFrames skills.
  - Shared Step 1 (4-track script + blind review + `workflow-learn`) and Step 2 (Edge-TTS + `timestamps.json`).
  - Eliminates audio/video desync caused by discrete Veo clip lengths vs. continuous TTS durations.
  - Protects Flow generation credits via pre-generation contract review and single-aspect default.
- **Negative**:
  - Flow unit rendering depends on `browser` SubAgent session availability and Google account login in the Flow web UI.
  - Re-encoding occurs once per unit inside `compose_flow_unit.py` (Step 5 final concat remains lossless `-c copy`).

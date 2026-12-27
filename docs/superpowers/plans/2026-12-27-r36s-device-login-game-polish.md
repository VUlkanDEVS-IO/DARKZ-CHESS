# DARKZ CHESS BUILD003.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a controller-first R36S experience with QR device login and complete local/online chess presentation features.

**Architecture:** Keep the existing Python/SDL2 client, Cloudflare Worker/D1 account contract and authoritative online game room. Add device flow, isolated game-feedback/analyzer modules and lightweight client integration; no online rules or account schema are replaced.

**Tech Stack:** Python 3.7.5, SDL2/SDL2_image/SDL2_ttf/SDL2 audio queue, JavaScript ES modules, Cloudflare Workers + D1, UCI engine, qrcode 7.4.2 (BSD).

**Spec:** `docs/build003/BUILD003.1-HANDHELD-EXPERIENCE-SPEC.md`

## Global Constraints
- Screen: 640×480; hardware: RK3326 / Mali-G31; no dependency on mouse or virtual keyboard.
- Preserve current DARK LOGIN users/passwords/sessions; device authorization expires in 600 seconds and can be claimed once.
- Never put the device secret or a bearer session in the QR; QR opens the public verification page with a short user code.
- Keep online FEN/PGN, legal moves, clocks and rated results server-authoritative.
- Use local UCI analysis only; no PGN/position upload to third-party services.
- Existing Sahne piece set remains MIT-0; board texture remains CC0; each added asset must have a license/credit entry.
- Keep all client runtime code compatible with Python 3.7.5.

## Review Focus
- Concurrent polls for one approved device must issue at most one client session.
- Expired, malformed, replayed, or already-consumed device/user codes must not authorize a session.
- A network timeout during polling must retain the device code and safely retry without resetting the flow.
- Checkmate, stalemate, agreed draw, timeout, resignation, abort and local-bot result must render distinct copy/actions.
- Disabled audio, missing SDL audio device, missing UCI engine and disabled animations must degrade gracefully.

---

### Task 1: Device authorization backend
**Files:**
- Create: `server/migrations/0003_device_authorizations.sql`
- Create: `server/worker/src/device_auth_logic.js`
- Modify: `server/worker/src/worker.js`
- Test: `tests/device_auth_logic.mjs`
- Modify: `package.json`

**Interfaces:**
- `createUserCode(randomBytes: Uint8Array): string` returns 8 unambiguous uppercase characters.
- `normalizeUserCode(value: string): string` removes separators and validates alphabet/length.
- `deviceExpiresAt(nowMs: number): string` returns an ISO deadline 600 seconds later.
- Worker routes: `POST /api/device/start`, `GET /api/device/info?code=`, `POST /api/device/approve`, `POST /api/device/poll`, `GET /device`.

- [ ] Add tests for code alphabet/format, normalization, expiry and poll interval.
- [ ] Run `node tests/device_auth_logic.mjs` and verify expected RED before implementation.
- [ ] Add additive D1 table with code hashes, user-code uniqueness, status, timestamps and user FK.
- [ ] Add start/info/approve/poll routes; use conditional D1 batch to create one session and consume approval atomically.
- [ ] Add responsive HTTPS verification page with sign-in/register and explicit approve/deny.
- [ ] Run `node tests/device_auth_logic.mjs` and Worker build.

### Task 2: R36S QR login and QR rendering
**Files:**
- Create: `client/r36s/darkz_device_auth.py`
- Create: `client/r36s/vendor/qrcode/*` (matrix-only qrcode 7.4.2 subset + license)
- Modify: `client/r36s/darkz_auth.py`
- Modify: `client/r36s/darkz_chess.py`
- Modify: R36S auth tests.

**Interfaces:**
- `start_device_authorization(api_base) -> dict`
- `poll_device_authorization(api_base, device_code) -> dict`
- `build_qr_matrix(verification_uri) -> list[list[bool]]`

- [ ] Add tests for device-start response validation, QR matrix bounds and poll pending/authorized/expired/error states.
- [ ] Remove the handheld virtual keyboard/form stage and render QR, code, URL and poll status.
- [ ] Poll on a worker thread with server-specified interval/slow-down handling.
- [ ] Save the returned session using the existing private account-file routine; restore existing sessions unchanged.
- [ ] Verify Python compile and tests under the project's supported interpreter matrix.

### Task 3: Controller, endgame and board feedback
**Files:**
- Create: `client/r36s/darkz_game_feedback.py`
- Modify: `client/r36s/darkz_chess.py`
- Modify: `client/r36s/chess_settings.py`
- Create: `tests/test_game_feedback.py`
- Modify: `tests/test_navigation.py`

**Interfaces:**
- `MoveAnimation.start(move, piece, captured, now, duration)`
- `MoveAnimation.position(now) -> (x, y, progress, done)`
- `classify_result(result, reason, local=False) -> dict`
- `result_actions(outcome) -> tuple[str, ...]`

- [ ] Add RED tests for animation interpolation, capture/check feedback and result mapping.
- [ ] Implement 180–220 ms eased piece animation with a static fallback when animations are disabled.
- [ ] Keep a visible board cursor and prevent duplicate/held button activations.
- [ ] Add endgame overlay for win/loss/draw/stalemate/checkmate/timeout/resignation/abort with rematch, analyze and menu actions.
- [ ] Add regression navigation tests for modal focus, repeated inputs and return-to-menu.

### Task 4: Sound, open assets and settings
**Files:**
- Create: `client/r36s/darkz_audio.py`
- Create: `client/r36s/assets/sounds/*.wav`
- Create: `client/r36s/assets/analysis/*.svg`
- Create: `tools/generate_sfx.py`
- Modify: `client/r36s/darkz_graphics.py`
- Modify: `client/r36s/chess_settings.py`
- Modify: `client/r36s/assets/ASSET-NOTICES.txt`
- Test: `tests/test_audio_settings.py`

**Interfaces:**
- `AudioFeedback.play(event: str)`
- `AudioFeedback.set_volume(value: int)`
- `AudioFeedback.set_muted(value: bool)`

- [ ] Generate original short PCM WAV SFX using only Python standard library.
- [ ] Use SDL2 queued audio (no SDL_mixer requirement) and graceful mute/no-device fallback.
- [ ] Add persistent sound enable/volume settings and fire move/capture/check/castle/win/loss/menu cues.
- [ ] Add documented evaluation marks; preserve existing real piece PNGs and board textures.

### Task 5: Local analysis and bot personalities
**Files:**
- Create: `client/r36s/darkz_analysis.py`
- Create: `client/r36s/darkz_personalities.py`
- Create: `tests/test_analysis.py`
- Modify: `client/r36s/darkz_chess.py`
- Modify: packaging/runtime asset checks.

**Interfaces:**
- `classify_move(previous_score_cp, current_score_cp, mover, is_capture=False, is_mate=False) -> dict`
- `analyze_pgn(pgn: str, engine_path: str, limit_ms: int) -> dict`
- `BotPersonality.choose_line(event, context) -> str | None`

- [ ] Add deterministic classification tests for brilliant/great/best/good/inaccuracy/mistake/blunder/book and score orientation.
- [ ] Use local UCI engine only, one thread and bounded memory/time; show an explicit unavailable message if engine is missing.
- [ ] Add opponent names, level profiles and rate-limited Portuguese dialogue for start, capture, check, major evaluation swing and result.
- [ ] Keep dialogue optional and avoid fabricated opponent presence or network identities.

### Task 6: Regression, packaging and rollout
**Files:**
- Modify: `.github/workflows/build003-ci.yml`
- Modify: packaging scripts and client self-test.
- Modify: `README.md`, `docs/build003/BUILD003-PROGRESS.md`.

- [ ] Add the feature branch to CI triggers.
- [ ] Run `npm run test:all`, `npm run build:worker`, `python -m compileall -q client tests`, and the R36S self-test.
- [ ] Build and inspect the installable ZIP manifest.
- [ ] Apply migration and deploy Worker only after the feature branch passes.
- [ ] Perform physical R36S QR login, game animation, sound, endgame and analysis smoke tests; record any hardware-only gaps.

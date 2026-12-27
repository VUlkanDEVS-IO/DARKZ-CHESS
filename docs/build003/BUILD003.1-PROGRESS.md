# BUILD003.1 — Progress ledger

## Implemented in `feature/r36s-device-login-game-polish`

- **DARK LOGIN QR:** additive D1 migration 0003, single-use device code, 10-minute expiry, authenticated approve/deny page, polling-to-session exchange, and QR matrix rendering on the R36S. The QR carries only the short verification URL/code; it never contains the device secret, password, or session token.
- **R36S controller UX:** no username/password keyboard on the handheld; D-pad, analog stick, hat and physical buttons are deduplicated; board cursor, legal-destination markers and modal focus are visible.
- **Endgame:** distinct win/loss/draw/stalemate/checkmate/timeout/resignation/abort copy, with rematch, local analysis and menu actions where appropriate.
- **Motion and feedback:** eased 200 ms piece interpolation, last-move highlight, capture flash, check-king highlight and corresponding SFX.
- **Audio:** seven original mono PCM cues (menu, move, capture, check, castle, win, loss), SDL2 queued-audio fallback, persistent mute/volume settings; assets are generated reproducibly by the checked-in synthesis tool for packaging.
- **Open artwork:** Sahne Chess Pieces (MIT-0) plus CC0 board textures with local notices; no proprietary Chess.com assets are bundled.
- **Free analysis:** Stockfish UCI PGN evaluation runs locally, uses one thread and bounded Hash/time/ply settings, and does not upload PGNs or positions. Move badges classify brilliant/great/best/good/inaccuracy/mistake/blunder/book/unrated.
- **Local personalities:** NOVA, BRASA and MESTRE NOX with optional, rate-limited Portuguese dialogue tied to start, move, capture, check and result events.
- **Installable ZIP:** root-level `DARKZ-CHESS.sh` plus the `DARKZ-CHESS/` application folder, with BUILD003.1 install instructions for extraction directly into `/roms/ports/`.

## Production rollout — 2026-12-27

- Confirmed the live Worker `darkz-chess-api` was previously serving version 7 and did not contain the QR routes.
- Confirmed the production D1 binding was the existing `darkz-chess-db` database (UUID `aab58b24-2f47-45ff-a7f0-fdf5a27551de`) and that the live Worker already referenced the existing `GameRoom` and `Matchmaker` Durable Object namespaces.
- Applied migration `0003_device_authorizations.sql` idempotently to that exact D1 database. The table and both indexes already existed with matching definitions, so the statements made no data changes (`changed_db=false`, `rows_written=0`). Existing data remained at 2 users and 1 session; no device authorization rows were left behind.
- Published Worker version **8**, ID `a602cb9a-63d3-4648-8836-7ba1edc319fa`, to 100% traffic. Deployment ID: `258c4f54-a07f-44d3-86bd-69dc61a17c5c`.
- The deployed version retained the exact D1 and Durable Object namespace IDs from the previous production Worker; no Durable Object migration or namespace replacement was performed.
- Read-only production smoke checks passed: `GET /api/health` returned version `0.3.1-device-login` and `database=connected`; `GET /device` returned HTTP 200 with CSP and `Cache-Control: no-store`.
- The authenticated end-to-end POST test (temporary account → approve → poll → session exchange → one-use replay rejection) is **awaiting the user's Run approval** after the desktop security gate blocked the first attempt. Do not mark the live QR transaction as fully smoke-tested until that test is run and its temporary records are cleaned up.

## Validation

- GitHub Actions run **#96** for head `309cd7d45952cd49003a63235497c1ce049503d8` completed successfully. All steps passed: full Node/Python tests, ARM64 Stockfish acquisition and GLIBC 2.30 compatibility check, original SFX generation, Python compilation, client self-test, Worker bundling and R36S ZIP assembly.
- Local validation also passed: `npm run test:all`, 69 Python unit tests, `npm run build:worker`, `python -m compileall -q client tests tools`, and `python client/r36s/darkz_chess.py --self-test`.
- Wrangler 4.177.0 `deploy --dry-run` recognized exactly the expected bindings: `DB`, `MATCHMAKER`, and `GAMES`.
- CI artifact `DARKZ-CHESS-R36S-BUILD003-DEV` from run #96: 2,247,841 bytes, SHA-256 `a4cc728bc0058fec94c254c0661a972d55c85a7ddb32cc178c35295440a826f3`.
- Extracted installable package: `DARKZ-CHESS-R36S-BUILD003.1.zip` (2,257,536 bytes; SHA-256 `55aa9ea595d83bcbb64302d586953d51cd6931b128703633b99b99549c3a6b29`). Verified ZIP integrity, 108 entries, root launcher executable bit, internal launcher, Stockfish ARM64 binary, seven SFX files, and BUILD003.1 install instructions.
- Windows test discovery was fixed by removing POSIX single quotes around unittest patterns in npm scripts; a regression test covers the behavior.
- PR #1 targets `build/build003-release`; `main` remains untouched. BUILD002 release archives remain separate and unchanged.

## Still pending

- Full live QR transaction test, currently waiting for the desktop security-gate approval described above.
- Physical R36S installation and smoke testing for QR scan/login, D-pad/buttons, animation smoothness, sound output, endgame actions and PGN analysis responsiveness. The PC can reach the handheld's SSH port, but passwordless authentication is not configured and the `DARKZ_SSH_PASS` environment variable is unset; no physical test is claimed yet.

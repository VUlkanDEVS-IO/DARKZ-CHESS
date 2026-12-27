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

## Validation

- GitHub Actions run **#79** for head `6469918eeff8c69bae6738abf32a6ef0bfdfd0a2` completed successfully.
- All configured steps passed: full Node/Python test suite, ARM64 Stockfish acquisition and GLIBC 2.30 compatibility check, original SFX generation, Python compilation, client self-test, Worker bundling and R36S ZIP assembly.
- The R36S development ZIP artifact was produced: `DARKZ-CHESS-R36S-BUILD003-DEV` (2,246,720 bytes; SHA-256 `98ec38fe817091632fb6206656c0c59ae3f40d7ff914096763ead43a768dc87c`).
- PR #1 targets `build/build003-release`; `main` remains untouched.

## Explicitly not performed

- No Worker deployment or D1 migration has been applied to production. Apply migration 0003 to the existing `darkz-chess-db` and publish the Worker only after confirming the production D1 binding and reviewing the rollout.
- The complete BUILD003.1 client package still needs physical R36S smoke testing for QR login, animations, sound output, endgame controls and analysis responsiveness. A previous Stockfish bot test is not a substitute for this full regression.

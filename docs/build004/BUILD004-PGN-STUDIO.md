# DARKZ CHESS BUILD004 — PGN Studio

## Goal

Build a fully offline PGN workspace for desktop and R36S. This work is isolated from BUILD003.1 and does not change the production Worker, D1 schema, DARK LOGIN, or multiplayer services.

## Scope

1. Import .pgn files from local storage.
2. Handle multiple games in a single PGN file.
3. Preserve all side variations and comments.
4. Navigate positions forward/backward, jump to start/end, and select alternate branches.
5. Display move tree, current board position, headers, and annotations.
6. Save edited PGN locally; never upload a PGN or board position.
7. Add Stockfish analysis as an optional local action after review navigation is stable.
8. Keep the UI usable at 640x480 and with D-pad/controller input.

## Implemented — Phase 1 (PGN core)

- Added client/r36s/darkz_pgn.py with bounded 2 MiB import and 100-game cap.
- Added multi-game parsing, metadata summaries, full variation-tree traversal, node navigation, PGN export, comment editing, and local save.
- Added malformed/empty input rejection and UTF-8 BOM handling.
- Added six focused regression tests in tests/test_pgn_studio.py.
- Added the module to the client self-test compile/file checks.

## Not yet implemented

- In-app file browser and PGN Studio screen.
- Interactive board and variation-tree controls.
- Game selection UI for multi-game files.
- Stockfish analysis integration from the PGN Studio screen.
- R36S physical validation and final BUILD004 package.

## Release gates

Do not label BUILD004 as a finished release until the UI, automated suites, package contents, and physical R36S smoke tests pass. BUILD003.1 remains the stable fallback.

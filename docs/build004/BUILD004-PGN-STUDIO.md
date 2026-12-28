# DARKZ CHESS BUILD004 — PGN Studio

## Goal

Build a fully offline PGN workspace for desktop and R36S. This work is isolated from BUILD003.1 and does not change the production Worker, D1 schema, DARK LOGIN, or multiplayer services.

## Phase 1 — PGN core

- Added client/r36s/darkz_pgn.py with bounded 2 MiB import and 100-game cap.
- Multi-game parsing, metadata summaries, full variation-tree traversal, node navigation, PGN export, comment editing, and local save.
- Malformed/empty input rejection and UTF-8 BOM handling.
- Six focused regression tests.

## Phase 2 — Interface integration

- Added PGN STUDIO to the main sidebar navigation.
- Added local file browser rooted at the installed app's PGN directory; supports parent folders, subfolders, and .pgn files.
- Added a game picker when a PGN contains multiple games.
- Added review screen with live board rendering from the selected node's FEN, game metadata, and a scrollable move/variation tree.
- Added D-pad and shoulder navigation for move-tree selection, left/right sibling variation selection, B to advance the main line, and A to return to the browser.
- Browser and review remain fully offline; no PGN or position is uploaded.
- Added UI/navigation tests, including file filtering, multi-game selection, variation navigation, and FEN-to-board rendering.

## Controls

- Browser: D-pad up/down selects entries; right or B opens a folder/file; left goes to the parent folder; A returns to the previous app page.
- Multi-game picker: up/down selects a game; B opens it; A returns to files.
- Review: up/down selects moves in the variation tree; left/right switches sibling variations; B advances the main line; A returns to files; L1/R1 step through adjacent tree nodes.
- Physical mapping remains B=confirm and A=back.

## File location

The browser starts in the PGN folder inside the installed DARKZ-CHESS app folder. On R36S this is /roms/ports/DARKZ-CHESS/PGN/. Copy .pgn files there using SFTP/USB or another file manager. The app creates this folder on first opening PGN STUDIO.

## Validation

- Focused PGN core and UI tests pass.
- Full automated suite and client self-test must pass before committing this phase.
- Physical R36S control/render validation remains a release gate.

## Not yet implemented

- In-screen comment editing and Save As controls.
- Launching Stockfish analysis directly from the PGN Studio review screen.
- Physical R36S validation and final BUILD004 installer.

BUILD003.1 remains the stable fallback.


## Review actions (continued)

- X opens the comment editor for the selected move node. It includes an on-screen keyboard navigable with the D-pad/left stick; B inserts the selected key, A deletes one character, and the DONE/CANCEL keys commit or discard. A USB keyboard can also type through SDL text input.
- Y exports the complete tree (including side variations and comments) back to the original local PGN file. L2 opens Save As with the on-screen keyboard and refuses to overwrite an existing destination. The core save method writes directly to the destination; users should keep backups of source PGNs.
- R2 analyzes the selected FEN with the bundled/local Stockfish UCI engine in a worker thread, with one thread, an 8 MB hash, and a short bounded think time. The result displays score/mate and best move; no PGN or FEN is uploaded.
- If Stockfish or python-chess is unavailable, the UI reports local analysis as unavailable rather than falling back to a network service.

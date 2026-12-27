# DARKZ CHESS — BUILD 002 Architecture

## Product

DARKZ CHESS is an independent online chess platform with its own DARK LOGIN account identity and multiplayer infrastructure. The R36S interface keeps the user's DARKZ HRZ STORE BUILD009 SDL2 renderer, login controller, visual assets and hardware-control behavior. It is inspired by familiar chess-service navigation patterns without copying Chess.com source code, branding or proprietary artwork.

## R36S client

- Native fullscreen SDL2 interface at 640×480.
- Python 3 client using SDL2, SDL2_image and SDL2_ttf.
- DARK LOGIN session persists in ~/.config/darkz-chess/account.json; settings in settings.json.
- The active bearer token is written with user-only permissions (0600 where supported).
- websocket-client 1.8.0 is vendored under client/r36s/vendor/websocket; no package installation is needed on the handheld.
- Controller: B confirms/selects/plays; A backs; D-pad and left stick move the cursor; Y opens the in-game menu; START+SELECT exits.

## Online service

- Cloudflare Worker: darkz-chess-api.
- Public endpoint: https://darkz-chess-api.enzolas140.workers.dev
- D1 account database: darkz-chess-db, binding DB.
- Durable Object MATCHMAKER: queue coordinator.
- Durable Object GAMES: per-match GameRoom instances, one room per game.

The D1 account schema and original DARK LOGIN authentication contract from BUILD001 are retained.

## Matchmaking

- POST /api/matchmaking/join authenticates the user and joins the unranked 10+0 queue.
- GET /api/matchmaking/status reports idle, waiting and matched status.
- POST /api/matchmaking/cancel removes a player who is still queued.
- Duplicate join for a currently queued or assigned player reuses the existing assignment.
- The queue coordinator creates one game id and assigns exactly one white and one black player.

## Authoritative game room

- GET /ws/game/{game_id} upgrades to an authenticated WebSocket only for assigned participants.
- GameRoom owns canonical FEN, PGN, side to move, ply count, move history, both remaining clocks, result and result reason.
- Game rules are evaluated server-side with chess.js; clients submit only move coordinates, optional promotion and expected ply.
- The server rejects illegal, stale, out-of-turn and post-finish moves.
- Move state is committed before broadcast to connected peers.
- Commands include legal, move, ping, state, resign, draw_offer, draw_accept and draw_decline.
- Clocks use server timestamps and alarms; final clock values are frozen at game completion.
- Waiting-player rooms expire rather than remaining indefinitely.
- WebSocket attachments restore participant identity after Durable Object hibernation.
- A reconnect receives the current game id and authoritative state; it never resets the board or clock.

## Time control and game rules

- BUILD002 exposes one unranked rapid control: 10 minutes per side, 0 increment.
- Rules include check, checkmate, stalemate, castling, en passant, promotion/underpromotion, repetition and insufficient-material handling.
- Match results include resignation, accepted draw, timeout, checkmate and stalemate.

## Security

- All REST matchmaking operations use the existing DARK LOGIN bearer session.
- WebSocket upgrade validates the bearer session and game assignment before accepting the socket.
- Passwords use per-account random salts and PBKDF2-HMAC-SHA256; session tokens are random opaque values and only their SHA-256 digests are stored in D1.
- Account actions are rate-limited by a hashed IP/action/username key.
- The client never controls canonical FEN, clock values or game result.

## Verification boundary

The deployed Worker has been tested with real temporary QA accounts using Chromium: pairing, legal and illegal turn handling, move synchronization, reconnect and resignation broadcast. The client and game modules pass their local test suites and the exact R36S ZIP was extracted and self-tested on the SnyX-PC.

A physical R36S graphics/controller smoke test remains required. BUILD002 does not include friends, rating, leaderboards, direct challenges, tournaments, chat, puzzles, lessons, Stockfish analysis, email verification or password recovery.

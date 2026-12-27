# DARKZ CHESS BUILD003.1 — Handheld Login & Game Experience

## Intent
Remove all text entry from the R36S authentication flow and make the chess experience readable and responsive at 640×480, with controller-first navigation, animated move feedback, clear results, sound controls, free analysis, and distinct local opponents.

## Architecture decisions
- Reuse the existing `darkz-chess-api` Worker, `darkz-chess-db` D1 database, account table and 30-day session contract.
- Use a device-authorization flow: the R36S owns a high-entropy device secret; a short user code and verification URL are shown on screen; an HTTPS page handles login/registration and explicit approval; the device polls and exchanges approval for its own session.
- Keep all QR encoding on the handheld. The QR contains only the short, single-use approval URL and never a session token or password.
- Keep game rules and online results server-authoritative. Add lightweight client presentation effects without changing the authoritative FEN/PGN contract.
- Use existing licensed Sahne PNG pieces and CC0 board textures. Add small, documented, openly licensed analysis marks and original/synthesized SFX; do not pull non-free Lichess standard sounds.
- Keep analysis and bot computation local using the bundled/available UCI engine; do not upload PGNs or positions to an external analysis provider.

## R36S experience
- Login screen contains one QR, one short code, a readable verification URL and a polling state. No virtual keyboard, username or password fields remain on the handheld.
- D-pad/left stick navigation has one visible focus target at a time; B confirms, A backs out, Y opens contextual menu, L1/R1 switch pages only in valid contexts.
- Board cursor is persistent and highly visible. Moves animate from origin to destination; capture, check and last move receive distinct feedback.
- Completed games show outcome, reason, and controller actions for rematch, local analysis or menu. Stalemate and draw are explicitly distinguished from resignation, timeout and checkmate.
- SFX cover menu movement, move, capture, check, castle, win and loss. Mute and volume persist in settings.
- Analysis labels classify moves (brilliant, great, best, good, inaccuracy, mistake, blunder, book) using local evaluation deltas and a deterministic fallback when no engine is installed.
- Local opponents have names, difficulty profiles and short contextual dialogue. Dialogue is event-based and rate-limited so it cannot spam.

## Security and compatibility
- Device codes expire after 10 minutes, are single-use, high entropy and stored only as SHA-256 hashes.
- Approval requires an authenticated DARK LOGIN account and explicit confirmation; the device code alone cannot authorize a session.
- Device polling returns a session exactly once; pending/slow-down/denied/expired states are explicit.
- Preserve existing users, passwords, sessions and all current D1 records. Add schema only; no table drops/renames.
- Python client remains compatible with Python 3.7.5 and SDL2 at 640×480 on RK3326/Mali-G31; no mandatory browser, keyboard or heavy native dependency on the handheld.

## Out of scope
- Replacing DARK LOGIN account identity or using Chess.com servers.
- Cloud-hosted PGN analysis or transmitting private games to third parties.
- Changing online chess rules, matchmaking policy, rated settlement or existing account credentials.

## Rollout
- Implement behind additive routes and client login stage changes on a feature branch.
- Run Python/Node tests and Worker bundle checks.
- Apply additive D1 migration, deploy Worker only after branch validation, then package R36S client and smoke-test physical hardware.

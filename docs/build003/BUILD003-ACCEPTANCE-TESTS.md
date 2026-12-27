# DARKZ CHESS BUILD003 — ACCEPTANCE & TEST MATRIX

Use this checklist as the release gate. Each test must record environment, build version, account fixture IDs (never passwords/tokens), expected result, actual result and PASS/FAIL.

## A. Elo calculation

- [ ] Equal rating, win: expected winner increase and loser decrease.
- [ ] Equal rating, draw: both changes are zero (subject to exact policy).
- [ ] Higher-rated player wins: smaller gain than lower-rated upset.
- [ ] Lower-rated player wins: larger gain than expected win.
- [ ] Provisional K=40 for each player's first 30 rated games.
- [ ] Established K=20 after 30 rated games.
- [ ] Correct negative rounding and halves-away-from-zero.
- [ ] Ratings never become NaN, infinity or non-integer database values.
- [ ] Client-supplied rating/K/result is ignored.
- [ ] Rating ledger and user summary agree after every fixture.
- [ ] Replaying the same game finalization never applies Elo twice.

## B. Result settlement

- [ ] Ranked checkmate updates both players.
- [ ] Ranked resignation updates both players.
- [ ] Ranked timeout updates both players.
- [ ] Ranked agreed draw records 0.5 score for each.
- [ ] Ranked stalemate/draw-rule result records draw.
- [ ] Aborted room before clock start does not change Elo.
- [ ] Casual queue never changes Elo.
- [ ] Friend challenge never changes Elo.
- [ ] D1 failure leaves settlement pending and retry-safe.
- [ ] Both rating changes and ledger rows commit atomically.
- [ ] Game history stores final PGN/result/rating snapshots.

## C. Ranked matchmaking

- [ ] Two users inside ±150 pair.
- [ ] Closest rating is preferred when multiple candidates wait.
- [ ] Rating window expands by 50 every 10 seconds.
- [ ] Pairing never exceeds ±400.
- [ ] Queue age breaks equal-distance ties.
- [ ] Same user cannot pair with itself or enter duplicate queue rows.
- [ ] User already assigned to another game cannot join.
- [ ] Cancel-vs-match race returns the real authoritative state.
- [ ] At 180 seconds, UI offers continue or switch-to-casual.
- [ ] No silent ranked-to-casual downgrade.
- [ ] Casual queue remains separate and unranked.
- [ ] BUILD002 legacy join defaults to casual/unranked during migration.

## D. Friend lifecycle

- [ ] Search exact username returns only safe public fields.
- [ ] Cannot send a friend request to self.
- [ ] Duplicate pending request is rejected cleanly.
- [ ] Incoming request can be accepted once.
- [ ] Request can be declined/cancelled by the correct party.
- [ ] Friendship appears in both lists.
- [ ] Removing a friend removes both directions.
- [ ] Blocking prevents requests and challenges in both directions.
- [ ] Unblocking restores the ability to send a new request.
- [ ] Friend cap enforced.
- [ ] Rate limit works without locking out normal use.
- [ ] Expired/unauthorized session cannot mutate social state.

## E. Presence

- [ ] Heartbeat marks current session Online.
- [ ] Active match derives In Game.
- [ ] Normal logout marks the session Offline.
- [ ] Process crash becomes Offline after lease expiry.
- [ ] Wi-Fi loss does not leave permanent Online status.
- [ ] A stale session cannot overwrite a newer active session.
- [ ] Friends page refresh is bounded and does not poll aggressively.

## F. Challenges

- [ ] Only accepted friends can challenge.
- [ ] Challenge has correct target, time control and expiry.
- [ ] Only target friend can accept.
- [ ] Expired challenge cannot be accepted.
- [ ] Declined/cancelled challenge cannot be replayed.
- [ ] Double acceptance creates exactly one game.
- [ ] Player already in active game cannot accept a challenge.
- [ ] Both users receive consistent status.
- [ ] Friend challenge is always unranked in BUILD003.
- [ ] Clock starts only after both players connect.

## G. Navigation and controller

- [ ] Home → Play → Ranked → queue → game works.
- [ ] Home → Play → Casual → queue → game works.
- [ ] Home → Friends → search → request → accept works.
- [ ] Friends → Challenge → accept → game works.
- [ ] Profile → rating summary → rating history works.
- [ ] A always backs out or closes the current modal.
- [ ] B confirms the focused action.
- [ ] D-pad and left stick navigate consistently.
- [ ] L1/R1 do not duplicate actions or skip unexpectedly.
- [ ] X/Y mapping is not inverted.
- [ ] START+SELECT safely exits.
- [ ] No primary workflow requires a mouse/keyboard.
- [ ] No stale async response changes the page after logout/navigation.
- [ ] Every dynamic page shows loading/empty/error/offline states.
- [ ] Text and focus are legible at native 640×480.

## H. Regression and release

- [ ] Existing chess engine tests pass, including perft(3)=8902.
- [ ] Existing DARK LOGIN registration/login/logout tests pass.
- [ ] Existing BUILD002 WebSocket reconnect/lifecycle tests pass.
- [ ] Existing GameRoom legal move/clock/result tests pass.
- [ ] D1 migration preserves all existing users and sessions.
- [ ] DO SQLite migration preserves live BUILD002 game objects.
- [ ] Worker version/health endpoint reports intended capabilities.
- [ ] Installer ZIP integrity passes.
- [ ] Source ZIP integrity and explicit file audit pass.
- [ ] No tokens, QA accounts, caches or debug credentials are packaged.
- [ ] Asset provenance audit covers every included asset/font; Chess.com items match the user's reported developer authorization.
- [ ] No Chess.com game server/API is used for authentication, matchmaking or matches.
- [ ] No anonymous developer identity or private DM content leaks into public artifacts.
- [ ] R36S physical device smoke test passes.
- [ ] One ranked R36S game changes both Elo ratings correctly.
- [ ] One real friend request and one friend challenge pass on R36S.
- [ ] Rollback procedure tested or documented with exact artifact/version.

## Release blockers

Any of these blocks BUILD003 release:
- Elo applied twice or computed from client data.
- Casual/friend games mutate Elo.
- Friend requests/challenges bypass block or ownership rules.
- Presence can remain Online indefinitely.
- User can enter multiple conflicting games.
- Core navigation cannot be completed with R36S controls.
- UI clips or becomes unreadable at 640×480.
- BUILD002 login or online play regresses.
- Physical R36S test is missing.

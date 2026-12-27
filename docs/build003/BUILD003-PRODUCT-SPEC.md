# DARKZ CHESS — BUILD003 PRODUCT & TECHNICAL SPECIFICATION

**Release codename:** Rated & Social Update  
**Status:** PLANNING — no source code or BUILD002 release has been modified  
**Target:** R36S / ArkOS / RK3326 / ARM64 / SDL2 / 640×480  
**Backend:** Existing Cloudflare Worker + D1 + Durable Objects  
**Identity:** Existing DARK LOGIN accounts and bearer-session contract

---

## 1. Product goal

Evolve DARKZ CHESS from the BUILD002 online-play foundation into a social and competitive chess client. BUILD003 must add a real rapid Elo rating pool, friend relationships, online presence, direct friend challenges, game history and a clear navigation system.

The result must feel like a complete chess platform rather than a single matchmaking screen. Chess.com may be used as a product-experience reference for information architecture and familiar interaction patterns, but DARKZ CHESS retains its own branding, visual language, layout decisions, code and licensed assets.

## 2. Baseline to preserve

BUILD002 already provides:
- DARK LOGIN registration, sign-in, profile and persistent session.
- Cloudflare Worker `darkz-chess-api`, D1 database `darkz-chess-db`.
- Matchmaker Durable Object and one SQLite-backed GameRoom Durable Object per game.
- Server-authoritative chess.js rules, FEN, PGN, turn, clocks and result.
- Authenticated WebSocket play, reconnect, resignation and draw offer/accept/decline.
- Python + SDL2 client, 640×480, R36S physical controls.
- Installer and source ZIPs separate from BUILD001.

BUILD003 must preserve:
- Existing account IDs, passwords, sessions and tokens.
- Existing production D1 data and API compatibility.
- Existing authoritative GameRoom model and legal move validation.
- BUILD001 and BUILD002 source/release archives unchanged.
- Existing R36S input contract unless a tested improvement is documented.

The BUILD002 workspace and ZIPs are immutable inputs. Create a new sibling workspace or a clean BUILD003 branch before implementation. Do not build BUILD003 by editing the only copy of BUILD002.

## 3. BUILD003 feature scope

### 3.1 Ranked Elo

BUILD003 introduces one rated pool:
- Pool: Rapid.
- Time control: 10 minutes + 0 seconds (10+0).
- Initial rating: 1200.
- Rating floor: 0; ratings never become negative.
- Rating label: DARKZ Rapid Elo / Rated Rapid.
- New players remain marked **Provisional** until completing 30 rated games.
- K-factor: 40 for the player's first 30 rated games; 20 after that. This is a DARKZ online policy inspired by the development coefficients in FIDE regulations, not an official FIDE rating and not an FIDE event.
- Expected score: E = 1 / (1 + 10 ^ ((opponent_rating - player_rating) / 400)).
- Actual score: win = 1.0, draw = 0.5, loss = 0.0.
- Per-player change: round(K × (actual_score - expected_score)) to the nearest integer, with halves rounded away from zero.
- Each player's K is based on that player's own rated-game count. Therefore rating updates need not be strictly zero-sum when one player is provisional and the other is established.
- Rating is recalculated only by the server after a valid rated result. The client never submits its own rating, K-factor, result or opponent snapshot.

Rated result handling:
- Checkmate, resignation, timeout and agreed draw count.
- Stalemate, repetition, insufficient material and other server-recognized drawn results count as draws.
- A room aborted before the game starts, a server integrity failure or an administrative void result does not change Elo.
- Once both players have connected and the game clock has started, disconnect does not automatically void the game. Server clocks continue under existing BUILD002 policy; a valid timeout result counts.
- A result and its rating events are applied once per game ID. Retried finalization must never apply rating twice.

Matchmaking:
- Separate queues: `rapid_ranked_10_0` and `rapid_casual_10_0`.
- Ranked queue reads both ratings from trusted D1 records; client-supplied rating values are ignored.
- Initial acceptable difference: ±150 points.
- Expand by 50 points every 10 seconds, up to ±400.
- Prefer the closest rating difference; use queue age as the tie-breaker.
- Never match an account with itself or an account already assigned to another live game.
- At 180 seconds, show a clear choice to keep waiting or switch manually to Casual. Never silently convert a ranked request into a casual match.
- Casual games and friend challenges do not change Elo or ranked statistics.
- BUILD003 only rates Rapid. Blitz/Bullet pools can be introduced in a later build.

### 3.2 Friends and social relationships

Friend functions:
- Search users by exact username and display a compact public profile before sending a request.
- Send, accept, decline and cancel friend requests.
- List accepted friends with avatar, username and presence.
- Display pending incoming/outgoing requests and request counts.
- Remove a friend.
- Block/unblock a user. A block prevents new requests and challenges in either direction and hides the blocker from the blocked user's friend search results where appropriate.
- Prevent sending a request to oneself, duplicate pending requests, repeated accepted friendships or requests across a block.
- Rate-limit searches, requests and challenge creation.
- Add a configurable server-enforced friend cap. Initial limit: 100 accepted friends per account; return a readable error at the limit.

Friend presence:
- States: Online, In Game, Offline.
- Presence is a temporary lease attached to an authenticated session, not a permanent user property.
- Client heartbeat target: every 45 seconds while the app is open.
- Lease expires after 120 seconds without heartbeat.
- On normal logout/app exit, attempt to mark the session offline immediately; expiry is the fallback for crashes or Wi-Fi loss.
- When an authenticated user is playing, show In Game; do not expose their opponent, game token or private game details.
- Friends list refresh target: 30–45 seconds, with no tight polling loop on the handheld.
- A stale lease must never leave a user permanently Online.

Direct friend challenges:
- Only accepted friends can challenge one another.
- Challenge invitation has an expiry (default 120 seconds), accept/decline/cancel state and selected time control.
- BUILD003 initial challenge mode: Casual Rapid 10+0. It is explicitly unranked.
- Challenge acceptance is atomic: only the invited recipient can accept, only once, and only while the invitation is pending and unexpired.
- If either player is already assigned to another live game, reject with a clear reason.
- Both players must connect to the generated GameRoom before the clock starts, retaining the BUILD002 start policy.
- No fake presence, fake invitations or synthetic matches.

No chat or private messaging is included in BUILD003. This keeps moderation, abuse reporting and message retention outside this release.

### 3.3 Improved navigation and UI

Design target:
- Genuine 640×480 R36S layout first; desktop preview is useful but cannot replace handheld constraints.
- Original DARKZ CHESS identity. Use a Chess.com-like clarity of navigation and task flow, not copied pixels, HTML/CSS, logos, trade dress or proprietary artwork.
- Consistent spacing, typography, icons, active states, focus states and page transitions.
- Large controller focus targets and readable Portuguese text.
- Every page must include loading, empty, error and offline states where applicable.
- No fake counters or buttons that imply unfinished functionality exists.

Primary navigation:
1. Home
2. Play
3. Friends
4. Profile
5. Settings

Play sub-navigation:
- Ranked Rapid
- Casual Rapid
- Challenge a Friend

Home:
- Signed-in user identity/avatar.
- Current Rapid Elo and Provisional indicator.
- Prominent Play Ranked button.
- Secondary Casual Play button.
- Recent game summary and latest rating change.
- Friend activity/presence preview, without exposing private game data.

Play:
- Separate Ranked and Casual cards with clear 10+0 time control and whether Elo changes.
- Queue state: connecting, searching, position/wait duration, cancel, matched, connection error.
- After the 180-second ranked threshold, show Keep Waiting and Switch to Casual as explicit separate actions.
- Friend challenge shortcut links to the Friends page.

Friends:
- Search field, request tabs, accepted friends, online/in-game/offline grouping.
- Actions: accept, decline, cancel request, challenge, remove friend, block.
- Clear empty states: no friends yet, no incoming requests, no search result.
- Confirmation before remove/block where appropriate.

Profile:
- Username and avatar.
- Rapid Elo, provisional/established status and number of rated games.
- Peak rating, wins, draws, losses and win percentage.
- Recent game list and rating movement.
- Public profile must expose only approved public statistics, never session, email, password hash or private account metadata.

Game screen:
- Hide/collapse main navigation to maximize board size.
- Show both players' names/avatars, side/color and readable clocks.
- Show whose turn it is, check indicator, last move and game result.
- Display a scrollable move list/PGN panel where space allows.
- Keep legal destination highlights and authoritative server validation.
- Menu: offer draw, accept/decline draw, resign, return to board.
- Make the difference between ranked and casual unmistakable before the game starts.

Settings:
- Preserve language, board theme, pieces, sound, coordinates and animation preferences.
- Add UI scale/high-contrast options only if they can be implemented and tested on the target display.

Deferred pages:
- Puzzles, Learn and Stockfish Analysis must remain clearly marked as future features or hidden from primary navigation. Do not present non-functional placeholders as working services.

### 3.4 R36S controller and interaction

Preserve the proven mapping:
- B: confirm/select/play.
- A: back/deselect.
- D-pad and left stick: navigate.
- L1/R1: change primary page or sub-tab only when that action is contextually valid.
- Y: open contextual/game menu.
- X: profile shortcut outside a game, unless a redesigned and tested mapping is approved.
- START + SELECT: exit application.

Requirements:
- No duplicate action caused by SDL button/axis event duplication.
- No X/Y inversion.
- Every visible primary action is reachable without a mouse.
- Focus must remain visible after page changes and modal dismissal.
- Queue cancellation, request acceptance, challenge acceptance and game actions must prevent double activation.
- Add automated input mapping tests and an actual R36S smoke-test checklist.

## 4. Backend and data design

Keep the current Worker, D1 database and Durable Object topology.

### 4.1 D1 migration 0002

Create an additive migration. Never drop or rename existing `users` or `sessions` data.

Proposed tables:

`user_ratings`
- user_id (primary key, FK users.id)
- pool (initially rapid)
- rating (default 1200)
- rated_games
- wins, draws, losses
- peak_rating
- updated_at
- unique (user_id, pool)

`rating_events`
- id
- game_id
- player_id
- opponent_id
- pool
- rating_before
- opponent_rating_before
- rating_after
- delta
- k_factor
- score (1.0 / 0.5 / 0.0)
- applied flag
- created_at
- unique (game_id, player_id)

`finished_games`
- game_id (primary key)
- white_id, black_id
- display-name snapshots
- result and result_reason
- mode (ranked/casual/friend_challenge)
- pool and time control
- final PGN and final FEN
- started_at, finished_at
- rated flag
- white/black rating before and after

`friend_requests`
- id
- requester_id, recipient_id
- status (pending/accepted/declined/cancelled)
- created_at, updated_at
- unique/conditional logic preventing duplicate pending pairs
- indexes for incoming and outgoing requests

`friendships`
- user_low_id, user_high_id (canonical sorted pair)
- created_at
- composite primary key
- check preventing a user from befriending themselves

`user_blocks`
- blocker_id, blocked_id
- created_at
- composite primary key
- check preventing self-block

`presence_leases`
- session_id (primary key)
- user_id
- state (online/in_game)
- last_seen_at
- expiry index

Add required foreign keys, indexes, CHECK constraints and bounded string fields. Normalize username lookup using the existing username_norm convention. Run migration against a copy/staging D1 database before production.

### 4.2 Durable Object changes

Matchmaker:
- Extend queue records to include mode, trusted rating snapshot and time-control identity.
- Use rating-aware pairing for ranked queue.
- Keep casual queue independent from ranked queue.
- Preserve duplicate join idempotency and unique user assignment.
- Add a durable challenge-invitation state machine with expiry, acceptance and cancellation.
- Make challenge acceptance and game assignment atomic inside the Matchmaker DO.
- Continue to use one GameRoom per live game.

GameRoom:
- Keep canonical board, FEN, PGN, clock and result ownership.
- Persist rated/casual mode and time-control metadata in room state.
- On finalization, call one idempotent result-settlement path.
- A rating event must be associated with one final game ID and two authenticated participants.
- Never accept client-supplied rating changes or authoritative results.
- Keep reconnect and WebSocket behavior intact.

Schema migration:
- Version Durable Object SQLite schemas explicitly with a migrations table (do not assume PRAGMA user_version support).
- Initialize/migrate in the constructor under blockConcurrencyWhile().
- Test old objects created by BUILD002 and new objects created by BUILD003.

### 4.3 Rating settlement and atomicity

Use D1 as the persistent source of truth for ratings and rating history.

Settlement sequence:
1. GameRoom verifies a terminal result and the game mode.
2. Casual games write history but do not touch Elo.
3. Ranked games read both current Rapid ratings and rated-game counts from D1.
4. Compute both rating changes on the server with the fixed formula.
5. In one D1 batch transaction, insert the result and both rating-event ledger rows, update both player summaries and mark ledger events applied.
6. Unique game/player constraints and an applied flag make retries idempotent.
7. Only after settlement succeeds should the game be reported as fully settled to clients.
8. If D1 settlement fails, retain a pending settlement marker in GameRoom storage and retry safely. Do not tell the player their rating changed until the result is committed.

Cloudflare D1 batch supports ordered multi-statement writes in one SQLite transaction; use it for the result/ledger/profile update boundary. Do not hand-roll BEGIN/COMMIT in the Worker.

### 4.4 API contract

All private endpoints require the existing DARK LOGIN bearer session.

Profile/rating:
- GET /api/me — add own public-facing Rapid rating summary without exposing secrets.
- GET /api/users/:username — limited public profile.
- GET /api/rating/summary — own rating, provisional state and W/D/L summary.
- GET /api/rating/history — paginated rating events.
- GET /api/games/history — paginated recent games.
- GET /api/games/:game_id — authorized game detail/PGN; visibility rules must be explicit.

Friends:
- GET /api/friends
- GET /api/friends/requests
- POST /api/friends/requests
- POST /api/friends/requests/:id/accept
- POST /api/friends/requests/:id/decline
- POST /api/friends/requests/:id/cancel
- DELETE /api/friends/:username
- POST /api/blocks/:username
- DELETE /api/blocks/:username

Presence:
- POST /api/presence/heartbeat
- POST /api/presence/offline

Challenges:
- POST /api/friends/:username/challenges
- GET /api/challenges
- POST /api/challenges/:id/accept
- POST /api/challenges/:id/decline
- POST /api/challenges/:id/cancel

Matchmaking:
- Extend existing join/status/cancel with explicit ranked/casual mode and validated time control.
- Server reads the player's rating; ignore any rating sent by the client.
- Keep old BUILD002 client requests compatible during rollout, defaulting them to the existing unranked behavior until the BUILD003 client sends an explicit mode.

### 4.5 Security, abuse and privacy

- Every social mutation derives the acting user from the bearer token, never from a client user_id field.
- Check blocks in both directions before requests/challenges.
- Validate ownership and state transitions on every accept/decline/cancel action.
- Rate-limit username search, friend requests, challenge creation and presence writes.
- Do not leak emails, session IDs, password hashes, token hashes or internal IDs through public profiles.
- Do not trust client-supplied ratings, match results, timestamps, clocks, PGN or game mode.
- Prevent duplicate settlement, repeated invites and multi-game assignment.
- Keep presence as expiring session leases.
- Log security-relevant events without logging bearer tokens or password material.
- Define account-level reporting/moderation as a later release; BUILD003 still includes block/unblock as the minimum user-safety control.

## 5. Client structure

Keep the existing Python + SDL2 stack. BUILD003 may split modules for maintainability, but avoid rewriting the working online client without a clear reason.

Suggested modules:
- `darkz_ratings.py`: rating/profile summaries and history rendering.
- `darkz_friends.py`: friend list, search, requests, blocks and challenge UI.
- `darkz_navigation.py`: page registry, focus model, back stack and navigation.
- `darkz_online.py`: extend existing REST/WebSocket client, retain generation-token lifecycle safety.
- `darkz_chess.py`: top-level app orchestration and SDL event routing.
- `darkz_auth.py`: preserve existing account/session contract.

Use background worker threads for network calls; SDL rendering and input remain on the main thread. All returned network messages must enter the existing thread-safe message queue. Add request IDs or state generations so stale results cannot replace a newer page/account state.

## 6. Observability and failure handling

Every network-backed page must distinguish:
- Loading.
- Empty but successful.
- Offline/unreachable.
- Unauthorized/expired session.
- Conflict (duplicate request, already in a game, invite expired).
- Rate limited.
- Server failure.

Add structured server logs for request IDs, game IDs, settlement state and friend/challenge transitions. Never log bearer tokens or password data.

Expose a health/version endpoint that identifies BUILD003 capabilities and migration status without exposing infrastructure secrets.

## 7. Explicit non-goals

Not part of BUILD003:
- Chat/private messaging.
- Tournaments.
- Stockfish engine analysis.
- Puzzle catalog and lesson system.
- Blitz/Bullet rating pools.
- FIDE rating submission or official FIDE status.
- Paid subscriptions, ads or external OAuth.
- Fake opponents or synthetic activity.
- Direct friend challenges that change Elo.
- A wholesale rewrite of the chess rules engine.

## 8. Release and backward compatibility

- BUILD001 and BUILD002 ZIPs remain byte-for-byte untouched.
- Create a new BUILD003 release directory and new installer/source archives.
- Keep the same ArkOS Ports installation convention.
- BUILD003 may update the deployed API, but rollout must preserve BUILD002 compatibility or explicitly provide a safe minimum-client version gate.
- Back up D1 and test migrations on staging before production.
- Keep rollback instructions for Worker deployment and additive D1 schema.
- Document whether BUILD002 can continue casual play after the BUILD003 backend deploy.

## 9. Definition of done

BUILD003 is complete only when:
- Ranked 10+0 works between two independent DARK LOGIN accounts.
- Elo changes correctly for wins, losses, draws, resignations and timeouts.
- Casual games and friend challenges never change Elo.
- A result retry never applies Elo twice.
- Rating history and profile statistics match the rating ledger.
- Friend requests, acceptance, decline, removal and block/unblock work.
- Presence expires correctly after app close, crash and network loss.
- Direct challenges are accepted only by the target friend and cannot be double accepted.
- Navigation and all major workflows work using only R36S controls.
- UI states are readable at native 640×480.
- Regression tests for BUILD002 chess rules, matchmaking, reconnect and DARK LOGIN continue to pass.
- Package integrity, installer self-test, source manifest and license audit pass.
- The app passes a real physical R36S test; PC screenshots alone do not satisfy this condition.

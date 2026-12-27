# DARKZ CHESS BUILD003 — IMPLEMENTATION PLAN

**Goal:** deliver the Rated & Social Update described in BUILD003-PRODUCT-SPEC.md.  
**Approach:** incremental work in a separate BUILD003 workspace/branch. BUILD002 remains the known-good baseline and rollback target.

## Phase 0 — Workspace, baseline and safety

- [ ] Create a sibling BUILD003 workspace from a clean, verified BUILD002 source snapshot.
- [ ] Record BUILD002 source commit/hash, installer ZIP hash, source ZIP hash and Worker deployment version.
- [ ] Run the full BUILD002 test suite before changes; save the baseline report.
- [ ] Export/backup production D1 and create a staging D1 database.
- [ ] Create a BUILD003 feature branch; no direct edits to BUILD002 release files.
- [ ] Capture baseline screenshots for all existing pages at 640×480.
- [ ] Record the exact current R36S control behavior and controller IDs.

**Exit gate:** baseline tests pass, backups verified, separate workspace exists.

## Phase 1 — UI navigation and visual system

- [ ] Create a page map and focus-navigation model for Home, Play, Friends, Profile and Settings.
- [ ] Define typography, spacing, color, active/focus/disabled states, button sizes and modal behavior.
- [ ] Inventory the Chess.com assets and fonts covered by the user's reported developer authorization; record filenames, hashes and intended UI usage in the private asset provenance record.
- [ ] Use the authorized Chess.com assets/fonts where appropriate while keeping DARKZ application code and online infrastructure independent.
- [ ] Produce a 640×480 wireframe for Home, Play, Friends, Profile and Game.
- [ ] Redesign the main navigation with a compact rail/header that does not waste handheld screen space.
- [ ] Reorganize Home around Rapid Elo, Play Ranked, Casual Play, recent games and friend activity.
- [ ] Add Play tabs/cards for Ranked Rapid, Casual Rapid and Friend Challenge.
- [ ] Define loading, empty, offline, error and conflict states for every dynamic page.
- [ ] Keep Puzzles/Learn/Analysis hidden or explicitly marked as future functionality.
- [ ] Add controller focus indicators and confirm every core action is reachable without a mouse.
- [ ] Verify no duplicate SDL action, X/Y inversion or lost focus after modal/page transitions.
- [ ] Capture and review screenshots at the actual 640×480 output size.

**Exit gate:** navigable visual prototype with no backend dependency; core flows make sense with a controller.

## Phase 2 — Database migration and rating core

- [ ] Write additive D1 migration 0002 for user_ratings, rating_events and finished_games.
- [ ] Add constraints, unique keys, foreign keys and indexes.
- [ ] Add pure Elo helpers with input validation and deterministic rounding.
- [ ] Add tests for equal ratings, large rating gaps, win/loss/draw, provisional K, established K and negative deltas.
- [ ] Add server-side rated-game settlement with no client-provided rating inputs.
- [ ] Add unique game/player ledger keys and idempotent applied-state handling.
- [ ] Write result, rating events, both user summaries and game history in one D1 batch transaction.
- [ ] Ensure casual/friend challenge modes write history but never alter ratings.
- [ ] Add a pending-settlement retry path for D1 transient failure.
- [ ] Verify rating totals and profile stats by replaying deterministic result fixtures.
- [ ] Test migration on a production-data copy and verify existing users/sessions remain unchanged.

**Exit gate:** rating helper and settlement tests pass; duplicate finalization cannot double-award Elo.

## Phase 3 — Ranked matchmaking

- [ ] Extend queue schema with mode, time-control key and trusted rating.
- [ ] Obtain rating from authenticated D1 user record on the server.
- [ ] Implement independent ranked and casual queues.
- [ ] Implement rating window ±150, expansion +50 every 10 seconds up to ±400.
- [ ] Pair closest rating first and queue age second.
- [ ] Preserve duplicate joins, one active assignment per account and atomic two-player pairing.
- [ ] Add explicit 180-second continue/switch-to-casual UI; never auto-switch.
- [ ] Persist ranked/casual mode in GameRoom and finished game record.
- [ ] Verify existing BUILD002 matchmaking request defaults to casual/unranked during transition.
- [ ] Run race tests for simultaneous joins, duplicate join and cancel-vs-match.

**Exit gate:** two ranked users with known ratings are paired by the expected range; casual pairing remains independent.

## Phase 4 — Friends, requests and blocks

- [ ] Write D1 migration tables for friend_requests, friendships and user_blocks.
- [ ] Implement normalized username search with bounded results and rate limits.
- [ ] Implement send request, duplicate prevention, accept, decline and cancel.
- [ ] Store friendships as canonical ordered user pairs.
- [ ] Implement list friends and incoming/outgoing request tabs.
- [ ] Implement remove friend and block/unblock.
- [ ] Enforce blocks in both directions for requests and challenges.
- [ ] Enforce friend cap of 100.
- [ ] Add public profile endpoint with strict field allowlist.
- [ ] Test self-request, duplicate request, race-to-accept, removed friend, blocked user and account deletion behavior.

**Exit gate:** friend lifecycle works end-to-end across two independent accounts with all invalid transitions rejected.

## Phase 5 — Presence and friend challenges

- [ ] Add presence_leases keyed by authenticated session.
- [ ] Implement 45-second client heartbeat and 120-second lease expiry.
- [ ] Mark offline on normal logout/exit; test expiry fallback after crash and network loss.
- [ ] Derive In Game from active server assignment; do not trust a client-provided status.
- [ ] Implement friend challenge creation and listing in Matchmaker DO.
- [ ] Implement 120-second expiry, target-only acceptance, decline and cancel.
- [ ] Ensure challenge is available only between accepted friends and never across blocks.
- [ ] Make challenge acceptance atomic and prevent double acceptance.
- [ ] Create casual 10+0 GameRoom and preserve clock-start-after-both-connect behavior.
- [ ] Add challenge notifications/counts to the Friends UI using bounded polling.
- [ ] Test simultaneous accept/decline/cancel and either player already in another match.

**Exit gate:** presence recovers from stale leases and direct challenges cannot be forged, replayed or double accepted.

## Phase 6 — Client integration

- [ ] Integrate Rapid Elo on Home and Profile.
- [ ] Add rating status, Provisional label, peak and W/D/L.
- [ ] Add rating history and recent finished games.
- [ ] Integrate friend search, requests, accepted friends, presence and block controls.
- [ ] Integrate challenge create/accept/decline/cancel states.
- [ ] Integrate ranked/casual queue mode and ranked wait expansion.
- [ ] Replace temporary UI navigation with the new page/focus model.
- [ ] Keep all network I/O off the SDL render/input thread.
- [ ] Use message IDs/generations to ignore stale asynchronous responses after page/account changes.
- [ ] Verify expired login returns safely to DARK LOGIN and does not leak session data.
- [ ] Verify all pages and modals with only D-pad, left stick, B, A, X, Y, L1/R1 and START+SELECT.

**Exit gate:** all planned product flows usable from the client; no fake or inert primary action.

## Phase 7 — Security, regression and live integration

- [ ] Run existing BUILD002 tests: chess rules, perft(3)=8902, matchmaking, Python client, auth and WebSocket lifecycle.
- [ ] Run new Elo deterministic tests and rating settlement integration tests.
- [ ] Run two-account rated win, loss, draw, resignation and timeout scenarios.
- [ ] Verify casual games and direct friend challenges leave ratings unchanged.
- [ ] Replay settlement for the same game ID and verify no second rating mutation.
- [ ] Run a third account through queue and friend-request scenarios.
- [ ] Test request rate limits, block enforcement, expired sessions and unauthorized endpoints.
- [ ] Test stale presence after forced process termination and Wi-Fi interruption.
- [ ] Test all challenge race conditions and queue assignment conflicts.
- [ ] Test Worker/DO migration from real BUILD002-shaped stored data.
- [ ] Run live production-like tests against staging first; never use normal player accounts as fixtures.

**Exit gate:** no open critical/high severity issue; existing BUILD002 flows still pass.

## Phase 8 — R36S hardware validation and packaging

- [ ] Build native 640×480 release package under a separate BUILD003 release folder.
- [ ] Verify launcher, Python dependencies, vendor modules and the authorized Chess.com asset/font inventory.
- [ ] Confirm no Chess.com server/API endpoint is used for matchmaking or game sessions.
- [ ] Keep the private permission/provenance note out of public artifacts unless the user explicitly approves disclosure.
- [ ] Run source compilation and packaged self-test.
- [ ] Verify ZIP integrity and explicit file manifest.
- [ ] Inspect screenshots of Login, Home, Play, Friends, Profile and Game at 640×480.
- [ ] Install on physical R36S through the established ArkOS Ports workflow.
- [ ] Verify first launch, login, Wi-Fi, navigation, analog direction, every face button and safe exit.
- [ ] Complete one ranked online match on actual R36S and confirm Elo changes on both accounts.
- [ ] Complete one friend request and one unranked direct challenge on actual R36S.
- [ ] Test disconnect/reconnect and ensure clock/rating remains server-authoritative.
- [ ] Verify BUILD002 rollback path and client/server compatibility notes.

**Exit gate:** physical device checklist passes; installer and source ZIP are verified; release notes and rollback steps are complete.

## Phase 9 — Release

- [ ] Deploy additive D1 migration to production only after staging verification.
- [ ] Deploy Worker with BUILD002 compatibility preserved or a clear minimum version guard.
- [ ] Verify health endpoint and capability/version fields.
- [ ] Run post-deploy smoke tests using temporary accounts.
- [ ] Remove all QA fixtures and temporary sessions.
- [ ] Build and publish BUILD003 R36S installer and source ZIP.
- [ ] Publish screenshot gallery showing real BUILD003 client captures, clearly labeled PC vs physical R36S.
- [ ] Publish changelog, known limitations, install instructions and rollback notes.

**Definition:** BUILD003 is not complete merely because it compiles or looks good on PC. Ranked settlement, friends, challenges, controller navigation and a physical R36S smoke test must all pass.

---

## Implementation order rule

Do not build friends, Elo and UI as one unreviewable patch. Use this order:
1. Lock the UI/navigation contract.
2. Add and test persistent rating ledger.
3. Make ranked matching consume trusted ratings.
4. Add friend relationships and safety controls.
5. Add presence and direct challenges.
6. Integrate and test the handheld UI.
7. Run staging, hardware validation and release.

This order reduces the risk of shipping a polished screen with an unreliable rating system or a reliable backend that cannot be operated on the R36S.

# DARKZ CHESS — BUILD003

**Version:** 0.3.0-dev  
**Target:** R36S / ArkOS / RK3326 / ARM64 / SDL2 / 640×480

BUILD003 is developed on an isolated branch and is not yet an installable release.

## Current implementation

- Preserves the BUILD002 DARK LOGIN and casual online 10+0 compatibility path.
- Reworks primary navigation to Home, Play, Friends, Profile and Settings.
- Adds the BUILD003 Home dashboard and page layouts at native 640×480.
- Implements the Rapid Elo calculation core (initial rating 1200; provisional K=40, established K=20).
- Adds the additive D1 schema for ratings and social foundations.
- Connects server-side rated-result settlement with idempotency protections.
- Adds rating-aware ranked matchmaking with an expanding search window.
- Keeps casual and friend-challenge modes outside Elo settlement.

## Validation

The development workspace passed its local automated suites, including the rating, settlement, ranked matchmaking, migration, navigation and online-client tests. GitHub Actions now repeats the test suite on every push to this branch, compiles the Python client, runs its self-test and bundles the Worker.

The CI workflow does **not** deploy the Cloudflare Worker or apply any D1 migration.

## Still required before BUILD003 release

- Real two-account online E2E verification against an isolated staging Worker and D1 database.
- Friend request, block, presence and direct-challenge backend implementation.
- Complete profile/history integration and final UI review.
- Final R36S-specific package, installer checks and dependency audit.
- Physical R36S controller, performance and network testing.

A passing CI run is not proof of real online operation or physical R36S compatibility. BUILD001 and BUILD002 release archives remain separate and unchanged.

## BUILD003.1 — R36S handheld experience

The active development branch adds QR-based DARK LOGIN device authorization, controller-first board navigation, eased piece movement, endgame result actions, original SFX, local Stockfish PGN analysis and three offline bot personalities. See [BUILD003.1 progress](docs/build003/BUILD003.1-PROGRESS.md) and [PR #1](https://github.com/VUlkanDEVS-IO/DARKZ-CHESS/pull/1). Worker/D1 production rollout and full BUILD003.1 hardware smoke testing remain separate release gates.

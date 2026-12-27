# SDD ledger — plan: docs/superpowers/plans/2026-12-27-r36s-device-login-game-polish.md

Pre-flight: Task 1 produces Worker device-auth routes and Task 2 consumes the exact JSON contracts; Task 1 will return `device_code`, `user_code`, `verification_uri`, `interval`, `expires_in` from start and `status` values `authorization_pending`, `slow_down`, `authorized`, `expired`, `denied` from poll.
Ruling: Use the existing Worker/D1 and user account system — avoids a second account store and preserves existing sessions.
Ruling: Generate QR on R36S from verification URL containing only the short user code — never expose a device secret or bearer token in a QR.
Ruling: Keep analysis fully local — user games/PGNs never leave R36S for evaluation.

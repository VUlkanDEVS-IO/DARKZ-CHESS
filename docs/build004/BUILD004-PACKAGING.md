# BUILD004 R36S packaging

The BUILD004 package is built independently from the BUILD003.1 release builder.
Do not overwrite the BUILD003.1 archive or its staging directory.

## Build

From the repository root on Windows or Linux:

```sh
python packaging/r36s/build004/make_zip.py client/r36s release-build004/DARKZ-CHESS-R36S-BUILD004.zip
```

The builder:
- packages the complete `client/r36s` application under `DARKZ-CHESS/`;
- adds the EmulationStation launcher at the ZIP root and an in-folder launcher;
- excludes Python bytecode and cache directories;
- requires Stockfish to be a little-endian ELF64 AArch64 executable;
- verifies the PGN Studio modules, engine, launchers, archive integrity and executable mode;
- prints the archive SHA-256 digest.

## Automated checks

```sh
python -m unittest tests.test_build004_package -v
python -m compileall -q client tests tools
python client/r36s/darkz_chess.py --self-test
npm run test:all
```

## Physical validation — intentionally deferred

Do not consider the package hardware-validated until the R36S is charged and tested.
The final device pass must verify:
- launcher and ArkOS SDL2 startup at 640x480;
- D-pad, B confirm, A back, L1/R1 and L2/R2 behavior;
- PGN browser, multi-game selection, variations and board orientation;
- comment editing, Y save and L2 Save As persistence;
- Stockfish ARM64 startup, analysis response and bounded memory/CPU use;
- audio, exit behavior and EmulationStation return.

The PC package checks do not claim that the R36S has run the binary.

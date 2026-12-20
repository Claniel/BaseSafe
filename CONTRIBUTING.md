# Contributing

Thanks for helping! A few notes:

- The packs are generated. Please change `basesafe/build.py`, not files inside a zip.
- Run the unit tests with `python -m pytest`. They need no network.
- `python -m basesafe.build` downloads the official client of every release (about 1.5 GB the first time) and keeps only small extracted JSON in `.cache/versions`.
- The in-game tests live in `gametest/` and need Java 25: `cd gametest && ./gradlew -p mc-26.4.1 runClientGameTest` with `BASESAFE_PACK` set to the zip you want to test. On Linux without a screen, wrap it in `xvfb-run -a`.
- Found a block that still rotates, or a version where the pack does not load? Open an issue with the version and a screenshot.

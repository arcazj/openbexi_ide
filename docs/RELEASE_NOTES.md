# OpenBEXI IDE v1.2.2-rc.2

**Prerelease for local evaluation** · [Paired OpenBEXI SPELL v0.8.0-rc.3](https://github.com/arcazj/openbexi_spell_plugin/releases/tag/v0.8.0-rc.3) · [Live demo](https://arcazj.github.io/openbexi_ide/)

The IDE release includes the Python 3.13 desktop and the browser interface for the SPELL simulator. Start with the desktop ZIP for your operating system or open the browser demo as Flight-01.

## Download and install

- [Installation, configuration and rollback](https://github.com/arcazj/openbexi_ide/blob/v1.2.2-rc.2/docs/INSTALL.md) · [Checksums](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/SHA256SUMS.txt) · [Test and qualification reports](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-validation.zip)
- Desktop offline installers with all six Python wheels and dependencies for [Windows x64](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-IDE-1.2.2-rc.2-windows-x64.zip) and [Linux x86-64](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-IDE-1.2.2-rc.2-linux-x86_64.zip). Bring standard CPython 3.13 and the required OS libraries. The desktop runs natively on Windows. Run the server in Linux containers.
- [Portal with generated Compose configuration](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Portal-0.8.0-rc.3.zip) and [Docker archive with both pinned Linux/amd64 images](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Docker-0.8.0-rc.3-linux-amd64.tar.gz). These existing runtime images load the paired application code and driver from read-only mounts at startup.
- [JetBrains 261–262 client](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/openbexi-spell-0.8.0.zip) · [Standalone portal](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Standalone-0.8.0-rc.3.zip) · [Offline controller demo](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-SPELL-demo.zip)
- GitHub provides source archives for this tag. The individual Python wheels use the internal versions 1.2.2 for IDE, 0.8.0 for server and plugins, and 0.1.0 for the separate simulator SDK. Use clean environments and verify the file hashes before upgrading.

## Changes and operator workflow

- The public and offline demos open as Flight-01 with shared playback across tabs. Follow a session, pin telemetry, respond to a prompt, acknowledge a fault or reset the demonstration.
- The timeline brings booking, live execution, monitoring and ASRUN history together. Procedure previews, inline corrections, resizable panels and per-user settings support development and scheduling.
- The offline catalog includes all 51 examples. The local portal still authenticates operators and runs native procedures through the companion server.

## Validation and limitations

Clean Windows and Linux desktop installs opened a project. Chrome and Edge passed the eight-route portal smoke test and the native wait-control workflow. The attached report separates package smoke tests from earlier qualification evidence. The [integrated language run](https://github.com/arcazj/openbexi_ide/tree/v1.2.2-rc.2/docs/evidence/spell-portal-coverage-20261213) exercised 763 of 763 SPELL 2.4.4 requirements through 141 procedures. The reference checker accepted [47 renewed reports](https://github.com/arcazj/openbexi_spell_plugin/blob/v0.8.0-rc.3/conformance/evidence/v08-d031c3054a3ca961/renewal.json). Four delivered-worker checks remain open for named limits, ranging, memory images and scheduled commands.

**Production qualification remains on hold.** The [release preflight](https://github.com/arcazj/openbexi_ide/tree/v1.2.2-rc.2/docs/evidence/spell-compliance-20261213) accepted 0 of 11 groups. Local runs passed 37 of 40 deep scenarios. The recorded full Linux run passed 1,853 tests in 888.54 seconds against a 600-second limit. Deployment architecture, independent recovery and approval remain open. JetBrains host acceptance and real GCS adapters require separate validation. Keep this version on an isolated simulator.

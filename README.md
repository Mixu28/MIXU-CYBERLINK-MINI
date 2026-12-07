# MIXU CYBERLINK MINI V1.0.2 PROFESSIONAL

Linux desktop hardware monitoring for the **LILYGO T-Dongle-S3**. The first public release pairs a local desktop app with the dongle's telemetry display and a local WebUI.

## Features

- Six live monitoring modules.
- Telemetry display on the LILYGO T-Dongle-S3.
- Integrated local WebUI with the same connection and approval status as the desktop app.
- Universal USB candidate discovery with explicit local device selection and approval before telemetry is sent.
- German, English and Polish interface support.
- Animated KDE Plasma widget.
- Per-user installer and uninstaller.
- Professional user manuals in German, English and Polish.

## Supported hardware

The tested firmware and physical acceptance apply to **LILYGO T-Dongle-S3, ESP32-S3 QFN56 v0.2, 16 MiB Quad-SPI flash**. Other boards, revisions and flash sizes have not been confirmed. Do not use the firmware on an unlisted model.

## Install

1. Download the Linux host archive and its `.sha256` file from the [v1.0.2 release](https://github.com/Mixu28/MIXU-CYBERLINK-MINI/releases/tag/v1.0.2).
2. Verify it with `sha256sum -c mixu-cyberlink-mini-1.0.2-linux.tar.gz.sha256`.
3. Extract the archive and read [`docs/mini06/INSTALL.en.md`](docs/mini06/INSTALL.en.md).
4. For a new or unconfigured dongle, read [`docs/first-flash/MIXU-CYBERLINK-MINI-V1.0.2-First-Installation-EN.md`](docs/first-flash/MIXU-CYBERLINK-MINI-V1.0.2-First-Installation-EN.md). Check the model and verify all firmware hashes before flashing. Back up existing firmware privately; never use `erase-flash` as a shortcut.
5. Start the desktop app, click **Select MINI device**, choose the matching dongle and click **Confirm device**. Start telemetry with **START HOST**. The local dashboard opens with **WEB UI**.

The host release expects Python, PyQt6, Qt, Pillow and pyserial to be provided by the Linux system; these dependencies are not bundled in the host archive. Online updates are not configured.

## Documentation

- First firmware installation: [English](docs/first-flash/MIXU-CYBERLINK-MINI-V1.0.2-First-Installation-EN.md), [Deutsch](docs/first-flash/MIXU-CYBERLINK-MINI-V1.0.2-Erstinstallation-DE.md), [Polski](docs/first-flash/MIXU-CYBERLINK-MINI-V1.0.2-Pierwsza-Instalacja-PL.md).
- Host install/uninstall: [English](docs/mini06/INSTALL.en.md), [Deutsch](docs/mini06/INSTALL.de.md), [Polski](docs/mini06/INSTALL.pl.md).
- Downloadable PDF manuals in all three languages are attached to the release.

## Known limitations

- Physical hardware acceptance used one T-Dongle-S3; another dongle and other hardware models have not been tested.
- Automatic start at login was not practically tested.
- Online update is disabled; no public update source is configured.
- The cause of an earlier USB instability was not established. A changed USB port arrangement was stable during the recorded 15-minute test.
- A `page_pool_release_retry` kernel warning was recorded.
- SDR stream, RX and TX activity remain UNKNOWN without activity evidence; stream status at the physical dongle was not separately confirmed.
- Screenshots in translated manuals may show German interface labels.

## License

MIXU CYBERLINK MINI original software and firmware source are licensed under **GPL-3.0-only**, Copyright 2026 MIXU / Mixu28. See [`LICENSE`](LICENSE) and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). Third-party software, graphics, fonts and libraries retain their own licenses. The MINI02 firmware binary and its corresponding LGPL source package are attached together to the release and must remain available together.

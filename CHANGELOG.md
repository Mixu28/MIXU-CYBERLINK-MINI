# MIXU CYBERLINK MINI

## 1.0.2

- Require explicit desktop confirmation of a USB candidate before transmitting. Confirm again after a device is disconnected, replaced or the host is stopped.
- Show the shared USB and approval status in the desktop app and local Web UI.
- Remove the device-specific USB serial from the application and public test fixtures. USB candidate discovery only reads system metadata.

## 1.0.1

- Read the mode of disconnected Wi-Fi adapters from iw without requiring an active profile.
- Isolate USB inventory, reuse cached metadata and keep telemetry available when the inventory fails.
- Keep SDR presence and connection distinct from UNKNOWN stream, RX and TX states.

## 1.0.0

- MINI03 host telemetry, MINI04 desktop application and MINI05 local WebUI.
- German, English and Polish controls and live status.
- MINI06 per-user installation, optional Plasma 6 launcher and optional login launcher.
- Local Ed25519 update verification, transactional activation and rollback.

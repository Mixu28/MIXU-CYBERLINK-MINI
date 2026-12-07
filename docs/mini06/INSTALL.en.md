# Install and uninstall

On Parrot, work as a regular user. Runtime dependencies are Python 3.13, PyQt6, Pillow and pyserial 3.5. The optional widget requires Plasma 6. Local updates need OpenSSL with Ed25519.

1. Put the release archive and its SHA-256 file in the same folder and confirm the digest through a trusted channel. Run `sha256sum -c mixu-cyberlink-mini-1.0.2-linux.tar.gz.sha256`.
2. Extract into an empty directory and run `./install.sh --check --lang en`.
3. Run `./install.sh --install --lang en` and enter **YES** at the prompt.
4. Open **MIXU CYBERLINK MINI V1.0 PROFESSIONAL** from KDE. Open **Select MINI device**, select the dongle running MINI firmware and choose **Confirm device**. **START HOST** then starts USB telemetry. Confirm the device again in the desktop app after unplugging it, changing devices or using **STOP HOST**. Without approval the host collects laptop readings only. **WEB UI** opens the local dashboard with the shared approval status.

Use `--desktop` for a desktop shortcut, `--widget` to register the launcher for manual placement in Plasma, or `--autostart` to open the GUI at the next login. Disable it with `./install.sh --install --autostart-off --lang en`. Autostart is off by default.

Exit MINI before uninstalling. Run `./uninstall.sh --check --lang en` and then `./uninstall.sh --uninstall --lang en`. Enter **YES**. Settings, data and logs are retained. For their removal specify `--purge-data` and separately enter **DATA**. Both scripts are also available under `~/.local/share/mixu-cyberlink-mini/control/`.

An approved local update source can later provide an archive, its signed JSON manifest and the 64-byte signature. Place its separately approved MINI public key at `$XDG_CONFIG_HOME/mixu-cyberlink-mini/update-ed25519.pem` (default `~/.config`). Verify with `./install.sh --update-check --archive FILE --manifest JSON --signature SIG`. Use `--update` to activate with confirmation, `--rollback` for the previous confirmed release or `--recover` after an interrupted transaction. No online source is configured.

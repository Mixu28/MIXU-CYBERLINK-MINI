# Installieren und deinstallieren

Auf Parrot als normaler Benutzer arbeiten. Die Laufzeit braucht Python 3.13, PyQt6, Pillow und pyserial 3.5. Das optionale Widget ist für Plasma 6. OpenSSL mit Ed25519 wird für lokale Updates benötigt.

1. Das bereitgestellte Archiv und seine SHA-256-Datei in denselben Ordner kopieren. Die Prüfsumme über einen vertrauenswürdigen Bezugspunkt bestätigen. `sha256sum -c mixu-cyberlink-mini-1.0.2-linux.tar.gz.sha256` ausführen.
2. In einem leeren Ordner entpacken und `./install.sh --check --lang de` ausführen.
3. Mit `./install.sh --install --lang de` installieren und bei der Rückfrage **JA** eingeben.
4. Im KDE-Menü **MIXU CYBERLINK MINI V1.0 PROFESSIONAL** starten. **MINI-Gerät wählen** öffnen, den Dongle mit der MINI-Firmware auswählen und mit **Gerät bestätigen** freigeben. **START HOST** startet danach die USB-Telemetrie. Nach Abziehen, einem Gerätewechsel oder **STOP HOST** erneut im Desktop bestätigen. Ohne Freigabe erfasst der Host nur Laptopwerte. **WEB UI** öffnet die lokale Oberfläche mit gemeinsamem Freigabestatus.

`--desktop` installiert zusätzlich ein Desktop-Symbol, `--widget` registriert den MINI-Starter zur manuellen Platzierung in Plasma, `--autostart` startet die Oberfläche bei der nächsten Anmeldung. Mit `./install.sh --install --autostart-off --lang de` wird Autostart wieder entfernt. Standardmäßig bleibt Autostart aus.

Vor der Deinstallation MINI über **BEENDEN** schließen. `./uninstall.sh --check --lang de` prüft die registrierte Installation. `./uninstall.sh --uninstall --lang de` fragt **JA** ab. Konfiguration, Daten und Logs bleiben erhalten. Nur mit `--purge-data` und der zusätzlichen Eingabe **DATEN** werden sie mit entfernt. Die Befehle stehen auch im Verzeichnis `~/.local/share/mixu-cyberlink-mini/control/` zur Verfügung.

Eine separat freigegebene lokale Updatequelle kann später ein Archiv, sein signiertes JSON-Manifest und eine 64-Byte-Signatur liefern. Der zugehörige öffentliche MINI-Schlüssel liegt dann in `$XDG_CONFIG_HOME/mixu-cyberlink-mini/update-ed25519.pem` (Standard `~/.config`). `./install.sh --update-check --archive ARCHIV --manifest JSON --signature SIG` prüft ohne Änderung. `--update` aktiviert nach Bestätigung. `--rollback` aktiviert die letzte bestätigte Installation, `--recover` stellt eine unterbrochene Transaktion wieder her. Eine Online-Quelle ist nicht konfiguriert.

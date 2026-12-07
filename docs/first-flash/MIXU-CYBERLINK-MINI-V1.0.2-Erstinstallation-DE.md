# MINI02 GOLD-Firmware und Erstinstallation – Deutsch

**Firmware:** MINI02 GOLD Normal-Build, Anzeigeversion „V1.0 PROFESSIONAL“, Telemetrie v1. **Host:** MIXU CYBERLINK MINI V1.0.2. **Getestetes Ziel:** LILYGO T-Dongle-S3, ESP32-S3 QFN56 v0.2, 16 MiB Quad-SPI. Andere Modelle/Flashgrößen sind nicht bestätigt.

## Geprüfte Firmwaredateien

H01 schrieb genau diese vier Dateien, prüfte jeden Hash beim Schreiben und verglich die Bereiche danach bytegenau per Readback. Kein vollständiges Erase: NVS `0x009000–0x00DFFF` blieb unangetastet.

| Adresse | Datei | Byte | SHA-256 |
|---|---|---:|---|
| `0x000000` | `normal/bootloader.bin` | 19968 | `31b3c1be45dc5a76aa85c82540d6787b675e711eaf11021a5eea7e36f469c6de` |
| `0x008000` | `normal/partitions.bin` | 3072 | `c0f18b9985732d349ade1b3671301ad33f13c910f5ad7d1defd969fa820e2da4` |
| `0x00E000` | `normal/boot_app0.bin` | 8192 | `f94c5d786a7a8fab06ac5d10e33bf37711a6697636dc037559ea19cc410a17f0` |
| `0x010000` | `normal/firmware.bin` | 319232 | `7968d79ec14a7c065d1a88a8aef4811ef8e8193ba06ae8a95e62fdee9e33f703` |

Geprüfte Parameter: `DIO`, `80 MHz`, `16 MB`, `921600 Baud`, esptool 5.7.0. Nicht für andere Boards verwenden.

## Vorbereitung

Benötigt: genau das oben beschriebene T-Dongle-S3, Parrot/Linux mit USB-A, Firmware-ZIP samt Prüfsumme, Host-Archiv V1.0.2 samt Prüfsumme, Python 3 und esptool 5.7.0. Als normaler Benutzer arbeiten. Niemals `erase-flash` aufrufen. Eine vorhandene Firmware zuerst privat sichern; ein vollständiges Backup kann gerätespezifische Daten enthalten und darf nicht weitergegeben werden.

## Schritt 1 – Paket prüfen

**Gerät:** Parrot/Linux-PC. **Programm:** Terminal. Lege ZIP und Prüfsummendatei zusammen, prüfe `sha256sum -c MIXU-CYBERLINK-MINI-FIRMWARE-GOLD.zip.sha256`, entpacke in einen neuen Ordner und führe darin `sha256sum -c SHA256SUMS.txt` aus.

**Soll:** Alle Dateien melden `OK`. Wenn ein Hash fehlschlägt: nicht flashen; Paket erneut aus einer vertrauenswürdigen Quelle beziehen.

## Schritt 2 – esptool installieren

Im Terminal:

```bash
python3 -m venv "$HOME/mini-flash-venv"
source "$HOME/mini-flash-venv/bin/activate"
python -m pip install esptool==5.7.0
python -m esptool version
```

**Soll:** `esptool v5.7.0`. Bei anderer Version nicht fortfahren.

## Schritt 3 – ROM-Download-Modus am Gerät einschalten

**Gerät:** physischer T-Dongle-S3. **Taste:** **BOOT**. Ziehe den Dongle ab. Halte **BOOT** gedrückt, während du ihn in USB-A am Parrot/Linux-PC steckst. Sobald er angeschlossen ist, lasse **BOOT** los.

**Soll:** Linux erkennt ein Espressif USB-Serial/JTAG-Gerät. Wenn keines erscheint oder mehrere passende Geräte angeschlossen sind: stoppen und Port nicht raten.

LILYGO dokumentiert BOOT gedrückt halten beim Einstecken als Weg in den Download-Modus. H01 verwendete `--before no-reset` und begann bereits im ROM-Bootloader/Flasher-Stub; die physische Tastenfolge dieses H01-Laufs ist nicht separat dokumentiert. Die Taste ist in dieser Anleitung deshalb als Herstellerangabe, nicht als erneut getesteter Schritt gekennzeichnet.

## Schritt 4 – genau einen Port und 16 MB prüfen

Im selben Terminal:

```bash
shopt -s nullglob
ports=(/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_*-if00)
if [ "${#ports[@]}" -ne 1 ]; then echo "STOP: genau ein passender Espressif-Port erforderlich"; exit 1; fi
PORT="${ports[0]}"
python -m esptool --chip esp32s3 --port "$PORT" --before no-reset --after no-reset flash-id
```

**Soll:** `ESP32-S3`, Flashgröße 16 MB. Bei anderer Chipfamilie/Größe oder Fehler nicht schreiben. Seriennummern und MAC-Adressen nicht weitergeben.

## Schritt 5 – bisherige 16-MiB-Firmware sichern

Dongle im Download-Modus lassen. Im selben Terminal:

```bash
mkdir -p "$HOME/mini-private-backups"
BACKUP="$HOME/mini-private-backups/t-dongle-s3-before-mini02-$(date +%Y%m%d-%H%M%S).bin"
python -m esptool --chip esp32s3 --port "$PORT" --baud 921600 \
  --before no-reset --after no-reset --no-stub --flash-size 16MB \
  read-flash 0x000000 0x1000000 "$BACKUP"
stat -c '%s bytes' "$BACKUP"
sha256sum "$BACKUP"
```

**Soll:** `16777216 bytes`. Hashes sind je Gerät verschieden. Backup und Hash privat behalten, nicht hochladen. Bei Fehler nicht flashen.

## Schritt 6 – vier geprüfte Dateien schreiben

Im entpackten Firmware-Ordner und selben Terminal den H01-Befehl unverändert ausführen:

```bash
python -c 'from esptool.loader import ESPLoader; ESPLoader.WRITE_FLASH_ATTEMPTS=1; from esptool import _main; _main()' \
  --chip esp32s3 --port "$PORT" --baud 921600 --connect-attempts 1 \
  --before no-reset --after no-reset-stub \
  write-flash -z --flash-mode dio --flash-freq 80m --flash-size 16MB \
  0x0000 normal/bootloader.bin 0x8000 normal/partitions.bin \
  0xe000 normal/boot_app0.bin 0x10000 normal/firmware.bin
```

**Soll:** Viermal `Hash of data verified`. Bei Fehler nicht löschen und nicht blind wiederholen. Fehlermeldung notieren, persönliche Gerätekennungen/Pfade schwärzen.

## Schritt 7 – normal starten

**Gerät:** T-Dongle-S3. Ziehe es ab und stecke es wieder ein, ohne **BOOT** zu halten.

**Soll:** SPI-Flash-Start; Display zeigt Startanimation und „V1.0 PROFESSIONAL“, danach M1. Die MINI02-Abnahme bestätigt diese Sichtprüfung. Über USB gibt die Firmware keinen Versionsstring und keine Telemetriequittung aus. Bei fehlender Anzeige nicht erneut flashen; zuerst Modell und Paket-Hashes prüfen.

## Schritt 8 – Host V1.0.2 installieren

**Gerät:** Parrot/Linux-PC. **Programm:** Terminal. Lege `mixu-cyberlink-mini-1.0.2-linux.tar.gz` und dessen `.sha256` zusammen. Prüfe:

```bash
sha256sum -c mixu-cyberlink-mini-1.0.2-linux.tar.gz.sha256
```

Entpacke in einen leeren Ordner, wechsle hinein und führe `./install.sh --check --lang de` und danach `./install.sh --install --lang de` aus. Bei der Rückfrage **JA** eingeben. Laufzeitbedarf: Python 3.13, PyQt6, Pillow, pyserial 3.5. Bei fehlender Abhängigkeit zuerst die beiliegende Linux-Installationsanleitung beachten.

**Soll:** Installer meldet Erfolg; **MIXU CYBERLINK MINI V1.0 PROFESSIONAL** erscheint im KDE-Menü. Bei falschem Hash oder fehlgeschlagenem `--check` nicht starten.

## Schritt 9 – erste Verbindung

Führe jede Aktion einzeln aus:

1. **Parrot-Desktop, MIXU CYBERLINK MINI:** Klicke **MINI-Gerät wählen**. Soll: Kandidatenliste erscheint. Bei keinem oder mehreren nicht eindeutig erkennbaren Einträgen abbrechen.
2. **Parrot-Desktop, Geräteauswahldialog:** Wähle den Espressif-Eintrag, der zu deinem T-Dongle-S3 gehört. Soll: Zeile markiert, **Gerät bestätigen** aktiv.
3. **Parrot-Desktop, derselbe Dialog:** Klicke **Gerät bestätigen**. Soll: Desktop zeigt MINI lokal bestätigt.
4. **Parrot-Desktop, MIXU CYBERLINK MINI:** Klicke **START HOST**. Soll: USB „verbunden“ und Framezähler steigt. Wenn USB wartet oder kein Frame ankommt, **STOP HOST** klicken und keine anderen seriellen Geräte ausprobieren.
5. **Parrot-Desktop, MIXU CYBERLINK MINI:** Klicke **WEB UI**. Soll: Browser zeigt denselben Verbindungs- und Freigabestatus.

Nach Abziehen, Austausch des Dongles oder **STOP HOST** musst du das Gerät erneut im Desktop bestätigen. Die WebUI hat keine separate serielle Geräteauswahl.

## Quellen und Grenzen

LILYGO BOOT-/Download-Modus: https://wiki.lilygo.cc/products/t-dongle-series/t-dongle-s3/  
Espressif ESP32-S3 ROM-Bootmodus/GPIO0: https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html  
Flash-Adressen, Hashes und Readback stammen aus MINI02-H01. Es wurde keine neue Firmware gebaut. Die BOOT-Tastenfolge ist Herstellerdokumentation und wurde in dieser Vorbereitung nicht erneut physisch getestet.

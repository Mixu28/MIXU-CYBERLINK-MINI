# MINI02 GOLD firmware and first installation – English

**Firmware:** MINI02 GOLD normal build, display version “V1.0 PROFESSIONAL”, telemetry v1. **Host:** MIXU CYBERLINK MINI V1.0.2. **Tested target:** LILYGO T-Dongle-S3, ESP32-S3 QFN56 v0.2, 16 MiB Quad-SPI. Other models/flash sizes are unconfirmed.

## Verified firmware files

H01 wrote these four files, verified each hash while writing and compared the readback byte for byte. It did not erase the full flash; NVS at `0x009000–0x00DFFF` remained untouched.

| Address | File | Bytes | SHA-256 |
|---|---|---:|---|
| `0x000000` | `normal/bootloader.bin` | 19968 | `31b3c1be45dc5a76aa85c82540d6787b675e711eaf11021a5eea7e36f469c6de` |
| `0x008000` | `normal/partitions.bin` | 3072 | `c0f18b9985732d349ade1b3671301ad33f13c910f5ad7d1defd969fa820e2da4` |
| `0x00E000` | `normal/boot_app0.bin` | 8192 | `f94c5d786a7a8fab06ac5d10e33bf37711a6697636dc037559ea19cc410a17f0` |
| `0x010000` | `normal/firmware.bin` | 319232 | `7968d79ec14a7c065d1a88a8aef4811ef8e8193ba06ae8a95e62fdee9e33f703` |

Verified settings: `DIO`, `80 MHz`, `16 MB`, `921600 baud`, esptool 5.7.0. Do not use for other boards.

## Before you start

You need the exact T-Dongle-S3 above, a Parrot/Linux computer with USB-A, the firmware ZIP and checksum, the V1.0.2 host archive and checksum, Python 3 and esptool 5.7.0. Work as a regular user. Never run `erase-flash`. Back up existing firmware first and keep it private; a complete backup may contain device-specific information.

## Step 1 – verify the package

**Device:** Parrot/Linux computer. **Program:** Terminal. Put the firmware ZIP and checksum file together. Run `sha256sum -c MIXU-CYBERLINK-MINI-FIRMWARE-GOLD.zip.sha256`, extract the ZIP into a new folder, enter it and run `sha256sum -c SHA256SUMS.txt`.

**Expected:** Every file reports `OK`. If a hash fails, do not flash; obtain the ZIP again from a trusted source.

## Step 2 – install esptool

In the terminal:

```bash
python3 -m venv "$HOME/mini-flash-venv"
source "$HOME/mini-flash-venv/bin/activate"
python -m pip install esptool==5.7.0
python -m esptool version
```

**Expected:** `esptool v5.7.0`. Stop if another version is shown.

## Step 3 – enter ROM download mode

**Device:** physical T-Dongle-S3. **Button:** **BOOT**. Unplug the dongle. Hold **BOOT** while inserting it into the computer’s USB-A port. Release **BOOT** once it is plugged in.

**Expected:** Linux detects an Espressif USB-Serial/JTAG device. If it does not appear or several matching devices are connected, stop; do not guess the serial port.

LILYGO documents holding BOOT while plugging in as the way to enter download mode. The H01 record used `--before no-reset` and started with the chip already in ROM bootloader/flasher-stub mode; it does not record a separate physical button sequence for that exact run. The BOOT action here is therefore manufacturer documentation, not a button sequence physically retested in this preparation.

## Step 4 – check one port and 16 MB flash

In the same terminal:

```bash
shopt -s nullglob
ports=(/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_*-if00)
if [ "${#ports[@]}" -ne 1 ]; then echo "STOP: exactly one matching Espressif port is required"; exit 1; fi
PORT="${ports[0]}"
python -m esptool --chip esp32s3 --port "$PORT" --before no-reset --after no-reset flash-id
```

**Expected:** `ESP32-S3`, flash size 16 MB. Stop if the chip family, size or connection is different. Do not share serial numbers or MAC addresses.

## Step 5 – back up existing 16 MiB firmware

Keep the dongle in download mode. In the same terminal:

```bash
mkdir -p "$HOME/mini-private-backups"
BACKUP="$HOME/mini-private-backups/t-dongle-s3-before-mini02-$(date +%Y%m%d-%H%M%S).bin"
python -m esptool --chip esp32s3 --port "$PORT" --baud 921600 \
  --before no-reset --after no-reset --no-stub --flash-size 16MB \
  read-flash 0x000000 0x1000000 "$BACKUP"
stat -c '%s bytes' "$BACKUP"
sha256sum "$BACKUP"
```

**Expected:** `16777216 bytes`. Its hash is device-specific. Keep the backup private; do not upload it or put it in the public ZIP. If reading fails, stop before writing.

## Step 6 – write the four verified files

In the extracted firmware folder and same terminal, run the H01 command unchanged:

```bash
python -c 'from esptool.loader import ESPLoader; ESPLoader.WRITE_FLASH_ATTEMPTS=1; from esptool import _main; _main()' \
  --chip esp32s3 --port "$PORT" --baud 921600 --connect-attempts 1 \
  --before no-reset --after no-reset-stub \
  write-flash -z --flash-mode dio --flash-freq 80m --flash-size 16MB \
  0x0000 normal/bootloader.bin 0x8000 normal/partitions.bin \
  0xe000 normal/boot_app0.bin 0x10000 normal/firmware.bin
```

**Expected:** `Hash of data verified` appears four times. If there is an error, do not erase flash or blindly repeat the command. Record the message, redacting device IDs and personal paths.

## Step 7 – boot normally

**Device:** physical T-Dongle-S3. Unplug it and plug it in again without holding **BOOT**.

**Expected:** SPI-flash boot; the display shows its startup animation and “V1.0 PROFESSIONAL”, then M1. The MINI02 acceptance report records this visual check. Firmware does not return a version string or telemetry receipt over USB. If the startup display is missing, do not reflash; first check the model and hashes.

## Step 8 – install host V1.0.2

**Device:** Parrot/Linux computer. **Program:** Terminal. Put `mixu-cyberlink-mini-1.0.2-linux.tar.gz` and its `.sha256` file together, then verify:

```bash
sha256sum -c mixu-cyberlink-mini-1.0.2-linux.tar.gz.sha256
```

Extract into an empty folder, enter it, run `./install.sh --check --lang en`, then `./install.sh --install --lang en`. Enter **YES** at the prompt. Runtime requirements: Python 3.13, PyQt6, Pillow and pyserial 3.5. If the check reports a missing dependency, follow the included Linux installation guide first.

**Expected:** installer succeeds and **MIXU CYBERLINK MINI V1.0 PROFESSIONAL** appears in KDE. Do not launch if the checksum or `--check` fails.

## Step 9 – first connection

Complete one action at a time:

1. **Device:** Parrot desktop. **Program:** MIXU CYBERLINK MINI. Click **Select MINI device**. **Expected:** candidate list opens. Cancel if there is no candidate or multiple candidates you cannot identify.
2. **Device:** Parrot desktop. **Program:** selection dialog. Select the Espressif entry that belongs to your T-Dongle-S3. **Expected:** row highlighted and **Confirm device** enabled.
3. **Device:** Parrot desktop. **Program:** same dialog. Click **Confirm device**. **Expected:** desktop says the MINI device is locally confirmed.
4. **Device:** Parrot desktop. **Program:** MIXU CYBERLINK MINI. Click **START HOST**. **Expected:** USB shows connected and frame count increases. If USB stays waiting or frames do not rise, click **STOP HOST** and do not try other serial devices.
5. **Device:** Parrot desktop. **Program:** MIXU CYBERLINK MINI. Click **WEB UI**. **Expected:** browser shows the same connection and approval status.

After unplugging, replacing the dongle or clicking **STOP HOST**, confirm it again in the desktop app. The WebUI has no separate serial-device selection.

## Sources and limits

LILYGO BOOT/download mode: https://wiki.lilygo.cc/products/t-dongle-series/t-dongle-s3/  
Espressif ESP32-S3 ROM boot mode/GPIO0: https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html  
Flash addresses, hashes and readback are from MINI02-H01. No new firmware was built. The BOOT sequence is manufacturer guidance and was not physically retested during this preparation.

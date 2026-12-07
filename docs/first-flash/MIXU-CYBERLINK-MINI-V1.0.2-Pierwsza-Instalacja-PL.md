# Firmware MINI02 GOLD i pierwsza instalacja – Polski

**Firmware:** normalny build MINI02 GOLD, wersja widoczna „V1.0 PROFESSIONAL”, telemetria v1. **Host:** MIXU CYBERLINK MINI V1.0.2. **Sprawdzony cel:** LILYGO T-Dongle-S3, ESP32-S3 QFN56 v0.2, 16 MiB Quad-SPI. Inne modele i pojemności pamięci nie są potwierdzone.

## Sprawdzone pliki firmware

W H01 zapisano te cztery pliki, sprawdzono każdy hash podczas zapisu i porównano odczyt bajt po bajcie. Nie skasowano całej pamięci; NVS `0x009000–0x00DFFF` pozostało nietknięte.

| Adres | Plik | Bajty | SHA-256 |
|---|---|---:|---|
| `0x000000` | `normal/bootloader.bin` | 19968 | `31b3c1be45dc5a76aa85c82540d6787b675e711eaf11021a5eea7e36f469c6de` |
| `0x008000` | `normal/partitions.bin` | 3072 | `c0f18b9985732d349ade1b3671301ad33f13c910f5ad7d1defd969fa820e2da4` |
| `0x00E000` | `normal/boot_app0.bin` | 8192 | `f94c5d786a7a8fab06ac5d10e33bf37711a6697636dc037559ea19cc410a17f0` |
| `0x010000` | `normal/firmware.bin` | 319232 | `7968d79ec14a7c065d1a88a8aef4811ef8e8193ba06ae8a95e62fdee9e33f703` |

Sprawdzone parametry: `DIO`, `80 MHz`, `16 MB`, `921600 bodów`, esptool 5.7.0. Nie używaj na innych płytkach.

## Przygotowanie

Potrzebujesz dokładnie powyższego T-Dongle-S3, komputera Parrot/Linux z USB-A, ZIP-a firmware z sumą SHA-256, archiwum hosta V1.0.2 z sumą, Pythona 3 i esptool 5.7.0. Pracuj jako zwykły użytkownik. Nigdy nie uruchamiaj `erase-flash`. Najpierw wykonaj prywatną kopię istniejącego firmware; pełna kopia może zawierać dane konkretnego urządzenia.

## Krok 1 – sprawdź pakiet

**Urządzenie:** komputer Parrot/Linux. **Program:** terminal. Umieść ZIP i plik sum kontrolnych w tym samym katalogu. Uruchom `sha256sum -c MIXU-CYBERLINK-MINI-FIRMWARE-GOLD.zip.sha256`, rozpakuj ZIP do nowego katalogu, przejdź do niego i uruchom `sha256sum -c SHA256SUMS.txt`.

**Oczekiwany wynik:** każdy plik zwraca `OK`. Jeśli hash się nie zgadza, nie flashuj; pobierz ZIP z zaufanego źródła.

## Krok 2 – zainstaluj esptool

W terminalu:

```bash
python3 -m venv "$HOME/mini-flash-venv"
source "$HOME/mini-flash-venv/bin/activate"
python -m pip install esptool==5.7.0
python -m esptool version
```

**Oczekiwany wynik:** `esptool v5.7.0`. Zatrzymaj się przy innej wersji.

## Krok 3 – włącz ROM-owy tryb pobierania

**Urządzenie:** fizyczny T-Dongle-S3. **Przycisk:** **BOOT**. Odłącz dongle. Przytrzymaj **BOOT**, podłącz go do USB-A komputera, a potem zwolnij **BOOT**.

**Oczekiwany wynik:** Linux wykrywa Espressif USB-Serial/JTAG. Jeśli urządzenie się nie pojawia lub podłączono kilka pasujących urządzeń, zatrzymaj się i nie zgaduj portu szeregowego.

LILYGO opisuje przytrzymanie BOOT podczas podłączania jako wejście w tryb pobierania. Raport H01 używał `--before no-reset` i rozpoczynał pracę, gdy układ był już w ROM-owym bootloaderze/flasher-stubie; nie zapisano w nim osobnej sekwencji przycisków dla tego przebiegu. Czynność BOOT pochodzi więc z dokumentacji producenta, a nie z ponownego fizycznego testu.

## Krok 4 – sprawdź jeden port i 16 MB

W tym samym terminalu:

```bash
shopt -s nullglob
ports=(/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_*-if00)
if [ "${#ports[@]}" -ne 1 ]; then echo "STOP: wymagany dokładnie jeden port Espressif"; exit 1; fi
PORT="${ports[0]}"
python -m esptool --chip esp32s3 --port "$PORT" --before no-reset --after no-reset flash-id
```

**Oczekiwany wynik:** `ESP32-S3`, pamięć 16 MB. Zatrzymaj się przy innej rodzinie układów, pojemności albo błędzie. Nie udostępniaj numerów seryjnych ani adresów MAC.

## Krok 5 – zabezpiecz dotychczasowe firmware 16 MiB

Pozostaw dongle w trybie pobierania. W tym samym terminalu:

```bash
mkdir -p "$HOME/mini-private-backups"
BACKUP="$HOME/mini-private-backups/t-dongle-s3-before-mini02-$(date +%Y%m%d-%H%M%S).bin"
python -m esptool --chip esp32s3 --port "$PORT" --baud 921600 \
  --before no-reset --after no-reset --no-stub --flash-size 16MB \
  read-flash 0x000000 0x1000000 "$BACKUP"
stat -c '%s bytes' "$BACKUP"
sha256sum "$BACKUP"
```

**Oczekiwany wynik:** `16777216 bytes`. Hash zależy od urządzenia. Zachowaj kopię prywatnie; nie wysyłaj jej i nie dodawaj do publicznego ZIP-a. Jeśli odczyt się nie powiedzie, nie zapisuj firmware.

## Krok 6 – zapisz cztery sprawdzone pliki

W rozpakowanym katalogu firmware, w tym samym terminalu, uruchom niezmienione polecenie H01:

```bash
python -c 'from esptool.loader import ESPLoader; ESPLoader.WRITE_FLASH_ATTEMPTS=1; from esptool import _main; _main()' \
  --chip esp32s3 --port "$PORT" --baud 921600 --connect-attempts 1 \
  --before no-reset --after no-reset-stub \
  write-flash -z --flash-mode dio --flash-freq 80m --flash-size 16MB \
  0x0000 normal/bootloader.bin 0x8000 normal/partitions.bin \
  0xe000 normal/boot_app0.bin 0x10000 normal/firmware.bin
```

**Oczekiwany wynik:** cztery komunikaty `Hash of data verified`. W razie błędu nie kasuj pamięci i nie powtarzaj polecenia w ciemno. Zapisz komunikat, usuwając identyfikatory urządzenia i prywatne ścieżki.

## Krok 7 – uruchom normalnie

**Urządzenie:** fizyczny T-Dongle-S3. Odłącz go i podłącz ponownie bez przytrzymywania **BOOT**.

**Oczekiwany wynik:** start z pamięci SPI Flash; ekran pokazuje animację startową i „V1.0 PROFESSIONAL”, potem M1. Odbiór MINI02 potwierdza tę kontrolę wizualną. Firmware nie zwraca przez USB wersji ani potwierdzenia telemetrii. Jeśli ekran startowy się nie pojawi, nie flashuj ponownie; najpierw sprawdź model i hashe.

## Krok 8 – zainstaluj host V1.0.2

**Urządzenie:** komputer Parrot/Linux. **Program:** terminal. Umieść `mixu-cyberlink-mini-1.0.2-linux.tar.gz` i plik `.sha256` w tym samym katalogu, a potem uruchom:

```bash
sha256sum -c mixu-cyberlink-mini-1.0.2-linux.tar.gz.sha256
```

Rozpakuj do pustego katalogu i uruchom `./install.sh --check --lang pl`, a następnie `./install.sh --install --lang pl`. Przy pytaniu wpisz **TAK**. Wymagania: Python 3.13, PyQt6, Pillow i pyserial 3.5. Jeśli kontrola zgłosi brak zależności, najpierw skorzystaj z dołączonej instrukcji instalacji Linux.

**Oczekiwany wynik:** instalator kończy się powodzeniem, a w menu KDE pojawia się **MIXU CYBERLINK MINI V1.0 PROFESSIONAL**. Nie uruchamiaj programu przy niezgodnym hashu lub błędzie `--check`.

## Krok 9 – pierwsze połączenie

Wykonuj po jednej czynności:

1. **Urządzenie:** pulpit Parrot. **Program:** MIXU CYBERLINK MINI. Kliknij **Wybierz urządzenie MINI**. **Oczekiwany wynik:** otwiera się lista. Anuluj, jeśli nie ma urządzenia albo nie potrafisz rozpoznać jednego z kilku.
2. **Urządzenie:** pulpit Parrot. **Program:** okno wyboru. Wybierz wpis Espressif należący do Twojego T-Dongle-S3. **Oczekiwany wynik:** wiersz jest zaznaczony, **Potwierdź urządzenie** jest aktywne.
3. **Urządzenie:** pulpit Parrot. **Program:** to samo okno. Kliknij **Potwierdź urządzenie**. **Oczekiwany wynik:** pulpit pokazuje lokalne potwierdzenie MINI.
4. **Urządzenie:** pulpit Parrot. **Program:** MIXU CYBERLINK MINI. Kliknij **URUCHOM HOST**. **Oczekiwany wynik:** USB pokazuje połączenie, licznik ramek rośnie. Jeśli USB czeka lub licznik stoi, kliknij **ZATRZYMAJ HOST** i nie próbuj innych urządzeń szeregowych.
5. **Urządzenie:** pulpit Parrot. **Program:** MIXU CYBERLINK MINI. Kliknij **WEB UI**. **Oczekiwany wynik:** przeglądarka pokazuje ten sam status połączenia i potwierdzenia.

Po odłączeniu, wymianie dongla albo kliknięciu **ZATRZYMAJ HOST** potwierdź go ponownie w aplikacji desktopowej. WebUI nie ma osobnego wyboru portu szeregowego.

## Źródła i ograniczenia

LILYGO – tryb BOOT/pobierania: https://wiki.lilygo.cc/products/t-dongle-series/t-dongle-s3/  
Espressif – ROM-owy tryb startu ESP32-S3/GPIO0: https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html  
Adresy, hashe i odczyt po zapisie pochodzą z MINI02-H01. Nie budowano nowego firmware. Sekwencja BOOT jest informacją producenta i nie została ponownie sprawdzona fizycznie w tych przygotowaniach.

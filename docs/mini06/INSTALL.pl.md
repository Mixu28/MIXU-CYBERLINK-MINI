# Instalowanie i odinstalowywanie

Pracuj w systemie Parrot jako zwykły użytkownik. Potrzebne są Python 3.13, PyQt6, Pillow i pyserial 3.5. Opcjonalny widżet wymaga Plasma 6. Do lokalnych aktualizacji potrzebny jest OpenSSL z obsługą Ed25519.

1. Umieść archiwum i plik SHA-256 w tym samym katalogu. Potwierdź sumę przez zaufany kanał. Wykonaj `sha256sum -c mixu-cyberlink-mini-1.0.2-linux.tar.gz.sha256`.
2. Rozpakuj archiwum do pustego katalogu i wykonaj `./install.sh --check --lang pl`.
3. Uruchom `./install.sh --install --lang pl` i wpisz **TAK**.
4. Otwórz **MIXU CYBERLINK MINI V1.0 PROFESSIONAL** z menu KDE. Otwórz **Wybierz urządzenie MINI**, wskaż urządzenie z oprogramowaniem MINI i kliknij **Potwierdź urządzenie**. **URUCHOM HOST** rozpocznie transmisję USB. Po odłączeniu, zmianie urządzenia lub użyciu **ZATRZYMAJ HOST** potwierdź urządzenie ponownie w aplikacji desktopowej. Bez potwierdzenia host zbiera tylko pomiary laptopa. **WEB UI** otwiera panel ze wspólnym stanem potwierdzenia.

`--desktop` dodaje skrót, `--widget` rejestruje widżet do ręcznego umieszczenia w Plasma, a `--autostart` otwiera aplikację przy następnym logowaniu. Polecenie `./install.sh --install --autostart-off --lang pl` wyłącza autostart. Domyślnie autostart jest wyłączony.

Przed odinstalowaniem zamknij MINI przyciskiem **ZAKOŃCZ**. Uruchom `./uninstall.sh --check --lang pl`, a potem `./uninstall.sh --uninstall --lang pl`. Wpisz **TAK**. Ustawienia, dane i dzienniki pozostaną. Aby je usunąć, dodaj `--purge-data` i osobno wpisz **DANE**. Skrypty są dostępne również w katalogu `~/.local/share/mixu-cyberlink-mini/control/`.

Zatwierdzone lokalne źródło może później dostarczyć archiwum, podpisany manifest JSON i podpis 64-bajtowy. Zatwierdzony klucz publiczny MINI należy umieścić w `$XDG_CONFIG_HOME/mixu-cyberlink-mini/update-ed25519.pem` (domyślnie `~/.config`). Polecenie `./install.sh --update-check --archive PLIK --manifest JSON --signature SIG` sprawdza pakiet. `--update` aktywuje wersję po potwierdzeniu, `--rollback` włącza poprzednią zaakceptowaną wersję, a `--recover` odzyskuje przerwaną transakcję. Źródło internetowe nie jest skonfigurowane.

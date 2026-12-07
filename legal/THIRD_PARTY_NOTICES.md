# License and third-party notices – MIXU CYBERLINK MINI V1.0.2

**Project license confirmed by the copyright holder:** original MIXU CYBERLINK MINI source is GPL-3.0-only, Copyright 2026 MIXU / Mixu28. The top-level `LICENSE` applies to MIXU-owned code. It does not relicense third-party software, assets, fonts, or libraries; their original notices remain applicable.

This inventory reflects the V1.0.2 Linux host archive, its source snapshot and the tested MINI02 GOLD firmware link map. Host software dependencies are system-installed and are not included in the host archive. Firmware sources and exact dependency sources are provided as the separate `MIXU-CYBERLINK-MINI-V1.0.2-FIRMWARE-CORRESPONDING-SOURCE.zip` release asset; make it available alongside the firmware binary.

## Host application

| Component | Exact tested version | License | Supplied how / treatment |
|---|---|---|---|
| MIXU CYBERLINK MINI host, desktop, WebUI and installer source | V1.0.2 | GPL-3.0-only | Full source and `LICENSE` are included. Copyright 2026 MIXU / Mixu28. |
| PyQt6 | 6.9.0 | GNU GPL v3 (or Riverbank Commercial License) | System-installed, not bundled. The application is GPL-3.0-only, so the GPL option is used; no commercial license is used or needed for this GPL distribution. |
| Qt | 6.8.2; runtime uses QtCore, QtGui and QtWidgets | Qt open-source terms include LGPL v3 for applicable modules and GPL for some modules | Supplied by the Parrot/Linux system, not bundled in the host archive. Only QtCore/QtGui/QtWidgets are imported at runtime. Confirm the system package's notices when redistributing that OS package. |
| Python | 3.13.5 | Python Software Foundation License 2.0 | System runtime; not bundled. |
| Pillow | 11.1.0 | HPND and component-specific notices | System-installed; not bundled. Its upstream license text is included for reference. |
| pyserial | 3.5 | BSD-3-Clause | System-installed; not bundled. Upstream license text is included for reference. |
| OpenSSL, KDE/Plasma, browser | System versions | Their own package licenses | Optional/system facilities; not bundled by the V1.0.2 host tarball. |

The host release archive contains application files and the established CYBER-INTRO-GOLD assets. It does not bundle PyQt6, Qt libraries, Python, Pillow or pyserial. The host installer checks for these dependencies but does not install or package them. The host release preserves the separate CYBER-INTRO-GOLD MIT license, DejaVu font copyright notice and `PROVENIENZ.tsv`; the MIXU GPL license does not replace them.

## Firmware and build components

| Component | Version / use in tested normal firmware | License | Source / distribution treatment |
|---|---|---|---|
| MIXU firmware source | MINI02 GOLD Normal Build | GPL-3.0-only | Complete source, board definition, partition table and build config included in the source snapshot and corresponding-source package. |
| Arduino-ESP32 core (including SPI) | 3.3.11; `libFrameworkArduino.a` used | LGPL-2.1-or-later | Exact upstream source archive and complete license are included. For components marked LGPL-2.1-or-later, this distribution selects LGPL-2.1 and supplies the corresponding-source route in section 6(a). The GNU GPL compatibility guidance permits the GPLv3 combination. |
| Arduino framework's precompiled ESP-IDF libraries | `framework-arduinoespressif32-libs` 5.5.5+sha.b774170ff46; S3-target library set used | Package metadata declares LGPL-2.1-or-later; component files also carry their own terms | Exact ESP-IDF 5.5.5 source tree/submodules, pinned lib-builder snapshot, exact S3 libraries/headers, package metadata and notices are included. Preserve all component-level licenses. |
| ESP-IDF | 5.5.5, exact source commit `b774170ff46c393eeb5e495ea37936038d3f4f4f` | Apache-2.0 plus separately licensed third-party components | Complete machine-readable source including pinned submodules is included. The original `LICENSE`, `COPYRIGHT` and component notices are retained in the source archive. |
| `esp_diagnostics` | 1.3.3; `libespressif__esp_diagnostics.a` appears in the link map | Apache-2.0 | Exact component-registry source archive and notice included. |
| ArduinoJson | 7.4.3; statically linked | MIT | Full source and original MIT license included. |
| Espressif binary SoC libraries and ROM support | Exact linked S3 archives listed in `LINKED-LIBRARIES.txt` | Per-component Espressif notices; Apache-2.0 is present for the inspected ESP-IDF Wi-Fi/coexistence/PHY/BT libraries | Original S3 library package, exact component source/metadata and license tree included. Do not remove individual license files. |
| Xtensa GCC runtime | `toolchain-xtensa-esp-elf` 14.2.0+20260121; compiler runtime archives used | GPL-2.0-or-later with the GCC Runtime Library Exception where applicable; other runtime components have their own notices | Toolchain is not bundled. Exception and GPL notices are included; exact toolchain package can be obtained separately through the pinned Espressif/PlatformIO build environment. |
| PlatformIO / pioarduino | PlatformIO Core 6.2.0; pioarduino Espressif32 55.03.311 | Build tools, separately installed | Exact platform archive, project configuration and package metadata included. |
| esptool | 5.3.0 for image generation; 5.7.0 in the H01 flash environment | Separately installed tool, not bundled | Not part of either firmware binary or host archive; version is recorded in build/flash documentation. |

The public firmware ZIP remains the four original, tested MINI02 GOLD Normal Build binaries. Their bytes and flash addresses are unchanged. The LGPL corresponding-source package supplies the complete library sources and complete machine-readable source for the work that uses those libraries, plus the exact build configuration and a documented re-link path. For components marked LGPL-2.1-or-later, the section 6(a) source route is used; this distribution does not rely on a written-offer-only route. The source and firmware packages are intended to be published together at the same release location.

The LGPL source bundle includes the full ESP-IDF source checkout with every pinned submodule, source for Arduino-ESP32 3.3.11 and SPI, `esp_diagnostics` 1.3.3, the complete S3 package from Espressif's 3.3.11 libraries archive, ArduinoJson 7.4.3, project firmware source, and the matching build files. ESP-IDF's component-specific licenses and notices are included unchanged. The exact linked archive inventory is generated from the saved MINI02 GOLD link map without disclosing its local machine paths.

## Terms and references

License texts are supplied in `licenses/` of the corresponding-source package. Where a dependency is system-installed, its package manager's copyright/license records are authoritative for that installed build. Official upstream references:

- PyQt licensing: https://www.riverbankcomputing.com/software/
- Qt 6.8 licensing and modules: https://doc.qt.io/qt-6.8/licensing.html
- Arduino-ESP32 3.3.11 source/license: https://github.com/espressif/arduino-esp32/releases/tag/3.3.11
- ESP-IDF v5.5.5 license/copyright: https://github.com/espressif/esp-idf/tree/v5.5.5
- ArduinoJson 7.4.3: https://github.com/bblanchon/ArduinoJson/tree/v7.4.3
- `esp_diagnostics` 1.3.3: https://components.espressif.com/components/espressif/esp_diagnostics/versions/1.3.3/readme
- pyserial 3.5: https://pypi.org/project/pyserial/3.5/
- Pillow 11.1.0: https://github.com/python-pillow/Pillow/tree/11.1.0

The project license applies only to original MIXU-owned material. It grants no rights over the LILYGO hardware, third-party code or third-party assets beyond the licenses identified above. No paid PyQt, Qt or other commercial license is used.




# MINI – gemeinsamer Designstandard aus CYBER-INTRO-GOLD

## Referenz und Integrität

Referenz ist der annotierte Git-Tag `CYBER-INTRO-GOLD` auf Branch `feature/cyber-intro-v3.0.1`, Commit `42a6dd4b31ff3b2ca10afe691c12fd7adeec4868`. Alle Dateien in `reference/` sind unveränderte Git-Blobs und behalten ihre ursprünglichen Pfade. `fonts/dejavu/` enthält die vom Originalcode verwendeten Parrot-Schriften mit Lizenz. [Dateiherkunft](PROVENIENZ.tsv) · [SHA-256-Manifest](SHA256SUMS.txt)

## Visuelles Original

| Komponente | Gesicherte Quelle |
| --- | --- |
| Cyberkrieger, Stadt und HUD-Rahmen | [cyber_intro.png](reference/assets/splash/cyber_intro.png), Originalkomposition 1672 × 941 Pixel. Die Figur und Teile der Ausstattung sind in der Komposition eingebettet. |
| Freigestelltes metallisches M | [Statisches Originalsymbol](reference/assets/icons/mixu-cyberlink-512.png) im Format 512 × 512 RGBA. Das [Originalmaster](reference/assets/icons/master_original.png) und die Originalgrößen 16 bis 512 Pixel liegen daneben. |
| Animiertes M im Intro | [CyberIntro](reference/gui/cyber_intro.py) maskiert das M in der Originalszene, dreht Vorder- und Rückseite mit simulierter Extrusion und setzt den transparenten Layer ohne Farbfläche hinter dem Logo zusammen. Periode 2,5 s. |
| Animiertes M im Desktop-Launcher | [KDE-QML-Referenz](reference/desktop/kde/org.mixu.cyberlink/contents/ui/main.qml) animiert das transparente Original-PNG um die Y-Achse von 0 bis 360 Grad in 4 s. Der vorhandene Startaufruf zielt auf das Hauptprojekt und bleibt reine Referenz. |
| Matrix, Neonfarben, HUD-Bewegung | [CyberIntro](reference/gui/cyber_intro.py) erzeugt Regen über beiden Szenenhälften mit Schutzzonen für Schrift, Ladeelemente und Visier, Neonextrusion, Visierpuls und Ladering. |
| Fensterrahmen und Typografie | [Originale Toplevel-Hülle](reference/gui/splash_screen.py), [dunkle Dialoge](reference/gui/cyber_dialog.py), [adaptive Layoutregeln](reference/gui/adaptive_layout.py) und DejaVu-Schriften. Die HUD-Umrandung und der metallische Schriftzug sind Bestandteil der Grafik. |
| Startanimation und Ladebalken | [CyberIntro](reference/gui/cyber_intro.py) und [show_splash](reference/gui/splash_screen.py). Der Einstieg des Hauptprojekts setzt die Dauer auf 10.000 ms. Die abgesicherte Hülle stellt die ursprüngliche Fensteransicht beim Schließen wieder her. |
| Bildschirmschoner und Live-Uhr | Dieselbe Originalszene und Engine. Im Schonerbetrieb aktualisiert die Engine die Uhr sekündlich im Format HH:MM:SS mit Datum und deutschem Wochentag. Die Hülle bindet ESC und linken Mausklick. |

Ergänzende Originale unter `reference/assets/splash/` sind `splash.png`, `widescreen.png` und das acht Frames umfassende Matrix-GIF. Das GIF ist ein separates Bestandsartefakt. Für das aktuelle Intro wird der Originalrenderer verwendet.

## Anforderungen an die spätere MINI-Oberfläche

- Produktbezeichnung sichtbar als **MIXU CYBERLINK MINI V1.0 PROFESSIONAL**. Die gebrannte Beschriftung der Vorlage bleibt im Archiv erhalten. Die spätere Oberfläche setzt ihre Produktbeschriftung in einer eigenen Ebene.
- Cyber-Intro über 10 Sekunden mit durchgehender Original-M-Rotation. Den Matrix-Regen dicht über die vorgesehenen Flächen führen und die originalen Schutzzonen lesbar halten.
- Schwarze Randflächen bei abweichenden Seitenverhältnissen. Das M als transparente Ebene ohne sichtbaren rechteckigen Hintergrund zeigen. Die vorhandene Neonpalette, Konturen und Monospace-Schriften beibehalten.
- Für den Ladering und Ladebalken ausschließlich tatsächliche Initialisierungsschritte anzeigen. Die Vorlage enthält statisch »72%«, und die Originalanimation berechnet den Fortschritt aus der verstrichenen Zeit. Beides bleibt originales Referenzmaterial. Der spätere MINI-Start blendet diesen statischen Wert aus und erhält den Fortschritt vom echten Initialisierungszustand. Die Uhr-Einblendung verwendet im Original den fest eingebauten Text »CYBER SYSTEM ONLINE«. Eine MINI-Betriebsanzeige braucht den tatsächlichen Status.
- Bildschirmschoner mit laufender Uhr, Sekunden, Datum und Wochentag. ESC oder linker Mausklick beendet ihn. Für die spätere deutsche und englische Oberfläche die aktuell fest eingebauten Wochentage an die gewählte Sprache binden.
- Statisches transparentes Original-M als Desktop-Programmsymbol. Originale M-Animation innerhalb der App und der WebUI. Für die WebUI fehlen im Referenz-Bundle Browserkomponenten und ein separates animiertes transparentes Asset. Die gespeicherten Python- und QML-Komponenten bleiben die Originalreferenzen für die spätere Integration.
- Eigenständig startfähige Desktop-App unter Parrot mit Desktop-Symbol, Anwendungsmenü, START/STOP der Telemetrie, automatischer USB-Zuordnung und Wiederverbindung, allen sechs Modulen, Live-Diagrammen, lokaler WebUI, System-Tray, optionalem Autostart, Installer und Uninstaller. Normalbetrieb ohne Terminal und unabhängig vom Hauptprodukt. Deutsch und Englisch gemäß [MINI GOLD](../../backups/MINI02_GOLD/docs/HOST_APP_ANFORDERUNGEN.md).

## Technischer Rahmen

Die Haupt-GUI ist Python mit Tkinter/ttk, das Intro und der Bildschirmschoner rendern über Pillow und ImageTk. Der separate Launcher nutzt Plasma 6 und QML. Auf Parrot standen Python 3.13.5, Tk 8.6, Pillow 11.1.0, ImageTk und DejaVu 2.37-8 bereit. Der Tk-Name Monospace löste zu DejaVu Sans Mono auf.

Die Pillow-Engine zeichnet auf der CPU. Tkinstanziierung, Dateipfade für Schriften und Browserintegration sind getrennt zu behandeln. Die Referenzmodule für Pfade, Sprache und KDE verwenden die Identität des Hauptprodukts. Der spätere MINI-Start braucht eigene Anwendungskennung, Speicherpfade und Launcher. Die Archivkopien werden dabei nicht verändert. Eine Framework-Entscheidung und die Host-App-Implementierung gehören zur nächsten Phase.

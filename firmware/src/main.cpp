#include "Board.h"
#include "Demo.h"
#include "Hardware.h"

#include <Arduino.h>

#if !ARDUINO_USB_MODE || !ARDUINO_USB_CDC_ON_BOOT
#error MINI02 needs native ESP32-S3 USB Serial/JTAG CDC at boot
#endif

namespace {
using namespace mini;

#ifdef MINI_DEMO
constexpr bool demo = true;
uint32_t demoTick, demoSeq;
#else
constexpr bool demo = false;
#endif

Panel panel;
Monitor monitor;
Button button;
Frame frame, displayed;
Led displayedLed = Led::Off;
uint32_t started, lastFrame;
bool startup = true, firstFrame = true;
}

void setup() {
    started = millis();
    lastFrame = started;
    monitor = Monitor(started);
    pinMode(board::button, INPUT_PULLUP);
    beginLed();
    panel.begin(started);
    if (!demo) {
        Serial.setRxBufferSize(4096);
        Serial.begin(115200);
    }
    // Neither Wi-Fi nor Bluetooth is initialized for this USB-only firmware.
}

void loop() {
    const uint32_t now = millis();
    monitor.tick(now);
    const auto page = button.update(digitalRead(board::button) == LOW, now);
#ifdef MINI_DEMO
    if (demoSeq == 0 || now - demoTick >= 500) {
        demoTick = now;
        feedDemo(monitor, demoSeq++, now);
    }
#else
    monitor.sampleLink(Serial.isPlugged(), now);
    // Cap per-loop work so a serial flood cannot starve the display or the button.
    for (int read = 0; read < 128 && Serial.available() > 0; ++read) {
        const int byte = Serial.read();
        if (byte >= 0) monitor.feed(static_cast<uint8_t>(byte), now);
    }
#endif
    const auto led = monitor.led(now);
    if (led != displayedLed) {
        setLed(led);
        displayedLed = led;
    }
    if (startup && now - started >= startupMs) startup = false;
    if (panel.ready(now) && now - lastFrame >= 45) {
        lastFrame = now;
        if (startup) renderStartup(frame, now - started, demo);
        else renderPage(frame, page, monitor, now, demo);
        if (firstFrame || frame.pixels != displayed.pixels) {
            panel.present(frame);
            displayed = frame;
            firstFrame = false;
        }
    }
    vTaskDelay(1);
}

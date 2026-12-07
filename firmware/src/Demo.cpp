#include "Demo.h"

#include <cinttypes>
#include <cstdio>

namespace mini {

void feedDemo(Monitor& monitor, uint32_t seq, uint32_t now) {
    char line[768];
    const unsigned step = seq % 20;
    const bool warning = (seq / 20) % 2 == 0;
    const int size = std::snprintf(line, sizeof(line),
        R"({"v":1,"session":"mini_demo","seq":%)" PRIu32
        R"(,"system":{"host":"parrot-demo","cpu_pct":%u,"ram_pct":%u})"
        R"(,"wlan":{"adapter":"wlan0","actual":{"mode":"managed","channel":%u,"metric":100,"role":"primary"},)"
        R"("desired":{"mode":"managed","channel":36,"metric":100,"role":"primary"},"rx_bps":%u,"tx_bps":%u})"
        R"(,"sdr":{"present":true,"stream":"running","rx":true,"tx":null})"
        R"(,"usb":{"name":"MIXU CYBERLINK MINI","online":true,"speed_kbps":12000})"
        R"(,"bt":{"adapters":["hci0","hci1"],"connected":true,"active":null})"
        R"(,"alerts":{"hardware_fault":%s}})",
        seq, 34 + step, 64 + step / 4, warning ? 44u : 36u,
        720000 + step * 40000, 115000 + step * 15000, warning ? "true" : "false");
    if (size <= 0 || static_cast<size_t>(size) >= sizeof(line)) return;
    monitor.setUsb(true);
    for (int i = 0; i < size; ++i) monitor.feed(line[i], now);
    monitor.feed('\n', now);
}

}

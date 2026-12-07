#include "Display.h"

#include <algorithm>
#include <cinttypes>
#include <cstdio>
#include <cstring>

namespace mini {
namespace {

constexpr uint16_t rgb(unsigned r, unsigned g, unsigned b) {
    return ((r & 248) << 8) | ((g & 252) << 3) | (b >> 3);
}
constexpr uint16_t black = 0, cyan = rgb(0, 245, 255), lime = rgb(172, 255, 54),
                   magenta = rgb(255, 54, 194), orange = rgb(255, 157, 41),
                   red = rgb(255, 72, 81), white = rgb(238, 249, 253),
                   muted = rgb(125, 165, 176), grid = rgb(23, 49, 56);
constexpr const char* unknown = "UNKNOWN";

// 5x7 column bitmap, ASCII space through underscore. Lowercase uses uppercase.
constexpr uint8_t font[][5] = {
    {0,0,0,0,0},{0,0,95,0,0},{0,7,0,7,0},{20,127,20,127,20},
    {36,42,127,42,18},{35,19,8,100,98},{54,73,85,34,80},{0,5,3,0,0},
    {0,28,34,65,0},{0,65,34,28,0},{20,8,62,8,20},{8,8,62,8,8},
    {0,80,48,0,0},{8,8,8,8,8},{0,96,96,0,0},{32,16,8,4,2},
    {62,81,73,69,62},{0,66,127,64,0},{66,97,81,73,70},{33,65,69,75,49},
    {24,20,18,127,16},{39,69,69,69,57},{60,74,73,73,48},{1,113,9,5,3},
    {54,73,73,73,54},{6,73,73,41,30},{0,54,54,0,0},{0,86,54,0,0},
    {8,20,34,65,0},{20,20,20,20,20},{0,65,34,20,8},{2,1,81,9,6},
    {50,73,121,65,62},{126,17,17,17,126},{127,73,73,73,54},{62,65,65,65,34},
    {127,65,65,34,28},{127,73,73,73,65},{127,9,9,9,1},{62,65,73,73,122},
    {127,8,8,8,127},{0,65,127,65,0},{32,64,65,63,1},{127,8,20,34,65},
    {127,64,64,64,64},{127,2,12,2,127},{127,4,8,16,127},{62,65,65,65,62},
    {127,9,9,9,6},{62,65,81,33,94},{127,9,25,41,70},{70,73,73,73,49},
    {1,1,127,1,1},{63,64,64,64,63},{31,32,64,32,31},{63,64,56,64,63},
    {99,20,8,20,99},{7,8,112,8,7},{97,81,73,69,67},{0,127,65,65,0},
    {2,4,8,16,32},{0,65,65,127,0},{4,2,1,2,4},{64,64,64,64,64},
};

constexpr const char* headings[] = {"M1 SYSTEM", "M2 WLAN", "M3 SDR", "M4 USB", "M5 BLUETOOTH", "M6 ALERT CENTER"};

int textX(const char* value, int right = 155) {
    return right - static_cast<int>(std::strlen(value)) * 6 + 1;
}

void right(Frame& f, int y, const char* value, uint16_t color = white, int edge = 155) {
    f.text(textX(value, edge), y, value, color);
}

void center(Frame& f, int y, const char* value, uint16_t color) {
    f.text((screenWidth - static_cast<int>(std::strlen(value)) * 6 + 1) / 2, y, value, color);
}

void row(Frame& f, int y, const char* key, const char* value, uint16_t color = white) {
    f.text(5, y, key, muted);
    right(f, y, value, color);
}

const char* label(const Label& value) { return value[0] ? value.data() : unknown; }

const char* yesNo(std::optional<bool> state, const char* yes, const char* no) {
    return !state ? unknown : *state ? yes : no;
}

const char* linkText(Link link) {
    switch (link) {
    case Link::Connected: return "ONLINE";
    case Link::Disconnected: return "OFFLINE";
    case Link::Lost: return "LOST";
    case Link::Unknown: return unknown;
    }
    return unknown;
}

const char* freshnessText(Freshness state) {
    switch (state) {
    case Freshness::Waiting: return "WAITING";
    case Freshness::Current: return "CURRENT";
    case Freshness::Stale: return "STALE";
    case Freshness::Offline: return "HOST OFFLINE";
    }
    return unknown;
}

void footer(Frame& f, const char* value, uint16_t color) {
    f.box(0, 69, 160, 1, grid);
    f.text(5, 72, value, color, 25);
}

void percent(Frame& f, int y, const char* key, std::optional<uint8_t> value) {
    char text[8];
    if (!value) {
        row(f, y, key, unknown, muted);
        return;
    }
    std::snprintf(text, sizeof(text), "%u%%", static_cast<unsigned>(*value));
    row(f, y, key, text, lime);
    f.box(43, y + 2, 78, 3, grid);
    f.box(43, y + 2, static_cast<int>(*value) * 78 / 100, 3, lime);
}

void rate(Frame& f, int y, const char* key, std::optional<uint32_t> bps, uint16_t color, uint32_t time) {
    char value[22];
    if (!bps) {
        row(f, y, key, unknown, muted);
        return;
    }
    const uint32_t scale = *bps >= 1000000 ? 1000000 : 1000;
    if (*bps < 1000) std::snprintf(value, sizeof(value), "%" PRIu32 " B/s", *bps);
    else std::snprintf(value, sizeof(value), "%" PRIu32 ".%" PRIu32 " %cB/s",
                       *bps / scale, (*bps % scale) / (scale / 10), scale == 1000 ? 'K' : 'M');
    row(f, y, key, value, color);
    const int segments = *bps ? std::min<uint32_t>(10, 1 + *bps / 100000u) : 0;
    const int pulse = segments ? (time / 90) % segments : -1;
    for (int i = 0; i < 10; ++i) {
        f.box(23 + i * 6, y + 1, 4, 5, i == pulse ? white : i < segments ? color : grid);
    }
}

void wifi(Frame& f, const Telemetry& d, uint32_t now, Freshness state) {
    const auto& route = d.actual;
    const auto diff = mismatch(route, d.desired);
    const char* role = !route.role ? unknown : *route.role == Role::Primary ? "PRIMARY" : "BACKUP";
    const char* mode = !route.mode ? unknown : *route.mode == WifiMode::Managed ? "MANAGED" : "MONITOR";
    f.text(5, 17, label(d.adapter), white, 16);
    right(f, 17, role, cyan);
    f.text(5, 27, mode, white);
    char line[24];
    if (route.channel) std::snprintf(line, sizeof(line), "CH %u", static_cast<unsigned>(*route.channel));
    else std::snprintf(line, sizeof(line), "CH %s", unknown);
    right(f, 27, line);
    if (route.metric) std::snprintf(line, sizeof(line), "%" PRIu32, *route.metric);
    row(f, 37, "METRIC", route.metric ? line : unknown);
    rate(f, 48, "RX", d.rx, lime, now);
    rate(f, 59, "TX", d.tx, magenta, now);
    if (state != Freshness::Current) footer(f, freshnessText(state), orange);
    else if (!diff) footer(f, "SOLL/IST: UNKNOWN", muted);
    else if (*diff) footer(f, "SOLL/IST: ABWEICHUNG", red);
    else footer(f, "SOLL/IST: OK", lime);
}

void alerts(Frame& f, const Telemetry& d, Freshness state, Link link) {
    bool any = false;
    int y = 18;
    const auto push = [&](const char* title, uint16_t color) {
        f.box(5, y, 2, 7, color);
        f.text(12, y, title, color);
        y += 11;
        any = true;
    };
    if (link == Link::Lost) push("USB CONNECTION LOST", red);
    if (state == Freshness::Current && fault(d)) push("HARDWARE FAULT", red);
    if (state == Freshness::Current && mismatch(d.actual, d.desired) == true) push("SOLL/IST ABWEICHUNG", red);
    if (state == Freshness::Stale || state == Freshness::Offline) push("TELEMETRY STALE", orange);
    if (state == Freshness::Offline) push("HOST OFFLINE", red);
    if (!any) f.text(5, 23, state == Freshness::Current ? "NO REPORTED ALERTS" : "WAITING FOR HOST", muted);
    footer(f, freshnessText(state), state == Freshness::Current ? cyan : orange);
}

}

void Frame::box(int x, int y, int width, int height, uint16_t color) {
    const int top = std::max(y, 0), bottom = std::min(y + height, screenHeight);
    const int left = std::max(x, 0), rightEdge = std::min(x + width, screenWidth);
    if (left >= rightEdge) return;
    for (int row = top; row < bottom; ++row) {
        auto start = pixels.begin() + row * screenWidth;
        std::fill(start + left, start + rightEdge, color);
    }
}

void Frame::text(int x, int y, const char* value, uint16_t color, int maxChars) {
    for (int i = 0; i < maxChars && value[i]; ++i) {
        char ch = value[i];
        if (ch >= 'a' && ch <= 'z') ch -= 'a' - 'A';
        if (ch < ' ' || ch > '_') ch = '?';
        for (int col = 0; col < 5; ++col) {
            for (int row = 0; row < 7; ++row) {
                if (font[ch - ' '][col] & (1 << row)) box(x + i * 6 + col, y + row, 1, 1, color);
            }
        }
    }
}

void renderStartup(Frame& f, uint32_t age, bool demo) {
    f.pixels.fill(black);
    f.box(0, 0, 160, 1, grid);
    if (demo) right(f, 4, "DEMO", orange);
    f.box(58, 8, 44, 1, grid);
    f.box(58, 37, 44, 1, grid);
    f.box(58, 8, 1, 30, grid);
    f.box(101, 8, 1, 30, grid);
    const int reveal = std::min<uint32_t>(26, age / 27u);
    for (int i = 0; i < reveal; ++i) {
        const uint16_t color = i + 2 >= reveal && reveal < 26 ? white : cyan;
        f.box(66 + i, 14 + std::min(i, 25 - i), 3, 3, color);
    }
    f.box(66, 14, 3, std::min<uint32_t>(17, age / 20u), cyan);
    f.box(91, 14, 3, std::min<uint32_t>(17, age > 380 ? (age - 380) / 20u : 0u), cyan);
    center(f, 45, "MIXU CYBERLINK MINI", white);
    center(f, 57, "V1.0 PROFESSIONAL", cyan);
    f.box(32, 73, 96, 2, grid);
    f.box(32, 73, std::min(age, startupMs) * 96 / startupMs, 2, cyan);
}

void renderPage(Frame& f, Page page, const Monitor& monitor, uint32_t now, bool demo) {
    f.pixels.fill(black);
    const auto state = monitor.freshness(now);
    const auto link = monitor.link();
    const auto* data = monitor.current(now);
    static const Telemetry empty;
    const auto& d = data ? *data : empty;
    const uint16_t status = state == Freshness::Current ? cyan : state == Freshness::Offline ? red : orange;
    f.box(0, 0, 160, 1, cyan);
    f.box(0, 13, 160, 1, grid);
    f.text(5, 4, headings[static_cast<unsigned>(page)], cyan);
    if (demo) right(f, 4, "DEMO", orange);
    else {
        static constexpr uint16_t indicators[] = {black, cyan, lime, magenta, orange, red, white};
        f.box(151, 5, 4, 4, indicators[static_cast<unsigned>(monitor.led(now))]);
    }

    switch (page) {
    case Page::System: {
        f.text(5, 18, "HOST", muted);
        f.text(36, 18, label(d.hostname), white, 20);
        percent(f, 30, "CPU", d.cpu);
        percent(f, 42, "RAM", d.ram);
        const char* host = unknown;
        if (state == Freshness::Offline) host = "OFFLINE";
        else if (link == Link::Lost) host = "LOST";
        else if (monitor.hasReceived() && !monitor.interrupted()) host = "ONLINE";
        row(f, 55, "HOST LINK", host, link == Link::Lost ? red : status);
        footer(f, freshnessText(state), status);
        break;
    }
    case Page::Wifi:
        wifi(f, d, now, state);
        break;
    case Page::Sdr: {
        row(f, 18, "HARDWARE", yesNo(d.sdrPresent, "DETECTED", "NOT FOUND"));
        const char* stream = unknown;
        if (d.sdrStream) {
            static constexpr const char* names[] = {"IDLE", "RUNNING", "ERROR"};
            stream = names[static_cast<unsigned>(*d.sdrStream)];
        }
        row(f, 30, "STREAM", stream, d.sdrStream == Stream::Error ? red : white);
        row(f, 42, "RX", yesNo(d.sdrRx, "ACTIVE", "IDLE"), d.sdrRx == true ? lime : white);
        row(f, 54, "TX", yesNo(d.sdrTx, "ACTIVE", "IDLE"), d.sdrTx == true ? magenta : white);
        footer(f, freshnessText(state), status);
        break;
    }
    case Page::Usb: {
        f.text(5, 18, label(d.usbName), white, 25);
        char speed[24];
        if (d.usbKbps && *d.usbKbps % 1000 == 0) std::snprintf(speed, sizeof(speed), "%" PRIu32 " MBIT/S", *d.usbKbps / 1000);
        else if (d.usbKbps) std::snprintf(speed, sizeof(speed), "%" PRIu32 " KBIT/S", *d.usbKbps);
        row(f, 30, "SPEED", d.usbKbps ? speed : unknown);
        row(f, 42, "DEVICE", yesNo(d.usbOnline, "ONLINE", "OFFLINE"), d.usbOnline == false ? red : white);
        row(f, 54, "NATIVE USB", linkText(link), link == Link::Lost ? red : cyan);
        footer(f, freshnessText(state), status);
        break;
    }
    case Page::Bluetooth: {
        char count[16];
        if (d.btCount) std::snprintf(count, sizeof(count), "%u", static_cast<unsigned>(*d.btCount));
        row(f, 18, "ADAPTERS", d.btCount ? count : unknown);
        if (d.btCount && *d.btCount) {
            const auto idx = (now / 1800) % *d.btCount;
            f.text(5, 30, d.btAdapters[idx].data(), white, 21);
            std::snprintf(count, sizeof(count), "%u/%u", static_cast<unsigned>(idx + 1), static_cast<unsigned>(*d.btCount));
            right(f, 30, count, muted);
        }
        row(f, 42, "LINK", yesNo(d.btConnected, "CONNECTED", "OFFLINE"));
        row(f, 54, "ACTIVITY", yesNo(d.btActive, "ACTIVE", "IDLE"), d.btActive == true ? lime : white);
        footer(f, freshnessText(state), status);
        break;
    }
    case Page::Alerts:
        alerts(f, d, state, link);
        break;
    }
}

}

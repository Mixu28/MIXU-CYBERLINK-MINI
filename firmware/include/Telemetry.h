#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace mini {

using Label = std::array<char, 32>;
enum class WifiMode { Managed, Monitor };
enum class Role { Primary, Backup };
enum class Stream { Idle, Running, Error };
enum class Freshness { Waiting, Current, Stale, Offline };
enum class Link { Unknown, Disconnected, Connected, Lost };
enum class Led { Off, Cyan, Green, Magenta, Orange, Red, White };
enum class Page { System, Wifi, Sdr, Usb, Bluetooth, Alerts };

struct Route {
    std::optional<WifiMode> mode;
    std::optional<uint16_t> channel;
    std::optional<uint32_t> metric;
    std::optional<Role> role;
};

struct Telemetry {
    Label session{};
    uint32_t seq{};
    Label hostname{};
    std::optional<uint8_t> cpu, ram;
    Label adapter{};
    Route actual, desired;
    std::optional<uint32_t> rx, tx;
    std::optional<bool> sdrPresent, sdrRx, sdrTx;
    std::optional<Stream> sdrStream;
    Label usbName{};
    std::optional<bool> usbOnline;
    std::optional<uint32_t> usbKbps;
    std::optional<uint8_t> btCount;
    std::array<Label, 4> btAdapters{};
    std::optional<bool> btConnected, btActive;
    std::optional<bool> hardwareFault;
};

constexpr uint32_t staleMs = 2000;
constexpr uint32_t offlineMs = 5000;
constexpr size_t maxLine = 1024;
bool parseTelemetry(const char* line, size_t length, Telemetry& output);
std::optional<bool> mismatch(const Route& actual, const Route& desired);
bool fault(const Telemetry& data);

class Monitor {
public:
    explicit Monitor(uint32_t start = 0) : last_(start) {}
    bool feed(uint8_t byte, uint32_t now);
    void tick(uint32_t now);
    void setUsb(bool connected);
    void sampleLink(bool connected, uint32_t now);
    Freshness freshness(uint32_t now) const;
    Link link() const { return link_; }
    bool hasReceived() const { return seen_; }
    bool interrupted() const { return interrupted_; }
    const Telemetry* current(uint32_t now) const;
    Led led(uint32_t now) const;

private:
    uint32_t last_;
    bool seen_ = false, discard_ = false, interrupted_ = false, expired_ = false;
    size_t length_ = 0;
    Link link_ = Link::Unknown;
    bool usbCandidate_ = false;
    uint32_t usbChanged_ = 0;
    std::array<char, maxLine + 1> line_{};
    Telemetry latest_{};
};

class Button {
public:
    Page update(bool down, uint32_t now);
    Page page() const { return page_; }

private:
    bool raw_ = false, stable_ = false, longSent_ = false;
    uint32_t changed_ = 0, pressed_ = 0;
    Page page_ = Page::System;
};

}

#include "Telemetry.h"

#include <ArduinoJson.h>
#include <cstring>

namespace mini {
namespace {

// ArduinoJson handles values. This scanner enforces complete, unambiguous JSON
// framing before decoding, including the restricted ASCII property names.
class JsonSyntax {
public:
    JsonSyntax(const char* line, size_t length) : p_(line), end_(line + length) {}
    bool valid() {
        space();
        if (peek() != '{' || !value(0)) return false;
        space();
        return p_ == end_;
    }

private:
    char peek() const { return p_ == end_ ? '\0' : *p_; }
    bool take(char c) {
        if (p_ == end_ || *p_ != c) return false;
        ++p_;
        return true;
    }
    void space() { while (take(' ') || take('\t') || take('\r')) {} }
    static bool digit(char c) { return c >= '0' && c <= '9'; }
    static bool hex(char c) {
        return digit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
    }
    bool literal(const char* word) {
        while (*word) if (!take(*word++)) return false;
        return true;
    }
    bool string(bool key) {
        if (!take('"')) return false;
        const char* start = p_;
        while (p_ != end_ && peek() != '"') {
            const auto c = static_cast<unsigned char>(*p_++);
            if (c < 32 || c > 126) return false;
            if (key && !(digit(c) || c == '_' || (c >= 'a' && c <= 'z'))) return false;
            if (c != '\\') continue;
            if (take('u')) {
                for (int i = 0; i < 4; ++i) {
                    if (!hex(peek())) return false;
                    ++p_;
                }
            } else {
                if (p_ == end_ || !std::strchr("\"\\/bfnrt", *p_) || !*p_) return false;
                ++p_;
            }
        }
        if (key && (p_ == start || p_ - start > 31)) return false;
        return take('"');
    }
    bool number() {
        take('-');
        if (!take('0')) {
            if (!digit(peek())) return false;
            while (digit(peek())) ++p_;
        }
        if (take('.')) {
            if (!digit(peek())) return false;
            while (digit(peek())) ++p_;
        }
        if (take('e') || take('E')) {
            if (!take('+')) take('-');
            if (!digit(peek())) return false;
            while (digit(peek())) ++p_;
        }
        return true;
    }
    bool collection(unsigned depth, bool object) {
        if (depth >= 5) return false;
        ++p_;
        const char close = object ? '}' : ']';
        space();
        if (take(close)) return true;
        struct Key { const char* start; size_t length; };
        Key keys[16];
        size_t count = 0;
        do {
            space();
            if (count == 16) return false;
            if (object) {
                const char* start = p_;
                if (!string(true)) return false;
                const size_t length = p_ - start;
                for (size_t i = 0; i < count; ++i) {
                    if (keys[i].length == length && !std::memcmp(keys[i].start, start, length)) return false;
                }
                keys[count] = {start, length};
                space();
                if (!take(':')) return false;
            }
            ++count;
            if (!value(depth + 1)) return false;
            space();
        } while (take(','));
        return take(close);
    }
    bool value(unsigned depth) {
        space();
        switch (peek()) {
        case '{': return collection(depth, true);
        case '[': return collection(depth, false);
        case '"': return string(false);
        case 't': return literal("true");
        case 'f': return literal("false");
        case 'n': return literal("null");
        default: return number();
        }
    }
    const char* p_;
    const char* end_;
};

using Value = JsonVariantConst;

template <typename T>
bool scalar(Value value, std::optional<T>& target, T min, T max) {
    if (value.isNull()) return true;
    if (!value.is<T>()) return false;
    const T parsed = value.as<T>();
    if (parsed < min || parsed > max) return false;
    target = parsed;
    return true;
}

bool flag(Value value, std::optional<bool>& target) {
    return scalar(value, target, false, true);
}

bool label(Value value, Label& target) {
    if (value.isNull()) return true;
    if (!value.is<JsonString>()) return false;
    const auto text = value.as<JsonString>();
    if (!text.size() || text.size() >= target.size()) return false;
    for (size_t i = 0; i < text.size(); ++i) {
        const unsigned char c = text.c_str()[i];
        if (c < 32 || c > 126) return false;
    }
    std::memcpy(target.data(), text.c_str(), text.size());
    return true;
}

template <typename T, size_t N>
bool enumeration(Value value, std::optional<T>& target, const char* const (&names)[N]) {
    if (value.isNull()) return true;
    if (!value.is<JsonString>()) return false;
    const auto text = value.as<JsonString>();
    for (size_t i = 0; i < N; ++i) {
        if (text.size() == std::strlen(names[i]) && !std::memcmp(text.c_str(), names[i], text.size())) {
            target = static_cast<T>(i);
            return true;
        }
    }
    return false;
}

bool optionalObject(Value value) { return value.isNull() || value.is<JsonObjectConst>(); }

bool route(Value value, Route& out) {
    static constexpr const char* modes[] = {"managed", "monitor"};
    static constexpr const char* roles[] = {"primary", "backup"};
    return optionalObject(value) &&
           enumeration(value["mode"], out.mode, modes) &&
           scalar<uint16_t>(value["channel"], out.channel, 1, 233) &&
           scalar<uint32_t>(value["metric"], out.metric, 0, UINT32_MAX) &&
           enumeration(value["role"], out.role, roles);
}

bool adapters(Value value, Telemetry& out) {
    if (value.isNull()) return true;
    if (!value.is<JsonArrayConst>()) return false;
    const auto list = value.as<JsonArrayConst>();
    if (list.size() > out.btAdapters.size()) return false;
    size_t i = 0;
    for (Value name : list) {
        if (name.isNull() || !label(name, out.btAdapters[i++])) return false;
    }
    out.btCount = list.size();
    return true;
}

}

bool parseTelemetry(const char* line, size_t length, Telemetry& output) {
    if (!line || length == 0 || length > maxLine || !JsonSyntax(line, length).valid()) return false;
    JsonDocument message;
    if (deserializeJson(message, line, length, DeserializationOption::NestingLimit(5))) return false;
    const auto system = message["system"].as<JsonObjectConst>();
    Telemetry next;
    if (!message["v"].is<uint8_t>() || message["v"].as<uint8_t>() != 1 ||
        !message["seq"].is<uint32_t>() || system.isNull() ||
        !label(message["session"], next.session) || !next.session[0] ||
        std::strspn(next.session.data(), "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-") !=
            std::strlen(next.session.data())) return false;
    next.seq = message["seq"].as<uint32_t>();
    const Value wlan = message["wlan"], sdr = message["sdr"], usb = message["usb"],
                bt = message["bt"], alerts = message["alerts"];
    static constexpr const char* streams[] = {"idle", "running", "error"};
    if (!optionalObject(wlan) || !optionalObject(sdr) || !optionalObject(usb) ||
        !optionalObject(bt) || !optionalObject(alerts) ||
        !label(system["host"], next.hostname) ||
        !scalar<uint8_t>(system["cpu_pct"], next.cpu, 0, 100) ||
        !scalar<uint8_t>(system["ram_pct"], next.ram, 0, 100) ||
        !label(wlan["adapter"], next.adapter) ||
        !route(wlan["actual"], next.actual) || !route(wlan["desired"], next.desired) ||
        !scalar<uint32_t>(wlan["rx_bps"], next.rx, 0, UINT32_MAX) ||
        !scalar<uint32_t>(wlan["tx_bps"], next.tx, 0, UINT32_MAX) ||
        !flag(sdr["present"], next.sdrPresent) || !flag(sdr["rx"], next.sdrRx) ||
        !flag(sdr["tx"], next.sdrTx) || !enumeration(sdr["stream"], next.sdrStream, streams) ||
        !label(usb["name"], next.usbName) || !flag(usb["online"], next.usbOnline) ||
        !scalar<uint32_t>(usb["speed_kbps"], next.usbKbps, 1, UINT32_MAX) ||
        !adapters(bt["adapters"], next) || !flag(bt["connected"], next.btConnected) ||
        !flag(bt["active"], next.btActive) || !flag(alerts["hardware_fault"], next.hardwareFault)) return false;
    output = next;
    return true;
}

std::optional<bool> mismatch(const Route& actual, const Route& desired) {
    bool compared = false, different = false, missing = false;
    const auto compare = [&](const auto& observed, const auto& wanted) {
        if (!wanted) return;
        if (observed) {
            compared = true;
            different |= *observed != *wanted;
        } else {
            missing = true;
        }
    };
    compare(actual.mode, desired.mode);
    compare(actual.channel, desired.channel);
    compare(actual.metric, desired.metric);
    compare(actual.role, desired.role);
    if (different) return true;
    if (compared && !missing) return false;
    return std::nullopt;
}

bool fault(const Telemetry& data) {
    return data.hardwareFault == true || data.sdrStream == Stream::Error ||
           data.usbOnline == false;
}

bool Monitor::feed(uint8_t byte, uint32_t now) {
    if (byte != '\n') {
        if (discard_) return false;
        // The extra byte permits a trailing CR for a full-size CRLF frame.
        if (byte == 0 || length_ == line_.size()) discard_ = true;
        else line_[length_++] = static_cast<char>(byte);
        return false;
    }
    size_t payload = length_;
    if (payload && line_[payload - 1] == '\r') --payload;
    const bool parse = !discard_ && payload <= maxLine && link_ != Link::Lost;
    length_ = 0;
    discard_ = false;
    Telemetry next;
    if (!parse || !parseTelemetry(line_.data(), payload, next)) return false;
    if (seen_) {
        if (next.session == latest_.session) {
            const uint32_t advance = next.seq - latest_.seq;
            if (!advance || advance >= 0x80000000u) return false;
        } else if (!expired_ && now - last_ < offlineMs && !interrupted_) {
            return false;
        }
    }
    last_ = now;
    seen_ = true;
    interrupted_ = false;
    expired_ = false;
    latest_ = next;
    return true;
}

void Monitor::tick(uint32_t now) {
    // Keep an expired session offline through a complete millis() cycle.
    if (now - last_ >= offlineMs) expired_ = true;
}

void Monitor::setUsb(bool connected) {
    if (connected) {
        link_ = Link::Connected;
    } else if (link_ == Link::Connected) {
        link_ = Link::Lost;
        interrupted_ = true;
        length_ = 0;
        discard_ = false;
    } else if (link_ == Link::Unknown) {
        link_ = Link::Disconnected;
    }
}

void Monitor::sampleLink(bool connected, uint32_t now) {
    if (usbCandidate_ != connected) {
        usbCandidate_ = connected;
        usbChanged_ = now;
    } else if (now - usbChanged_ >= 120) {
        setUsb(connected);
    }
}

Freshness Monitor::freshness(uint32_t now) const {
    const uint32_t age = now - last_;
    if (expired_ || age >= offlineMs) return Freshness::Offline;
    if (age >= staleMs || interrupted_) return Freshness::Stale;
    return seen_ ? Freshness::Current : Freshness::Waiting;
}

const Telemetry* Monitor::current(uint32_t now) const {
    return freshness(now) == Freshness::Current ? &latest_ : nullptr;
}

Led Monitor::led(uint32_t now) const {
    if (link_ == Link::Lost) return Led::Red;
    const auto* data = current(now);
    if (!data) return now / 250 % 2 == 0 ? Led::White : Led::Off;
    if (fault(*data) || mismatch(data->actual, data->desired) == true) return Led::Red;
    const bool rx = data->rx.value_or(0) > 0 || data->sdrRx == true;
    const bool tx = data->tx.value_or(0) > 0 || data->sdrTx == true;
    if (rx && tx) return Led::Orange;
    if (rx) return Led::Green;
    if (tx) return Led::Magenta;
    return Led::Cyan;
}

Page Button::update(bool down, uint32_t now) {
    if (down != raw_) {
        raw_ = down;
        changed_ = now;
    }
    if (raw_ != stable_ && now - changed_ >= 25) {
        stable_ = raw_;
        if (stable_) {
            pressed_ = changed_;
            longSent_ = false;
        } else if (!longSent_) {
            if (changed_ - pressed_ >= 650) page_ = Page::System;
            else page_ = static_cast<Page>((static_cast<unsigned>(page_) + 1) % 6);
        }
    }
    if (raw_ && stable_ && !longSent_ && now - pressed_ >= 650) {
        page_ = Page::System;
        longSent_ = true;
    }
    return page_;
}

}

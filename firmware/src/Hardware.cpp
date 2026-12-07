#include "Hardware.h"
#include "Board.h"

#include <Arduino.h>
#include <SPI.h>

namespace mini {
namespace {

SPIClass lcd(FSPI);
const SPISettings lcdSettings(32000000, MSBFIRST, SPI_MODE0);

void command(uint8_t code, const uint8_t* data = nullptr, size_t count = 0) {
    digitalWrite(board::lcdDataCommand, LOW);
    lcd.write(code);
    if (count) {
        digitalWrite(board::lcdDataCommand, HIGH);
        lcd.writeBytes(data, count);
    }
}

void beginTransfer() {
    lcd.beginTransaction(lcdSettings);
    digitalWrite(board::lcdSelect, LOW);
}

void endTransfer() {
    digitalWrite(board::lcdSelect, HIGH);
    lcd.endTransaction();
}

// ST7735 register values and landscape offsets from LILYGO's T-Dongle-S3 LCD example.
struct Command {
    uint8_t code, size;
    uint8_t bytes[16];
};
constexpr Command panelSettings[] = {
    {0xB1, 3, {0x05, 0x3A, 0x3A}}, {0xB2, 3, {0x05, 0x3A, 0x3A}},
    {0xB3, 6, {0x05, 0x3A, 0x3A, 0x05, 0x3A, 0x3A}}, {0xB4, 1, {0x03}},
    {0xC0, 3, {0x62, 0x02, 0x04}}, {0xC1, 1, {0xC0}}, {0xC2, 2, {0x0D, 0x00}},
    {0xC3, 2, {0x8D, 0x6A}}, {0xC4, 2, {0x8D, 0xEE}}, {0xC5, 1, {0x0E}},
    {0x21, 0, {}}, {0x3A, 1, {0x05}}, {0x36, 1, {0xA8}},
    {0xE0, 16, {0x10,0x0E,0x02,0x03,0x0E,0x07,0x02,0x07,0x0A,0x12,0x27,0x37,0x00,0x0D,0x0E,0x10}},
    {0xE1, 16, {0x10,0x0E,0x03,0x03,0x0F,0x06,0x02,0x08,0x0A,0x13,0x26,0x36,0x00,0x0D,0x0E,0x10}},
    {0x13, 0, {}},
};

struct Rgb { uint8_t r, g, b; };
constexpr Rgb ledColors[] = {
    {0, 0, 0}, {0, 240, 255}, {60, 255, 0}, {255, 0, 190},
    {255, 115, 0}, {255, 0, 0}, {255, 255, 255},
};

}

void Panel::begin(uint32_t now) {
    pinMode(board::lcdBacklight, OUTPUT);
    digitalWrite(board::lcdBacklight, HIGH);
    pinMode(board::lcdSelect, OUTPUT);
    digitalWrite(board::lcdSelect, HIGH);
    pinMode(board::lcdReset, OUTPUT);
    digitalWrite(board::lcdReset, LOW);
    pinMode(board::lcdDataCommand, OUTPUT);
    lcd.begin(board::lcdClock, -1, board::lcdMosi, board::lcdSelect);
    changed_ = now;
    stage_ = 0;
}

bool Panel::ready(uint32_t now) {
    const auto age = now - changed_;
    switch (stage_) {
    case 0:
        if (age < 12) return false;
        digitalWrite(board::lcdReset, HIGH);
        break;
    case 1:
        if (age < 120) return false;
        beginTransfer();
        command(0x11); // Sleep out
        endTransfer();
        break;
    case 2:
        if (age < 120) return false;
        beginTransfer();
        for (const auto& reg : panelSettings) command(reg.code, reg.bytes, reg.size);
        command(0x29); // Display on
        endTransfer();
        break;
    case 3:
        if (age < 20) return false;
        break;
    default:
        return true;
    }
    ++stage_;
    changed_ = now;
    return stage_ == 4;
}

void Panel::present(const Frame& frame) {
    constexpr uint8_t x = 1, y = 26;
    constexpr uint8_t columns[] = {0, x, 0, x + screenWidth - 1};
    constexpr uint8_t rows[] = {0, y, 0, y + screenHeight - 1};
    beginTransfer();
    command(0x2A, columns, sizeof(columns)); // CASET
    command(0x2B, rows, sizeof(rows)); // RASET
    command(0x2C); // RAMWR
    digitalWrite(board::lcdDataCommand, HIGH);
    lcd.writePixels(frame.pixels.data(), sizeof(frame.pixels));
    endTransfer();
    digitalWrite(board::lcdBacklight, LOW);
}

void beginLed() {
    pinMode(board::ledClock, OUTPUT);
    pinMode(board::ledData, OUTPUT);
    digitalWrite(board::ledClock, LOW);
    digitalWrite(board::ledData, LOW);
    setLed(Led::Off);
}

void setLed(Led color) {
    const auto rgb = ledColors[static_cast<unsigned>(color)];
    const uint8_t bytes[] = {0,0,0,0, 0xE5,rgb.b,rgb.g,rgb.r, 0xFF,0xFF,0xFF,0xFF};
    for (uint8_t byte : bytes) shiftOut(board::ledData, board::ledClock, MSBFIRST, byte);
}

}

#pragma once

namespace mini::board {
constexpr int lcdReset = 1;
constexpr int lcdDataCommand = 2;
constexpr int lcdMosi = 3;
constexpr int lcdSelect = 4;
constexpr int lcdClock = 5;
constexpr int lcdBacklight = 38;
constexpr int button = 0;
constexpr int ledClock = 39;
constexpr int ledData = 40;
// GPIO19 (D-) and GPIO20 (D+) belong to the native USB peripheral.
}

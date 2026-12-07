#pragma once

#include "Telemetry.h"

namespace mini {

constexpr int screenWidth = 160;
constexpr int screenHeight = 80;
constexpr uint32_t startupMs = 1600;

struct Frame {
    std::array<uint16_t, screenWidth * screenHeight> pixels{};
    void box(int x, int y, int width, int height, uint16_t color);
    void text(int x, int y, const char* text, uint16_t color, int maxChars = 26);
};

void renderStartup(Frame& frame, uint32_t age, bool demo);
void renderPage(Frame& frame, Page page, const Monitor& monitor, uint32_t now, bool demo);

}

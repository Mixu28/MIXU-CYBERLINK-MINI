#pragma once

#include "Display.h"

namespace mini {

class Panel {
public:
    void begin(uint32_t now);
    bool ready(uint32_t now);
    void present(const Frame& frame);

private:
    uint32_t changed_ = 0;
    unsigned stage_ = 0;
};

void beginLed();
void setLed(Led color);

}

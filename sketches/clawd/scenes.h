// Drawing Clawd's states ("pure pixel" style, working = "typing").
#pragma once
#include <Arduino.h>

void bootSplash();          // boot logo, drawn straight to the screen
void render(uint32_t now);  // draws the current frame into fb

// Color swatches to match the background orange to the PLA.
extern const uint32_t SWATCHES[9];

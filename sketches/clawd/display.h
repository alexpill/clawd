// Screen: setup, in-memory frame, backlight and colors.
#pragma once
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>

extern Adafruit_ST7789 tft;
extern GFXcanvas16* fb;   // 240x240 frame drawn in memory, then sent in one go

struct Palette {
  uint16_t bg;     // background orange, adjustable to match the PLA
  uint16_t ink;    // eyes
  uint16_t cream;  // bubbles, light text
  uint16_t deep;   // keyboard keys
  uint16_t off;    // empty quota blocks
  uint16_t on;     // filled quota blocks
  uint16_t hot;    // pressed keys, sparkles, quota alert
  uint16_t white;  // "waiting for you" frame
};
extern Palette pal;

uint16_t rgb565(uint32_t rgb);
void displayBegin();
void displayPush();
void paletteRefresh();  // after cfg.bg changes
void applyLight();      // accounts for sleep

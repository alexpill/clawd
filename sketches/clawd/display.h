// Screen: setup, in-memory frame, backlight and colors.
#pragma once
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>

extern Adafruit_ST7789 tft;

// The frame is drawn in memory one band at a time (top half, then bottom half), each band sent
// in one go: a whole 240x240 frame (115 KB) leaves too little memory for Wi-Fi next to BLE.
class Frame : public Adafruit_GFX {
 public:
  Frame(int16_t w, int16_t h);
  bool ok() const { return buf; }
  void band(uint8_t i) { y0 = i * rows; }  // drawing outside the band is dropped
  uint8_t bands() const { return (_height + rows - 1) / rows; }
  void drawPixel(int16_t x, int16_t y, uint16_t c) override;
  void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t c) override;
  void drawFastHLine(int16_t x, int16_t y, int16_t w, uint16_t c) override { fillRect(x, y, w, 1, c); }
  void drawFastVLine(int16_t x, int16_t y, int16_t h, uint16_t c) override { fillRect(x, y, 1, h, c); }
  void fillScreen(uint16_t c) override { fillRect(0, 0, _width, _height, c); }
  void push(Adafruit_ST7789& out);  // sends the current band

 private:
  int16_t rows, y0 = 0;
  uint16_t* buf;
};
extern Frame* fb;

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

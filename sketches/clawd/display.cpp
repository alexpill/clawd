#include "display.h"
#include "config.h"
#include "model.h"
#include "settings.h"
#include <SPI.h>

Adafruit_ST7789 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
Frame* fb = nullptr;

Frame::Frame(int16_t w, int16_t h) : Adafruit_GFX(w, h), rows((h + 1) / 2) {
  buf = (uint16_t*)malloc(w * rows * 2);
}

void Frame::drawPixel(int16_t x, int16_t y, uint16_t c) {
  y -= y0;
  if (x < 0 || y < 0 || x >= _width || y >= rows) return;
  buf[y * _width + x] = c;
}

void Frame::fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t c) {
  int16_t xa = max<int16_t>(x, 0), xb = min<int16_t>(x + w, _width);
  int16_t ya = max<int16_t>(y - y0, 0), yb = min<int16_t>(y + h - y0, rows);
  for (int16_t yy = ya; yy < yb; yy++) {
    uint16_t* row = buf + yy * _width;
    for (int16_t xx = xa; xx < xb; xx++) row[xx] = c;
  }
}

void Frame::push(Adafruit_ST7789& out) {
  out.drawRGBBitmap(0, y0, buf, _width, min<int16_t>(rows, _height - y0));
}
Palette pal;

static int lastDuty = -1;

uint16_t rgb565(uint32_t c) {
  return ((c >> 8) & 0xF800) | ((c >> 5) & 0x07E0) | ((c >> 3) & 0x001F);
}

static uint32_t scale(uint32_t c, float f) {
  uint8_t r = min(255.f, ((c >> 16) & 0xFF) * f);
  uint8_t g = min(255.f, ((c >> 8) & 0xFF) * f);
  uint8_t b = min(255.f, (c & 0xFF) * f);
  return (r << 16) | (g << 8) | b;
}

void paletteRefresh() {
  pal.bg    = rgb565(cfg.bg);
  pal.deep  = rgb565(scale(cfg.bg, 0.82f));
  pal.off   = rgb565(scale(cfg.bg, 0.89f));
  pal.ink   = rgb565(0x17110D);
  pal.on    = rgb565(0x5A2810);
  pal.cream = rgb565(0xF2ECE2);
  pal.hot   = rgb565(0xFFF4E6);
  pal.white = rgb565(0xFFFFFF);
}

void applyLight() {
  uint8_t pct = cfg.light;
  if (model.mood == Mood::Sleep && !model.demo) pct = max<uint8_t>(3, pct / 6);
  // quadratic curve: the eye resolves low levels better
  int duty = pct == 0 ? 0 : max(1, (int)(pct * pct * 255 / 10000));
  if (duty == lastDuty) return;
  lastDuty = duty;
  ledcWrite(PIN_TFT_BL, duty);
}

void displayBegin() {
  paletteRefresh();
  ledcAttach(PIN_TFT_BL, 5000, 8);
  ledcWrite(PIN_TFT_BL, 0);

  SPI.begin(PIN_TFT_SCK, -1, PIN_TFT_MOSI, PIN_TFT_CS);
  tft.init(SCREEN, SCREEN);
  tft.setSPISpeed(40000000);
  tft.setRotation(1);
  tft.fillScreen(pal.bg);

  fb = new Frame(SCREEN, SCREEN);
  if (!fb->ok()) Serial.println("err not enough memory for the frame");
  applyLight();
}

void displayPush() {
  if (fb && fb->ok()) fb->push(tft);
}

#include "display.h"
#include "config.h"
#include "model.h"
#include "settings.h"
#include <SPI.h>

Adafruit_ST7789 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
GFXcanvas16* fb = nullptr;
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
  // courbe quadratique : l'œil perçoit mieux les faibles niveaux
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

  fb = new GFXcanvas16(SCREEN, SCREEN);
  if (!fb || !fb->getBuffer()) Serial.println("err pas assez de memoire pour l'image");
  applyLight();
}

void displayPush() {
  if (fb && fb->getBuffer()) tft.drawRGBBitmap(0, 0, fb->getBuffer(), SCREEN, SCREEN);
}

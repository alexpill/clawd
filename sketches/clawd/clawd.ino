/*
 * Clawd: a desk buddy that shows what Claude Code is doing.
 * ESP32-C3 Super Mini + ST7789 1.54" 240x240 (clawd-mochi wiring).
 *
 * The computer sends text commands (protocol.h) over USB serial at 115200
 * baud or over Bluetooth (ble.h). It has to be paired first (auth.h).
 */
#include "auth.h"
#include "ble.h"
#include "config.h"
#include "display.h"
#include "model.h"
#include "protocol.h"
#include "scenes.h"
#include "settings.h"
#include "touch.h"

static Session usb;
static String serialBuf;
static uint32_t nextFrame = 0;

static void readSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (serialBuf.length()) handleLine(serialBuf, usb, Serial);
      serialBuf = "";
    } else if (serialBuf.length() < 160) {
      serialBuf += c;
    }
  }
}

void setup() {
  Serial.begin(115200);
  Serial.setTxTimeoutMs(0);  // never block when no computer is listening
  usb.usb = true;
  settingsLoad();
  authLoad();
  displayBegin();
  bootSplash();
  bleBegin();
  touchBegin();
  model.moodSince = millis();
  Serial.printf("clawd fw=%s ready %s (free heap %u)\n", FW_VERSION, bleName(), ESP.getFreeHeap());
}

void loop() {
  readSerial();
  bleLoop();
  uint32_t now = millis();
  protocolTick(now);
  touchLoop(now);
  if ((int32_t)(now - nextFrame) >= 0) {
    nextFrame = now + FRAME_MS;
    applyLight();
    for (uint8_t b = 0; fb && b < fb->bands(); b++) {
      fb->band(b);
      render(now);
      displayPush();
    }
  }
}

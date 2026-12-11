/*
 * Clawd : compagnon de bureau qui montre ce que fait Claude Code.
 * ESP32-C3 Super Mini + ST7789 1,54" 240×240 (câblage de clawd-mochi).
 *
 * L'ordinateur envoie des commandes texte (protocol.h), par USB série à
 * 115200 bauds ou en Bluetooth (ble.h). Il faut d'abord l'appairer (auth.h).
 */
#include "auth.h"
#include "ble.h"
#include "config.h"
#include "display.h"
#include "model.h"
#include "protocol.h"
#include "scenes.h"
#include "settings.h"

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
  Serial.setTxTimeoutMs(0);  // ne jamais bloquer si aucun PC n'écoute
  usb.usb = true;
  settingsLoad();
  authLoad();
  displayBegin();
  bootSplash();
  bleBegin();
  model.moodSince = millis();
  Serial.printf("clawd fw=%s pret %s (heap libre %u)\n", FW_VERSION, bleName(), ESP.getFreeHeap());
}

void loop() {
  readSerial();
  bleLoop();
  uint32_t now = millis();
  protocolTick(now);
  if ((int32_t)(now - nextFrame) >= 0) {
    nextFrame = now + FRAME_MS;
    applyLight();
    render(now);
    displayPush();
  }
}

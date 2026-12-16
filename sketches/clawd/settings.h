// Settings kept in flash (NVS): they survive power cuts.
#pragma once
#include <Arduino.h>
#include <Preferences.h>

struct Settings {
  uint8_t  light    = 100;       // brightness, %
  uint32_t bg       = 0xFF6A00;  // background orange, to match the PLA
  uint16_t sleepS   = 90;        // no news from the computer for this long: sleep
  uint16_t doneMin  = 15;        // `done` goes back to `idle` after this long
  bool     quotaBar = true;      // shows the quota bar
  bool     touch    = true;      // feels a hand on its head (Wi-Fi CSI, see touch.h)
};

extern Settings cfg;

Preferences& nvs();
void settingsLoad();
bool settingsSet(const String& key, const String& value, String& err);
void settingsPrint(Print& out);

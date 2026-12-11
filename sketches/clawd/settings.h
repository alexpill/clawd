// Réglages gardés en mémoire (NVS) : ils survivent aux coupures de courant.
#pragma once
#include <Arduino.h>
#include <Preferences.h>

struct Settings {
  uint8_t  light    = 100;       // luminosité, %
  uint32_t bg       = 0xFF6A00;  // orange du fond, à accorder au PLA
  uint16_t sleepS   = 90;        // sans nouvelles du PC pendant ce temps : dodo
  uint16_t doneMin  = 15;        // « fini » repasse en « repos » après ce temps
  bool     quotaBar = true;      // affiche la barre de quota
};

extern Settings cfg;

Preferences& nvs();
void settingsLoad();
bool settingsSet(const String& key, const String& value, String& err);
void settingsPrint(Print& out);

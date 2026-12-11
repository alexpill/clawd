// Clawd's state, independent of how it gets its orders (USB, BLE…).
#pragma once
#include <Arduino.h>

enum class Mood : uint8_t { Idle, Working, Waiting, Done, Sleep };

struct Model {
  Mood     mood         = Mood::Sleep;
  uint32_t moodSince    = 0;      // millis() of the last state change
  int8_t   quota        = -1;     // 5-hour quota in %, -1 = unknown (bar hidden)
  bool     hostSeen     = false;  // a paired computer talked to us recently
  uint32_t lastHost     = 0;
  bool     demo         = false;  // cycles through the states by itself
  uint32_t demoNext     = 0;
  bool     swatches     = false;  // shows the color swatches
  uint32_t welcomeAt    = 0;      // start of the welcome animation (0 = none)
};

extern Model model;

const char* moodName(Mood m);
bool parseMood(const String& s, Mood& out);
void setMood(Mood m);

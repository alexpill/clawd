#include "model.h"

Model model;

static const char* const NAMES[] = {"idle", "working", "waiting", "done", "sleep"};

const char* moodName(Mood m) { return NAMES[(uint8_t)m]; }

bool parseMood(const String& s, Mood& out) {
  for (uint8_t i = 0; i < 5; i++) {
    if (s.equalsIgnoreCase(NAMES[i])) { out = (Mood)i; return true; }
  }
  return false;
}

void setMood(Mood m) {
  if (m == model.mood) return;
  model.mood = m;
  model.moodSince = millis();
}

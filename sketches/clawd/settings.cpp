#include "settings.h"
#include "display.h"
#include "touch.h"

Settings cfg;
static Preferences prefs;

Preferences& nvs() { return prefs; }

void settingsLoad() {
  prefs.begin("clawd", false);
  cfg.light    = prefs.getUChar("light", cfg.light);
  cfg.bg       = prefs.getUInt("bg", cfg.bg);
  cfg.sleepS   = prefs.getUShort("sleep", cfg.sleepS);
  cfg.doneMin  = prefs.getUShort("done", cfg.doneMin);
  cfg.quotaBar = prefs.getBool("quotabar", cfg.quotaBar);
  cfg.touch    = prefs.getBool("touch", cfg.touch);
}

static bool parseLong(const String& s, long lo, long hi, long& out) {
  if (!s.length()) return false;
  char* end;
  out = strtol(s.c_str(), &end, 10);
  return *end == 0 && out >= lo && out <= hi;
}

bool settingsSet(const String& key, const String& value, String& err) {
  long v;
  if (key == "light") {
    if (!parseLong(value, 0, 100, v)) { err = "light 0-100"; return false; }
    cfg.light = v;
    prefs.putUChar("light", cfg.light);
  } else if (key == "bg") {
    String hex = value.startsWith("#") ? value.substring(1) : value;
    char* end;
    uint32_t c = strtoul(hex.c_str(), &end, 16);
    if (hex.length() != 6 || *end) { err = "bg RRGGBB"; return false; }
    cfg.bg = c;
    prefs.putUInt("bg", cfg.bg);
    paletteRefresh();
  } else if (key == "sleep") {
    if (!parseLong(value, 30, 3600, v)) { err = "sleep 30-3600 (seconds)"; return false; }
    cfg.sleepS = v;
    prefs.putUShort("sleep", cfg.sleepS);
  } else if (key == "done") {
    if (!parseLong(value, 1, 240, v)) { err = "done 1-240 (minutes)"; return false; }
    cfg.doneMin = v;
    prefs.putUShort("done", cfg.doneMin);
  } else if (key == "quotabar") {
    if (value != "on" && value != "off") { err = "quotabar on|off"; return false; }
    cfg.quotaBar = value == "on";
    prefs.putBool("quotabar", cfg.quotaBar);
  } else if (key == "touch") {
    if (value != "on" && value != "off") { err = "touch on|off"; return false; }
    cfg.touch = value == "on";
    prefs.putBool("touch", cfg.touch);
    touchEnable(cfg.touch);
  } else {
    err = "unknown setting (light, bg, sleep, done, quotabar, touch)";
    return false;
  }
  return true;
}

void settingsPrint(Print& out) {
  out.printf("light=%u bg=%06lX sleep=%u done=%u quotabar=%s touch=%s\n", cfg.light, (unsigned long)cfg.bg,
             cfg.sleepS, cfg.doneMin, cfg.quotaBar ? "on" : "off", cfg.touch ? "on" : "off");
}

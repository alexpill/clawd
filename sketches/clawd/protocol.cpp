#include "protocol.h"
#include "ble.h"
#include "config.h"
#include "display.h"
#include "model.h"
#include "scenes.h"
#include "settings.h"
#include "touch.h"

static void hostContact() {
  model.hostSeen = true;
  model.lastHost = millis();
}

static void factoryReset(Print& out) {
  out.println("ok reset, restarting");
  Serial.flush();
  nvs().clear();
  bleForgetAll();
  delay(200);
  ESP.restart();
}

void handleLine(String line, Session& s, Print& out) {
  line.trim();
  if (line.length() == 0) return;
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  String arg = sp < 0 ? String() : line.substring(sp + 1);
  cmd.toLowerCase();
  arg.trim();

  // ── Without authentication ──────────────────────────────────
  if (cmd == "hello") {
    newNonce(s);
    out.printf("clawd fw=%s name=%s paired=%u transport=%s nonce=%s\n", FW_VERSION, bleName(),
               hostCount(), s.usb ? "usb" : "ble", s.nonce);
    return;
  }
  if (cmd == "auth") {
    int sp2 = arg.indexOf(' ');
    if (sp2 < 0) { out.println("err auth <id> <hmac>"); return; }
    if (authCheck(s, arg.substring(0, sp2), arg.substring(sp2 + 1))) {
      hostContact();
      out.println("ok");
    } else {
      out.println("err authentication refused");
    }
    return;
  }
  if (cmd == "pair") {
    if (arg == "start") { pairStart(); out.println("ok code shown"); return; }
    if (arg == "cancel") { pairCancel(); out.println("ok"); return; }
    int sp2 = arg.indexOf(' ');
    String code = sp2 < 0 ? arg : arg.substring(0, sp2);
    String name = sp2 < 0 ? String() : arg.substring(sp2 + 1);
    String id, key, err;
    if (pairFinish(code, name, id, key, err)) {
      model.welcomeAt = millis();
      out.printf("ok %s %s\n", id.c_str(), key.c_str());
    } else {
      out.printf("err %s\n", err.c_str());
    }
    return;
  }
  if (cmd == "ping") {
    if (s.authed) hostContact();
    out.println("pong");
    return;
  }
  if (cmd == "reset") {
    if (!s.usb) { out.println("err reset is allowed over USB only"); return; }
    factoryReset(out);
    return;
  }

  // ── Authenticated ────────────────────────────────────────────
  if (!s.authed) { out.println("err not authenticated"); return; }
  hostContact();

  if (cmd == "state") {
    Mood m;
    if (!parseMood(arg, m)) { out.println("err unknown state"); return; }
    model.demo = false;
    model.swatches = false;
    setMood(m);
    out.println("ok");
  } else if (cmd == "quota") {
    if (arg == "off") model.quota = -1;
    else {
      char* end;
      long v = strtol(arg.c_str(), &end, 10);
      if (!arg.length() || *end || v < 0 || v > 100) { out.println("err quota 0-100 or off"); return; }
      model.quota = v;
    }
    out.println("ok");
  } else if (cmd == "set") {
    int sp2 = arg.indexOf(' ');
    String err;
    if (sp2 < 0) { out.println("err set <setting> <value>"); return; }
    if (settingsSet(arg.substring(0, sp2), arg.substring(sp2 + 1), err)) {
      if (arg.startsWith("bg")) model.swatches = false;
      out.println("ok");
    } else {
      out.printf("err %s\n", err.c_str());
    }
  } else if (cmd == "get") {
    settingsPrint(out);
  } else if (cmd == "swatch") {
    if (!arg.length()) {
      model.swatches = true;
      for (int i = 0; i < 9; i++) out.printf("swatch %d %06lX\n", i + 1, (unsigned long)SWATCHES[i]);
      out.println("ok");
    } else {
      long n = arg.toInt();
      String err;
      if (n < 1 || n > 9) { out.println("err swatch 1-9"); return; }
      char buf[8];
      snprintf(buf, sizeof buf, "%06lX", (unsigned long)SWATCHES[n - 1]);
      settingsSet("bg", buf, err);
      model.swatches = false;
      out.printf("ok bg %s\n", buf);
    }
  } else if (cmd == "welcome") {
    model.welcomeAt = millis();
    out.println("ok");
  } else if (cmd == "demo") {
    model.demo = true;
    model.swatches = false;
    model.demoNext = 0;
    if (model.quota < 0) model.quota = 42;
    out.println("ok");
  } else if (cmd == "hosts") {
    hostsPrint(out);
  } else if (cmd == "forget") {
    out.println(hostForget(arg) ? "ok" : "err unknown host");
  } else if (cmd == "touch") {
    touchReport(out);
  } else if (cmd == "info") {
    out.printf("clawd fw=%s state=%s quota=%d ", FW_VERSION, moodName(model.mood), model.quota);
    settingsPrint(out);
  } else {
    out.println("err unknown command");
  }
}

void protocolTick(uint32_t now) {
  if (model.demo) {
    if ((int32_t)(now - model.demoNext) >= 0) {
      static const Mood ORDER[] = {Mood::Idle, Mood::Working, Mood::Waiting, Mood::Done, Mood::Sleep};
      static uint8_t i = 0;
      setMood(ORDER[i++ % 5]);
      model.demoNext = now + DEMO_STEP_MS;
    }
    return;
  }
  if (model.hostSeen && now - model.lastHost > cfg.sleepS * 1000UL) {
    model.hostSeen = false;
    model.quota = -1;
    setMood(Mood::Sleep);
  }
  if (model.mood == Mood::Done && now - model.moodSince > cfg.doneMin * 60000UL) setMood(Mood::Idle);
}

#include "auth.h"
#include "settings.h"
#include <HMACBuilder.h>
#include <SHA2Builder.h>

#define PAIR_WINDOW_MS 120000UL
#define PAIR_MAX_TRIES 5

struct Host {
  uint8_t used;
  char id[9];
  uint8_t key[16];
  char name[24];
};

static Host hosts[MAX_HOSTS];
static uint8_t nextSlot = 0;

static bool pairing = false;
static char code[7] = {0};
static uint32_t pairUntil = 0;
static uint8_t tries = 0;

static void hex(const uint8_t* b, size_t n, char* out) {
  static const char* H = "0123456789abcdef";
  for (size_t i = 0; i < n; i++) { out[2 * i] = H[b[i] >> 4]; out[2 * i + 1] = H[b[i] & 15]; }
  out[2 * n] = 0;
}

static void saveHosts() {
  nvs().putBytes("hosts", hosts, sizeof hosts);
  nvs().putUChar("hnext", nextSlot);
}

void authLoad() {
  memset(hosts, 0, sizeof hosts);
  if (nvs().getBytesLength("hosts") == sizeof hosts) nvs().getBytes("hosts", hosts, sizeof hosts);
  nextSlot = nvs().getUChar("hnext", 0) % MAX_HOSTS;
}

uint8_t hostCount() {
  uint8_t n = 0;
  for (auto& h : hosts) n += h.used ? 1 : 0;
  return n;
}

void newNonce(Session& s) {
  uint8_t r[16];
  esp_fill_random(r, sizeof r);
  hex(r, sizeof r, s.nonce);
  s.authed = false;
  s.host = -1;
}

bool authCheck(Session& s, const String& id, const String& macHex) {
  if (!s.nonce[0]) return false;
  for (int i = 0; i < MAX_HOSTS; i++) {
    Host& h = hosts[i];
    if (!h.used || id != h.id) continue;
    SHA256Builder sha;
    HMACBuilder hmac(&sha);
    hmac.setKey(h.key, sizeof h.key);
    hmac.begin();
    hmac.add((const uint8_t*)s.nonce, strlen(s.nonce));
    hmac.calculate();
    uint8_t mac[32];
    hmac.getBytes(mac);
    char expect[65];
    hex(mac, sizeof mac, expect);
    String got = macHex;
    got.toLowerCase();
    // comparaison sans fuite de temps
    uint8_t diff = got.length() != 64;
    for (int k = 0; k < 64 && k < (int)got.length(); k++) diff |= got[k] ^ expect[k];
    s.nonce[0] = 0;  // un nonce ne sert qu'une fois
    if (diff) return false;
    s.authed = true;
    s.host = i;
    return true;
  }
  s.nonce[0] = 0;
  return false;
}

void hostsPrint(Print& out) {
  for (auto& h : hosts)
    if (h.used) out.printf("host %s %s\n", h.id, h.name);
  out.println("ok");
}

bool hostForget(const String& id) {
  for (auto& h : hosts) {
    if (h.used && id == h.id) {
      memset(&h, 0, sizeof h);
      saveHosts();
      return true;
    }
  }
  return false;
}

void pairStart() {
  snprintf(code, sizeof code, "%06lu", (unsigned long)(esp_random() % 1000000));
  pairing = true;
  tries = 0;
  pairUntil = millis() + PAIR_WINDOW_MS;
}

void pairCancel() { pairing = false; }

bool pairActive() {
  if (pairing && (int32_t)(millis() - pairUntil) >= 0) pairing = false;
  return pairing;
}

const char* pairCode() { return code; }

float pairRemaining() {
  if (!pairActive()) return 0;
  return (pairUntil - millis()) / (float)PAIR_WINDOW_MS;
}

bool pairFinish(const String& c, const String& name, String& id, String& keyHex, String& err) {
  if (!pairActive()) { err = "pas d'appairage en cours"; return false; }
  if (c != code) {
    if (++tries >= PAIR_MAX_TRIES) { pairing = false; err = "trop d'essais, appairage annule"; }
    else err = "mauvais code";
    return false;
  }
  pairing = false;
  // place libre, sinon on remplace la plus ancienne
  int slot = -1;
  for (int i = 0; i < MAX_HOSTS; i++) if (!hosts[i].used) { slot = i; break; }
  if (slot < 0) { slot = nextSlot; nextSlot = (nextSlot + 1) % MAX_HOSTS; }
  Host& h = hosts[slot];
  memset(&h, 0, sizeof h);
  h.used = 1;
  uint8_t idb[4];
  esp_fill_random(idb, sizeof idb);
  hex(idb, sizeof idb, h.id);
  esp_fill_random(h.key, sizeof h.key);
  strncpy(h.name, name.length() ? name.c_str() : "ordinateur", sizeof h.name - 1);
  saveHosts();
  char k[33];
  hex(h.key, sizeof h.key, k);
  id = h.id;
  keyHex = k;
  return true;
}

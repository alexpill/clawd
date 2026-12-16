#include "touch.h"
#include "settings.h"
#include <WiFi.h>
#include <esp_wifi.h>
#include <esp_coexist.h>
#include <algorithm>

#define NSUB 64              // legacy LTF subcarriers: only packets carrying them are used
#define WARMUP_MS 3000       // a transmitter's first seconds only feed its reference
#define REF_ALPHA 0.03f      // each transmitter's RSSI reference, per packet, only while untouched
#define LAG_WINDOWS 4        // a hand is a drop against the reference of 2 s ago
#define NOISE_ALPHA 0.01f
#define MIN_Z_SAMPLES 20     // packets of noise estimate before a transmitter votes
#define MAX_TX 8
#define WINDOW_MS 500
#define MIN_VOTERS 2         // one transmitter alone is too noisy to decide
#define ON_Z 1.0f            // tuned on 95 s of guided petting (sketches/clawd_csi): 5/5 caresses,
#define OFF_Z 0.5f           // no false alarm, but it did not carry over to other sessions
#define MAX_TOUCH_MS 10000   // past this, Clawd was moved or the room changed: learn again
#define SURVEY_MS 400        // listening time per channel during a survey
#define QUIET_RATE 10        // below this many packets/s for QUIET_SECS, survey again
#define QUIET_SECS 10

struct Sample { uint32_t ms; uint8_t mac[6]; int8_t rssi; };
struct Tx {
  uint8_t mac[6];
  uint32_t n, k, firstMs, lastMs;
  float ref, lag[LAG_WINDOWS], dropMean, dropVar, zSum;
  uint8_t lagCount, lagHead;
  uint16_t zCount;
};

static QueueHandle_t queue = nullptr;
static Tx txs[MAX_TX];
static volatile uint32_t heard = 0;
static volatile bool listening = false;  // CSI packets go to the queue
static bool enabled = false, touched = false;
static uint32_t touchedSince = 0;
static int surveyChan = 0, bestChan = 1;  // surveyChan > 0: surveying that channel
static uint32_t surveyUntil = 0, bestHeard = 0;
static uint32_t rate = 0, dropped = 0;  // diagnostics
static float lastScore = NAN;
static int initErr[5];
static int lastVoters = 0;

// Runs in the Wi-Fi task: copy and hand over, nothing more.
static void onCsi(void *, wifi_csi_info_t *info) {
  if (!info || info->len < NSUB * 2) return;
  heard++;
  if (!listening) return;
  Sample s;
  s.ms = millis();
  memcpy(s.mac, info->mac, 6);
  s.rssi = info->rx_ctrl.rssi;
  if (xQueueSend(queue, &s, 0) != pdTRUE) dropped++;
}

static void forget() {
  for (auto &t : txs) t = {};
  touched = false;
}

static void startSurvey(uint32_t now) {
  listening = false;
  surveyChan = 1;
  bestHeard = 0;
  heard = 0;
  esp_wifi_set_channel(surveyChan, WIFI_SECOND_CHAN_NONE);
  surveyUntil = now + SURVEY_MS;
}

// One channel at a time, so the rest of the loop keeps running.
static void stepSurvey(uint32_t now) {
  if ((int32_t)(now - surveyUntil) < 0) return;
  if (heard > bestHeard) { bestHeard = heard; bestChan = surveyChan; }
  if (++surveyChan <= 13) {
    heard = 0;
    esp_wifi_set_channel(surveyChan, WIFI_SECOND_CHAN_NONE);
    surveyUntil = now + SURVEY_MS;
    return;
  }
  surveyChan = 0;
  esp_wifi_set_channel(bestChan, WIFI_SECOND_CHAN_NONE);
  forget();
  xQueueReset(queue);
  listening = true;
}

// The transmitter's slot; a full table recycles the slot silent for the longest.
static int slotFor(const Sample &s) {
  int oldest = 0;
  for (int i = 0; i < MAX_TX; i++) {
    if (txs[i].n && !memcmp(txs[i].mac, s.mac, 6)) return i;
    if (!txs[i].n) { oldest = i; break; }
    if (txs[i].lastMs < txs[oldest].lastMs) oldest = i;
  }
  if (txs[oldest].n && s.ms - txs[oldest].lastMs < 2000) return -1;
  txs[oldest] = {};
  memcpy(txs[oldest].mac, s.mac, 6);
  txs[oldest].firstMs = s.ms;
  return oldest;
}

// Feeds one packet to its transmitter; returns how far its RSSI dropped below the reference of
// LAG_WINDOWS windows ago, in units of its usual drop noise, or NAN while it is still learning.
// A hand on the head attenuates every path; nothing is learnt while it is there.
static float feed(Tx &t, const Sample &s, bool learn) {
  if (t.n == 0) t.ref = s.rssi;
  if (learn) t.ref += REF_ALPHA * (s.rssi - t.ref);
  t.n++;
  t.lastMs = s.ms;
  if (s.ms - t.firstMs < WARMUP_MS || t.lagCount < LAG_WINDOWS) return NAN;
  float drop = t.lag[t.lagHead] - s.rssi;
  if (learn) {
    t.k++;
    float na = max(NOISE_ALPHA, 1.f / t.k), d = drop - t.dropMean;
    t.dropMean += na * d;
    t.dropVar += na * (1.5708f * d * d - t.dropVar);  // from mean |d|: robust to the odd outlier
  }
  if (t.k < MIN_Z_SAMPLES) return NAN;
  return (drop - t.dropMean) / sqrtf(t.dropVar + 1.f);
}

// Once per window, while untouched, each reference joins its lag line.
static void snapshot() {
  for (auto &t : txs) {
    if (!t.n) continue;
    t.lag[t.lagHead] = t.ref;
    t.lagHead = (t.lagHead + 1) % LAG_WINDOWS;
    if (t.lagCount < LAG_WINDOWS) t.lagCount++;
  }
}

// A hand disturbs every path at once, a person walking by only some: the median of the
// transmitters' mean z over the window decides. Resets the window.
static float windowScore() {
  float zs[MAX_TX];
  int n = 0;
  for (auto &t : txs) {
    if (t.zCount) zs[n++] = t.zSum / t.zCount;
    t.zSum = 0;
    t.zCount = 0;
  }
  lastVoters = n;
  if (!n) return NAN;
  std::sort(zs, zs + n);
  return n % 2 ? zs[n / 2] : (zs[n / 2 - 1] + zs[n / 2]) / 2;
}

void touchEnable(bool on) {
  if (on == enabled) return;
  enabled = on;
  touched = false;
  listening = false;
  if (!on) {
    esp_wifi_set_promiscuous(false);
    WiFi.mode(WIFI_OFF);
    return;
  }
  if (!queue) queue = xQueueCreate(32, sizeof(Sample));
  esp_wifi_set_storage(WIFI_STORAGE_RAM);
  initErr[0] = !WiFi.mode(WIFI_STA);
  wifi_promiscuous_filter_t filter = {.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT | WIFI_PROMIS_FILTER_MASK_DATA};
  esp_wifi_set_promiscuous_filter(&filter);
  initErr[1] = esp_wifi_set_promiscuous(true);
  wifi_csi_config_t csi = {};
  csi.lltf_en = true;
  csi.channel_filter_en = true;
  initErr[2] = esp_wifi_set_csi_config(&csi);
  initErr[3] = esp_wifi_set_csi_rx_cb(onCsi, nullptr);
  initErr[4] = esp_wifi_set_csi(true);
  esp_coex_preference_set(ESP_COEX_PREFER_WIFI);  // the radio is shared with BLE: CSI needs airtime
  startSurvey(millis());
}

void touchBegin() { touchEnable(cfg.touch); }

void touchLoop(uint32_t now) {
  static uint32_t lastWin = 0, lastRate = 0, count = 0, quietSecs = 0;
  if (!enabled) return;
  if (surveyChan) { stepSurvey(now); return; }
  if (touched && now - touchedSince > MAX_TOUCH_MS) forget();
  Sample s;
  while (xQueueReceive(queue, &s, 0) == pdTRUE) {
    int i = slotFor(s);
    if (i < 0) continue;
    float z = feed(txs[i], s, !touched);
    count++;
    if (isnan(z)) continue;
    txs[i].zSum += z;
    txs[i].zCount++;
  }
  if (now - lastRate >= 1000) {
    rate = count;
    quietSecs = count < QUIET_RATE ? quietSecs + 1 : 0;
    count = 0;
    lastRate = now;
    if (quietSecs >= QUIET_SECS) { quietSecs = 0; startSurvey(now); return; }
  }
  if (now - lastWin >= WINDOW_MS) {
    lastWin = now;
    float score = lastScore = windowScore();
    if (!isnan(score) && lastVoters >= MIN_VOTERS) {
      if (!touched && score > ON_Z) { touched = true; touchedSince = now; }
      else if (touched && score < OFF_Z) touched = false;
    }
    if (!touched) snapshot();
  }
}

bool touchActive() { return enabled && touched; }

void touchReport(Print &out) {
  int ntx = 0;
  for (auto &t : txs) ntx += t.n > 0;
  out.printf("touch on=%d survey=%d channel=%d rate=%lu dropped=%lu tx=%d voters=%d score=%.2f touched=%d heap=%lu heard=%lu err=%d,%d,%d,%d,%d\n",
             enabled, surveyChan, bestChan, (unsigned long)rate, (unsigned long)dropped, ntx, lastVoters, lastScore,
             touched, (unsigned long)ESP.getFreeHeap(), (unsigned long)heard, initErr[0], initErr[1], initErr[2],
             initErr[3], initErr[4]);
}

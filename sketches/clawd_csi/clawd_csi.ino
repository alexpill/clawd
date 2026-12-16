// Wi-Fi CSI touch experiment: listens passively (no association) on the busiest channel, surveyed
// again when traffic dies down, and tracks every transmitter heard there. Each one keeps a
// reference amplitude shape and the noise of its deviation from it, both learnt only while
// Clawd is not touched, so a resting hand is not absorbed into the reference. A hand on the
// head disturbs every path at once, a person walking by only some: every 250 ms the median of
// the transmitters' normalised deviations decides.
// Serial:
//   chan,<channel>,<csi packets>              channel survey
//   tx,<slot>,<mac>                           a transmitter takes a slot
//   csi,<ms>,<slot>,<rssi>,<z>,<amp0>,...     one line per packet
//   win,<ms>,<score>,<transmitters>,<touched> every window
//   phase,<ms>,<0 hand off | 1 hand on>        labelling cue shown on screen
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include <SPI.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <algorithm>

#define PIN_TFT_CS   4
#define PIN_TFT_DC   1
#define PIN_TFT_RST  2
#define PIN_TFT_BL   3
#define PIN_TFT_SCK  8
#define PIN_TFT_MOSI 10

#define NSUB 64              // legacy LTF subcarriers, 2 bytes each (imag, real)
#define WARMUP_MS 3000       // a transmitter's plain averages, untouched, before it votes
#define REF_ALPHA 0.0005f    // then the room is followed slowly, only while untouched; faster
#define NOISE_ALPHA 0.003f   // learning absorbs a hand that is not detected at once
#define MAX_TX 8
#define WINDOW_MS 250
#define PHASE_MS 8000        // labelling cue: alternate 'hand off' and 'hand on'
#define ON_Z 2.0f            // touched after two windows above, released below OFF_Z
#define OFF_Z 1.0f
#define MAX_TOUCH_MS 5000    // past this, Clawd was moved or the room changed: learn again
#define SURVEY_MS 400        // listening time per channel during a survey
#define QUIET_RATE 10        // below this many packets/s for QUIET_SECS, survey again
#define QUIET_SECS 10

Adafruit_ST7789 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);  // hardware SPI, as in the Clawd firmware

struct Sample { uint32_t ms; uint8_t mac[6]; int8_t rssi; uint8_t amp[NSUB]; };
struct Tx {
  uint8_t mac[6];
  uint32_t n, firstMs, lastMs;
  float ref[NSUB], devMean, devVar, zSum;
  uint16_t zCount;
};
static QueueHandle_t queue;
static Tx txs[MAX_TX];
static volatile uint32_t dropped = 0, heard = 0;
static volatile bool surveying = true;
static bool touched = false;
static uint32_t touchedSince = 0, surveyedAt = 0;

// Runs in the Wi-Fi task: copy and hand over, nothing more.
static void onCsi(void *, wifi_csi_info_t *info) {
  if (!info || info->len < NSUB * 2) return;
  heard++;
  if (surveying) return;
  Sample s;
  s.ms = millis();
  memcpy(s.mac, info->mac, 6);
  s.rssi = info->rx_ctrl.rssi;
  for (int k = 0; k < NSUB; k++) {
    float im = info->buf[2 * k], re = info->buf[2 * k + 1];
    s.amp[k] = (uint8_t)fminf(255.f, sqrtf(im * im + re * re));
  }
  if (xQueueSend(queue, &s, 0) != pdTRUE) dropped++;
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
  Serial.printf("tx,%d,%02X:%02X:%02X:%02X:%02X:%02X\n", oldest, s.mac[0], s.mac[1], s.mac[2], s.mac[3],
                s.mac[4], s.mac[5]);
  return oldest;
}

// Feeds one packet to its transmitter; returns its normalised deviation (z), or NAN while warming up.
// The shape is normalised by its mean, which removes the receiver's gain changes.
static float feed(Tx &t, const Sample &s, bool learn) {
  float sum = 0, shape[NSUB];
  int n = 0;
  for (int k = 0; k < NSUB; k++) if (s.amp[k]) { sum += s.amp[k]; n++; }
  if (n < 20) return NAN;
  for (int k = 0; k < NSUB; k++) shape[k] = s.amp[k] * n / sum;
  if (t.n == 0) memcpy(t.ref, shape, sizeof shape);
  float dev = 0;
  for (int k = 0; k < NSUB; k++) if (s.amp[k]) dev += fabsf(shape[k] - t.ref[k]);
  dev = 100.f * dev / n;
  bool warm = s.ms - t.firstMs < WARMUP_MS;
  if (learn || warm) {
    float a = warm ? 1.f / (t.n + 1) : REF_ALPHA, na = warm ? 1.f / (t.n + 1) : NOISE_ALPHA;
    for (int k = 0; k < NSUB; k++) t.ref[k] += a * (shape[k] - t.ref[k]);
    float d = dev - t.devMean;
    t.devMean += na * d;
    t.devVar += na * (d * d - t.devVar);
  }
  t.n++;
  t.lastMs = s.ms;
  return warm ? NAN : (dev - t.devMean) / sqrtf(t.devVar + 1.f);
}

// Median over the transmitters heard in this window of their mean z; resets the window.
static float windowScore(int *voters) {
  float zs[MAX_TX];
  int n = 0;
  for (auto &t : txs) {
    if (t.zCount) zs[n++] = t.zSum / t.zCount;
    t.zSum = 0;
    t.zCount = 0;
  }
  *voters = n;
  if (!n) return NAN;
  std::sort(zs, zs + n);
  return n % 2 ? zs[n / 2] : (zs[n / 2 - 1] + zs[n / 2]) / 2;
}

static int16_t graph[240];
static int gx = 0;

static void draw(float score, int voters, uint32_t rate) {
  tft.setTextSize(2);
  tft.setCursor(0, 20);
  tft.printf("z %5.1f  %d tx  \n%3lu pkt/s d%lu  ", isnan(score) ? 0.f : score, voters, rate, dropped);
  tft.setTextSize(3);
  tft.setCursor(4, 60);
  tft.setTextColor(ST77XX_RED, ST77XX_BLACK);
  bool warming = voters == 0 && millis() - surveyedAt < WARMUP_MS + 2000;
  tft.print(touched ? "CARESSE !    " : warming ? "NE TOUCHE PAS" : "             ");
  tft.setTextColor(ST77XX_WHITE, ST77XX_BLACK);
  tft.fillRect(0, 100, 240, 140, ST77XX_BLACK);
  int thr = 240 - (int)(ON_Z * 20);
  tft.drawFastHLine(0, thr, 240, 0x7BEF);
  for (int x = 0; x < 240; x++) {
    int v = graph[(gx + x) % 240];
    if (v > 0) tft.drawFastVLine(x, 240 - v, v, 240 - v < thr ? ST77XX_RED : 0xDB28);
  }
}

// Listens to each channel in turn and stays on the one with the most CSI packets.
static void survey() {
  surveying = true;
  tft.fillScreen(ST77XX_BLACK);
  tft.setTextSize(2);
  tft.setCursor(0, 0);
  tft.print("survey...");
  int channel = 1;
  uint32_t most = 0;
  for (int c = 1; c <= 13; c++) {
    esp_wifi_set_channel(c, WIFI_SECOND_CHAN_NONE);
    heard = 0;
    delay(SURVEY_MS);
    Serial.printf("chan,%d,%lu\n", c, heard);
    if (heard > most) { most = heard; channel = c; }
  }
  esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
  for (auto &t : txs) t = {};
  touched = false;
  xQueueReset(queue);
  surveying = false;
  surveyedAt = millis();
  tft.fillScreen(ST77XX_BLACK);
  tft.setCursor(0, 0);
  tft.printf("canal %d", channel);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TFT_BL, OUTPUT);
  digitalWrite(PIN_TFT_BL, HIGH);
  SPI.begin(PIN_TFT_SCK, -1, PIN_TFT_MOSI, PIN_TFT_CS);
  tft.init(240, 240);
  tft.setSPISpeed(40000000);
  tft.setRotation(1);  // same as the Clawd firmware
  tft.fillScreen(ST77XX_BLACK);
  tft.setTextColor(ST77XX_WHITE, ST77XX_BLACK);

  queue = xQueueCreate(64, sizeof(Sample));
  esp_wifi_set_storage(WIFI_STORAGE_RAM);
  WiFi.mode(WIFI_STA);
  wifi_promiscuous_filter_t filter = {.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT | WIFI_PROMIS_FILTER_MASK_DATA};
  esp_wifi_set_promiscuous_filter(&filter);
  esp_wifi_set_promiscuous(true);
  wifi_csi_config_t cfg = {};
  cfg.lltf_en = true;
  cfg.channel_filter_en = true;
  esp_err_t e1 = esp_wifi_set_csi_config(&cfg);
  esp_err_t e2 = esp_wifi_set_csi_rx_cb(onCsi, nullptr);
  esp_err_t e3 = esp_wifi_set_csi(true);
  Serial.printf("csi_setup,%d,%d,%d\n", e1, e2, e3);
  survey();
  if (e1 || e2 || e3) { tft.setCursor(0, 60); tft.printf("CSI err %d %d %d", e1, e2, e3); }
}

void loop() {
  static uint32_t lastWin = 0, lastRate = 0, count = 0, rate = 0, quietSecs = 0;
  static int above = 0;
  uint32_t now = millis();
  if (touched && now - touchedSince > MAX_TOUCH_MS) {
    for (auto &t : txs) t = {};
    touched = false;
    surveyedAt = now;
    Serial.printf("relearn,%lu\n", now);
  }
  bool learn = !touched;
  Sample s;
  while (xQueueReceive(queue, &s, 0) == pdTRUE) {
    int i = slotFor(s);
    if (i < 0) continue;
    float z = feed(txs[i], s, learn);
    count++;
    if (isnan(z)) continue;
    txs[i].zSum += z;
    txs[i].zCount++;
    Serial.printf("csi,%lu,%d,%d,%.2f", s.ms, i, s.rssi, z);
    for (int k = 0; k < NSUB; k++) Serial.printf(",%u", s.amp[k]);
    Serial.println();
  }
  if (now - lastRate >= 1000) {
    rate = count; count = 0; lastRate = now;
    quietSecs = rate < QUIET_RATE ? quietSecs + 1 : 0;
    if (quietSecs >= QUIET_SECS) { quietSecs = 0; survey(); return; }
  }
  static int phase = -1;
  int ph = (now / PHASE_MS) % 2;
  if (ph != phase) {
    phase = ph;
    Serial.printf("phase,%lu,%d\n", now, phase);
    tft.setTextSize(2);
    tft.fillRect(0, 0, 240, 18, phase ? ST77XX_RED : 0x03E0);
    tft.setTextColor(ST77XX_WHITE, phase ? ST77XX_RED : 0x03E0);
    tft.setCursor(4, 1);
    tft.print(phase ? "CARESSE-LE" : "NE TOUCHE PAS");
    tft.setTextColor(ST77XX_WHITE, ST77XX_BLACK);
  }
  if (now - lastWin >= WINDOW_MS) {
    lastWin = now;
    int voters;
    float score = windowScore(&voters);
    if (!isnan(score)) {
      above = score > ON_Z ? above + 1 : 0;
      if (!touched && above >= 2) { touched = true; touchedSince = now; }
      if (touched && score < OFF_Z) touched = false;
    }
    Serial.printf("win,%lu,%.2f,%d,%d\n", now, score, voters, touched);
    graph[gx] = isnan(score) ? 0 : (int16_t)constrain(score * 20, 0, 139);  // z = 7 fills the graph
    gx = (gx + 1) % 240;
    draw(score, voters, rate);
  }
  delay(2);
}

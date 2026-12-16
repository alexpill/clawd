#include "scenes.h"
#include "config.h"
#include "display.h"
#include "model.h"
#include "logo.h"
#include "auth.h"
#include "settings.h"
#include "touch.h"

// Everything sits on a 4 px grid: movements go in steps, like the blocky
// printed case.
static inline int16_t q4(float v) { return (int16_t)lroundf(v / 4.f) * 4; }

static uint32_t hash01(uint32_t n, uint32_t mod) {
  n = (n ^ 0x9e3779b9u) * 0x85ebca6bu;
  n ^= n >> 13;
  n *= 0xc2b2ae35u;
  n ^= n >> 16;
  return n % mod;
}

// Eye height during a blink: 200 ms every `per` ms.
static int16_t blinkH(uint32_t t, uint32_t per, uint32_t off) {
  static const int16_t H[] = {44, 20, 8, 20, 44};
  uint32_t ph = (t + off) % per;
  return ph >= 200 ? 64 : H[ph / 40];
}

static const int16_t EY = 60;  // top of the eye area

static void eyes(float dx, float dy, int16_t h, int16_t y, uint16_t col) {
  h = max<int16_t>(8, q4(h));
  int16_t cy = y + 32 + q4(dy);
  fb->fillRect(32 + q4(dx), cy - h / 2, 32, h, col);
  fb->fillRect(176 + q4(dx), cy - h / 2, 32, h, col);
}

// Squinting ">" or "<" eye, in 8 px blocks.
static void chevron(int16_t x, int16_t y, bool flip, uint16_t col) {
  for (int r = 0; r < 7; r++) {
    int k = r <= 3 ? r : 6 - r;
    if (flip) k = 3 - k;
    fb->fillRect(x + k * 8, y + r * 8, 16, 8, col);
  }
}

static void spark(int16_t x, int16_t y, int r, uint16_t col) {
  fb->fillRect(x - 2, y - 2, 4, 4, col);
  for (int i = 1; i <= r; i++) {
    fb->fillRect(x - 2 + i * 4, y - 2, 4, 4, col);
    fb->fillRect(x - 2 - i * 4, y - 2, 4, 4, col);
    fb->fillRect(x - 2, y - 2 + i * 4, 4, 4, col);
    fb->fillRect(x - 2, y - 2 - i * 4, 4, 4, col);
  }
}

static void text(const char* s, int16_t x, int16_t y, uint8_t size, uint16_t col) {
  fb->setTextWrap(false);
  fb->setTextSize(size);
  fb->setTextColor(col);
  fb->setCursor(x, y);
  fb->print(s);
}

static void bubble(int16_t x, int16_t y, uint16_t col, uint16_t ink) {
  fb->fillRect(x, y, 52, 44, col);
  fb->fillRect(x + 4, y - 4, 44, 52, col);
  fb->fillRect(x + 8, y + 48, 8, 8, col);
  fb->fillRect(x + 4, y + 56, 4, 4, col);
  text("?", x + 16, y + 6, 4, ink);
}

static void quotaBlocks(uint16_t off, uint16_t on) {
  if (model.quota < 0 || !cfg.quotaBar) return;
  const int16_t y = 216;
  const int pct = model.quota;
  const bool hot = pct >= 80;
  const int n = (pct + 5) / 10;
  for (int i = 0; i < 10; i++) fb->fillRect(16 + i * 16, y, 13, 10, i < n ? (hot ? pal.hot : on) : off);
  char buf[6];
  snprintf(buf, sizeof buf, "%d%%", pct);
  text(buf, 224 - strlen(buf) * 12 + 2, y - 3, 2, hot ? pal.hot : on);
}

// ── States ────────────────────────────────────────────────────

static void sceneIdle(uint32_t t) {
  uint32_t g = (t / 5200) % 3, ph = t % 5200;
  static const int8_t LOOK[] = {-12, 12, 0};
  float dx = (ph > 2600 && ph < 3600) ? LOOK[g] : 0;
  fb->fillScreen(pal.bg);
  eyes(dx, 0, blinkH(t, 3700, 0), EY, pal.ink);
  quotaBlocks(pal.off, pal.on);
}

// "Typing": it looks down at its little keyboard, keys crackle.
static void sceneWorking(uint32_t t) {
  fb->fillScreen(pal.bg);
  eyes(0, 10, min<int16_t>(48, blinkH(t, 4700, 300)), EY - 8, pal.ink);
  uint32_t tick = t / 90;
  uint32_t a = hash01(tick * 2, 27), b = hash01(tick * 2 + 1, 27);
  for (int r = 0; r < 3; r++) {
    for (int k = 0; k < 10 - r; k++) {
      uint32_t id = r * 10 + k;
      bool down = id == a || id == b;
      fb->fillRect(32 + r * 8 + k * 18, 158 + r * 16 + (down ? 2 : 0), 14, 10, down ? pal.hot : pal.deep);
    }
  }
  quotaBlocks(pal.off, pal.on);
}

// "Waiting for you": "?" bubble, pulsing white frame.
static void sceneWaiting(uint32_t t) {
  fb->fillScreen(pal.bg);
  float bounce = fabsf(sinf(t / 260.f));
  int16_t h = min(blinkH(t, 2200, 0), blinkH(t, 2200, 260));
  eyes(0, -bounce * 6, h, EY, pal.ink);
  bubble(180, EY - 50 + q4(fabsf(sinf(t / 300.f)) * -6), pal.cream, pal.ink);
  int16_t w = 4 + q4(fabsf(sinf(t / 400.f)) * 8);
  fb->fillRect(0, 0, SCREEN, w, pal.white);
  fb->fillRect(0, SCREEN - w, SCREEN, w, pal.white);
  fb->fillRect(0, 0, w, SCREEN, pal.white);
  fb->fillRect(SCREEN - w, 0, w, SCREEN, pal.white);
  quotaBlocks(pal.off, pal.on);
}

// "Done": squinting eyes bounce then settle, sparkles.
static void sceneDone(uint32_t t, uint32_t e) {
  fb->fillScreen(pal.bg);
  float k = e < 2400 ? 1.f - e / 2400.f : 0.f;
  int16_t dy = -q4(fabsf(sinf(e / 150.f)) * 12 * k);
  chevron(28, EY + 4 + dy, false, pal.ink);
  chevron(172, EY + 4 + dy, true, pal.ink);
  static const int16_t SP[][3] = {{118, 8, 0}, {100, 58, 500}, {150, 88, 1000}, {206, -14, 1500}};
  static const int8_t R[] = {0, 1, 2, 1, 0, 0};
  for (auto& s : SP) spark(s[0], EY + s[1], R[((t + s[2]) / 140) % 6], pal.hot);
  quotaBlocks(pal.off, pal.on);
}

// "Sleep": no computer, eyes closed, rising z's.
static void sceneSleep(uint32_t t) {
  fb->fillScreen(pal.bg);
  eyes(0, 12, 8, EY, pal.ink);
  for (int i = 0; i < 3; i++) {
    float p = fmodf(t / 2600.f + i / 3.f, 1.f);
    text("z", q4(168 + p * 36), q4(70 - p * 56), p < 0.5f ? 2 : 3, pal.ink);
  }
}

// "Petted": a hand on its head. Smiling "^ ^" eyes and pink cheeks sway, hearts float up.
static void happyEye(int16_t x, int16_t y, uint16_t col) {
  static const char* ROWS[] = {"..XXX..", ".XXXXX.", "XX...XX", "X.....X"};
  for (int r = 0; r < 4; r++)
    for (int c = 0; c < 7; c++)
      if (ROWS[r][c] == 'X') fb->fillRect(x + c * 8, y + r * 8, 8, 8, col);
}

static void heart(int16_t x, int16_t y, uint16_t col) {
  static const char* ROWS[] = {".XX.XX.", "XXXXXXX", "XXXXXXX", ".XXXXX.", "..XXX..", "...X..."};
  for (int r = 0; r < 6; r++)
    for (int c = 0; c < 7; c++)
      if (ROWS[r][c] == 'X') fb->fillRect(x + c * 4, y + r * 4, 4, 4, col);
}

static void scenePetted(uint32_t t) {
  fb->fillScreen(pal.bg);
  int16_t dx = q4(sinf(t / 400.f) * 6);
  int16_t dy = -q4(fabsf(sinf(t / 300.f)) * 4);
  happyEye(20 + dx, EY + 12 + dy, pal.ink);
  happyEye(164 + dx, EY + 12 + dy, pal.ink);
  const uint16_t blush = rgb565(0xFF8FA3);
  fb->fillRect(12 + dx, EY + 60 + dy, 36, 12, blush);
  fb->fillRect(192 + dx, EY + 60 + dy, 36, 12, blush);
  for (int i = 0; i < 3; i++) {
    float p = fmodf(t / 1800.f + i / 3.f, 1.f);
    heart(q4(60 + i * 56 + sinf(t / 300.f + i) * 8), q4(190 - p * 150), pal.cream);
  }
}

// From reddest to yellowest; 9 is the old orange, for comparison.
const uint32_t SWATCHES[9] = {0xFF4A00, 0xFF5A00, 0xFF6A00, 0xFF7400, 0xFF7F00,
                          0xFF8A00, 0xFF9500, 0xF26B1D, 0xE2763A};

static void sceneSwatches() {
  fb->fillScreen(0);
  for (int i = 0; i < 9; i++) {
    int16_t x = (i % 3) * 80, y = (i / 3) * 80;
    fb->fillRect(x, y, 80, 80, rgb565(SWATCHES[i]));
    char n[2] = {char('1' + i), 0};
    text(n, x + 6, y + 6, 3, pal.ink);
  }
}

// Pairing: it looks at the code, a block bar counts down the time left.
static void scenePairing(uint32_t t) {
  fb->fillScreen(pal.bg);
  eyes(0, 8, min<int16_t>(40, blinkH(t, 3900, 0)), 16, pal.ink);
  text("CODE", 120 - 4 * 6, 100, 1, pal.on);
  // 6 digits at size 5: 30 px per character, grouped 3 + 3
  const char* c = pairCode();
  char a[4] = {c[0], c[1], c[2], 0}, b[4] = {c[3], c[4], c[5], 0};
  text(a, 18, 120, 5, pal.ink);
  text(b, 132, 120, 5, pal.ink);
  int n = (int)ceilf(pairRemaining() * 10);
  for (int i = 0; i < 10; i++) fb->fillRect(40 + i * 16, 196, 12, 8, i < n ? pal.on : pal.off);
}

// Welcome: happy squinting eyes, sparkles, "Hello!".
static void sceneWelcome(uint32_t t, uint32_t e) {
  fb->fillScreen(pal.bg);
  int16_t dy = -q4(fabsf(sinf(e / 140.f)) * 10);
  chevron(28, EY + 4 + dy, false, pal.ink);
  chevron(172, EY + 4 + dy, true, pal.ink);
  static const int16_t SP[][3] = {{120, 0, 0}, {16, 20, 300}, {224, 30, 600}, {96, 76, 900}, {150, 96, 1200}};
  static const int8_t R[] = {0, 1, 2, 3, 2, 1, 0, 0};
  for (auto& s : SP) spark(s[0], EY + s[1], R[((t + s[2]) / 110) % 8], pal.hot);
  text("Hello!", 120 - 6 * 9, 176, 3, pal.cream);
}

#define WELCOME_MS 4000UL

void render(uint32_t now) {
  if (!fb || !fb->ok()) return;
  if (pairActive()) { scenePairing(now); return; }
  if (model.welcomeAt) {
    uint32_t e = now - model.welcomeAt;
    if (e < WELCOME_MS) { sceneWelcome(now, e); return; }
    model.welcomeAt = 0;
  }
  if (model.swatches) { sceneSwatches(); return; }
  if (touchActive()) { scenePetted(now); return; }
  uint32_t e = now - model.moodSince;
  switch (model.mood) {
    case Mood::Idle:    sceneIdle(now); break;
    case Mood::Working: sceneWorking(now); break;
    case Mood::Waiting: sceneWaiting(now); break;
    case Mood::Done:    sceneDone(now, e); break;
    case Mood::Sleep:   sceneSleep(now); break;
  }
}

void bootSplash() {
  tft.fillScreen(pal.bg);
  for (uint16_t i = 0; i < LOGO_SEG_COUNT; i++) {
    int16_t x1 = pgm_read_word(&LOGO_SEGS[i][0]), y1 = pgm_read_word(&LOGO_SEGS[i][1]);
    int16_t x2 = pgm_read_word(&LOGO_SEGS[i][2]), y2 = pgm_read_word(&LOGO_SEGS[i][3]);
    tft.drawLine(x1, y1, x2, y2, ST77XX_WHITE);
    tft.drawLine(x1 + 1, y1, x2 + 1, y2, ST77XX_WHITE);
    if (i % 4 == 0) delay(8);
  }
  for (uint16_t i = 0; i < LOGO_TRI_COUNT; i++) {
    tft.fillTriangle(pgm_read_word(&LOGO_TRIS[i][0]), pgm_read_word(&LOGO_TRIS[i][1]),
                     pgm_read_word(&LOGO_TRIS[i][2]), pgm_read_word(&LOGO_TRIS[i][3]),
                     pgm_read_word(&LOGO_TRIS[i][4]), pgm_read_word(&LOGO_TRIS[i][5]),
                     ST77XX_WHITE);
  }
  delay(900);
}

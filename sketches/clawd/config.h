// Hardware settings and constants of the Clawd firmware.
#pragma once

#define FW_VERSION "0.2.0"

// Wiring (same as clawd-mochi)
#define PIN_TFT_CS   4
#define PIN_TFT_DC   1
#define PIN_TFT_RST  2
#define PIN_TFT_BL   3
#define PIN_TFT_SCK  8
#define PIN_TFT_MOSI 10

#define SCREEN 240

// One frame every 40 ms, i.e. 25 frames per second.
#define FRAME_MS 40
// Demo mode: how long each state is shown.
#define DEMO_STEP_MS 5000UL

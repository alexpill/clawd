// Réglages matériels et constantes du firmware Clawd.
#pragma once

#define FW_VERSION "0.2.0"

// Câblage (identique à clawd-mochi)
#define PIN_TFT_CS   4
#define PIN_TFT_DC   1
#define PIN_TFT_RST  2
#define PIN_TFT_BL   3
#define PIN_TFT_SCK  8
#define PIN_TFT_MOSI 10

#define SCREEN 240

// Sans nouvelles du PC pendant ce temps, Clawd s'endort.
#define HOST_TIMEOUT_MS 90000UL
// « Fini » repasse en « repos » au bout de ce temps.
#define DONE_TIMEOUT_MS (15UL * 60UL * 1000UL)
// Une image toutes les 40 ms, soit 25 images par seconde.
#define FRAME_MS 40
// Mode démo : durée de chaque état.
#define DEMO_STEP_MS 5000UL

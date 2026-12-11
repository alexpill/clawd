// Écran : initialisation, image en mémoire, rétroéclairage et couleurs.
#pragma once
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>

extern Adafruit_ST7789 tft;
extern GFXcanvas16* fb;   // image 240×240 dessinée en mémoire puis envoyée d'un coup

struct Palette {
  uint16_t bg;     // orange du fond, réglable pour coller au PLA
  uint16_t ink;    // yeux
  uint16_t cream;  // bulles, texte clair
  uint16_t deep;   // touches du clavier
  uint16_t off;    // blocs de quota vides
  uint16_t on;     // blocs de quota pleins
  uint16_t hot;    // touches enfoncées, étincelles, alerte quota
  uint16_t white;  // cadre « il t'attend »
};
extern Palette pal;

uint16_t rgb565(uint32_t rgb);
void displayBegin();
void displayPush();
void paletteRefresh();  // après un changement de cfg.bg
void applyLight();      // tient compte du sommeil

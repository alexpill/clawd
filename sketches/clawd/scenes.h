// Dessin des états de Clawd (style « Pixel pur », travail = « Tape »).
#pragma once
#include <Arduino.h>

void bootSplash();          // logo au démarrage, directement à l'écran
void render(uint32_t now);  // dessine l'image courante dans fb

// Mire de couleurs pour régler l'orange du fond sur celui du PLA.
extern const uint32_t MIRE[9];

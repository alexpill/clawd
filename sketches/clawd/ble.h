// Transport Bluetooth basse consommation : un service à deux caractéristiques,
// RX (l'ordinateur écrit des lignes) et TX (Clawd répond par notifications).
// Le lien est chiffré (appairage BLE « Just Works ») ; l'autorisation, elle,
// passe par l'appairage par code de auth.h.
#pragma once
#include <Arduino.h>

#define CLAWD_SVC_UUID "4c415744-0001-4b1d-9e7f-c1a3d0c0ffee"
#define CLAWD_RX_UUID  "4c415744-0002-4b1d-9e7f-c1a3d0c0ffee"
#define CLAWD_TX_UUID  "4c415744-0003-4b1d-9e7f-c1a3d0c0ffee"

void bleBegin();
void bleLoop();          // traite les lignes reçues (dans loop())
bool bleConnected();
const char* bleName();   // « Clawd-XXXX »
void bleForgetAll();     // oublie les liens BLE chiffrés (réinitialisation)

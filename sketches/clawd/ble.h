// Bluetooth Low Energy transport: one service with two characteristics,
// RX (the computer writes lines) and TX (Clawd answers with notifications).
// The link is encrypted ("Just Works" BLE bonding); authorization itself goes
// through the code pairing in auth.h.
#pragma once
#include <Arduino.h>

#define CLAWD_SVC_UUID "4c415744-0001-4b1d-9e7f-c1a3d0c0ffee"
#define CLAWD_RX_UUID  "4c415744-0002-4b1d-9e7f-c1a3d0c0ffee"
#define CLAWD_TX_UUID  "4c415744-0003-4b1d-9e7f-c1a3d0c0ffee"

void bleBegin();
void bleLoop();          // handles received lines (from loop())
bool bleConnected();
const char* bleName();   // "Clawd-XXXX"
void bleForgetAll();     // forgets encrypted BLE bonds (factory reset)

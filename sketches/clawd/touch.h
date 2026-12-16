// Feeling a hand on Clawd's head through Wi-Fi channel state information (CSI): it listens
// passively to the busiest channel, without joining any network, and notices when every
// transmitter's signal is disturbed at once. Experiment: sketches/clawd_csi.
#pragma once
#include <Arduino.h>

void touchBegin();             // starts listening if cfg.touch
void touchEnable(bool on);
void touchLoop(uint32_t now);
bool touchActive();            // a hand is on the head
void touchReport(Print& out);  // one line of diagnostics

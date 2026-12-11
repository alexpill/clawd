// Text commands, one per line, the same over USB and Bluetooth.
//
// Without authentication:
//   hello                         version, number of paired computers, nonce
//   auth <id> <hmac>              authenticate (see auth.h)
//   pair start | pair cancel      show / hide the pairing code
//   pair <code> [name]            pair this computer -> "ok <id> <key>"
//   ping                          -> pong
//   reset                         factory reset (USB only)
//
// Authenticated:
//   state idle|working|waiting|done|sleep
//   quota <0-100> | quota off
//   set <setting> <value> | get   settings (see settings.h)
//   swatch [n]                    color swatches; n picks orange n
//   welcome                       welcome animation
//   demo                          cycles through the states
//   hosts | forget <id>           paired computers
//   info                          current state
//
// Replies: "ok …", "pong", "clawd …" or "err <reason>".
#pragma once
#include <Arduino.h>
#include "auth.h"

void handleLine(String line, Session& s, Print& out);
void protocolTick(uint32_t now);  // timers: sleep without a computer, demo, end of `done`

// Code pairing and computer authentication.
//
// Pairing: the computer sends `pair start`, Clawd shows a 6-digit code, the
// computer sends back `pair <code> <name>`. Clawd then creates a secret key for
// that computer, hands it over once, and keeps it.
//
// Connecting: `hello` gives a nonce, the computer answers
// `auth <id> <HMAC-SHA256(key, nonce) in hex>`. The key never travels again
// after pairing.
#pragma once
#include <Arduino.h>

#define MAX_HOSTS 4

// A conversation with one computer, per transport.
struct Session {
  bool usb = false;      // USB allows a factory reset
  bool authed = false;
  int8_t host = -1;
  char nonce[33] = {0};
};

void authLoad();
uint8_t hostCount();
void newNonce(Session& s);
bool authCheck(Session& s, const String& id, const String& macHex);
void hostsPrint(Print& out);
bool hostForget(const String& id);

void pairStart();
void pairCancel();
bool pairActive();
const char* pairCode();
float pairRemaining();  // from 1 to 0 during the pairing window
bool pairFinish(const String& code, const String& name, String& id, String& keyHex, String& err);

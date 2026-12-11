// Appairage par code et authentification des ordinateurs.
//
// Appairage : l'ordinateur envoie « pair start », Clawd affiche un code à
// 6 chiffres, l'ordinateur renvoie « pair <code> <nom> ». Clawd crée alors une
// clé secrète pour cet ordinateur, la lui donne une seule fois et la garde.
//
// Connexion : « hello » donne un nonce, l'ordinateur répond
// « auth <id> <HMAC-SHA256(clé, nonce) en hexa> ». La clé ne circule jamais
// après l'appairage.
#pragma once
#include <Arduino.h>

#define MAX_HOSTS 4

// Une conversation avec un ordinateur, par transport.
struct Session {
  bool usb = false;      // l'USB autorise la réinitialisation d'usine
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
float pairRemaining();  // de 1 à 0 pendant la fenêtre d'appairage
bool pairFinish(const String& code, const String& name, String& id, String& keyHex, String& err);

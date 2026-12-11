// Commandes texte, une par ligne, identiques en USB et en Bluetooth.
//
// Sans authentification :
//   hello                         version, nombre d'ordinateurs appairés, nonce
//   auth <id> <hmac>              s'authentifier (voir auth.h)
//   pair start | pair cancel      afficher / retirer le code d'appairage
//   pair <code> [nom]             appairer cet ordinateur → « ok <id> <clé> »
//   ping                          → pong
//   reset                         réinitialisation d'usine (USB seulement)
//
// Authentifié :
//   state idle|working|waiting|done|sleep
//   quota <0-100> | quota off
//   set <réglage> <valeur> | get  réglages (voir settings.h)
//   mire [n]                      mire de couleurs, n = choisit l'orange n
//   welcome                       animation de bienvenue
//   demo                          fait défiler les états
//   hosts | forget <id>           ordinateurs appairés
//   info                          état courant
//
// Réponses : « ok … », « pong », « clawd … » ou « err <raison> ».
#pragma once
#include <Arduino.h>
#include "auth.h"

void handleLine(String line, Session& s, Print& out);
void protocolTick(uint32_t now);  // délais : sommeil sans PC, démo, fin de « fini »

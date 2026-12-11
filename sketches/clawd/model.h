// L'état de Clawd, indépendant de la façon dont il reçoit ses ordres (USB, BLE…).
#pragma once
#include <Arduino.h>

enum class Mood : uint8_t { Idle, Working, Waiting, Done, Sleep };

struct Model {
  Mood     mood         = Mood::Sleep;
  uint32_t moodSince    = 0;      // millis() du dernier changement d'état
  int8_t   quota        = -1;     // quota 5 h en %, -1 = inconnu (barre masquée)
  bool     hostSeen     = false;  // un ordinateur appairé nous a parlé récemment
  uint32_t lastHost     = 0;
  bool     demo         = false;  // fait défiler les états tout seul
  uint32_t demoNext     = 0;
  bool     mire         = false;  // affiche la mire de couleurs
  uint32_t welcomeAt    = 0;      // début de l'animation de bienvenue (0 = aucune)
};

extern Model model;

const char* moodName(Mood m);
bool parseMood(const String& s, Mood& out);
void setMood(Mood m);

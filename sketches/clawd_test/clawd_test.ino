// Test écran ST7789 1.54" 240x240 (8 broches, avec CS) sur ESP32-C3 Super Mini
// Librairies (Gestionnaire de bibliothèques Arduino) : "Adafruit ST7735 and ST7789 Library" + "Adafruit GFX Library"
// Carte : "ESP32C3 Dev Module", Outils > USB CDC On Boot : Enabled

#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>

#define TFT_SCLK 8   // SCL
#define TFT_MOSI 10  // SDA
#define TFT_RST  2   // RES
#define TFT_DC   1   // DC
#define TFT_BL   3   // BLK
#define TFT_CS   4   // CS

Adafruit_ST7789 tft(TFT_CS, TFT_DC, TFT_MOSI, TFT_SCLK, TFT_RST);

const uint16_t ORANGE = 0xDB28;  // orange Claude approx.

void setup() {
  Serial.begin(115200);
  pinMode(TFT_BL, OUTPUT);
  digitalWrite(TFT_BL, HIGH);

  tft.init(240, 240);
  tft.setRotation(0);

  tft.fillScreen(ST77XX_RED);   delay(400);
  tft.fillScreen(ST77XX_GREEN); delay(400);
  tft.fillScreen(ST77XX_BLUE);  delay(400);

  tft.fillScreen(ST77XX_BLACK);
  // petit visage : deux yeux
  tft.fillRoundRect(60, 80, 30, 50, 8, ORANGE);
  tft.fillRoundRect(150, 80, 30, 50, 8, ORANGE);
  tft.setTextColor(ST77XX_WHITE);
  tft.setTextSize(2);
  tft.setCursor(50, 180);
  tft.print("Ca marche !");
  Serial.println("Ecran OK");
}

void loop() {
  // clignement des yeux
  delay(2500);
  tft.fillRect(60, 80, 30, 50, ST77XX_BLACK);
  tft.fillRect(150, 80, 30, 50, ST77XX_BLACK);
  tft.fillRect(60, 102, 30, 6, ORANGE);
  tft.fillRect(150, 102, 30, 6, ORANGE);
  delay(150);
  tft.fillRect(60, 102, 30, 6, ST77XX_BLACK);
  tft.fillRect(150, 102, 30, 6, ST77XX_BLACK);
  tft.fillRoundRect(60, 80, 30, 50, 8, ORANGE);
  tft.fillRoundRect(150, 80, 30, 50, 8, ORANGE);
}

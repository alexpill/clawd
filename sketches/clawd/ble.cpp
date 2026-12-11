#include "ble.h"
#include "protocol.h"
#include <NimBLEDevice.h>
#include "esp_mac.h"

static NimBLEServer* server = nullptr;
static NimBLECharacteristic* tx = nullptr;
static char name[16] = "Clawd";

// Les rappels NimBLE tournent dans une autre tâche : on passe les octets
// reçus à loop() sous verrou.
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static String inbox;
static volatile bool connected = false;
static volatile bool justDisconnected = false;
static uint16_t connHandle = 0;

static Session session;
static String lineBuf;

// Accumule la réponse, envoyée ensuite en morceaux de la taille du MTU.
class BleOut : public Print {
 public:
  String buf;
  size_t write(uint8_t c) override { buf += (char)c; return 1; }
};

class ServerCB : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer*, NimBLEConnInfo& info) override {
    connHandle = info.getConnHandle();
    connected = true;
  }
  void onDisconnect(NimBLEServer*, NimBLEConnInfo&, int) override {
    connected = false;
    justDisconnected = true;
    NimBLEDevice::startAdvertising();
  }
};

class RxCB : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* c, NimBLEConnInfo&) override {
    NimBLEAttValue v = c->getValue();
    portENTER_CRITICAL(&mux);
    if (inbox.length() < 1024) inbox.concat((const char*)v.data(), v.length());
    portEXIT_CRITICAL(&mux);
  }
};

void bleBegin() {
  uint8_t mac[6];
  esp_read_mac(mac, ESP_MAC_BT);
  snprintf(name, sizeof name, "Clawd-%02X%02X", mac[4], mac[5]);

  NimBLEDevice::init(name);
  NimBLEDevice::setSecurityAuth(true, false, true);  // lien chiffré, retenu, LE Secure Connections
  NimBLEDevice::setSecurityIOCap(BLE_HS_IO_NO_INPUT_OUTPUT);

  server = NimBLEDevice::createServer();
  server->setCallbacks(new ServerCB());
  NimBLEService* svc = server->createService(CLAWD_SVC_UUID);
  NimBLECharacteristic* rx = svc->createCharacteristic(
      CLAWD_RX_UUID, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR | NIMBLE_PROPERTY::WRITE_ENC);
  rx->setCallbacks(new RxCB());
  tx = svc->createCharacteristic(CLAWD_TX_UUID, NIMBLE_PROPERTY::NOTIFY | NIMBLE_PROPERTY::READ |
                                                    NIMBLE_PROPERTY::READ_ENC);
  svc->start();

  NimBLEAdvertising* adv = NimBLEDevice::getAdvertising();
  adv->addServiceUUID(CLAWD_SVC_UUID);
  adv->setName(name);
  adv->enableScanResponse(true);
  adv->start();
}

static void send(const String& s) {
  if (!connected || !tx) return;
  size_t chunk = max<int>(20, server->getPeerMTU(connHandle) - 3);
  for (size_t i = 0; i < s.length(); i += chunk) {
    size_t n = min(chunk, s.length() - i);
    tx->setValue((const uint8_t*)s.c_str() + i, n);
    tx->notify();
  }
}

void bleLoop() {
  if (justDisconnected) {
    justDisconnected = false;
    session = Session();
    lineBuf = "";
  }
  String data;
  portENTER_CRITICAL(&mux);
  data = inbox;
  inbox = "";
  portEXIT_CRITICAL(&mux);

  for (size_t i = 0; i < data.length(); i++) {
    char c = data[i];
    if (c == '\n' || c == '\r') {
      if (lineBuf.length()) {
        BleOut out;
        handleLine(lineBuf, session, out);
        send(out.buf);
      }
      lineBuf = "";
    } else if (lineBuf.length() < 160) {
      lineBuf += c;
    }
  }
}

bool bleConnected() { return connected; }
const char* bleName() { return name; }
void bleForgetAll() { NimBLEDevice::deleteAllBonds(); }

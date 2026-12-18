/*
  JARVIS WiFi Cihazi - ornek (ESP32 + role ya da LED)

  JARVIS iki adres kullanir:
    http://<ESP32_IP>/cmd?c=KOMUT   -> komutu calistirir
    http://<ESP32_IP>/durum         -> cihazin durumunu yazar

  Kurulum:
    1) wifi_ayarlar.ornek.h dosyasini wifi_ayarlar.h adiyla kopyala, WiFi bilgilerini yaz.
    2) Tools > Board: "ESP32 Dev Module". Yukle, Seri Monitor'u (115200) ac, IP adresini not al.
       Modemden bu cihaza sabit IP ver; yoksa adres degisebilir.
    3) JARVIS klasorunde data/cihazlar.json dosyasina ekle (ornek: cihazlar.ornek.json):
         [{"ad": "masa lambasi", "ip": "192.168.1.50", "komutlar": ["ac", "kapat", "degistir"]}]

  Yeni komut: asagidaki komutCalistir() icine bir satir ekle, sonra cihazlar.json'daki listeye de yaz.
  Listede olmayan komutu JARVIS gondermez, burada olmayan komutu da cihaz reddeder.

  UYARI: Bu adreslerde sifre yoktur; ayni WiFi agindaki herkes cihazi kullanabilir. Modemde port acma.
  220 V tasiyan roleyi yalnizca kapali kutuda ve isi bilen biriyle bagla.
*/

#include <WiFi.h>
#include <WebServer.h>

// WiFi sifresi bu dosyaya yazilmaz; wifi_ayarlar.h .gitignore'dadir, GitHub'a gitmez.
#if __has_include("wifi_ayarlar.h")
#include "wifi_ayarlar.h"
#else
#warning "wifi_ayarlar.h yok: WiFi baglanmaz. wifi_ayarlar.ornek.h dosyasini kopyala."
#define WIFI_AG_ADI "WIFI_ADIN"
#define WIFI_SIFRE  "WIFI_SIFREN"
#endif

// ---- PIN AYARLARI ----
#define CIKIS_PIN   2       // cogu ESP32 kartinda dahili LED; role icin orn. 26
#define ACIK_SEVIYE HIGH    // role LOW ile cekiyorsa LOW yap

WebServer server(80);
bool acik = false;

void cikisiAyarla(bool yeni) {
  acik = yeni;
  digitalWrite(CIKIS_PIN, acik ? ACIK_SEVIYE : !ACIK_SEVIYE);
}

// Bilinen komutsa calistirir ve true doner.
bool komutCalistir(const String& komut) {
  if (komut == "ac")       { cikisiAyarla(true);  return true; }
  if (komut == "kapat")    { cikisiAyarla(false); return true; }
  if (komut == "degistir") { cikisiAyarla(!acik); return true; }
  return false;
}

void handleCmd() {
  if (!komutCalistir(server.arg("c"))) {
    server.send(400, "text/plain", "BILINMEYEN KOMUT");
    return;
  }
  Serial.println("Komut: " + server.arg("c"));
  server.send(200, "text/plain", acik ? "ACILDI" : "KAPANDI");
}

void handleDurum() { server.send(200, "text/plain", acik ? "ACIK" : "KAPALI"); }

void setup() {
  Serial.begin(115200);
  pinMode(CIKIS_PIN, OUTPUT);
  cikisiAyarla(false);

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);      // baglanti koparsa kendiliginden yeniden dener
  WiFi.begin(WIFI_AG_ADI, WIFI_SIFRE);

  server.on("/cmd", handleCmd);
  server.on("/durum", handleDurum);
  server.begin();
}

void loop() {
  static bool bagliydi = false;
  bool bagli = WiFi.status() == WL_CONNECTED;
  if (bagli && !bagliydi) {
    Serial.print("WiFi baglandi. JARVIS icin IP: ");
    Serial.println(WiFi.localIP());
  }
  bagliydi = bagli;
  server.handleClient();
  delay(2);
}

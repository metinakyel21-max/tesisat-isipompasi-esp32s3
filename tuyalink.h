// Tuya bulutuna (TuyaLink, MQTT standart protokol) doluluk + sensor arizasi raporu.
// Home Assistant baglantisindan bagimsiz: Tuya'ya ulasilamazsa kart normal calismaya devam eder.
// Belge: developer.tuya.com/en/docs/iot/MQTT-protocol (kullanici adi/parola HMAC-SHA256, TLS 8883).
#pragma once
#include <ctime>
#include <cmath>
#include <string>
#include <mutex>
#include <map>
#include <vector>
#include <cstdlib>
#include "mqtt_client.h"
#include "mbedtls/md.h"
#include "esphome/core/log.h"

namespace tuyalink {

static const char *const TAG = "tuyalink";
// Tuya sunucusunun kok sertifikasi (Go Daddy Root CA - G2, 2037 sonuna kadar gecerli)
static const char *const KOK_SERTIFIKA =
    "-----BEGIN CERTIFICATE-----\n"
    "MIIDxTCCAq2gAwIBAgIBADANBgkqhkiG9w0BAQsFADCBgzELMAkGA1UEBhMCVVMx\n"
    "EDAOBgNVBAgTB0FyaXpvbmExEzARBgNVBAcTClNjb3R0c2RhbGUxGjAYBgNVBAoT\n"
    "EUdvRGFkZHkuY29tLCBJbmMuMTEwLwYDVQQDEyhHbyBEYWRkeSBSb290IENlcnRp\n"
    "ZmljYXRlIEF1dGhvcml0eSAtIEcyMB4XDTA5MDkwMTAwMDAwMFoXDTM3MTIzMTIz\n"
    "NTk1OVowgYMxCzAJBgNVBAYTAlVTMRAwDgYDVQQIEwdBcml6b25hMRMwEQYDVQQH\n"
    "EwpTY290dHNkYWxlMRowGAYDVQQKExFHb0RhZGR5LmNvbSwgSW5jLjExMC8GA1UE\n"
    "AxMoR28gRGFkZHkgUm9vdCBDZXJ0aWZpY2F0ZSBBdXRob3JpdHkgLSBHMjCCASIw\n"
    "DQYJKoZIhvcNAQEBBQADggEPADCCAQoCggEBAL9xYgjx+lk09xvJGKP3gElY6SKD\n"
    "E6bFIEMBO4Tx5oVJnyfq9oQbTqC023CYxzIBsQU+B07u9PpPL1kwIuerGVZr4oAH\n"
    "/PMWdYA5UXvl+TW2dE6pjYIT5LY/qQOD+qK+ihVqf94Lw7YZFAXK6sOoBJQ7Rnwy\n"
    "DfMAZiLIjWltNowRGLfTshxgtDj6AozO091GB94KPutdfMh8+7ArU6SSYmlRJQVh\n"
    "GkSBjCypQ5Yj36w6gZoOKcUcqeldHraenjAKOc7xiID7S13MMuyFYkMlNAJWJwGR\n"
    "tDtwKj9useiciAF9n9T521NtYJ2/LOdYq7hfRvzOxBsDPAnrSTFcaUaz4EcCAwEA\n"
    "AaNCMEAwDwYDVR0TAQH/BAUwAwEB/zAOBgNVHQ8BAf8EBAMCAQYwHQYDVR0OBBYE\n"
    "FDqahQcQZyi27/a9BUFuIMGU2g/eMA0GCSqGSIb3DQEBCwUAA4IBAQCZ21151fmX\n"
    "WWcDYfF+OwYxdS2hII5PZYe096acvNjpL9DbWu7PdIxztDhC2gV7+AJ1uP2lsdeu\n"
    "9tfeE8tTEH6KRtGX+rcuKxGrkLAngPnon1rpN5+r5N9ss4UXnT3ZJE95kTXWXwTr\n"
    "gIOrmgIttRD02JDHBHNA7XIloKmf7J6raBKZV8aPEjoJpL1E/QYVN8Gb5DKj7Tjo\n"
    "2GTzLH4U/ALqn83/B2gX2yKQOC16jdFU8WnjXzPKej17CuPKf1855eJ1usV2GDPO\n"
    "LPAvTK33sefOT6jEm0pUBsV/fdUID+Ic/n4XuKxe9tQWskMJDE32p2u0mYRlynqI\n"
    "4uJEvlz36hz1\n"
    "-----END CERTIFICATE-----\n";
static const char *const SUNUCU = "mqtts://m1.tuyaeu.com:8883";  // Orta Avrupa veri merkezi

static esp_mqtt_client_handle_t istemci = nullptr;
static volatile bool bagli = false;
static uint32_t kopma_ms = 0;  // baglanti yokken gecen sure takibi
static uint32_t son_bagli_ms = 0;  // en son bagli gorulme (uzun kopuklukta kart yeniden baslar)
static uint32_t mesaj_no = 0;
static std::string cihaz, kullanici, parola, istemci_id, konu_rapor;

inline std::string hmac_hex(const std::string &anahtar, const std::string &metin) {
  unsigned char cikti[32];
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),
                  reinterpret_cast<const unsigned char *>(anahtar.data()), anahtar.size(),
                  reinterpret_cast<const unsigned char *>(metin.data()), metin.size(), cikti);
  char hex[65];
  for (int i = 0; i < 32; i++) snprintf(hex + 2 * i, 3, "%02x", cikti[i]);
  return std::string(hex, 64);
}

// --- Uygulamadan gelen ayarlar (property/set) ---
// MQTT gorevi kuyruga yazar, ana dongu (bekleyen) okur: kilitle korunur.
static std::mutex ayar_kilit;
static std::vector<std::string> ayar_kuyrugu;

// JSON icinde "anahtar": konumunu bulur; degerin ilk karakterinin konumunu dondurur.
inline size_t json_deger_konum(const std::string &j, const char *anahtar) {
  std::string ara = std::string("\"") + anahtar + "\"";
  size_t p = j.find(ara);
  if (p == std::string::npos) return std::string::npos;
  p = j.find(':', p + ara.size());
  if (p == std::string::npos) return std::string::npos;
  return j.find_first_not_of(" \t\r\n", p + 1);
}

// "anahtar":"deger" metnini cikarir (\" ve \ kacislari desteklenir).
inline bool json_metin(const std::string &j, const char *anahtar, std::string &cikti) {
  size_t p = json_deger_konum(j, anahtar);
  if (p == std::string::npos || j[p] != '"') return false;
  cikti.clear();
  for (size_t i = p + 1; i < j.size(); i++) {
    char c = j[i];
    if (c == '\\' && i + 1 < j.size()) { cikti += j[++i]; continue; }
    if (c == '"') return true;
    cikti += c;
  }
  return false;
}

inline bool json_sayi(const std::string &j, const char *anahtar, float &cikti) {
  size_t p = json_deger_konum(j, anahtar);
  if (p == std::string::npos) return false;
  const char *bas = j.c_str() + p;
  char *son = nullptr;
  double v = strtod(bas, &son);
  if (son == bas || !std::isfinite(v)) return false;
  cikti = (float) v;
  return true;
}

inline bool json_mantik(const std::string &j, const char *anahtar, bool &cikti) {
  size_t p = json_deger_konum(j, anahtar);
  if (p == std::string::npos) return false;
  if (j.compare(p, 4, "true") == 0) { cikti = true; return true; }
  if (j.compare(p, 5, "false") == 0) { cikti = false; return true; }
  return false;
}

inline std::string json_kacis(const std::string &s) {
  std::string o;
  for (char c : s) {
    if (c == '"' || c == '\\') o += '\\';
    if ((unsigned char) c >= 0x20) o += c;
  }
  return o;
}

static void ayar_geldi(const std::string &j) {
  std::string msg_id;
  json_metin(j, "msgId", msg_id);
  {
    std::lock_guard<std::mutex> k(ayar_kilit);
    if (ayar_kuyrugu.size() < 8) ayar_kuyrugu.push_back(j);
  }
  ESP_LOGI(TAG, "Uygulamadan ayar geldi");
  std::string yanit = "{\"msgId\":\"" + json_kacis(msg_id) + "\",\"time\":" +
                      std::to_string((long long) ::time(nullptr) * 1000LL) + ",\"code\":0}";
  esp_mqtt_client_publish(istemci, ("tylink/" + cihaz + "/thing/property/set_response").c_str(), yanit.c_str(), 0, 1, 0);
}

// Ana donguden cagrilir: kuyruktaki ilk ayar mesajini verir.
inline bool bekleyen(std::string &j) {
  std::lock_guard<std::mutex> k(ayar_kilit);
  if (ayar_kuyrugu.empty()) return false;
  j = ayar_kuyrugu.front();
  ayar_kuyrugu.erase(ayar_kuyrugu.begin());
  return true;
}

static void olay(void *, esp_event_base_t, int32_t kimlik, void *veri) {
  auto *e = static_cast<esp_mqtt_event_handle_t>(veri);
  switch (kimlik) {
    case MQTT_EVENT_CONNECTED:
      bagli = true;
      ESP_LOGI(TAG, "Tuya'ya baglandi");
      esp_mqtt_client_subscribe(istemci, (std::string("tylink/") + cihaz + "/thing/property/report_response").c_str(), 1);
      esp_mqtt_client_subscribe(istemci, (std::string("tylink/") + cihaz + "/thing/property/set").c_str(), 1);
      break;
    case MQTT_EVENT_DISCONNECTED:
      bagli = false;
      ESP_LOGW(TAG, "Tuya baglantisi koptu");
      break;
    case MQTT_EVENT_DATA: {
      std::string konu(e->topic ? e->topic : "", e->topic_len);
      std::string j(e->data ? e->data : "", e->data_len);
      static const std::string SON = "/thing/property/set";
      if (konu.size() >= SON.size() && konu.compare(konu.size() - SON.size(), SON.size(), SON) == 0 &&
          e->current_data_offset == 0 && e->data_len == e->total_data_len) {
        ayar_geldi(j);
      }
      break;
    }
    case MQTT_EVENT_ERROR:
      ESP_LOGW(TAG, "Tuya MQTT hatasi (tip %d)", e->error_handle ? (int) e->error_handle->error_type : -1);
      break;
    default:
      break;
  }
}

// Parola zaman damgasi icerir: her (yeniden) baglanmada taze uretilir.
inline void durdur() {
  if (istemci == nullptr) return;
  esp_mqtt_client_stop(istemci);
  esp_mqtt_client_destroy(istemci);
  istemci = nullptr;
  bagli = false;
}

inline void baslat(const char *cihaz_id, const char *sir) {
  time_t simdi = ::time(nullptr);
  if (simdi < 1700000000) return;  // saat (SNTP) henuz gelmedi
  durdur();
  cihaz = cihaz_id;
  std::string ts = std::to_string((long long) simdi);
  kullanici = cihaz + "|signMethod=hmacSha256,timestamp=" + ts + ",secureMode=1,accessType=1";
  parola = hmac_hex(sir, "deviceId=" + cihaz + ",timestamp=" + ts + ",secureMode=1,accessType=1");
  istemci_id = "tuyalink_" + cihaz;
  konu_rapor = "tylink/" + cihaz + "/thing/property/report";

  esp_mqtt_client_config_t ayar = {};
  ayar.broker.address.uri = SUNUCU;
  ayar.broker.verification.certificate = KOK_SERTIFIKA;
  ayar.credentials.client_id = istemci_id.c_str();
  ayar.credentials.username = kullanici.c_str();
  ayar.credentials.authentication.password = parola.c_str();
  ayar.session.keepalive = 60;
  ayar.network.disable_auto_reconnect = true;  // yeniden baglanmayi (taze parolayla) biz yapariz
  istemci = esp_mqtt_client_init(&ayar);
  if (istemci == nullptr) return;
  esp_mqtt_client_register_event(istemci, MQTT_EVENT_ANY, olay, nullptr);
  esp_mqtt_client_start(istemci);
  kopma_ms = esphome::millis();
  ESP_LOGI(TAG, "Tuya'ya baglaniliyor");
}

// Yeniden deneme araligi: ilk deneme 1 dk sonra, her basarisizlikta iki katina cikar
// (1 -> 2 -> 4 dk), en fazla 5 dk. Baglaninca 1 dk'ya doner. Kart yorulmaz, kopukluk uzamaz.
static uint32_t bekleme_ms = 60000;

// Her 30 sn cagrilir.
inline void bekci(const char *cihaz_id, const char *sir) {
  if (bagli) { kopma_ms = esphome::millis(); son_bagli_ms = kopma_ms; bekleme_ms = 60000; return; }
  if (istemci == nullptr) { baslat(cihaz_id, sir); return; }   // ilk acilis
  if (esphome::millis() - kopma_ms > bekleme_ms) {
    baslat(cihaz_id, sir);
    bekleme_ms = bekleme_ms * 2 > 300000 ? 300000 : bekleme_ms * 2;
  }
}

// Wi-Fi varken 6 saat boyunca Tuya'ya baglanilamadiysa true (son care: kart yeniden baslar). 2026-12-15: eskiden 30 dk idi;
// internet kesintisinde yeniden baslamak internete cozum olmaz, ama kamera yayinini ve isi pompasi okumasini her 30 dk'da kesiyordu.
inline bool uzun_kopuk() {
  if (son_bagli_ms == 0) son_bagli_ms = esphome::millis();
  return !bagli && esphome::millis() - son_bagli_ms > 6UL * 60UL * 60UL * 1000UL;
}

// --- Rapor ---
// Her deger kendi JSON bicimiyle tutulur. Ayarlar (anlik) degisince hemen; olcumler degisince en erken
// 30 sn'de bir; hicbiri degismezse 5 dk'da bir hepsi (uygulama guncel kalsin). Yeniden baglanınca hepsi.
struct Deger { std::string simdi, gonderilen; bool anlik; };
static std::map<std::string, Deger> degerler;
static uint32_t son_rapor_ms = 0, son_tam_rapor_ms = 0;
static bool hepsi_gonderilecek = true;

inline void deger_ayarla(const char *k, const std::string &json, bool anlik) {
  Deger &d = degerler[k];
  d.simdi = json;
  d.anlik = anlik;
}
inline void sayi(const char *k, float v, float alt, float ust, bool anlik = false) {
  if (std::isnan(v)) return;
  long n = lroundf(v);
  if (n < (long) alt) n = (long) alt;
  if (n > (long) ust) n = (long) ust;
  deger_ayarla(k, std::to_string(n), anlik);
}
inline void mantik(const char *k, bool v, bool anlik = false) { deger_ayarla(k, v ? "true" : "false", anlik); }
inline void metin(const char *k, const std::string &v, bool anlik = true) {
  deger_ayarla(k, "\"" + json_kacis(v) + "\"", anlik);
}

inline void gonder() {
  if (!bagli || istemci == nullptr) { hepsi_gonderilecek = true; return; }
  uint32_t simdi = esphome::millis();
  bool tam = hepsi_gonderilecek || simdi - son_tam_rapor_ms > 300000;
  bool olcum_zamani = simdi - son_rapor_ms > 30000;
  long long ms = (long long) ::time(nullptr) * 1000LL;
  std::string z = std::to_string(ms), veri;
  for (auto &kv : degerler) {
    Deger &d = kv.second;
    bool gerek = tam || (d.simdi != d.gonderilen && (d.anlik || olcum_zamani));
    if (!gerek || d.simdi.empty()) continue;
    if (!veri.empty()) veri += ",";
    veri += "\"" + kv.first + "\":{\"value\":" + d.simdi + ",\"time\":" + z + "}";
    d.gonderilen = d.simdi;
  }
  if (veri.empty()) return;
  std::string json = "{\"msgId\":\"" + std::to_string(++mesaj_no) + "\",\"time\":" + z + ",\"data\":{" + veri + "}}";
  if (esp_mqtt_client_publish(istemci, konu_rapor.c_str(), json.c_str(), 0, 1, 0) < 0) { hepsi_gonderilecek = true; return; }
  son_rapor_ms = simdi;
  if (tam) { son_tam_rapor_ms = simdi; hepsi_gonderilecek = false; }
}

}  // namespace tuyalink

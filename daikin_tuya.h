// Tuya "PI ZERO 2 W" kartına ısı pompası değerleri (Pi'deki pi-tuya.py ile AYNI DP adları ve ölçekler).
// Ondalıklı sayılar x10 tamsayı; bool; yazı (<=32). Hat cevap vermiyorsa değerler SİLİNİR (bayat değer gitmesin),
// yalnız isi_pompasi_baglantisi=false gider.
#pragma once
#include "daikin_glue.h"
#include "tuyalink.h"
#include "esphome/components/wifi/wifi_component.h"
namespace daikin {
// Tuya ürününde DP 152-157 (basinc, debi, sicaklik, toplam_su, basinc_arizasi, sicaklik_arizasi) eklenince true yap.
static const bool TESISAT_DP_VAR = true;
struct TuyaNum { const char *kod; int idx; int carpan; };
static const TuyaNum TUYA_SAYI[] = {
  {"dis_hava", S01, 10}, {"boyler_tank", S02, 10}, {"cikis_suyu_yis", S03, 10}, {"cikis_suyu_yio", S04, 10},
  {"likit_hatti", S05, 10}, {"giris_suyu", S06, 10}, {"su_debisi", S07, 10}, {"su_basinci", S08, 10},
  {"boyler_hedef", S09, 10}, {"su_cikis_hedef", S10, 10}, {"inverter_akim", S27, 10},
  {"kompresor_frekansi", S35, 1}, {"su_pompasi_sinyali", S17, 1}, {"fan1_hizi", S16, 1}, {"eev", S36, 1},
};
static const char *const TUYA_BOOL[] = {"yedek_isitici_1", "yedek_isitici_2", "hizli_boyler", "mekan_isitma", "defrost", "yag_donusu", "su_pompasi"};
static const char *const TUYA_YAZI[] = {"cevirici_vana", "calisma_modu", "hata_tipi"};

inline void tuya_sil_hepsi() {
  for (auto &t : TUYA_SAYI) tuyalink::degerler.erase(t.kod);
  for (auto k : TUYA_BOOL) tuyalink::degerler.erase(k);
  for (auto k : TUYA_YAZI) tuyalink::degerler.erase(k);
  tuyalink::degerler.erase("sebeke_gucu");
}

inline void tuya_rapor() {
  Reader &r = inst();
  bool bagli = fresh();
  // ESP32 S3'ün kendi durumu (panelde "ESP32 S3" bloğu): Wi-Fi sinyali (DP109), açık kalma süresi saat x10 (DP107)
  if (esphome::wifi::global_wifi_component->is_connected()) {
    int rssi = esphome::wifi::global_wifi_component->wifi_rssi();
    if (rssi > -100 && rssi < 0) tuyalink::sayi("wifi_sinyali", rssi, -100, 0);
  }
  tuyalink::sayi("calisma_suresi", (millis() / 360000UL), 0, 1000000);
  tuyalink::mantik("isi_pompasi_baglantisi", bagli, true);
  if (!bagli) { tuya_sil_hepsi(); return; }
  for (auto &t : TUYA_SAYI) {
    float v = r.v[t.idx];
    if (std::isnan(v)) tuyalink::degerler.erase(t.kod); else tuyalink::sayi(t.kod, v * t.carpan, -100000, 100000);
  }
  if (std::isnan(r.power_w)) tuyalink::degerler.erase("sebeke_gucu"); else tuyalink::sayi("sebeke_gucu", r.power_w, -100000, 100000);
  const bool dolu[] = {r.bit_ok[B_YEDEK1], r.bit_ok[B_YEDEK2], r.bit_ok[B_HIZLI], r.bit_ok[B_MEKAN], true, true, r.bit_ok[B_POMPA]};
  const bool deger[] = {r.bit[B_YEDEK1], r.bit[B_YEDEK2], r.bit[B_HIZLI], r.bit[B_MEKAN], r.defrost, r.oil, r.bit[B_POMPA]};
  for (int i = 0; i < 7; i++) { if (dolu[i]) tuyalink::mantik(TUYA_BOOL[i], deger[i]); else tuyalink::degerler.erase(TUYA_BOOL[i]); }
  if (r.bit_ok[B_VANA]) tuyalink::metin("cevirici_vana", r.bit[B_VANA] ? "BOYLER" : "A.ISITMA", false); else tuyalink::degerler.erase("cevirici_vana");
  if (!r.mode.empty() && r.mode != "-") tuyalink::metin("calisma_modu", r.mode, false); else tuyalink::degerler.erase("calisma_modu");
  if (!r.error.empty() && r.error != "-") tuyalink::metin("hata_tipi", r.error, false); else tuyalink::degerler.erase("hata_tipi");
}
}  // namespace daikin

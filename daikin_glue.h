// ESPHome yapıştırıcı: tek Reader nesnesi + "taze değilse yok" yardımcıları.
#pragma once
#include <stdio.h>
#include "daikin_core.h"
namespace daikin {
inline Reader &inst() { static Reader r; return r; }
// Hat cevap vermiyorsa (45 sn) UYDURMA DEĞER YOK: NAN döner.
inline float val(int i) { Reader &r = inst(); return r.fresh(millis()) ? r.v[i] : NAN; }
inline bool fresh() { return inst().fresh(millis()); }
// Web sayfası için 134 değer (önce 26 önemli) <=230 baytlık parçalar halinde: PaketK (HA state sınırı 255).
// Bağlantı yoksa boş döner (sayfa "–" gösterir).
inline std::string paket(int k) { Reader &r = inst(); return (r.fresh(millis()) && k >= 0 && k < 8) ? r.paket_[k] : std::string(); }
}  // namespace daikin

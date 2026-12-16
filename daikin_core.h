// Alan/register haritası raomin/ESPAltherma (MIT, © 2020 Raomin) projesinden uyarlanmıştır; bkz. THIRD_PARTY_NOTICES.md
// Daikin Altherma / Rotex X10A okuma çekirdeği (ESPHome'dan bağımsız, PC'de test edilebilir).
// Kaynak: Pi Zero 2 W'deki kanıtlanmış daikin_main.py (C:\Projects\Daikin_HeatPump_Monitor).
// Seri: 9600 8E1. Sorgu: 0x03 0x40 <reg> <~toplam>. Cevap: 0x40 <reg> <uzunluk> veri... <~toplam>.
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <math.h>
#include <string.h>
#include <string>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

namespace daikin {

inline uint8_t crc(const uint8_t *b, size_t n) { uint8_t s = 0; for (size_t i = 0; i < n; i++) s += b[i]; return (uint8_t)(~s); }

// Register sırası (Pi'deki sorgulanan register'lar).
static const uint8_t REGS[] = {0x00, 0x10, 0x11, 0x20, 0x21, 0x30, 0x60, 0x61, 0x62, 0x63, 0x64};
enum { R00, R10, R11, R20, R21, R30, R60, R61, R62, R63, R64, NREG };
static const size_t FRAME_MAX = 80;

struct Frame { uint8_t d[FRAME_MAX]; size_t n = 0; bool ok = false; };

// Python clean_frame: b[i]==0x40 && b[i+1]==reg, toplam=uzunluk+2, çerçeve tam ve CRC doğru.
inline bool find_frame(const uint8_t *b, size_t n, uint8_t reg, Frame &out) {
  if (n < 5) return false;
  for (size_t i = 0; i + 4 < n; i++) {
    if (b[i] == 0x40 && b[i + 1] == reg) {
      size_t total = (size_t)b[i + 2] + 2;
      if (i + total <= n && total <= FRAME_MAX && crc(b + i, total - 1) == b[i + total - 1]) {
        memcpy(out.d, b + i, total); out.n = total; out.ok = true; return true;
      }
    }
  }
  return false;
}

inline int16_t s16le(const uint8_t *r) { return (int16_t)(r[0] | (r[1] << 8)); }
inline uint16_t u16le(const uint8_t *r) { return (uint16_t)(r[0] | (r[1] << 8)); }

// Sayısal sensör tanımı: (no, register, ofset, boyut, dönüşüm, min, max)
struct Def { const char *no; uint8_t reg; uint8_t off; uint8_t size; uint16_t conv; float mn, mx; };
enum {
  S01, S31, S02, S03, S04, S05, S06, S07, S08, S09, S10, S35, S27, S29, S17, S16, S36, S57, S24, NS
};
static const Def DEFS[NS] = {
  {"01", R20, 0, 2, 105, -40, 70},    // dış hava
  {"31", R20, 2, 2, 105, -40, 140},   // dış eşanjör
  {"02", R61, 10, 2, 105, -10, 90},   // boyler tank
  {"03", R61, 4, 2, 105, -10, 90},    // çıkış suyu YIS
  {"04", R61, 2, 2, 105, -10, 90},    // çıkış suyu YIÖ
  {"05", R61, 6, 2, 105, -40, 90},    // likit hattı
  {"06", R61, 8, 2, 105, -10, 90},    // giriş suyu
  {"07", R62, 9, 2, 105, 0, 100},     // debi l/dk
  {"08", R62, 11, 1, 156, 0, 6},      // su basıncı bar
  {"09", R60, 7, 2, 105, 0, 90},      // boyler hedef
  {"10", R60, 9, 2, 105, 0, 90},      // su çıkış hedef
  {"35", R30, 0, 1, 152, 0, 150},     // kompresör rps
  {"27", R21, 0, 2, 105, 0, 60},      // inverter primer akım A
  {"29", R21, 4, 2, 101, 0, 300},     // N fazı voltajı
  {"17", R62, 12, 1, 152, NAN, NAN},  // su pompası sinyali
  {"16", R30, 1, 1, 211, 0, 2000},    // fan 1
  {"36", R30, 3, 2, 151, 0, 2000},    // EEV
  {"57", R61, 12, 2, 105, -10, 50},   // iç ortam
  {"24", R20, 4, 2, 105, -40, 140},   // kompresör basma borusu
};

// Bit sensörleri (conv 30x: bit = conv%10). (ad, register, ofset, bit)
struct BitDef { uint8_t reg; uint8_t off; uint8_t bit; };
enum { B_YEDEK1, B_YEDEK2, B_HIZLI, B_MEKAN, B_POMPA, B_VANA, B_RAWDEF, B_RAWOIL, NB };
static const BitDef BITS[NB] = {
  {R60, 12, 4}, {R60, 12, 3}, {R62, 2, 4}, {R62, 2, 3}, {R60, 12, 1}, {R60, 12, 6}, {R10, 1, 4}, {R10, 1, 3},
};

inline float convert(uint16_t conv, const uint8_t *r, uint8_t size) {
  switch (conv) {
    case 101: return (float)s16le(r);
    case 105: return size == 1 ? r[0] * 0.1f : s16le(r) * 0.1f;
    case 151: return (float)u16le(r);
    case 152: return (float)r[0];
    case 156: return r[0] * 0.1f;
    case 211: return (float)(r[0] * 10);
  }
  return NAN;
}

inline const char *mode_name(uint8_t b) {
  switch (b >> 4) { case 0: return "KAPALI"; case 1: return "ISITMA"; case 2: return "SOĞUTMA"; case 4: return "BOYLER";
    case 5: return "ISITMA+BOYLER"; case 6: return "SOĞUTMA+BOYLER"; }
  return "-";
}
inline const char *error_name(uint8_t b) {
  switch (b) { case 0: return "NORMAL"; case 1: return "HATA"; case 2: return "UYARI"; case 3: return "DİKKAT"; }
  return "-";
}

// Olay (DEFROST / YAĞ DÖNÜŞÜ) ayrımı sabitleri — Pi ile aynı.
static const float FROST_COIL_C = 0.0f;
static const uint32_t FROST_LOOKBACK_S = 1800, FROST_MIN_COLD_S = 600, EVENT_STALE_IDLE_S = 600;
static const float FALLBACK_DEFROST_OUTDOOR_C = 7.0f;
static const size_t HIST_MAX = 420;   // (1800+120)/5 s

}  // namespace daikin
#include "daikin_tablo.h"
namespace daikin {

// ---- Pi convert() fonksiyonunun dizgi çıktılı birebir karşılığı (hepsi 31 dönüşüm türü) ----
inline std::string fmtd(double x, int d) { char b[40]; snprintf(b, sizeof b, "%.*f", d, x); return b; }
inline std::string fmti(long long x) { char b[32]; snprintf(b, sizeof b, "%lld", x); return b; }
inline long long ubig(const uint8_t *r, int n) { long long v = 0; for (int i = 0; i < n; i++) v = (v << 8) | r[i]; return v; }
inline long long ulit(const uint8_t *r, int n) { long long v = 0; for (int i = n - 1; i >= 0; i--) v = (v << 8) | r[i]; return v; }
inline long long slit(const uint8_t *r, int n) { long long v = ulit(r, n); if (n > 0 && (r[n - 1] & 0x80)) v -= (1LL << (8 * n)); return v; }
inline long long sbig(const uint8_t *r, int n) { long long v = ubig(r, n); if (n > 0 && (r[0] & 0x80)) v -= (1LL << (8 * n)); return v; }
inline std::string hex2(uint8_t b) { char x[4]; snprintf(x, sizeof x, "%02X", b); return x; }

inline std::string convert_str(int conv, const uint8_t *r, int n) {
  if (n <= 0) return "--";
  switch (conv) {
    case 101: return fmti(slit(r, n));
    case 105: return fmtd((n == 1 ? (double) r[0] : (double) slit(r, n)) * 0.1, 1);
    case 151: return fmti(ulit(r, n));
    case 152: return fmti(ubig(r, n));
    case 156: return fmtd((double) ubig(r, n) * 0.1, 1);
    case 203: return r[0] == 0 ? "NORMAL" : r[0] == 1 ? "HATA" : r[0] == 2 ? "UYARI" : r[0] == 3 ? "DİKKAT" : "-";
    case 211: return fmti((long long) r[0] * 10);
    case 300: case 301: case 302: case 303: case 304: case 305: case 306: case 307:
      return (r[0] & (1 << (conv % 10))) ? "ON" : "OFF";
    case 315: return mode_name(r[0]);
    case 114: {
      if (n < 2) return "--";
      if (r[0] == 0 && r[1] == 0x80) return "YOK";
      int nn = (r[1] << 8) | r[0]; bool neg = r[1] & 0x80;
      if (neg) nn = (~(nn - 1)) & 0xFFFF;
      double v = ((nn & 0xFF00) >> 8) + (nn & 0xFF) / 256.0;
      return fmtd(neg ? -v * 10 : v * 10, 1);
    }
    case 118: return fmtd((double) sbig(r, n) * 0.01, 1);
    case 204: {
      if (r[0] == 0) return "0";
      static const char A[] = " ACEHFJLPU987654", B[] = "0123456789AHCJEF";
      std::string o; if (A[r[0] >> 4] != ' ') o += A[r[0] >> 4]; o += B[r[0] & 15]; return o;
    }
    case 217: {
      static const char *N[] = {"FAN", "ISITMA", "SOĞUTMA", "OTOMATİK", "HAVALANDIRMA", "OTO SOĞUTMA", "OTO ISITMA", "NEM ALMA", "YARDIMCI", "SOĞUTMA DEPOLAMA", "ISITMA DEPOLAMA"};
      return r[0] < 11 ? N[r[0]] : fmti(r[0]);
    }
    case 219: {
      if (r[0] == 0 || r[0] == 50 || r[0] == 63) return "---";
      static const int K[] = {17, 22, 28, 36, 45, 56, 71, 80, 90, 112, 125, 140, 160, 180, 224};
      static const char *V[] = {"15", "20", "25", "32", "40", "50", "63", "71", "80", "100", "112", "125", "140", "160", "200"};
      for (int i = 0; i < 15; i++) if (K[i] == r[0]) return V[i];
      return fmti(r[0]);
    }
    case 310: return fmti((r[0] & 0x70) >> 4);
    case 311: return fmti(r[0] & 0x07);
    case 316: return (r[0] >> 4) == 0 ? "YALNIZ ISI POMPASI" : (r[0] >> 4) == 1 ? "HİBRİT" : (r[0] >> 4) == 2 ? "YALNIZ KAZAN" : "BİLİNMİYOR";
    case 405: {
      double d = slit(r, n) * 0.1;
      double t = (-8.4448460086362E-07 * pow(d, 6) + 0.000112833751855216 * pow(d, 5) - 0.00584955138495273 * pow(d, 4) +
                  0.149130933664499 * pow(d, 3) - 1.99373679674187 * d * d + 16.0504901396224 * d - 53.2854030662239);
      return fmtd(t, 1);
    }
    case 905: { std::string o; for (int i = n - 1; i >= 0; i--) { if (!o.empty()) o += " "; o += hex2(r[i]); } return o; }
    case 906: case 907: {
      if (n < 6) return "--";
      auto dg = [](uint8_t b, bool two) { char x[8]; if (two) snprintf(x, sizeof x, "%d%d", b >> 4, b & 15); else snprintf(x, sizeof x, "%d", b & 15); return std::string(x); };
      std::string rev = r[5] == 0 ? "" : (r[5] <= 24 ? std::string(1, (char) ('A' + r[5] - 1)) : fmti(r[5]));
      if (conv == 906) return dg(r[0], false) + "·" + dg(r[1], true) + dg(r[2], true) + dg(r[3], true) + "-" + dg(r[4], false) + rev;
      return dg(r[0], false) + dg(r[1], true) + dg(r[2], true) + dg(r[3], true) + "-" + dg(r[4], false) + rev;
    }
  }
  std::string o; for (int i = 0; i < n; i++) { if (i) o += " "; o += hex2(r[i]); } return o;
}

// Python sane(): sayısal alanda akıl-sınırı dışıysa son geçerli değere düş (yoksa "--").
inline bool parse_float(const std::string &s, double &out) {
  if (s.empty()) return false; char *e = nullptr; out = strtod(s.c_str(), &e); return e && *e == 0;
}

struct Reader {
  // ---- çıktılar ----
  float v[NS];          // son geçerli değerler (NAN = yok)
  bool bit[NB];
  bool bit_ok[NB];
  float power_w = NAN;
  std::string mode, error;
  bool defrost = false, oil = false;
  uint32_t last_ok_ms = 0; bool any_ok = false;
  uint32_t frames_ok = 0, frames_fail = 0;
  // ---- iç durum ----
  Frame fr[NREG];
  uint8_t buf[160]; size_t blen = 0;
  enum St { IDLE, WAIT, GAP } st = IDLE;
  uint8_t idx = 0, attempt = 0; uint32_t t_mark = 0, next_cycle = 0;
  bool waiting_enabled = false;
  // olay sınıflandırıcı
  float last_comp_run_s = -1;   // son kompresör dönme anı (saniye)
  float hist_v[HIST_MAX]; double hist_t[HIST_MAX]; size_t hist_n = 0, hist_head = 0;
  int event_kind = 0;   // 0 yok, 1 defrost, 2 oil
  // ---- tüm değerler (Pi'deki 138 kalem): dizgi olarak ----
  std::string tv[NTAB], tlast[NTAB];
  int i15 = -1, i40 = -1, i29 = -1, i27 = -1, iPWR = -1;
  long long ev_last[2] = {0, 0}; long long ev_times[2][40]; int ev_n[2] = {0, 0}; bool ev_prev[2] = {false, false};
  std::string paket_[8];

  Reader() { for (int i = 0; i < NTAB; i++) { tv[i] = "--"; if (!strcmp(TAB[i].no, "15")) i15 = i; if (!strcmp(TAB[i].no, "40")) i40 = i; if (!strcmp(TAB[i].no, "29")) i29 = i; if (!strcmp(TAB[i].no, "27")) i27 = i; if (!strcmp(TAB[i].no, "PWR")) iPWR = i; }
    for (int i = 0; i < NS; i++) v[i] = NAN; for (int i = 0; i < NB; i++) { bit[i] = false; bit_ok[i] = false; } }

  void feed(uint8_t b) { if (st == WAIT && blen < sizeof(buf)) buf[blen++] = b; }

  // true dönerse cmd[4] gönderilmelidir.
  bool tick(uint32_t now, uint8_t *cmd) {
    switch (st) {
      case IDLE:
        if (now >= next_cycle) { idx = 0; attempt = 0; return begin(now, cmd); }
        return false;
      case GAP:
        if (now - t_mark >= 30) return begin(now, cmd);
        return false;
      case WAIT:
        if (now - t_mark < 160) return false;
        {
          Frame f;
          if (find_frame(buf, blen, REGS[idx], f)) { fr[idx] = f; idx++; attempt = 0; }
          else if (++attempt >= 2) { fr[idx].ok = false; idx++; attempt = 0; }
          else return begin(now, cmd);   // yeniden dene
        }
        if (idx >= NREG) { finish(now); st = IDLE; next_cycle = now + 5000; return false; }
        st = GAP; t_mark = now; return false;
    }
    return false;
  }

  bool begin(uint32_t now, uint8_t *cmd) {
    cmd[0] = 0x03; cmd[1] = 0x40; cmd[2] = REGS[idx]; cmd[3] = crc(cmd, 3);
    blen = 0; st = WAIT; t_mark = now; return true;
  }

  // Tüm 7 register okunduktan sonra: çözümle + kapılar + güç.
  void finish(uint32_t now) {
    bool ok_any = false;
    for (int i = 0; i < NS; i++) {
      const Def &d = DEFS[i];
      const Frame &f = fr[d.reg];
      if (!f.ok || (size_t)d.off + 3 + d.size > f.n) continue;
      float x = convert(d.conv, f.d + d.off + 3, d.size);
      if (isnan(d.mn) || (x >= d.mn && x <= d.mx)) v[i] = x;   // akıl-sınırı dışı: son geçerli kalır
      ok_any = true;
    }
    for (int i = 0; i < NB; i++) {
      const BitDef &b = BITS[i]; const Frame &f = fr[b.reg];
      if (f.ok && (size_t)b.off + 3 < f.n) { bit[i] = (f.d[b.off + 3] >> b.bit) & 1; bit_ok[i] = true; ok_any = true; }
    }
    if (fr[R60].ok && 2 + 3 < (int)fr[R60].n) mode = mode_name(fr[R60].d[2 + 3] );
    if (fr[R60].ok && 5 + 3 < (int)fr[R60].n) error = error_name(fr[R60].d[5 + 3]);
    if (!isnan(v[S29]) && !isnan(v[S27])) power_w = roundf(v[S29] * v[S27]);
    gates(now / 1000.0);
    hesapla_hepsi();
    if (ok_any) { frames_ok++; last_ok_ms = now; any_ok = true; } else frames_fail++;
  }

  // Pi read_once(): her sensör için convert + sane; sonra kapılar (15/40) ve PWR; olay sayacı; web paketi.
  void hesapla_hepsi() {
    for (int i = 0; i < NTAB; i++) {
      const Tab &t = TAB[i];
      if (t.reg == 255) { tv[i] = "--"; continue; }
      const Frame &f = fr[t.reg];
      if (!f.ok || (size_t) t.off + 3 + t.size > f.n) { tv[i] = "--"; continue; }
      std::string val = convert_str(t.conv, f.d + t.off + 3, t.size);
      bool ok = true;
      if (!isnan(t.mn)) { double x; if (parse_float(val, x) && (x < t.mn || x > t.mx)) { val = tlast[i].empty() ? "--" : tlast[i]; ok = false; } }
      if (ok && val != "--" && val != "-") tlast[i] = val;
      tv[i] = val;
    }
    if (i15 >= 0) tv[i15] = defrost ? "ON" : "OFF";
    if (i40 >= 0) tv[i40] = oil ? "ON" : "OFF";
    tv[iPWR] = "--";
    { double vv, aa; if (parse_float(tv[i29], vv) && parse_float(tv[i27], aa)) tv[iPWR] = fmti((long long) llround(vv * aa)); }
    long long now_s = (long long) ::time(nullptr);
    bool on2[2] = {defrost, oil};
    for (int k = 0; k < 2; k++) {
      if (on2[k] && !ev_prev[k]) {
        ev_last[k] = now_s;
        if (ev_n[k] < 40) ev_times[k][ev_n[k]++] = now_s; else { for (int j = 1; j < 40; j++) ev_times[k][j - 1] = ev_times[k][j]; ev_times[k][39] = now_s; }
      }
      ev_prev[k] = on2[k];
    }
    // web paketi: ORDER sırasıyla (önce 26 önemli, sonra kalanı), gizli olanlar atlanır, sekme ayrımlı;
    // 15/40 için "|son_ON|24sa_sayı" eklenir; her parça <=230 bayt (ESPHome text_sensor state sınırı için).
    std::string cur; int pi = 0;
    for (int i = 0; i < 8; i++) paket_[i].clear();
    for (int oi = 0; oi < NTAB; oi++) {
      int i = ORDER[oi];
      if (TAB[i].gizli) continue;
      std::string tok = tv[i];
      int k = (i == i15) ? 0 : (i == i40) ? 1 : -1;
      if (k >= 0) { int c = 0; for (int j = 0; j < ev_n[k]; j++) if (now_s - ev_times[k][j] <= 86400) c++; tok += "|" + fmti(ev_last[k]) + "|" + fmti(c); }
      if (!cur.empty() && cur.size() + 1 + tok.size() > 230) { if (pi < 7) paket_[pi++] = cur; cur.clear(); }
      if (!cur.empty()) cur += "	";
      cur += tok;
    }
    paket_[pi] = cur;
  }

  // ---- DEFROST / YAĞ DÖNÜŞÜ (Pi apply_physical_gates + classify_event birebir) ----
  int classify(double now, bool raw_oil_only, float tout) {
    if (raw_oil_only) return 2;
    // geçmiş noktaları (son FROST_LOOKBACK_S)
    double t_first = -1, t_last = -1; float mn = 1e9; double cold = 0; int cnt = 0;
    double pt = 0; float pv = 0; bool have = false;
    for (size_t k = 0; k < hist_n; k++) {
      size_t i = (hist_head + HIST_MAX - hist_n + k) % HIST_MAX;
      if (now - hist_t[i] > FROST_LOOKBACK_S) continue;
      if (cnt == 0) t_first = hist_t[i];
      t_last = hist_t[i]; if (hist_v[i] < mn) mn = hist_v[i];
      if (have && pv <= FROST_COIL_C) { double dt = hist_t[i] - pt; cold += dt < 60.0 ? dt : 60.0; }
      pt = hist_t[i]; pv = hist_v[i]; have = true; cnt++;
    }
    if (cnt >= 2 && t_last - t_first >= 300) return cold >= FROST_MIN_COLD_S ? 1 : 2;
    if (!isnan(tout)) return tout <= FALLBACK_DEFROST_OUTDOOR_C ? 1 : 2;
    return 2;
  }

  void gates(double now) {
    float comp = v[S35], tout = v[S01], coil = v[S31];
    if (!isnan(comp) && comp > 0) last_comp_run_s = (float)now;
    double idle = last_comp_run_s >= 0 ? now - last_comp_run_s : 1e9;
    bool stale = idle > EVENT_STALE_IDLE_S;
    bool raw_def = bit_ok[B_RAWDEF] && bit[B_RAWDEF], raw_oil = bit_ok[B_RAWOIL] && bit[B_RAWOIL];
    bool raw_event = raw_def || raw_oil;
    if (raw_event && stale) raw_event = false;   // bayat bayrak: ikisi de OFF
    if (raw_event) {
      if (event_kind == 0) event_kind = classify(now, raw_oil && !raw_def, tout);
    } else {
      event_kind = 0;
      if (!isnan(coil)) {   // eşanjör geçmişi yalnız olay DIŞINDA kaydedilir
        hist_t[hist_head] = now; hist_v[hist_head] = coil; hist_head = (hist_head + 1) % HIST_MAX; if (hist_n < HIST_MAX) hist_n++;
      }
    }
    defrost = raw_event && event_kind == 1;
    oil = raw_event && event_kind == 2;
  }

  bool fresh(uint32_t now) const { return any_ok && (now - last_ok_ms) < 45000; }
};

}  // namespace daikin

// pinharita.h - ADC1 pinlerinin canlı haritası (2026-12-09): hangi pinde ne var, kart kendisi gösterir.
#pragma once
#include <string>
#include <cmath>
#include <cstdio>
namespace ph {
static const int PINLER[8] = {1, 2, 5, 6, 7, 8, 9, 10};
static float son[11][5];
static int n[11];
static float mn[11], mx[11];
static bool ogren = false;
inline void ekle(int pin, float v) {
  if (pin < 1 || pin > 10 || std::isnan(v)) return;
  son[pin][n[pin] % 5] = v; n[pin]++;
  if (ogren) { if (v < mn[pin]) mn[pin] = v; if (v > mx[pin]) mx[pin] = v; }
}
inline float deger(int pin) {
  if (pin < 1 || pin > 10 || n[pin] == 0) return NAN;
  return son[pin][(n[pin] - 1) % 5];
}
inline bool kararsiz(int pin) {
  if (pin < 1 || pin > 10 || n[pin] < 5) return false;
  float lo = son[pin][0], hi = lo;
  for (int i = 1; i < 5; i++) { lo = fminf(lo, son[pin][i]); hi = fmaxf(hi, son[pin][i]); }
  return (hi - lo) > 0.15f;
}
inline void ogren_basla() { for (int p : PINLER) { mn[p] = 9; mx[p] = -9; } ogren = true; }
// Öğrenme penceresinde en çok değişen pin (en az 0,10 V oynadıysa); basınç pini hariç
inline int ogren_bitir(int haric) {
  ogren = false; int best = -1; float bs = 0.10f;
  for (int p : PINLER) { if (p == haric || mx[p] < mn[p]) continue; float s = mx[p] - mn[p]; if (s > bs) { bs = s; best = p; } }
  return best;
}
inline std::string harita() {
  std::string s; char b[40];
  for (int p : PINLER) {
    float v = deger(p);
    if (std::isnan(v)) snprintf(b, sizeof(b), "GPIO%d ? | ", p);
    else snprintf(b, sizeof(b), "GPIO%d %.2f V%s | ", p, v, kararsiz(p) ? " (oynuyor)" : "");
    s += b;
  }
  return s;
}
}  // namespace ph

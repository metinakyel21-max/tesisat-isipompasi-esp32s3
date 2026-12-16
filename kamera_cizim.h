// Kamera ekranı çizici: Pi daikin_main.py render_frame() BİREBİR (640x480, 13+13 önemli parametre).
// Taşınabilir C++ (ESP ve PC testi ortak): yalnız RGB888 tampona çizer + I420'ye çevirir.
#pragma once
#include <stdint.h>
#include <string.h>
#include <string>
#include <time.h>
#include "kamera_font.h"
#include "kamera_tablo.h"

namespace kamera {

static const int W = 640, H = 480;

struct Girdi {
  bool online = false;
  long long yas = -1;          // Pi: age (sn), veri hiç yoksa -1
  std::string hata;            // Pi: last_error
  std::string saat;            // "HH:MM:SS" (yerel)
  std::string deger[26];       // ham değer (Reader tv), SATIR sırasıyla
  long long ev_last[2] = {0, 0};   // 0: DEFROST(15), 1: YAĞ DÖNÜŞÜ(40); 0 = hiç görülmedi
  long long simdi = 0;         // epoch sn (olay kısa metni için)
};

struct Renk { uint8_t r, g, b; };

// ---------- UTF-8 ----------
inline int utf8_coz(const char *s, uint32_t &kod) {
  const uint8_t *u = (const uint8_t *) s;
  if (u[0] < 0x80) { kod = u[0]; return 1; }
  if ((u[0] & 0xE0) == 0xC0 && u[1]) { kod = ((u[0] & 0x1F) << 6) | (u[1] & 0x3F); return 2; }
  if ((u[0] & 0xF0) == 0xE0 && u[1] && u[2]) { kod = ((u[0] & 0x0F) << 12) | ((u[1] & 0x3F) << 6) | (u[2] & 0x3F); return 3; }
  kod = '?'; return 1;
}
inline int utf8_uzunluk(const std::string &s) { int n = 0; uint32_t k; for (size_t i = 0; i < s.size(); n++) i += utf8_coz(s.c_str() + i, k); return n; }
inline std::string utf8_ilk(const std::string &s, int n) {   // Python s[:n]
  size_t i = 0; uint32_t k; for (int c = 0; c < n && i < s.size(); c++) i += utf8_coz(s.c_str() + i, k); return s.substr(0, i);
}

inline const Glif *glif_bul(const Font &f, uint32_t kod) {
  int lo = 0, hi = f.n - 1;
  while (lo <= hi) { int m = (lo + hi) / 2; if (f.g[m].kod == kod) return &f.g[m]; if (f.g[m].kod < kod) lo = m + 1; else hi = m - 1; }
  return glif_bul(f, '?');
}

inline int metin_genislik(const Font &f, const std::string &s) {
  int w = 0; uint32_t k; for (size_t i = 0; i < s.size();) { i += utf8_coz(s.c_str() + i, k); w += glif_bul(f, k)->adv; } return w;
}

struct Tuval {
  uint8_t *p;   // W*H*3 RGB
  uint8_t maske[W * 40];   // tek satır metin maskesi (PIL: tüm dizgi tek maske, glifler max ile birleşir)

  void dikdortgen(int x0, int y0, int x1, int y1, Renk dolgu, const Renk *kenar = nullptr) {
    if (x0 < 0) x0 = 0; if (y0 < 0) y0 = 0; if (x1 > W - 1) x1 = W - 1; if (y1 > H - 1) y1 = H - 1;
    for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
      bool kn = kenar && (y == y0 || y == y1 || x == x0 || x == x1);
      Renk c = kn ? *kenar : dolgu; uint8_t *q = p + (y * W + x) * 3; q[0] = c.r; q[1] = c.g; q[2] = c.b;
    }
  }
  // PIL ImageDraw.text((x, y), s, font, fill): her glif int(x)+kalem+ofset'e, dizgi maskesi max ile; sonra karıştır.
  void yaz(int x, int y, const std::string &s, const Font &f, Renk c) {
    // maske sınırları: ofsetlerin en küçüğü/en büyüğü
    int ymin = 1 << 20, ymax = -(1 << 20), xmin = 1 << 20, xmax = -(1 << 20), kalem = 0; uint32_t k;
    for (size_t i = 0; i < s.size();) {
      i += utf8_coz(s.c_str() + i, k); const Glif *g = glif_bul(f, k);
      if (g->w && g->h) { ymin = ymin < g->oy ? ymin : g->oy; ymax = ymax > g->oy + g->h ? ymax : g->oy + g->h;
        xmin = xmin < kalem + g->ox ? xmin : kalem + g->ox; xmax = xmax > kalem + g->ox + g->w ? xmax : kalem + g->ox + g->w; }
      kalem += g->adv;
    }
    if (ymax <= ymin) return;
    int mh = ymax - ymin, mw = xmax - xmin; if (mh > 40) mh = 40; if (mw > W) mw = W;
    for (int my = 0; my < mh; my++) memset(maske + my * W, 0, mw);
    kalem = 0;
    for (size_t i = 0; i < s.size();) {
      i += utf8_coz(s.c_str() + i, k); const Glif *g = glif_bul(f, k);
      const uint8_t *b = f.bmp + g->ofs;
      for (int gy = 0; gy < g->h; gy++) {
        int my = g->oy + gy - ymin; if (my < 0 || my >= mh) continue;
        for (int gx = 0; gx < g->w; gx++) {
          int mx = kalem + g->ox + gx - xmin; if (mx < 0 || mx >= mw) continue;
          uint8_t a = b[gy * g->w + gx]; uint8_t &m = maske[my * W + mx]; if (a) { unsigned t = a + (m * (255 - a) + 127) / 255; m = (uint8_t) (t > 255 ? 255 : t); }
        }
      }
      kalem += g->adv;
    }
    for (int my = 0; my < mh; my++) {
      int yy = y + ymin + my; if (yy < 0 || yy >= H) continue;
      for (int mx = 0; mx < mw; mx++) {
        int xx = x + xmin + mx; if (xx < 0 || xx >= W) continue;
        unsigned a = maske[my * W + mx]; if (!a) continue;
        uint8_t *q = p + (yy * W + xx) * 3; const uint8_t cc[3] = {c.r, c.g, c.b};
        for (int j = 0; j < 3; j++) { unsigned t = q[j] * (255 - a) + cc[j] * a + 128; q[j] = (uint8_t) (((t >> 8) + t) >> 8); }
      }
    }
  }
};

inline std::string kirp(const std::string &s) {   // Python str.strip()
  size_t a = 0, b = s.size(); while (a < b && (unsigned char) s[a] <= ' ') a++; while (b > a && (unsigned char) s[b - 1] <= ' ') b--; return s.substr(a, b - a);
}
inline std::string buyuk(const std::string &s) {   // Python upper(): ASCII + Türkçe küçük harfler
  std::string o; uint32_t k;
  for (size_t i = 0; i < s.size();) {
    int n = utf8_coz(s.c_str() + i, k);
    if (k >= 'a' && k <= 'z') o += (char) (k - 32);
    else if (k == 0xE7) o += "\xC3\x87"; else if (k == 0x11F) o += "\xC4\x9E"; else if (k == 0x131) o += "I";
    else if (k == 0xF6) o += "\xC3\x96"; else if (k == 0x15F) o += "\xC5\x9E"; else if (k == 0xFC) o += "\xC3\x9C";
    else o += s.substr(i, n);
    i += n;
  }
  return o;
}
inline std::string normalize(const Satir &st, const std::string &ham) {
  std::string s = kirp(ham);
  if (st.cevirici) { if (s == "off" || s == "OFF" || s == "Off") return "A.ISITMA"; if (s == "on" || s == "ON" || s == "On") return "BOYLER"; }
  return buyuk(s);
}
inline Renk deger_rengi(const Satir &st, const std::string &deger) {
  std::string v = kirp(buyuk(deger));
  static const char *yesil[] = {"ON", "BOYLER", "ISITMA", "NORMAL", "A.ISITMA", "ISITMA+BOYLER", "SO\xC4\x9EUTMA", "SO\xC4\x9EUTMA+BOYLER"};
  for (auto y : yesil) if (v == y) return {0, 255, 80};
  if (v == "OFF" || v == "KAPALI") return {255, 45, 45};
  if (st.hata && v != "0" && v != "0.0" && v != "--" && v != "NORMAL") return {255, 45, 45};
  return {0, 230, 255};
}
// Pi event_summary()["short"]: son 24 saat "HH:MM", daha eski "dd.mm HH:MM", hiç yoksa "yok".
inline std::string olay_kisa(long long son, long long simdi) {
  if (!son) return "yok";
  time_t t = (time_t) son; struct tm lt;
#ifdef _WIN32
  localtime_s(&lt, &t);
#else
  localtime_r(&t, &lt);
#endif
  char b[24];
  strftime(b, sizeof b, (simdi - son < 86400) ? "%H:%M" : "%d.%m %H:%M", &lt);
  return b;
}

inline void ciz(Tuval &tv, const Girdi &g) {
  const Renk arka = {10, 10, 10};
  for (int i = 0; i < W * H; i++) { tv.p[i * 3] = arka.r; tv.p[i * 3 + 1] = arka.g; tv.p[i * 3 + 2] = arka.b; }
  // üst şerit
  tv.dikdortgen(0, 0, W, 34, {28, 28, 28});
  tv.yaz(8, 8, g.online ? "ONLINE" : "OFFLINE", F14, g.online ? Renk{0, 255, 0} : Renk{255, 0, 0});
  tv.yaz(150, 4, "EVIM DA\xC4\xB0K\xC4\xB0N \xC4\xB0ZLEME", F21, {255, 220, 0});
  tv.yaz(520, 6, g.saat, F17, {255, 255, 255});

  const int col_w = 314, value_x = 222, COLS = 2;
  int rows = NSOL > NSAG ? NSOL : NSAG; if (rows < 1) rows = 1;
  int row_h = (H - 18 - 36 - 24 - 4) / rows; if (row_h > 32) row_h = 32; if (row_h < 26) row_h = 26;
  const int gap = 4, top = 36;
  int left_x = (W - ((col_w * COLS) + gap)) / 2;
  int right_x = left_x + col_w + gap;
  const Renk kb = {170, 170, 170}, ks = {150, 150, 150};

  for (int c = 0; c < 2; c++) {
    int x = c ? right_x : left_x, i0 = c ? NSOL : 0, n = c ? NSAG : NSOL;
    tv.dikdortgen(x, top, x + col_w, top + 24, {55, 55, 55}, &kb);
    tv.yaz(x + 6, top + 5, "PARAMETRE", F15, {255, 220, 0});
    tv.yaz(x + value_x, top + 5, "DE\xC4\x9E" "ER", F15, {0, 220, 255});
    int y = top + 24; const int row_gap = 3;
    for (int i = 0; i < n; i++) {
      const Satir &st = SATIR[i0 + i];
      Renk bg = (i % 2 == 0) ? Renk{24, 24, 24} : Renk{48, 48, 48};
      tv.dikdortgen(x, y, x + col_w, y + row_h - row_gap, bg, &ks);
      std::string value = normalize(st, g.deger[i0 + i]);
      std::string unit = st.birim, shown = value;
      if (!unit.empty() && value.find(unit) == std::string::npos) shown = kirp(value + " " + unit);
      if (st.olay && kirp(value) == "OFF") {
        int k = (strcmp(st.etiket, "DEFROST \xC4\xB0\xC5\x9ELEM\xC4\xB0") == 0) ? 0 : 1;
        std::string ev = olay_kisa(g.ev_last[k], g.simdi);
        shown = ev == "yok" ? "OFF" : "OFF " + ev;
      }
      Renk color = deger_rengi(st, value);
      int ty = y + (row_h - row_gap - 17) / 2;
      tv.yaz(x + 5, ty + 1, st.etiket, F15, {240, 240, 240});
      if (st.olay && utf8_uzunluk(shown) > 11) {
        int vw = metin_genislik(F17, shown);
        tv.yaz(x + col_w - 5 - vw, ty, shown, F17, color);
      } else {
        tv.yaz(x + value_x, ty, utf8_ilk(shown, 11), F17, color);
      }
      y += row_h;
    }
  }
  // alt şerit
  tv.dikdortgen(0, H - 18, W, H, {20, 20, 20});
  std::string foot = "\xC3\x96NEML\xC4\xB0 PARAMETRELER";
  if (g.yas >= 0) foot += "  \xC2\xB7  g\xC3\xBCncel " + std::to_string(g.yas) + " sn \xC3\xB6nce";
  foot += "  \xC2\xB7  t\xC3\xBCm veriler: web aray\xC3\xBCz\xC3\xBC";
  if (!g.hata.empty()) foot += "  \xC2\xB7  " + utf8_ilk(g.hata, 30);
  tv.yaz(8, H - 16, foot, F13, {150, 150, 150});
}

// RGB888 -> I420 (BT.601 sınırlı aralık; ffmpeg format=yuv420p ile aynı formül)
inline void rgb_i420(const uint8_t *rgb, uint8_t *yuv) {
  uint8_t *Y = yuv, *U = yuv + W * H, *V = U + W * H / 4;
  for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
    const uint8_t *q = rgb + (y * W + x) * 3;
    Y[y * W + x] = (uint8_t) (((66 * q[0] + 129 * q[1] + 25 * q[2] + 128) >> 8) + 16);
  }
  for (int y = 0; y < H; y += 2) for (int x = 0; x < W; x += 2) {
    int r = 0, gg = 0, b = 0;
    for (int dy = 0; dy < 2; dy++) for (int dx = 0; dx < 2; dx++) { const uint8_t *q = rgb + ((y + dy) * W + x + dx) * 3; r += q[0]; gg += q[1]; b += q[2]; }
    r = (r + 2) >> 2; gg = (gg + 2) >> 2; b = (b + 2) >> 2;
    U[(y / 2) * (W / 2) + x / 2] = (uint8_t) (((-38 * r - 74 * gg + 112 * b + 128) >> 8) + 128);
    V[(y / 2) * (W / 2) + x / 2] = (uint8_t) (((112 * r - 94 * gg - 18 * b + 128) >> 8) + 128);
  }
}

}  // namespace kamera

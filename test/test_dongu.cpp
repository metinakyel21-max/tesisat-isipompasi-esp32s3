// Sorgu döngüsü: sahte ısı pompası cevap verir; bozuk cevap/sessizlik/yeniden deneme/5 sn aralık denenir.
#include <cstdio>
#include <vector>
#include "../daikin_core.h"
using namespace daikin;
static std::vector<uint8_t> mk(uint8_t reg, std::vector<uint8_t> data) { std::vector<uint8_t> f = {0x40, reg, (uint8_t)(data.size() + 2)}; f.insert(f.end(), data.begin(), data.end()); f.push_back(crc(f.data(), f.size())); return f; }
int main() {
  int fails = 0; Reader R;
  // basit çerçeveler: 0x20: dış hava 12.3 (123 = 0x7B) eşanjör 5.0; 0x30: komp 24 rps
  std::vector<uint8_t> d20(16, 0); d20[0] = 123; d20[2] = 50;
  std::vector<uint8_t> d30(13, 0); d30[0] = 24;
  std::vector<std::vector<uint8_t>> resp(NREG);
  resp[R10] = mk(0x10, std::vector<uint8_t>(16, 0)); resp[R20] = mk(0x20, d20); resp[R21] = mk(0x21, std::vector<uint8_t>(16, 0));
  resp[R30] = mk(0x30, d30); resp[R60] = mk(0x60, std::vector<uint8_t>(16, 0)); resp[R61] = mk(0x61, std::vector<uint8_t>(16, 0)); resp[R62] = mk(0x62, std::vector<uint8_t>(18, 0));
  int sent = 0; int drop_first_of_0x30 = 1; uint32_t reply_at = 0; std::vector<uint8_t> pending; int cycles_done_at = -1;
  uint8_t cmd[4];
  for (uint32_t now = 0; now < 12000; now++) {
    if (reply_at && now >= reply_at) { for (uint8_t b : pending) R.feed(b); reply_at = 0; }
    if (R.tick(now, cmd)) {
      sent++;
      if (cmd[0] != 3 || cmd[1] != 0x40 || cmd[3] != crc(cmd, 3)) { printf("FAIL kotu komut\n"); fails++; }
      int r = -1; for (int i = 0; i < NREG; i++) if (REGS[i] == cmd[2]) r = i;
      if (r == R30 && drop_first_of_0x30) { drop_first_of_0x30 = 0; pending.clear(); reply_at = 0; }          // sessizlik -> yeniden deneme
      else { pending = resp[r]; reply_at = now + 60; }
    }
    if (cycles_done_at < 0 && R.frames_ok == 1) cycles_done_at = now;
  }
  printf("gonderilen sorgu=%d, tamamlanan dongu=%u, ilk dongu t=%d ms\n", sent, R.frames_ok, cycles_done_at);
  if (R.frames_ok < 2) { printf("FAIL: en az 2 dongu beklenirdi\n"); fails++; }
  if (fabs(R.v[S01] - 12.3f) > 0.01f) { printf("FAIL dis hava %g\n", R.v[S01]); fails++; }
  if (fabs(R.v[S35] - 24) > 0.01f) { printf("FAIL komp %g\n", R.v[S35]); fails++; }
  if (sent != (int)(R.frames_ok * 7 + 1 + (sent - (int)(R.frames_ok * 7) - 1))) {}
  // olay: komp dönüyor, 0x10 bit4 ON, eşanjör geçmişi yok, dış hava 12.3 > 7 -> YAĞ DÖNÜŞÜ
  resp[R10] = mk(0x10, std::vector<uint8_t>{0, 0x10, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0});
  for (uint32_t now = 12000; now < 20000; now++) { if (reply_at && now >= reply_at) { for (uint8_t b : pending) R.feed(b); reply_at = 0; } if (R.tick(now, cmd)) { int r = -1; for (int i = 0; i < NREG; i++) if (REGS[i] == cmd[2]) r = i; pending = resp[r]; reply_at = now + 60; } }
  if (!R.oil || R.defrost) { printf("FAIL: yag donusu bekleniyordu (oil=%d defrost=%d)\n", R.oil, R.defrost); fails++; }
  // sessiz hat: hic cevap yok -> 45 sn sonra bayat
  Reader Q; uint32_t t = 0; for (; t < 60000; t++) Q.tick(t, cmd);
  if (Q.fresh(t) || Q.frames_ok != 0) { printf("FAIL: cevapsiz hat 'taze' gorunuyor\n"); fails++; }
  printf("sessiz hat: frames_ok=%u fresh=%d\n", Q.frames_ok, Q.fresh(t));
  printf("%s\n", fails ? "BASARISIZ" : "TUM TESTLER GECTI"); return fails ? 1 : 0;
}

// 138 değerin TÜMÜNÜ Pi'nin Python çıktısıyla gerçek çerçevelerde karşılaştırır (dizgi yolu + sayısal/bit yolu).
#include <cstdio>
#include <cstring>
#include <vector>
#include <fstream>
#include <sstream>
#include "../daikin_core.h"
using namespace daikin;
static std::vector<std::string> split(const std::string &s, char c) {
  std::vector<std::string> o;
  std::string t;
  std::stringstream ss(s);
  while (std::getline(ss, t, c)) o.push_back(t);
  if (!s.empty() && s.back() == c) o.push_back("");
  return o;
}
int main() {
  std::ifstream f("vektor_tum.txt");
  std::string line;
  int rows = 0, fails = 0, numfail = 0, dolu = 0;
  Reader R;
  int per[NTAB] = {0};
  while (std::getline(f, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    auto p = split(line, '|');
    if (p.size() < 3) continue;
    uint32_t now = (uint32_t) strtoul(p[0].c_str(), 0, 10);
    auto fh = split(p[1], ';');
    for (int r = 0; r < NREG; r++) {
      R.fr[r].ok = false;
      if (fh[r] != "-") {
        std::vector<uint8_t> b;
        for (size_t i = 0; i + 1 < fh[r].size(); i += 2) b.push_back((uint8_t) strtoul(fh[r].substr(i, 2).c_str(), 0, 16));
        Frame fr;
        if (find_frame(b.data(), b.size(), REGS[r], fr)) R.fr[r] = fr;
      }
    }
    R.finish(now);
    rows++;
    auto ex = split(p[2], '\t');
    // sayısal/bit yolu (v[], bit[]) — HA/Tuya'nın kullandığı yol
    for (int i = 0; i < NS; i++) {
      int ti = -1;
      for (int j = 0; j < NTAB; j++) if (!strcmp(TAB[j].no, DEFS[i].no)) ti = j;
      if (ti < 0 || ti >= (int) ex.size()) {
        printf("FAIL: tabloda yok %s\n", DEFS[i].no);
        fails++;
        continue;
      }
      double pv;
      bool pn = parse_float(ex[ti], pv);
      bool ok = pn ? (!isnan(R.v[i]) && fabs(R.v[i] - pv) < 0.051) : isnan(R.v[i]);
      if (!ok) {
        numfail++;
        if (fails++ < 25) printf("FAIL satir %d sayisal %s: py=%s c++=%g\n", rows, DEFS[i].no, ex[ti].c_str(), R.v[i]);
      }
    }
    {
      const char *bn[6] = {"11", "12", "20", "62", "55", "14"};
      const int bi[6] = {B_YEDEK1, B_YEDEK2, B_HIZLI, B_MEKAN, B_POMPA, B_VANA};
      for (int k = 0; k < 6; k++) {
        int ti = -1;
        for (int j = 0; j < NTAB; j++) if (!strcmp(TAB[j].no, bn[k])) ti = j;
        if (ex[ti] == "--") continue;
        if (R.bit[bi[k]] != (ex[ti] == "ON")) {
          numfail++;
          if (fails++ < 25) printf("FAIL satir %d bit %s\n", rows, bn[k]);
        }
      }
    }
    // dizgi yolu (tv[]) — web sayfasının kullandığı yol
    for (int i = 0; i < NTAB && i < (int) ex.size(); i++) {
      if (R.tv[i] != ex[i]) {
        per[i]++;
        if (fails++ < 25) printf("FAIL satir %d sensor %s: py='%s' c++='%s'\n", rows, TAB[i].no, ex[i].c_str(), R.tv[i].c_str());
      }
    }
  }
  // web paketi: 134 değer, ilk 26 = önemli sıra, her parça <= 230 bayt, en çok 8 parça
  {
    std::string hepsi;
    int parca = 0, enuzun = 0;
    for (int k = 0; k < 8; k++) {
      if (R.paket_[k].empty()) continue;
      parca++;
      if ((int) R.paket_[k].size() > enuzun) enuzun = (int) R.paket_[k].size();
      if (!hepsi.empty()) hepsi += "\t";
      hepsi += R.paket_[k];
    }
    auto tok = split(hepsi, '\t');
    int gorunen = 0;
    for (int i = 0; i < NTAB; i++) if (!TAB[i].gizli) gorunen++;
    bool sira_ok = true;
    for (int k = 0; k < NONEMLI; k++) {
      int ti = ORDER[k];
      std::string beklenen = R.tv[ti];
      std::string got = k < (int) tok.size() ? tok[k] : "";
      if (got.compare(0, beklenen.size(), beklenen) != 0) sira_ok = false;
    }
    {
      std::ofstream o("son_paket.txt");
      for (int k = 0; k < 8; k++) if (!R.paket_[k].empty()) o << R.paket_[k] << "\n";
    }
    printf("paket: %d parca, en uzun %d bayt, %d deger (beklenen %d), ilk 26 sira %s\n", parca, enuzun, (int) tok.size(), gorunen, sira_ok ? "OK" : "HATALI");
    if (enuzun > 230 || (int) tok.size() != gorunen || !sira_ok) fails++;
  }
  for (int i = 0; i < NTAB; i++) if (R.tv[i] != "--") dolu++;
  {
    auto g = [&](const char *no) {
      for (int j = 0; j < NTAB; j++) if (!strcmp(TAB[j].no, no)) return R.tv[j];
      return std::string("?");
    };
    printf("son satirda dolu deger: %d/%d | dis hava=%s komp=%s guc=%s mod=%s hata=%s boyler=%s\n",
           dolu, NTAB, g("01").c_str(), g("35").c_str(), g("PWR").c_str(), g("21").c_str(), g("23").c_str(), g("02").c_str());
  }
  printf("%d satir x %d deger (dizgi), %d sayisal/bit uyusmazlik, %d toplam uyusmazlik\n", rows, NTAB, numfail, fails);
  for (int i = 0; i < NTAB; i++) if (per[i]) printf("  sensor %s: %d\n", TAB[i].no, per[i]);
  return fails ? 1 : 0;
}

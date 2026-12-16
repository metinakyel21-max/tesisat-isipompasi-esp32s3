# Pi'nin daikin_main.py tablosundan C++ tablosu (daikin_tablo.h) ve web verisi (web/hp_veri.js) üretir.
# Çalıştır: python uret/uret_tablo.py   (proje klasöründen)
import os, sys, json
os.environ.setdefault("DAIKIN_JSON", os.path.join(os.environ.get("TEMP", "."), "daikin_uret.json"))
sys.path.insert(0, r"C:\Projects\Daikin_HeatPump_Monitor\src")
import daikin_main as dm

REGS = [0x00, 0x10, 0x11, 0x20, 0x21, 0x30, 0x60, 0x61, 0x62, 0x63, 0x64]
S = dm.SENSORS
onemli = dm.IMPORTANT_NOS                     # kameradaki "ÖNEMLİ PARAMETRELER" (LEFT_NOS + RIGHT_NOS = 26)
by_no = {s[dm.S_NO]: s for s in S}
no_to_idx = {s[dm.S_NO]: i for i, s in enumerate(S)}


def f(x):
    return "NAN" if x is None else repr(float(x)) + "f"


rows = []
for s in S:
    reg = s[dm.S_REG]
    ri = REGS.index(reg) if reg >= 0 else 255
    rows.append('  {"%s", %d, %d, %d, %d, %s, %s, %d},' % (
        s[dm.S_NO], ri, s[dm.S_OFF], s[dm.S_SIZE], s[dm.S_CONV], f(s[dm.S_MIN]), f(s[dm.S_MAX]),
        1 if s[dm.S_NO] in dm.HIDDEN_NOS else 0))

# Sıra: önce 26 önemli, sonra kalan (tablo sırasıyla). Gizli 4 değer web/Tuya paketine girmez.
sirali_no = [n for n in onemli if n in by_no] + [s[dm.S_NO] for s in S if s[dm.S_NO] not in onemli]
order = [no_to_idx[n] for n in sirali_no]

h = [
    "// ÜRETİLDİ (uret/uret_tablo.py): Pi daikin_main.py SENSORS tablosunun C++ karşılığı. Elle düzenleme.",
    "#pragma once",
    "#include <math.h>",
    "namespace daikin {",
    "static const int NTAB = %d;" % len(S),
    "static const int NONEMLI = %d;  // ORDER'ın ilk bu kadarı 'önemli' (kameradaki ÖNEMLİ PARAMETRELER)" % len(onemli),
    "struct Tab { const char *no; uint8_t reg; uint8_t off; uint8_t size; uint16_t conv; float mn, mx; uint8_t gizli; };",
    "static const Tab TAB[NTAB] = {",
] + rows + [
    "};",
    "// Web sayfası sırası: önce önemli 26, sonra kalanı; TAB içindeki indeks.",
    "static const uint8_t ORDER[NTAB] = {%s};" % ", ".join(str(i) for i in order),
    "}  // namespace daikin",
    "",
]
open("daikin_tablo.h", "w", encoding="utf-8", newline="\n").write("\n".join(h))

cats = list(dm.CAT_ORDER)
veri = [[by_no[n][dm.S_NO], by_no[n][dm.S_LABEL], by_no[n][dm.S_UNIT], by_no[n][dm.S_CAT],
         dm.DESCRIPTIONS.get(n, ""), n in onemli]
        for n in sirali_no if n not in dm.HIDDEN_NOS]
baslik = ("// ÜRETİLDİ: Pi tablosundan. [no, etiket, birim, kategori, açıklama, önemli_mi] (gizli 4 değer hariç).\n"
          "// İlk %d satır = kameradaki ÖNEMLİ PARAMETRELER.\n" % len(onemli))
js = (baslik + "const HP_ONEMLI_SAYI = %d;\n" % len(onemli) +
      "const HP_KAT = " + json.dumps(cats, ensure_ascii=False) + ";\n" +
      "const HP_VERI = " + json.dumps(veri, ensure_ascii=False, separators=(",", ":")) + ";\n")
os.makedirs("web", exist_ok=True)
open("web/hp_veri.js", "w", encoding="utf-8", newline="\n").write(js)
print(len(S), "sensör,", len(veri), "web satırı,", os.path.getsize("web/hp_veri.js"), "bayt JS verisi")

# Kamera ekranı için C++ verisi üretir (Pi daikin_main.py'den, elle düzenleme yok):
#   kamera_font.h  : DejaVuSans glif bitmapleri (Pi'deki boyutlar: 21/14/15/17/13)
#   kamera_tablo.h : 26 önemli parametre (SOL 13 + SAĞ 13) etiket, birim, TAB indeksi, olay/çevirici bayrakları
# Çalıştır: python uret/uret_kamera.py   (proje klasöründen)
import os, sys
os.environ.setdefault("DAIKIN_JSON", os.path.join(os.environ.get("TEMP", "."), "daikin_uret.json"))
sys.path.insert(0, r"C:\Projects\Daikin_HeatPump_Monitor\src")
import daikin_main as dm
from PIL import Image, ImageFont

FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "font", "DejaVuSans.ttf")
# Pi load_fonts(): title 21, top 14, header 15, row 15, value 17, foot 13  -> 5 ayrı boyut
SIZES = [("F13", 13), ("F14", 14), ("F15", 15), ("F17", 17), ("F21", 21)]
CHARS = [chr(c) for c in range(32, 127)] + list("ÇĞİÖŞÜçğıöşü°·")

tab_no = [s[dm.S_NO] for s in dm.SENSORS]   # daikin_tablo.h TAB sırası = SENSORS sırası


def c_str(s):
    return '"' + "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\' else "".join("\\x%02X" % b for b in ch.encode("utf-8")) + '""' for ch in s) + '"'


out = ["// ÜRETİLDİ (uret/uret_kamera.py): DejaVuSans 2.37 glifleri, Pi PIL getmask2 ile birebir. Elle düzenleme.",
       "#pragma once", "#include <stdint.h>", "namespace kamera {",
       "struct Glif { uint32_t kod; int16_t ox, oy; uint8_t w, h, adv; uint32_t ofs; };",
       "struct Font { const Glif *g; int n; const uint8_t *bmp; };"]
for name, size in SIZES:
    f = ImageFont.truetype(FONT, size)
    glifs, bmp = [], bytearray()
    for ch in CHARS:
        m, off = f.getmask2(ch, "L")
        w, h = m.size
        adv = f.getlength(ch)
        assert adv == int(adv), (ch, adv)
        glifs.append((ord(ch), off[0], off[1], w, h, int(adv), len(bmp)))
        if w and h:
            bmp += Image.frombytes("L", (w, h), bytes(m)).tobytes()
    glifs.sort()
    out.append("static const uint8_t %s_BMP[%d] = {%s};" % (name, len(bmp), ",".join(str(b) for b in bmp)))
    out.append("static const Glif %s_G[%d] = {%s};" % (name, len(glifs), ",".join(
        "{%d,%d,%d,%d,%d,%d,%d}" % g for g in glifs)))
    out.append("static const Font %s = {%s_G, %d, %s_BMP};" % (name, name, len(glifs), name))
out += ["}  // namespace kamera", ""]
open("kamera_font.h", "w", encoding="utf-8", newline="\n").write("\n".join(out))

rows = []
for no in dm.LEFT_NOS + dm.RIGHT_NOS:
    s = dm.SENSOR_BY_NO[no]
    rows.append("  {%d, %s, %s, %d, %d, %d}," % (
        tab_no.index(no), c_str(s[dm.S_LABEL][:27]), c_str(s[dm.S_UNIT]),
        1 if no in dm.EVENT_NOS else 0,
        1 if "ÇEVİRİCİ VANA" in s[dm.S_LABEL].upper() else 0,
        1 if "HATA" in s[dm.S_LABEL] else 0))
t = ["// ÜRETİLDİ (uret/uret_kamera.py): Pi kamera ekranı LEFT_NOS + RIGHT_NOS. Elle düzenleme.",
     "#pragma once", "namespace kamera {",
     "struct Satir { int tab; const char *etiket; const char *birim; uint8_t olay, cevirici, hata; };",
     "static const int NSOL = %d, NSAG = %d;" % (len(dm.LEFT_NOS), len(dm.RIGHT_NOS)),
     "static const Satir SATIR[%d] = {" % (len(rows))] + rows + ["};",
     "// olay satırları: 15 = DEFROST, 40 = YAĞ DÖNÜŞÜ (Reader ev_last indeksi: 15->0, 40->1)",
     "}  // namespace kamera", ""]
open("kamera_tablo.h", "w", encoding="utf-8", newline="\n").write("\n".join(t))
print("font:", os.path.getsize("kamera_font.h"), "bayt; satır:", len(rows))

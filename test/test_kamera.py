# Pi render_frame (gerçek Python kodu) ile S3 C++ çizicisini aynı veriyle piksel piksel karşılaştırır.
import os, sys, subprocess, time as _t
import numpy as np
from PIL import Image
os.environ.setdefault("DAIKIN_JSON", os.path.join(os.environ.get("TEMP", "."), "daikin_uret.json"))
sys.path.insert(0, r"C:\Projects\Daikin_HeatPump_Monitor\src")
import daikin_main as dm
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "..", "uret", "font", "DejaVuSans.ttf")
dm.FONT_PATH = FONT
fonts = dm.load_fonts()
NOS = dm.LEFT_NOS + dm.RIGHT_NOS

class SahteZaman:
    def __init__(s, now): s.now = now
    def time(s): return s.now
    def strftime(s, f, t=None): return _t.strftime(f, _t.localtime(s.now) if t is None else t)
    def localtime(s, x=None): return _t.localtime(s.now if x is None else x)
    def __getattr__(s, k): return getattr(_t, k)

def senaryo(ad, degerler, online=True, yas=3, hata="", ev15=None, ev40=None, now=1765800000.0):
    z = SahteZaman(now); dm.time = z
    dm.data.clear()
    for no, v in zip(NOS, degerler):
        dm.data[no] = {"value": v, "unit": dm.SENSOR_BY_NO[no][dm.S_UNIT]}
    dm.last_update = (now - yas) if yas >= 0 else 0
    dm.STALE_SECONDS = 45
    dm.last_error = hata
    for no, ev in (("15", ev15), ("40", ev40)):
        dm.event_state[no] = {"last_on": ev, "last_off": None, "on_since": None, "times": []}
    ref = dm.render_frame(fonts)[:, :, ::-1]
    gir = os.path.join(HERE, "kam_%s.txt" % ad)
    with open(gir, "w", encoding="utf-8", newline="\n") as f:
        f.write("%d %d %s %d %d %d\n%s\n" % (1 if (online and yas >= 0 and yas < 45) else 0, yas if yas >= 0 else -1,
                _t.strftime("%H:%M:%S", _t.localtime(now)), int(now), int(ev15 or 0), int(ev40 or 0), hata))
        for v in degerler: f.write(v + "\n")
    ppm = os.path.join(HERE, "kam_%s.ppm" % ad)
    subprocess.check_call([os.path.join(HERE, "test_kamera.exe"), gir, ppm])
    s3 = np.asarray(Image.open(ppm).convert("RGB"))
    d = np.abs(ref.astype(int) - s3.astype(int))
    Image.fromarray(ref.astype(np.uint8)).save(os.path.join(HERE, "kam_%s_pi.png" % ad))
    Image.fromarray(s3).save(os.path.join(HERE, "kam_%s_s3.png" % ad))
    farkli = int((d.max(axis=2) > 0).sum())
    print("%-10s farklı piksel: %d  en büyük fark: %d" % (ad, farkli, int(d.max())))
    if farkli:
        ys, xs = np.nonzero(d.max(axis=2)); print("   ilk farklar:", list(zip(xs[:8].tolist(), ys[:8].tolist())))
    return farkli

N = 1765800000.0
tipik = ["3.8", "48.5", "35.0", "34.5", "30.1", "29.0", "17.3", "1.85", "48", "35", "OFF", "OFF", "OFF",
         "32", "1250", "4.6", "ON", "560", "339", "ISITMA", "ON", "OFF", "OFF", "ON", "OFF", "0"]
bos = ["--"] * 26
uzun = ["-12.5", "100.0", "--", "-", "123456789012345", "29.0", "0.0", "0.00", "60", "55", "ON", "ON", "ON",
        "150", "10000", "60.0", "OFF", "1000", "2000", "SOĞUTMA+BOYLER", "OFF", "ON", "ON", "OFF", "ON", "E7"]
sonuc = 0
sonuc += senaryo("tipik", tipik, ev15=N - 3600, ev40=N - 200000)
sonuc += senaryo("bos", bos, online=False, yas=-1)
sonuc += senaryo("uzun", uzun, yas=120, hata="seri port: cevap yok uzun bir hata metni burada kesilmeli")
sonuc += senaryo("olayyok", tipik, yas=44)
print("SONUÇ:", "GEÇTİ (birebir)" if sonuc == 0 else "FARK VAR")

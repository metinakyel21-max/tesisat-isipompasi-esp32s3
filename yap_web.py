# web/hp_veri.js (Pi tablosundan üretilen veri) + web/sade_govde.js -> web/sade.js (ESPHome js_include)
import os
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
veri = open(os.path.join(d, "hp_veri.js"), encoding="utf-8").read()
govde = open(os.path.join(d, "sade_govde.js"), encoding="utf-8").read()
open(os.path.join(d, "sade.js"), "w", encoding="utf-8").write(veri + "\n" + govde)
print("sade.js:", os.path.getsize(os.path.join(d, "sade.js")), "bayt")

# Pi'nin daikin_main.py kodunu GERÇEK kayıtlı çerçevelerle çalıştırır; 138 değerin tümünün beklenen çıktısını yazar.
import os, sys, csv, json, datetime
sys.path.insert(0, r"C:\Projects\Daikin_HeatPump_Monitor\src")
os.environ.setdefault("DAIKIN_JSON", os.path.join(os.environ.get("TEMP", "."), "daikin_vek.json"))
import daikin_main as dm
REGS = [0x00,0x10,0x11,0x20,0x21,0x30,0x60,0x61,0x62,0x63,0x64]
dm.reset_event_classifier(); dm.last_comp_run = 0.0
out = open("vektor_tum.txt", "w", encoding="utf-8"); t0 = None; cnt = 0
for fn in sys.argv[1:]:
    for row in csv.reader(open(fn, encoding="utf-8")):
        try: t = datetime.datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S").timestamp(); fr = json.loads(row[1])
        except Exception: continue
        if t0 is None: t0 = t
        frames = {}
        for reg in REGS:
            h = fr.get(str(reg))
            if h:
                b = bytes.fromhex(h)
                if len(b) >= 5 and b[0] == 0x40 and b[1] == reg and len(b) == b[2] + 2 and dm.crc(b[:-1]) == b[-1]: frames[reg] = b
        if not frames: continue
        nd = {}
        for s in dm.SENSORS:
            f = frames.get(s[dm.S_REG])
            if not f: continue
            raw = f[s[dm.S_OFF]+3: s[dm.S_OFF]+3+s[dm.S_SIZE]]
            if len(raw) != s[dm.S_SIZE]: continue
            val = dm.convert(s[dm.S_CONV], raw); val, ok = dm.sane(s[dm.S_NO], val)
            if ok and val not in ("--","-"): dm.last_good[s[dm.S_NO]] = val
            nd[s[dm.S_NO]] = {"value": val, "unit": s[dm.S_UNIT]}
        dm.apply_physical_gates(nd, now=t - t0 + 1000.0); dm.compute_power(nd)
        vals = [str(nd.get(s[dm.S_NO], {}).get("value", "--")) for s in dm.SENSORS]
        out.write("|".join([str(int((t - t0 + 1000.0) * 1000)), ";".join(frames[r].hex() if r in frames else "-" for r in REGS), "\t".join(vals)]) + "\n"); cnt += 1
print(cnt, "satır")

// Tesisat + ısı pompası sayfası. İnternet gerektirmez. Kaynak: web/sade_govde.js + web/hp_veri.js (yap_web.py birleştirir -> sade.js).
// Üstte tesisat (basınç, akış, sıcaklık); altında ısı pompasının 134 parametresi: önce 26 ÖNEMLİ, sonra kalanı kategorilere göre.
// Veri: /text_sensor/Ozet (tesisat + bağlantı bayrağı) ve /text_sensor/Paket1..4 (ısı pompası değerleri, sekme ayrımlı, HP_VERI sırasıyla).

const SATIR = [
  { ad: "Basınç", birim: "bar", ondalik: 2 },
  { ad: "Akış", birim: "L/dk", ondalik: 1 },
  { ad: "Sıcaklık", birim: "°C", ondalik: 1 },
];
const durum = { tes: [NaN, NaN, NaN], koruma: "", baglanti: "", hpBagli: false };
let hp = [];          // HP_VERI sırasıyla ham simgeler ("12.3", "ON", "ON|1700000000|3" ...)
let sonVeri = 0, hpYas = 0;

document.head.insertAdjacentHTML("beforeend", `<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--zemin:#10161c;--yazi:#e8edf2;--soluk:#8592a0;--cizgi:#26313b;--uyari:#ffb35c;--iyi:#3fb97a;--kart:#161e26}
@media (prefers-color-scheme:light){:root{--zemin:#f5f6f7;--yazi:#17202a;--soluk:#5f6b76;--cizgi:#dde1e5;--uyari:#b35c00;--iyi:#1f8f55;--kart:#fff}}
*{box-sizing:border-box}
html,body{margin:0;background:var(--zemin);color:var(--yazi);font:17px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:640px;margin:0 auto;padding:24px 18px 60px}
.s{display:flex;justify-content:space-between;align-items:baseline;gap:16px;padding:20px 0;border-bottom:1px solid var(--cizgi)}
.s span{color:var(--soluk);font-size:19px}
.s b{font-size:clamp(32px,9vw,46px);font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.s b small{font-size:.45em;font-weight:400;color:var(--soluk);margin-left:6px}
h2{margin:36px 0 6px;font-size:21px;font-weight:600;display:flex;justify-content:space-between;align-items:baseline;gap:10px}
h2 i{font-style:normal;font-size:14px;font-weight:400;color:var(--soluk)} h2 i.ok{color:var(--iyi)}
h3{margin:26px 0 4px;font-size:13px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--soluk)}
#ara{width:100%;margin:8px 0 2px;padding:10px 12px;border-radius:10px;border:1px solid var(--cizgi);background:var(--kart);color:var(--yazi);font:inherit}
.k{padding:11px 0;border-bottom:1px solid var(--cizgi)}
.k .r{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.k .r span{font-size:15.5px}
.k .r b{font-weight:600;font-variant-numeric:tabular-nums;text-align:right}
.k .r b small{font-size:.78em;font-weight:400;color:var(--soluk);margin-left:3px}
.k .r b.w{color:var(--uyari)}.k .r b.a{color:var(--iyi)}
.k p{margin:4px 0 0;color:var(--soluk);font-size:13px;line-height:1.35}
.k p em{font-style:normal;color:var(--uyari)}
.k.gizli{display:none}
#u{margin-top:18px;color:var(--uyari);font-size:16px;min-height:1.4em}
#b{margin-top:6px;color:var(--soluk);font-size:13px}
</style>`);

function satirHtml(v, i) {
  return `<div class="k" id="k${i}" data-ara="${(v[1] + " " + v[4]).toLocaleLowerCase("tr").replace(/"/g, "")}">` +
    `<div class="r"><span>${v[1]}</span><b id="h${i}">–</b></div><p>${v[4]}<em id="o${i}"></em></p></div>`;
}
// 0..25 = önemli; sonrası kategoriye göre
let govde = `<h2>Isı pompası <i id="hs">–</i></h2><input id="ara" type="search" placeholder="Ara (ör. basınç, defrost, voltaj)" autocomplete="off">`;
govde += `<h3>Önemli parametreler</h3>` + HP_VERI.slice(0, HP_ONEMLI_SAYI).map((v, i) => satirHtml(v, i)).join("");
HP_KAT.forEach((kat) => {
  const idx = [];
  HP_VERI.forEach((v, i) => { if (i >= HP_ONEMLI_SAYI && v[3] === kat) idx.push(i); });
  if (idx.length) govde += `<h3>${kat} (${idx.length})</h3>` + idx.map((i) => satirHtml(HP_VERI[i], i)).join("");
});
document.body.innerHTML = `<main>${SATIR.map((s, i) =>
  `<div class="s"><span>${s.ad}</span><b id="d${i}">–</b></div>`).join("")}${govde}
<div id="u"></div><div id="b"></div></main>`;

document.getElementById("ara").addEventListener("input", (e) => {
  const q = e.target.value.toLocaleLowerCase("tr").trim();
  HP_VERI.forEach((v, i) => {
    const el = document.getElementById("k" + i);
    el.classList.toggle("gizli", !!q && !el.dataset.ara.includes(q));
  });
});

function tesYaz(i) {
  const s = SATIR[i], el = document.getElementById("d" + i), n = durum.tes[i];
  el.textContent = "";
  if (isFinite(n)) {
    el.append(n.toFixed(s.ondalik).replace(".", ","));
    const k = document.createElement("small"); k.textContent = s.birim; el.append(k);
  } else {
    el.append("–");
    const k = document.createElement("small"); k.textContent = "bağlı değil"; el.append(k);
  }
}

function tarih(sn) {
  if (!sn || sn < 1700000000) return "kayıt yok";
  const d = new Date(sn * 1000), p = (x) => String(x).padStart(2, "0");
  return `${p(d.getDate())}.${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function hpYaz(i) {
  const v = HP_VERI[i], el = document.getElementById("h" + i), ek = document.getElementById("o" + i);
  el.className = ""; el.textContent = ""; ek.textContent = "";
  const ham = hp[i];
  if (!durum.hpBagli || ham === undefined || ham === "" || ham === "--" || ham === "-") { el.textContent = "–"; return; }
  const parca = ham.split("|"), deger = parca[0], no = v[0], birim = v[2];
  if (no === "15" || no === "40") {                       // DEFROST / YAĞ DÖNÜŞÜ: son ON + 24 saat sayısı
    const acik = deger === "ON";
    el.textContent = acik ? "ÇALIŞIYOR" : "Hayır"; if (acik) el.className = "w";
    ek.textContent = ` — Son ON: ${tarih(+parca[1])}; son 24 saatte ${parca[2] || 0} kez.`;
    return;
  }
  if (no === "14") { el.textContent = deger === "ON" ? "Boyler" : "Mekan ısıtma"; return; }
  if (deger === "ON" || deger === "OFF") { el.textContent = deger === "ON" ? "Açık" : "Kapalı"; if (deger === "ON") el.className = "a"; return; }
  if (no === "23" || no === "44") { el.textContent = deger; if (deger !== "NORMAL") el.className = "w"; return; }
  const n = parseFloat(deger);
  if (/^-?\d+(\.\d+)?$/.test(deger) && isFinite(n)) {
    el.append(String(deger).replace(".", ","));
    if (birim) { const k = document.createElement("small"); k.textContent = birim; el.append(k); }
  } else el.textContent = deger;
}

function ciz() {
  SATIR.forEach((s, i) => tesYaz(i));
  HP_VERI.forEach((v, i) => hpYaz(i));
  const hs = document.getElementById("hs");
  hs.textContent = !sonVeri ? "–" : durum.hpBagli ? `Bağlı · ${HP_VERI.length} parametre` : "Bağlantı yok";
  hs.className = durum.hpBagli ? "ok" : "";
  document.getElementById("u").textContent = durum.koruma && durum.koruma !== "Normal" ? "⚠ " + durum.koruma : "";
  const yas = (Date.now() - sonVeri) / 1000;
  document.getElementById("b").textContent = (sonVeri && yas < 15 ? "Canlı" : "Karta bağlanılıyor…") + (durum.baglanti ? " · " + durum.baglanti : "");
}

// Canlı akış (EventSource) YOK: kartın sınırlı soketlerini doldurup sayfayı donduruyordu. Kısa istekler sırayla; 4 sn'de dönmezse iptal.
async function getir(yol) {
  const c = new AbortController(), z = setTimeout(() => c.abort(), 4000);
  try {
    const r = await fetch(yol, { cache: "no-store", signal: c.signal });
    const d = await r.json();
    return String(d.value !== undefined ? d.value : d.state);
  } finally { clearTimeout(z); }
}
async function yokla() {
  try {
    const p = (await getir("/text_sensor/Ozet")).split("\t");
    durum.tes = [parseFloat(p[0]), parseFloat(p[1]), parseFloat(p[2])];
    durum.koruma = p[3]; durum.baglanti = p[4]; durum.hpBagli = p[5] === "1";
    sonVeri = Date.now();
    if (durum.hpBagli && Date.now() - hpYas > 4500) {
      let tum = [];
      for (let k = 1; k <= 4; k++) { const t = await getir("/text_sensor/Paket" + k); if (t) tum.push(t); }
      hp = tum.join("\t").split("\t"); hpYas = Date.now();
    }
  } catch (_) {
  }
  ciz();
}
(async function dongu() {
  for (;;) { await yokla(); await new Promise((r) => setTimeout(r, 2500)); }
})();
setInterval(ciz, 2000);

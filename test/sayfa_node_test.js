// sade.js'i sahte bir DOM + gerçek paketle (test/son_paket.txt) çalıştırır: satır sayısı, başlıklar ve değer biçimleri doğru mu?
const fs = require('fs');
const src = fs.readFileSync(__dirname + '/../web/sade.js', 'utf8');
const paket = fs.readFileSync(__dirname + '/son_paket.txt', 'utf8').split('\n').filter(Boolean);
const ozet = '1.02\t12.3\t52.7\tNormal\tSıcaklık: GPIO6 · Basınç: GPIO2 · Akış: GPIO4\t1';

function el() {
  return {
    _t: '', _kids: [], className: '', dataset: {}, classList: { toggle() {} },
    set textContent(v) { this._t = String(v); this._kids = []; },
    get textContent() { return this._t + this._kids.map((k) => k.textContent).join(''); },
    append(x) { if (typeof x === 'string') this._t += x; else this._kids.push(x); },
    addEventListener() {},
  };
}
const els = {};
global.document = {
  head: { insertAdjacentHTML() {} },
  body: { set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } },
  getElementById: (id) => els[id] || (els[id] = el()),
  createElement: () => el(),
};
global.window = global;
global.fetch = async (u) => {
  let v = '';
  if (u.includes('Ozet')) v = ozet; else v = paket[parseInt(u.slice(-1), 10) - 1] || '';
  return { json: async () => ({ value: v }) };
};
let fails = 0;
const kontrol = (ad, ok, ayrinti) => { console.log((ok ? 'OK   ' : 'FAIL ') + ad + (ok ? '' : '  [' + ayrinti + ']')); if (!ok) fails++; };

new Function(src)();
setTimeout(() => {
  const h = document.body.innerHTML;
  kontrol('134 parametre satiri', (h.match(/class="k"/g) || []).length === 134, (h.match(/class="k"/g) || []).length);
  kontrol('9 baslik (onemli + 8 kategori)', (h.match(/<h3>/g) || []).length === 9, (h.match(/<h3>/g) || []).length);
  kontrol('ilk satir DIŞ HAVA', /<span>DIŞ HAVA SICAKLIĞI<\/span><b id="h0"/.test(h), '');
  kontrol('tesisat basinc 1,02 bar', els.d0 && els.d0.textContent === '1,02bar', els.d0 && els.d0.textContent);
  kontrol('tesisat sicaklik 52,7', els.d2 && els.d2.textContent === '52,7°C', els.d2 && els.d2.textContent);
  kontrol('dis hava 7,0 °C', els.h0 && els.h0.textContent === '7,0°C', els.h0 && els.h0.textContent);
  kontrol('baglanti etiketi', els.hs && els.hs.textContent.startsWith('Bağlı'), els.hs && els.hs.textContent);
  const o = [];
  for (let i = 0; i < 26; i++) o.push(els['h' + i].textContent);
  console.log('ilk 26 deger:', o.join(' | '));
  kontrol('ilk 26 hepsi dolu', o.every((x) => x !== '–' && x !== ''), o.filter((x) => x === '–' || x === '').length + ' bos');
  process.exit(fails ? 1 : 0);
}, 400);

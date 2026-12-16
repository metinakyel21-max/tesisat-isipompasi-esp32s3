# Üçüncü taraf bildirimleri

## raomin/ESPAltherma (MIT)

Daikin Altherma / Rotex X10A alan ve register haritası (`daikin_tablo.h`, `daikin_core.h`, `uret/daikin_main.py`,
`web/hp_veri.js`) [raomin/ESPAltherma](https://github.com/raomin/ESPAltherma) projesinin tanım dosyalarından
(`ALTHERMA(LT_CA_CB_04-08KW).h` ve komşu tanım dosyaları) uyarlanmıştır. Alan adları Türkçeleştirilmiş, çözümleme mantığı yeniden yazılmıştır.
Depo lisansı MIT olduğu için kopyalama izni vardır; şartı gereği telif ve izin bildirimi aşağıda aynen verilmiştir.

```
MIT License

Copyright (c) 2020 Raomin

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## DejaVu Sans

`kamera_font.h`, DejaVu Sans 2.37 yazı tipinden üretilmiş glif bitmaplerini içerir. DejaVu lisansı (Bitstream Vera + kamu malı eklemeleri)
serbest dağıtıma izin verir. Yazı tipi dosyasının kendisi bu depoda yoktur; https://dejavu-fonts.github.io/ adresinden indirin.

## Bağımlılıklar (depoya dahil değil)

- [ESPHome](https://esphome.io) (derleme sırasında kullanılır; çıktı üretici yazılım ESPHome lisanslarına tabidir)
- `espressif/esp_h264` (IDF bileşeni, derleme sırasında indirilir; kendi lisansına tabidir)

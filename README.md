# Tesisat sensörü + Daikin ısı pompası okuyucu (ESP32-S3 + ESPHome)

Tek ESP32-S3 kartı: tesisat sensörleri (basınç, sıcaklık, akış), Daikin Altherma / Rotex ısı pompasının X10A seri
verisi, Tuya bulut raporu, OLED ekran ve ısı pompası özet ekranının RTSP kamera yayını.
Kimlik ve ağ bilgileri örnek değerlerle değiştirilmiştir.

## İlgili depolar
- Home Assistant yapılandırması: [`ev-otomasyon-home-assistant`](https://github.com/metinakyel21-max/ev-otomasyon-home-assistant)
- Su deposu kartı: [`su-deposu-esp32`](https://github.com/metinakyel21-max/su-deposu-esp32)

## Görevleri
- **Tesisat:** basınç (GPIO5), NTC sıcaklık (GPIO6), su akışı (GPIO4); arıza durumları, toplam su.
- **Daikin okuyucu:** X10A (9600 baud, 8E1) hattından 138 parametreyi çözer (kompresör devri, sıcaklıklar, debi,
  yedek ısıtıcı, defrost/yağ dönüşü...). Yalnızca **okur**, ısı pompasına komut göndermez.
- **Tuya (TuyaLink):** seçili değerleri Smart Life panosuna gönderir.
- **OLED:** 1,3" SH1106 ekranda basınç, akış, sıcaklık, toplam su.
- **Kamera yayını:** ısı pompası özetini 640x480, 2 kare/sn H.264 RTSP olarak yayınlar (şifresiz).
- **Web arayüzü:** üstte tesisat, altta ısı pompası parametreleri (açıklamalı, aramalı).

## Dosyalar
| Dosya / klasör | Görevi |
|---|---|
| `tesisat-isipompasi.yaml` | ESPHome yapılandırması |
| `daikin_core.h`, `daikin_glue.h`, `daikin_tablo.h` | Daikin çerçeve okuma, çözümleme ve alan tablosu |
| `daikin_tuya.h`, `tuyalink.h`, `tuya_tesisat_dp.md` | Tuya bulut bağlantısı ve veri noktaları |
| `kamera_*.h` | Ekran çizimi, yazı tipi verisi, H.264 + RTSP yayını |
| `pinharita.h` | Pin eşlemesi |
| `web/` | Cihaz web arayüzü (`yap_web.py` ile üretilir) |
| `uret/` | Tabloları ve kamera verisini üreten betikler (`daikin_main.py` referans uygulaması dahil) |
| `test/` | Çözümleme, kamera çizimi ve sayfa testleri |

## Kaynak ve lisans
Daikin alan/register haritası [raomin/ESPAltherma](https://github.com/raomin/ESPAltherma) projesinin tanım
dosyalarından uyarlanmıştır. O proje **MIT** lisanslıdır (© 2020 Raomin); yayına uygundur, telif ve izin bildirimi
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) içindedir. Bu depodaki özgün kod da MIT'dir (`LICENSE`).

## Bağlantı
| Parça | Pin |
|---|---|
| Isı pompası X10A | TX = GPIO43, RX = GPIO44, GND (kartın G pini); dirençsiz doğrudan |
| Basınç (5 V) | sarı → 10k → GPIO5 → 10k → GND |
| Sıcaklık (NTC) | 3V3 → 10k → GPIO6 → prob → GND |
| Akış | sarı → GPIO4 |
| OLED I2C | SDA = GPIO14, SCL = GPIO19 |

## Kurulum
1. `secrets.example.yaml` dosyasını `secrets.yaml` olarak kopyalayıp doldurun.
2. `uret/font/` altına `DejaVuSans.ttf` koyun (bkz. `THIRD_PARTY_NOTICES.md`).
3. `esphome run tesisat-isipompasi.yaml` ile ilk yüklemeyi USB'den yapın; sonrası OTA. Derleme belleği düşük
   bilgisayarlarda `compile_process_limit: 1` kullanılır.
4. HA kartı otomatik bulur; ısı pompası varlıkları "Isı Pompası" alt cihazı altında görünür.
5. Testler: `test/` (C++ testleri için `g++`, Python için `uret/daikin_main.py` ve gerçek kayıt satırları gerekir; kayıt dosyaları depoda yoktur).

## Güvenlik
- Web arayüzü ve RTSP yayını parolasızdır; yalnızca güvenilir ağda kullanın.
- Daikin alan haritası başka bir model ailesininkinden uyarlanmıştır; kendi cihazınızda alan alan doğrulayın.

## Örnek kullanım: güvenlik özellikleri (genel örnekler)

> Bu bölüm **yalnızca genel örneklerdir**; bu deponun yazılımına dahil değildir. Varlık adları ve pin numaraları uydurmadır,
> kendi kartınıza göre değiştirin. Güvenlikle ilgili cihazları internete açmayın ve kimlik bilgilerini `secrets.yaml` içinde tutun.

### Kapı / pencere kontağı (ESPHome)
```yaml
binary_sensor:
  - platform: gpio
    name: "Ornek Kapi Kontak"
    pin: { number: GPIO15, mode: INPUT_PULLUP, inverted: true }
    device_class: door
    filters:
      - delayed_on_off: 50ms
```

### Hareket algılayıcı (PIR) ve alarm çıkışı
```yaml
binary_sensor:
  - platform: gpio
    name: "Ornek Hareket"
    pin: GPIO16
    device_class: motion

switch:
  - platform: gpio
    name: "Ornek Siren"
    pin: GPIO17
    restore_mode: ALWAYS_OFF
```

### Kilit / kapı rölesi (kısa darbe)
```yaml
switch:
  - platform: gpio
    name: "Ornek Kapi Role"
    pin: GPIO18
    restore_mode: ALWAYS_OFF
    on_turn_on:
      - delay: 500ms
      - switch.turn_off: ornek_kapi_role
    id: ornek_kapi_role
```

### Kamera ve evde var/yok
- Kamera için ESP32-CAM ya da ağ kamerası kullanılabilir; örnek bir `camera.ornek_kamera` tanımı için
  [`ev-otomasyon-home-assistant`](https://github.com/metinakyel21-max/ev-otomasyon-home-assistant) README'sine bakın.
- Evde var/yok bilgisi (`person.ornek_kisi`) Home Assistant tarafında telefon uygulamasıyla çözülür; karta eklenmez.

## Otomasyon örnekleri

Örnekler genel olup varlık adları, eşikler ve süreler uydurmadır; kendi varlıklarınıza göre değiştirin. Eşik ve süreleri `input_number`
yardımcılarında tutmanız önerilir (bkz. [`ev-otomasyon-home-assistant`](https://github.com/metinakyel21-max/ev-otomasyon-home-assistant) README'sindeki "Otomasyon örnekleri").

**Isı pompası hata verirse bildir**
```yaml
automation:
  - alias: "Örnek: ısı pompası hata bildirimi"
    triggers:
      - trigger: state
        entity_id: sensor.ornek_isi_pompasi_hata_durumu
        not_to: ["NORMAL", "unavailable", "unknown"]
    actions:
      - action: notify.ornek_telefon
        data: { title: "Isı pompası", message: "Hata durumu: {{ trigger.to_state.state }}" }
```

**Veri akışı kesilirse bildir**
```yaml
automation:
  - alias: "Örnek: ısı pompası verisi gelmiyor"
    triggers:
      - trigger: state
        entity_id: binary_sensor.ornek_isi_pompasi_baglantisi
        to: "off"
        for: { minutes: "{{ states('input_number.ornek_sure_dk') | int }}" }
    actions:
      - action: notify.ornek_telefon
        data: { message: "Isı pompası okuyucusundan veri gelmiyor." }
```

**Hat sıcaklığına göre yardımcı pompa** (alt eşiğin altında kapat, üst eşiğin üstünde aç)
```yaml
automation:
  - alias: "Örnek: yardımcı pompa sıcaklık kuralı"
    triggers:
      - trigger: state
        entity_id: sensor.ornek_hat_sicakligi
    conditions:
      - condition: template
        value_template: "{{ states('sensor.ornek_hat_sicakligi') not in ['unknown', 'unavailable'] }}"
    actions:
      - choose:
          - conditions: "{{ states('sensor.ornek_hat_sicakligi') | float < states('input_number.ornek_esik_alt') | float }}"
            sequence: [{ action: switch.turn_off, target: { entity_id: switch.ornek_yardimci_pompa } }]
          - conditions: "{{ states('sensor.ornek_hat_sicakligi') | float > states('input_number.ornek_esik_ust') | float }}"
            sequence: [{ action: switch.turn_on, target: { entity_id: switch.ornek_yardimci_pompa } }]
```

**Tesisat basıncı düşerse bildir**
```yaml
automation:
  - alias: "Örnek: tesisat basıncı düşük"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.ornek_tesisat_basinci
        below: input_number.ornek_esik_alt
        for: { minutes: "{{ states('input_number.ornek_sure_dk') | int }}" }
    actions:
      - action: notify.ornek_telefon
        data: { message: "Tesisat basıncı düşük." }
```

Güvenlik ile ilgili (kapı, kilit, kamera, alarm) genel örnek otomasyonlar için HA deposunun README'sine bakın.

## Lisans
MIT, bkz. `LICENSE` ve `THIRD_PARTY_NOTICES.md`.

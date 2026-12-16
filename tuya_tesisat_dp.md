# Tuya "PI ZERO 2 W" (<URUN_ID>) — eklenecek TESİSAT veri noktaları (ısı pompası DP 111-141'den AYRI aralık: 152-157)
Firmware hazır: daikin_tuya.h `TESISAT_DP_VAR=false` -> DP'ler platformda eklenince `true` yap + OTA (ota.cmd).
| DP | code | Türkçe ad | tür | ölçek | aralık | birim | erişim |
|---|---|---|---|---|---|---|---|
| 152 | basinc | Tesisat basıncı | Value | 2 | 0-1200 | bar | ro |
| 153 | debi | Tesisat su debisi | Value | 2 | 0-4500 | L/dk | ro |
| 154 | sicaklik | Tesisat su sıcaklığı | Value | 1 | -100-1200 | °C | ro |
| 155 | toplam_su | Tesisat toplam su | Value | 1 | 0-999999 | L | ro |
| 156 | basinc_arizasi | Tesisat basınç sensörü arızası | Bool | - | - | - | ro |
| 157 | sicaklik_arizasi | Tesisat sıcaklık probu arızası | Bool | - | - | - | ro |
Panel (PiZeroPanel): ayrı "Tesisat" bölümü (basınç/debi/sıcaklık), "Isı Pompası" bölümünden ayrı; Pi Zero/Pi 3B bölümleri kaldırılacak.
Model okuma (API): GET /v2.0/cloud/thing/{device_id}/model (yazma ucu yok -> platform arayüzü/xlsx içe aktarma). Mevcut model yedeği: C:\HomeAssistant\tools\pizero_model.json

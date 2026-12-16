# Alan/register haritası raomin/ESPAltherma (MIT, © 2020 Raomin) projesinden uyarlanmıştır; bkz. THIRD_PARTY_NOTICES.md
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EVIM DAİKİN İZLEME — Raspberry Pi Zero 2 W
===========================================

Daikin Altherma ısı pompasını servis/seri portundan okur, verileri:
  1) bir web sayfasında (port 80),
  2) bir RTSP video akışında (MediaMTX üzerinden, NVR bunu kamera gibi kaydeder)
aynı bilgilerle gösterir.

Bu, çalışan orijinal sistemin sağlamlaştırılmış ve genişletilmiş sürümüdür.
Kanıtlanmış seri protokol (0x03/0x40 sorgu, ~sum CRC) aynen korundu; eklenenler:

  * Config-tabanlı sensör haritası + kategoriler (genişletmesi kolay).
  * Register KEŞİF modu: /raw.json her okunan register'ın ham baytlarını,
    /scan.json ise tüm 0x00-0xFF aralığını tarayıp CEVAP VEREN yeni
    register'ları gösterir — böylece ısı pompasının sunduğu HİÇBİR veri
    gözden kaçmaz, hepsi keşfedilebilir.
  * Sağlık metrikleri: register başına başarı sayacı, seri yeniden bağlanma,
    son hata, çalışma süresi, bayat (stale) tespiti.
  * Değer akıl-sınırı (sane range): saçma okumalar son geçerli değere düşülür.
  * Sayfalı video: 30'dan fazla sensör olsa bile NVR kanalında dönerek hepsi
    görünür (Pi Zero'yu yormadan, kare başına yalnız bir sayfa çizilir).
  * cv2 bağımlılığı kaldırıldı (numpy ile RGB->BGR); daha az yük, daha sağlam.

Bağımlılıklar: pyserial, numpy, pillow, ffmpeg (sistem).  cv2 GEREKMEZ.
"""

import io
import collections
import json
import os
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import serial
from PIL import Image, ImageDraw, ImageFont

# ------------------------------------------------------------------ ayarlar
WIDTH, HEIGHT = 640, 480
FPS = 2            # ffmpeg'e saniyede 2 kare; kare yalniz saniye degisince YENIDEN cizilir (CPU/isi: 5 fps -> 60°C+)
RTSP_URL = os.environ.get("DAIKIN_RTSP", "rtsp://127.0.0.1:8554/daikin")
JSON_FILE = os.environ.get("DAIKIN_JSON", "/home/pi/daikin.json")
HTTP_PORT = int(os.environ.get("DAIKIN_PORT", "80"))

SERIAL_CANDIDATES = ["/dev/serial0", "/dev/ttyAMA0", "/dev/ttyS0"]
STALE_SECONDS = 45
# Fiziksel akıl-sınırları (0x10 dış ünite durum baytı, dış ünite beklemedeyken
# iç ünite tarafından yenilenmiyor -> bayat bit; ESPAltherma #75 ve canlı gözlem:
# yazın 24.8°C / komp 0 rps iken "DEFROST ON"). İki ayrı olay, iki ayrı kapı:
#   DEFROST (0x10 off1 bit4, ESPAltherma conv 304): dış eşanjördeki buzu eritir.
#     Yalnız kompresör dönerken VE dış eşanjör donma altındayken (bkz. FROST_*)
#     fiziksel olarak mümkündür.
#   YAĞ DÖNÜŞÜ (0x10 off1 bit3, conv 303): kompresör yağını devreden geri toplar.
#     Yalnız kompresör dönerken olur; dış hava sıcaklığına BAĞLI DEĞİLDİR (yazın,
#     boyler ısıtırken de olur) -> defrost'un sıcaklık kapısı BUNA UYGULANMAZ.
#   BASINÇ EŞİTLEME (bit2, conv 302): kompresör kalkışından ÖNCE (komp=0 iken)
#     olur -> hiç kapı uygulanmaz.
# 2026-11-18 — DEFROST / YAĞ DÖNÜŞÜ AYRIMI (kullanıcı: "ikisini birbirinden ayır").
# Dış ünite ikisini de AYNI bitle (0x10 off1 bit4) bildiriyor; ikisinde de 4-yollu vana
# ters döner, kompresör ~1 dk durur, dış eşanjör ısınır -> ham veriden "hangisi" okunamaz.
# Ayrımı FİZİK yapar: buz ancak dış eşanjör 0 °C'nin altında bir süre kaldıysa oluşur.
#   Olaydan önceki FROST_LOOKBACK_S içinde eşanjör (31) en az FROST_MIN_COLD_S süre
#   <= FROST_COIL_C kaldıysa -> BUZ ÇÖZME (15), değilse -> YAĞ DÖNÜŞÜ (40).
# Kanıt (logs/raw_20261118.csv): 11:45 ve 17:47 olaylarında dış hava 14 / 13 °C, olay
# öncesi eşanjör +8 °C -> buz imkânsız; eski "dış hava <= 15 °C = defrost" kuralı bunları
# YANLIŞLIKLA defrost sayıyordu. Eşanjör geçmişi yoksa (servis yeni başladı) dış hava
# <= FALLBACK_DEFROST_OUTDOOR_C ise buz çözme varsayılır.
FROST_COIL_C = 0.0
FROST_LOOKBACK_S = 1800
FROST_MIN_COLD_S = 600
FALLBACK_DEFROST_OUTDOOR_C = 7.0
EVENT_STALE_IDLE_S = 600       # kompresor bu kadar suredir duruyorsa bayrak bayattir
READ_INTERVAL_SECONDS = 5
PAGE_SECONDS = 8          # video sayfaları arası süre (30'dan çok sensörde)
ROWS_PER_COL = 15
COLS = 2
PER_PAGE = ROWS_PER_COL * COLS

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# ------------------------------------------------------------- sensör haritası
# (no, etiket, reg, offset, size, conv, birim, kategori, sane_min, sane_max)
# sane_min/max None ise akıl-sınırı uygulanmaz (durum/metin alanları).
KAT_SICAKLIK = "SICAKLIK / ORTAM"
KAT_SU = "SU DEVRESİ"
KAT_KOMP = "KOMPRESÖR / SOĞUTUCU"
KAT_ELEK = "ELEKTRİK / FAN"
KAT_DURUM = "DURUM / KONTROL"
KAT_HATA = "HATA / SAĞLIK"
KAT_KORUMA = "KORUMA / KISITLAMA"
KAT_KIMLIK = "CİHAZ BİLGİSİ"

SENSORS = [
    # --- reg 0x00: dis unite konfig (bir kez, kapasite) ---
    ("00", "DIŞ ÜNİTE KAPASİTESİ", 0x00, 12, 1, 105, "kW", KAT_KIMLIK, 0, 50),   # ESPAltherma: 1 bayt (2 bayt çerçeve dışına taşıyordu -> hep "--")
    # --- reg 0x10: dis unite durum ---
    ("15", "DEFROST İŞLEMİ", 0x10, 1, 1, 304, "", KAT_DURUM, None, None),
    ("40", "YAĞ DÖNÜŞ İŞLEMİ", 0x10, 1, 1, 303, "", KAT_KOMP, None, None),
    ("41", "BASINÇ EŞİTLEME", 0x10, 1, 1, 302, "", KAT_KOMP, None, None),
    ("42", "DEMAND SİNYALİ", 0x10, 1, 1, 301, "", KAT_DURUM, None, None),
    ("43", "DÜŞÜK GÜRÜLTÜ MODU", 0x10, 1, 1, 300, "", KAT_DURUM, None, None),
    ("44", "DIŞ ÜNİTE HATA TİPİ", 0x10, 4, 1, 203, "", KAT_HATA, None, None),
    # --- reg 0x20: dis unite sicaklik/basinc ---
    ("01", "DIŞ HAVA SICAKLIĞI", 0x20, 0, 2, 105, "°C", KAT_SICAKLIK, -40, 70),
    ("31", "O/Ü EŞANJÖR SICAKLIĞI", 0x20, 2, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("24", "KOMP. BASMA BORU SICAK", 0x20, 4, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("32", "EMME BORU SICAKLIĞI", 0x20, 6, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("25", "EŞANJÖR ORTA SICAKLIĞI", 0x20, 8, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("33", "LİKİT BORU SICAKLIĞI", 0x20, 10, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("26", "SOĞUTUCU BLOK SICAKLIĞI", 0x20, 12, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("34", "SOĞUTUCU BASINCI", 0x20, 14, 2, 105, "bar", KAT_KOMP, 0, 60),
    # --- reg 0x21: akim/voltaj ---
    ("27", "İNVERTER PRİMER AKIM", 0x21, 0, 2, 105, "A", KAT_ELEK, 0, 60),
    ("28", "İNVERTER SEKONDER AKIM", 0x21, 2, 2, 105, "A", KAT_ELEK, 0, 60),
    ("29", "N FAZI VOLTAJI", 0x21, 4, 2, 101, "V", KAT_ELEK, 0, 300),
    ("PWR", "ŞEBEKEDEN ÇEKİLEN GÜÇ", -1, 0, 0, 999, "W", KAT_ELEK, 0, 10000),
    # Cihazin kendi kumanda panelinde (Calisma modlari) TEK satir var: "Defrost/yag donusu".
    # Dis unite ikisini de ayni bayrakla bildiriyor (2026-09-22 kaniti: 32 C disarida, buz
    # olmasi imkansizken 3.4 dk boyunca bit4 ON + komp 0->37->54 rps => yag donusu).
    # --- reg 0x30: fan (kompresor frekansi 0x30'da dinamik offset -> /raw.json ile
    #     gercek donanimda haritalanacak, tahminle yanlis deger gosterilmiyor) ---
    ("35", "KOMPRESÖR FREKANSI", 0x30, 0, 1, 152, "rps", KAT_KOMP, 0, 150),
    ("16", "FAN 1 HIZI", 0x30, 1, 1, 211, "", KAT_ELEK, 0, 2000),
    ("30", "FAN 2 HIZI", 0x30, 2, 1, 211, "", KAT_ELEK, 0, 2000),
    ("36", "GENLEŞME VALFİ (EEV)", 0x30, 3, 2, 151, "pls", KAT_KOMP, 0, 2000),
    ("37", "GENLEŞME VALFİ 2 (EEV)", 0x30, 5, 2, 151, "pls", KAT_KOMP, 0, 2000),
    # --- reg 0x60: ic unite kontrol/setpoint/durum ---
    ("21", "ÇALIŞMA MODU", 0x60, 2, 1, 315, "", KAT_DURUM, None, None),
    ("18", "TERMOSTAT DURUMU", 0x60, 2, 1, 303, "", KAT_DURUM, None, None),
    ("19", "DONMA KORUMASI", 0x60, 2, 1, 302, "", KAT_DURUM, None, None),
    ("45", "SESSİZ MOD", 0x60, 2, 1, 301, "", KAT_DURUM, None, None),
    ("46", "SU BORUSU DONMA KOR.", 0x60, 2, 1, 300, "", KAT_DURUM, None, None),
    ("22", "DETAYLI HATA KODU", 0x60, 4, 1, 152, "", KAT_HATA, None, None),
    ("23", "HATA TİPİ", 0x60, 5, 1, 203, "", KAT_HATA, None, None),
    ("09", "BOYLER HEDEF SICAKLIĞI", 0x60, 7, 2, 105, "°C", KAT_SU, 0, 90),
    ("10", "SU ÇIKIŞ HEDEF SICAKLIĞI", 0x60, 9, 2, 105, "°C", KAT_SU, 0, 90),
    ("47", "SU AKIŞ SWİTCH", 0x60, 11, 1, 307, "", KAT_SU, None, None),
    ("48", "TERMİK KORUYUCU Q1L", 0x60, 11, 1, 306, "", KAT_HATA, None, None),
    ("49", "TERMİK KORUYUCU BSH", 0x60, 11, 1, 305, "", KAT_HATA, None, None),
    ("50", "KWh TARİFE BESLEMESİ", 0x60, 11, 1, 304, "", KAT_DURUM, None, None),
    ("51", "SOLAR GİRİŞ", 0x60, 11, 1, 303, "", KAT_DURUM, None, None),
    ("52", "BİVALENT ÇALIŞMA", 0x60, 11, 1, 300, "", KAT_DURUM, None, None),
    ("14", "ÇEVİRİCİ VANA", 0x60, 12, 1, 306, "", KAT_DURUM, None, None),
    ("53", "2-YOLLU VANA", 0x60, 12, 1, 307, "", KAT_DURUM, None, None),
    ("13", "BOYLER TAKVİYE ISITICI", 0x60, 12, 1, 305, "", KAT_DURUM, None, None),
    ("11", "YEDEK ISITICI KADEMESİ 1", 0x60, 12, 1, 304, "", KAT_DURUM, None, None),
    ("12", "YEDEK ISITICI KADEMESİ 2", 0x60, 12, 1, 303, "", KAT_DURUM, None, None),
    ("54", "PAN ISITICI (BPH)", 0x60, 12, 1, 302, "", KAT_DURUM, None, None),
    ("55", "SU POMPASI ÇALIŞMA", 0x60, 12, 1, 301, "", KAT_ELEK, None, None),
    ("56", "SOLAR POMPA ÇALIŞMA", 0x60, 12, 1, 300, "", KAT_ELEK, None, None),
    # --- reg 0x61: ic unite sicakliklar ---
    ("04", "ÇIKIŞ SUYU SICAKLIĞI - YIÖ", 0x61, 2, 2, 105, "°C", KAT_SU, -10, 90),
    ("03", "ÇIKIŞ SUYU SICAKLIĞI - YIS", 0x61, 4, 2, 105, "°C", KAT_SU, -10, 90),
    ("05", "LİKİT HATTI SICAKLIĞI", 0x61, 6, 2, 105, "°C", KAT_KOMP, -40, 90),
    ("06", "GİRİŞ SUYU SICAKLIĞI", 0x61, 8, 2, 105, "°C", KAT_SU, -10, 90),
    ("02", "BOYLER TANK SICAKLIĞI", 0x61, 10, 2, 105, "°C", KAT_SU, -10, 90),
    ("57", "İÇ ORTAM SICAKLIĞI", 0x61, 12, 2, 105, "°C", KAT_SICAKLIK, -10, 50),
    ("58", "HARİCİ ORTAM SENSÖRÜ", 0x61, 14, 2, 105, "°C", KAT_SICAKLIK, -40, 60),
    # --- reg 0x62: ic unite akis/basinc/durum/setpoint ---
    ("20", "HIZLI BOYLER ISITMA", 0x62, 2, 1, 304, "", KAT_DURUM, None, None),
    ("59", "REHEAT (YENİDEN ISITMA)", 0x62, 2, 1, 307, "", KAT_DURUM, None, None),
    ("60", "DEPOLAMA EKO", 0x62, 2, 1, 306, "", KAT_DURUM, None, None),
    ("61", "DEPOLAMA KONFOR", 0x62, 2, 1, 305, "", KAT_DURUM, None, None),
    ("62", "MEKAN ISITMA ÇALIŞIYOR", 0x62, 2, 1, 303, "", KAT_DURUM, None, None),
    ("63", "SİSTEM KAPALI", 0x62, 2, 1, 302, "", KAT_DURUM, None, None),
    ("64", "ACİL DURUM", 0x62, 2, 1, 300, "", KAT_HATA, None, None),
    ("65", "EK BÖLGE SU HEDEF", 0x62, 3, 2, 105, "°C", KAT_SU, 0, 90),
    ("66", "ODA HEDEF SICAKLIĞI", 0x62, 5, 2, 105, "°C", KAT_SU, 0, 50),
    ("67", "TANK ÖN ISITMA", 0x62, 8, 1, 303, "", KAT_DURUM, None, None),
    ("68", "SİRKÜLASYON POMPASI", 0x62, 8, 1, 302, "", KAT_ELEK, None, None),
    ("69", "ALARM ÇIKIŞI", 0x62, 8, 1, 301, "", KAT_HATA, None, None),
    ("70", "MEKAN ISITMA ÇIKIŞI", 0x62, 8, 1, 300, "", KAT_DURUM, None, None),
    ("07", "SU AKIŞ HIZI DEBİ", 0x62, 9, 2, 105, "l/min", KAT_SU, 0, 100),
    ("08", "SU BASINCI BAR", 0x62, 11, 1, 156, "bar", KAT_SU, 0, 6),
    ("17", "SU POMPASI SİNYALİ", 0x62, 12, 1, 152, "", KAT_ELEK, None, None),
    # =================================================================================
    # 2026-11-18 — ESPAltherma ALTHERMA(LT_CA_CB_04-08KW).h haritasının GERİ KALANI
    # (70 -> 138). Boş "Not in use"/adres/veri-geçerli baytları alınmadı; geri kalan her
    # tanım eklendi. Bayt yerleri canlı Pi çerçeveleriyle (logs/raw_20261118.csv, 1088
    # örnek) tek tek karşılaştırıldı.
    # --- reg 0x00: dış ünite yapılandırması (sabit; 0x30'un bayt düzenini belirler) ---
    ("71", "SENSÖR VERİ ADEDİ", 0x00, 0, 1, 152, "", KAT_KIMLIK, None, None),
    ("72", "İNVERTER KOMPRESÖR ADEDİ", 0x00, 1, 1, 152, "", KAT_KIMLIK, None, None),
    ("73", "SABİT HIZLI KOMP. ADEDİ", 0x00, 2, 1, 152, "", KAT_KIMLIK, None, None),
    ("74", "DIŞ FAN ADEDİ", 0x00, 3, 1, 152, "", KAT_KIMLIK, None, None),
    ("75", "GENLEŞME VALFİ ADEDİ", 0x00, 4, 1, 152, "", KAT_KIMLIK, None, None),
    ("76", "4-YOLLU VANA ADEDİ", 0x00, 5, 1, 152, "", KAT_KIMLIK, None, None),
    ("77", "KARTER ISITICI ADEDİ", 0x00, 6, 1, 152, "", KAT_KIMLIK, None, None),
    ("78", "SOLENOİD VALF ADEDİ", 0x00, 7, 1, 152, "", KAT_KIMLIK, None, None),
    ("79", "MAKS. BAĞLANABİLİR İÇ ÜNİTE", 0x00, 8, 1, 152, "", KAT_KIMLIK, None, None),
    ("80", "BAĞLI İÇ ÜNİTE ADEDİ", 0x00, 9, 1, 152, "", KAT_KIMLIK, None, None),
    ("81", "DIŞ ÜNİTE İŞLEMCİ (MPU) KİMLİĞİ", 0x00, 10, 2, 905, "", KAT_KIMLIK, None, None),
    # --- reg 0x10: dış ünite çalışma durumu + koruma (düşürme) kontrolleri ---
    ("82", "DIŞ ÜNİTE ÇALIŞMA MODU", 0x10, 0, 1, 217, "", KAT_DURUM, None, None),
    ("83", "DIŞ ÜNİTE TERMOSTATI", 0x10, 1, 1, 307, "", KAT_DURUM, None, None),
    ("84", "YENİDEN KALKIŞ BEKLEMESİ", 0x10, 1, 1, 306, "", KAT_KOMP, None, None),
    ("85", "KALKIŞ KONTROLÜ", 0x10, 1, 1, 305, "", KAT_KOMP, None, None),
    ("86", "DIŞ ÜNİTE HATA KODU", 0x10, 5, 1, 204, "", KAT_HATA, None, None),
    ("87", "HEDEF BUHARLAŞMA SICAKLIĞI", 0x10, 6, 2, 114, "°C", KAT_KOMP, -60, 80),
    ("88", "HEDEF YOĞUŞMA SICAKLIĞI", 0x10, 8, 2, 114, "°C", KAT_KOMP, -60, 80),
    ("89", "BASMA SICAKLIĞI DÜŞÜRME", 0x10, 10, 1, 307, "", KAT_KORUMA, None, None),
    ("90", "BASMA KORUMA TEKRAR SAYISI", 0x10, 10, 1, 310, "", KAT_KORUMA, None, None),
    ("91", "İNVERTER AKIM DÜŞÜRME", 0x10, 10, 1, 303, "", KAT_KORUMA, None, None),
    ("92", "AKIM KORUMA TEKRAR SAYISI", 0x10, 10, 1, 311, "", KAT_KORUMA, None, None),
    ("93", "YÜKSEK BASINÇ DÜŞÜRME", 0x10, 11, 1, 307, "", KAT_KORUMA, None, None),
    ("94", "YÜKSEK BASINÇ TEKRAR SAYISI", 0x10, 11, 1, 310, "", KAT_KORUMA, None, None),
    ("95", "ALÇAK BASINÇ DÜŞÜRME", 0x10, 11, 1, 303, "", KAT_KORUMA, None, None),
    ("96", "ALÇAK BASINÇ TEKRAR SAYISI", 0x10, 11, 1, 311, "", KAT_KORUMA, None, None),
    ("97", "SOĞUTUCU BLOK (FİN) DÜŞÜRME", 0x10, 12, 1, 307, "", KAT_KORUMA, None, None),
    ("98", "FİN KORUMA TEKRAR SAYISI", 0x10, 12, 1, 310, "", KAT_KORUMA, None, None),
    ("99", "DİĞER DÜŞÜRME KONTROLÜ", 0x10, 12, 1, 303, "", KAT_KORUMA, None, None),
    # --- reg 0x11: dış ünite EEPROM (yazılım/parça kodu) ---
    ("100", "DIŞ ÜNİTE EEPROM KODU", 0x11, 0, 6, 906, "", KAT_KIMLIK, None, None),
    # --- reg 0x20 / 0x21: ek soğutucu değerleri ---
    ("101", "BASINCA KARŞILIK DOYMA SIC.", 0x20, 14, 2, 405, "°C", KAT_KOMP, -60, 80),
    ("102", "BUHARLAŞTIRICI GİRİŞ SOĞUTUCU", 0x21, 11, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("103", "BUHARLAŞTIRICI ÇIKIŞ SOĞUTUCU", 0x21, 13, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("104", "0x21 EK SICAKLIK A (BRINE GİRİŞ)", 0x21, 7, 2, 105, "°C", KAT_KOMP, -40, 140),
    ("105", "0x21 EK SICAKLIK B (BRINE ÇIKIŞ)", 0x21, 9, 2, 105, "°C", KAT_KOMP, -40, 140),
    # --- reg 0x30: aktüatörler (düzen 0x00 adetlerine göre: 1 inv + 2 fan + 2 EEV,
    #     ardından 4-yollu vana / karter ısıtıcı / solenoid bayt'ları) ---
    ("106", "4-YOLLU VANA", 0x30, 7, 1, 307, "", KAT_KOMP, None, None),
    ("107", "KARTER ISITICI", 0x30, 8, 1, 307, "", KAT_KOMP, None, None),
    ("108", "SOLENOİD VALF 1", 0x30, 9, 1, 307, "", KAT_KOMP, None, None),
    ("109", "SOLENOİD VALF 2", 0x30, 9, 1, 306, "", KAT_KOMP, None, None),
    # --- reg 0x60: iç ünite kimlik/hata ---
    ("110", "İÇ ÜNİTE HATA KODU", 0x60, 3, 1, 204, "", KAT_HATA, None, None),
    ("111", "İÇ ÜNİTE KAPASİTE KODU", 0x60, 6, 1, 219, "", KAT_KIMLIK, None, None),
    ("112", "İÇ ÜNİTE OPSİYON KODU", 0x60, 13, 1, 152, "", KAT_KIMLIK, None, None),
    ("113", "İÇ ÜNİTE YAZILIM KİMLİĞİ", 0x60, 14, 2, 905, "", KAT_KIMLIK, None, None),
    ("114", "İÇ ÜNİTE EEPROM SÜRÜMÜ", 0x60, 16, 1, 152, "", KAT_KIMLIK, None, None),
    # --- reg 0x62: oda termostatı girişleri + güç tüketim sınırı + karışım vanaları ---
    ("115", "EK BÖLGE TERMOSTAT SOĞUTMA", 0x62, 7, 1, 307, "", KAT_DURUM, None, None),
    ("116", "EK BÖLGE TERMOSTAT ISITMA", 0x62, 7, 1, 306, "", KAT_DURUM, None, None),
    ("117", "ANA TERMOSTAT SOĞUTMA", 0x62, 7, 1, 305, "", KAT_DURUM, None, None),
    ("118", "ANA TERMOSTAT ISITMA", 0x62, 7, 1, 304, "", KAT_DURUM, None, None),
    ("119", "GÜÇ TÜKETİM SINIRI 4", 0x62, 7, 1, 303, "", KAT_KORUMA, None, None),
    ("120", "GÜÇ TÜKETİM SINIRI 3", 0x62, 7, 1, 302, "", KAT_KORUMA, None, None),
    ("121", "GÜÇ TÜKETİM SINIRI 2", 0x62, 7, 1, 301, "", KAT_KORUMA, None, None),
    ("122", "GÜÇ TÜKETİM SINIRI 1", 0x62, 7, 1, 300, "", KAT_KORUMA, None, None),
    ("123", "KARIŞIM VANASI 1", 0x62, 13, 1, 152, "", KAT_SU, None, None),
    ("124", "KARIŞIM VANASI 2", 0x62, 14, 1, 152, "", KAT_SU, None, None),
    # --- reg 0x63: iç ünite EEPROM ---
    ("125", "İÇ ÜNİTE EEPROM KODU", 0x63, 2, 6, 907, "", KAT_KIMLIK, None, None),
    # --- reg 0x64: hibrit/kazan + hedef ΔT ---
    ("126", "HİBRİT ÇALIŞMA MODU", 0x64, 2, 1, 316, "", KAT_DURUM, None, None),
    ("127", "KAZAN ÇALIŞMA TALEBİ", 0x64, 2, 1, 303, "", KAT_DURUM, None, None),
    ("128", "KAZAN BOYLER TALEBİ", 0x64, 2, 1, 302, "", KAT_DURUM, None, None),
    ("129", "BYPASS VANA ÇIKIŞI", 0x64, 2, 1, 301, "", KAT_SU, None, None),
    ("130", "BE_COP (KAZAN/ISI POMPASI EŞİĞİ)", 0x64, 3, 2, 105, "", KAT_DURUM, None, None),
    ("131", "HİBRİT ISITMA HEDEFİ", 0x64, 5, 2, 105, "°C", KAT_SU, -10, 90),
    ("132", "KAZAN ISITMA HEDEFİ", 0x64, 7, 2, 105, "°C", KAT_SU, -10, 90),
    ("133", "EK POMPA", 0x64, 9, 1, 302, "", KAT_ELEK, None, None),
    ("134", "ANA POMPA (0x64)", 0x64, 9, 1, 301, "", KAT_ELEK, None, None),
    ("135", "KARIŞIK SU SICAKLIĞI (R7T)", 0x64, 10, 2, 118, "°C", KAT_SU, -10, 90),
    ("136", "2. BOYLER SICAKLIĞI", 0x64, 12, 2, 105, "°C", KAT_SU, -10, 90),
    ("137", "HEDEF ΔT ISITMA [9-09]", 0x64, 14, 1, 152, "K", KAT_SU, 0, 30),
    ("138", "HEDEF ΔT SOĞUTMA", 0x64, 15, 1, 152, "K", KAT_SU, 0, 30),
]

# Alan erişimi için isimli indeksler (okunabilirlik).
S_NO, S_LABEL, S_REG, S_OFF, S_SIZE, S_CONV, S_UNIT, S_CAT, S_MIN, S_MAX = range(10)

# Her parametrenin ne anlama geldiği — web arayüzünde açıklama olarak gösterilir.
DESCRIPTIONS = {
    "00": "Dış ünitenin bildirdiği kapasite değeri (ESPAltherma 'O/U capacity', 1 bayt × 0,1). Bu 8 kW sınıfı ünitede 16,0 okunuyor — ölçek modele göre farklı olabilir, gerçek kW yerine sınıf kodu gibi düşünün.",
    "01": "Dış ünitenin ölçtüğü ortam hava sıcaklığı. Isı pompasının verimini (COP) doğrudan etkiler; düştükçe ısıtma verimi azalır.",
    "02": "Sıcak kullanım suyu (boyler/DHW) deposunun anlık sıcaklığı.",
    "03": "Yedek ısıtıcı SONRASI tesisata giden su sıcaklığı (R2T). Radyatör/yerden ısıtmaya giden gerçek sıcaklık.",
    "04": "Isı pompasının ürettiği, yedek ısıtıcı ÖNCESİ çıkış suyu sıcaklığı (R1T).",
    "05": "Soğutucu akışkanın sıvı hattı sıcaklığı (R3T). Şarj miktarı ve genleşme durumunu yansıtır.",
    "06": "Tesisattan dönen (ısı pompasına giren) su sıcaklığı (R4T). Çıkış-giriş farkı üretilen ısıyı verir.",
    "07": "Su devresindeki debi (l/dk). Düşük debi hava/kirlilik/pompa sorununun işaretidir.",
    "08": "Kapalı su devresinin basıncı. Normal aralık ~1.5-2.5 bar; düşükse su takviyesi gerekir.",
    "09": "Boyler (sıcak kullanım suyu) için ayarlanan hedef sıcaklık.",
    "10": "Tesisat çıkış suyu için hedeflenen sıcaklık. Hava koşuluna göre otomatik değişebilir (hava kompanzasyonu).",
    "11": "Elektrikli yedek ısıtıcının 1. kademesi. Isı pompası tek başına yetmezse devreye girer (fatura artırır).",
    "12": "Elektrikli yedek ısıtıcının 2. kademesi.",
    "13": "Boyler için ek elektrikli takviye ısıtıcı (BSH).",
    "14": "3-yollu çevirici vana. Üretilen ısıyı mahal ısıtma ile boyler arasında yönlendirir.",
    "15": "Dış eşanjörde biriken BUZUN eritilmesi (defrost). Dış ünite bunu ve yağ dönüşünü AYNI bitle bildirir; ayrımı fizik yapar: olaydan önceki 30 dakikada dış eşanjör en az 10 dakika 0 °C'nin altında kaldıysa buz oluşabilir → BUZ ÇÖZME. Kışın normaldir; saatte birden sık olması eşanjör/fan sorununa işaret eder. YAĞ DÖNÜŞÜ ile asla aynı anda ON olmaz.",
    "16": "Dış ünite 1. fan devri. Eşanjör hava akışını sağlar.",
    "17": "Sirkülasyon pompası PWM sinyali (ölçek: 0=tam güç ... 100=durma).",
    "18": "Oda/su termostatı ısı çağırıyor mu (ON=talep var).",
    "19": "Düşük sıcaklıkta suyun donmasını önleyen koruma aktif mi.",
    "20": "Boyleri hızlı ısıtma (powerful) modu aktif mi.",
    "21": "Sistemin ana çalışma modu: Isıtma / Soğutma / Boyler / Kapalı.",
    "22": "Arıza durumunda cihazın verdiği detay hata kodu (0 = sorun yok).",
    "23": "Genel durum özeti: NORMAL / UYARI / HATA / DİKKAT.",
    "24": "Kompresör çıkışı (deşarj) boru sıcaklığı. Aşırı yükseklik kompresörün zorlandığını gösterir.",
    "25": "Dış ünite ısı eşanjörünün orta nokta sıcaklığı.",
    "26": "İnverter/güç kartı soğutucu bloğu (heat sink) sıcaklığı. Yükseklik elektronik zorlanmasıdır.",
    "27": "İnverterin şebekeden çektiği birincil (primer) akım. Güç tüketimini yansıtır.",
    "28": "İnverterin kompresöre verdiği ikincil (sekonder) akım.",
    "29": "Şebeke besleme voltajı (nötr faz). Aşırı düşük/yüksek voltaj arıza yapabilir.",
    "PWR": "Isı pompasının şebekeden çektiği anlık güç (W) — voltaj × inverter primer akım ile hesaplanır.",
    "30": "Dış ünite 2. fan devri (ikinci fan varsa).",
    "31": "Dış ünite ısı eşanjörü (buharlaştırıcı/yoğuşturucu) sıcaklığı.",
    "32": "Kompresör girişi (emme/suction) soğutucu sıcaklığı. Aşırı kızdırma hesabında kullanılır.",
    "33": "Dış ünite sıvı hattı soğutucu sıcaklığı (R6T).",
    "34": "Soğutucu akışkan devresinin yüksek basıncı. Çevrimin sağlığını ve dolgu durumunu gösterir.",
    "35": "Kompresörün anlık dönüş frekansı (rps). İnverter kompresörün ne kadar yüklendiğini gösterir; ısı talebiyle artar.",
    "36": "Elektronik genleşme valfinin (EEV) açıklık adımı. Soğutucu akışını ve aşırı kızdırmayı ayarlar.",
    "37": "İkinci elektronik genleşme valfi adımı (varsa).",
    "40": "Kompresör yağının devreden geri toplanması (yağ dönüşü). Uzun düşük devirli çalışmada boruda kalan yağı kompresöre geri getirir; vana ters döner, kompresör ~1 dk durur, sonra yüksek devirde (~55 rps) birkaç dakika çalışır. Olaydan önce dış eşanjör 0 °C'nin üstündeyse buz oluşamaz → olay YAĞ DÖNÜŞÜ sayılır (2026-11-18: 11:45 ve 17:47'deki olaylar böyle; eşanjör +8 °C). Bu cihazda yaklaşık 6 saatte bir görülüyor. DEFROST ile asla aynı anda ON olmaz.",
    "41": "Kompresör çalışmadan önce yüksek/alçak basınç dengeleme işlemi.",
    "42": "Dış üniteye gelen kapasite kısıtlama (demand) sinyali aktif mi.",
    "43": "Sessiz/gece (düşük gürültü) çalışma modu aktif mi.",
    "44": "Dış ünitenin genel arıza durumu.",
    "45": "İç ünite sessiz mod isteği.",
    "46": "Su borularının donmaya karşı korunması aktif mi.",
    "47": "Akış anahtarı; suyun gerçekten aktığını doğrular. Kapalıysa pompa/debi sorunu vardır.",
    "48": "Yedek ısıtıcı termik koruması (Q1L). Aşırı ısınmada ısıtıcıyı keser.",
    "49": "Boyler ısıtıcısı termik koruması (BSH).",
    "50": "Ucuz elektrik tarifesi (benefit kWh) sinyali aktif mi.",
    "51": "Güneş enerjisi girişi bağlı/aktif mi.",
    "52": "İkincil ısı kaynağıyla (kazan vb.) ortak (bivalent) çalışma.",
    "53": "Isıtma/soğutma yönlendiren 2-yollu vana durumu.",
    "54": "Dış ünite tavası yoğuşma suyu donma önleyici ısıtıcı (BPH).",
    "55": "Ana sirkülasyon pompası çalışıyor mu.",
    "56": "Güneş enerjisi devresi pompası çalışıyor mu.",
    "57": "Oda termostatının ölçtüğü iç ortam sıcaklığı.",
    "58": "Harici oda sıcaklık sensörü değeri (varsa).",
    "59": "Boyler yeniden ısıtma (reheat) fonksiyonu.",
    "60": "Boyler ekonomik depolama modu.",
    "61": "Boyler konfor depolama modu.",
    "62": "Mahal (mekan) ısıtma şu an aktif mi.",
    "63": "Sistem komple kapalı durumda mı.",
    "64": "Acil durum modu — ısı pompası devre dışı, yalnız yedek ısıtıcı çalışır.",
    "65": "İkinci ısıtma bölgesi için su hedef sıcaklığı.",
    "66": "Oda için ayarlanan hedef sıcaklık.",
    "67": "Boyler ön ısıtma fonksiyonu.",
    "68": "Sıcak su resirkülasyon (sirkülasyon) pompası durumu.",
    "69": "Harici alarm çıkış rölesi aktif mi.",
    "70": "Mahal ısıtma talep çıkışı aktif mi.",
    # ---- 2026-11-18 eklenenler (ESPAltherma haritasının geri kalanı) ----
    "71": "Dış ünitenin bildirdiği sensör veri adedi (yapılandırma sabiti, değişmez).",
    "72": "Dış ünitedeki inverter (değişken devirli) kompresör sayısı. Bu cihazda 1.",
    "73": "Sabit devirli kompresör sayısı. Bu cihazda 0.",
    "74": "Dış ünite fan sayısı. Kompresör/fan baytlarının yerini belirler.",
    "75": "Elektronik genleşme valfi (EEV) sayısı.",
    "76": "4-yollu (ısıtma/soğutma/defrost yön değiştirme) vana sayısı.",
    "77": "Kompresör karter ısıtıcısı sayısı (soğukta yağın soğutucuyla karışmasını önler).",
    "78": "Solenoid valf sayısı.",
    "79": "Dış üniteye bağlanabilecek en fazla iç ünite sayısı.",
    "80": "Şu an bağlı iç ünite sayısı. 1 dışı bir değer iletişim sorununa işaret eder.",
    "81": "Dış ünite ana işlemci (MPU) kimliği (onaltılık). Servis/yazılım sürümünü tanımlar.",
    "82": "Dış ünitenin kendi çalışma modu (ısıtma / soğutma / fan vb.). İç ünite modundan bağımsız, dış ünitenin o an yaptığını gösterir.",
    "83": "Dış ünite termostatı: ON = dış ünite kompresörü çalıştırma izni/talebi alıyor.",
    "84": "Kompresör durduktan sonra tekrar kalkmadan önceki zorunlu bekleme (kompresörü korur, birkaç dakika sürer).",
    "85": "Kompresörün kalkış (start-up) kontrol aşaması — yağ ve basınç dengelenene kadar devir sınırlı tutulur.",
    "86": "Dış ünitenin kendi hata kodu (Daikin kod biçimi, ör. E7, U4). 0 = hata yok.",
    "87": "Kontrol kartının hedeflediği buharlaşma sıcaklığı (soğutmada geçerli). Isıtmada 'YOK' görünmesi normaldir.",
    "88": "Kontrol kartının hedeflediği yoğuşma sıcaklığı (ısıtmada geçerli). Su çıkış hedefinin birkaç derece üstünde olmalıdır; kompresör devri buna göre ayarlanır.",
    "89": "Kompresör basma sıcaklığı çok yükseldiği için devir düşürülüyor mu (koruma). ON ise kompresör kendini kısıyor.",
    "90": "Basma sıcaklığı korumasının son dönemde kaç kez yeniden denendiği (0-7).",
    "91": "İnverter akımı sınırı aşıldığı için kompresör devri düşürülüyor mu (koruma).",
    "92": "Akım korumasının tekrar sayısı (0-7).",
    "93": "Yüksek basınç (HP) sınırına yaklaşıldığı için devir düşürülüyor mu. Düşük su debisi/kirli filtrede görülebilir.",
    "94": "Yüksek basınç korumasının tekrar sayısı (0-7).",
    "95": "Alçak basınç (LP) sınırı nedeniyle devir düşürülüyor mu. Gaz eksikliği veya dış eşanjör buzlanmasında görülebilir.",
    "96": "Alçak basınç korumasının tekrar sayısı (0-7).",
    "97": "İnverter soğutucu bloğu (fin/heat sink) aşırı ısındığı için devir düşürülüyor mu.",
    "98": "Fin sıcaklığı korumasının tekrar sayısı (0-7).",
    "99": "Yukarıdakiler dışındaki bir nedenle (ör. akım/voltaj dengesizliği) kompresör kısıtlaması aktif mi. Kompresör neden düşük devirde kalıyor sorusunun cevabı koruma bayraklarındadır — hepsi OFF ise kısıtlama koruma kaynaklı DEĞİLDİR.",
    "100": "Dış ünite EEPROM (yazılım/parça) kodu. Servis kaydı ve yazılım güncellemesi kontrolü için.",
    "101": "Soğutucu basıncının (34) R410A doyma sıcaklığına çevrilmiş hali (ESPAltherma conv 405). Isıtmada bu, dış eşanjördeki buharlaşma sıcaklığıdır; dış eşanjör sıcaklığına (31) yakın çıkmalıdır.",
    "102": "Buharlaştırıcıya giren soğutucu sıcaklığı (ESPAltherma 'Refrig. temp. evap. In'). Bu cihazda dış eşanjör sıcaklığına (31) çok yakın okunuyor.",
    "103": "Buharlaştırıcıdan çıkan soğutucu sıcaklığı ('evap. Out'). Bu cihazda emme borusu sıcaklığına (32) çok yakın okunuyor. Çıkış-giriş farkı ≈ aşırı kızdırma.",
    "104": "ESPAltherma bu baytı 'Brine inlet' (toprak kaynaklı modellerde tuzlu su girişi) diye tanımlar. Bu cihaz hava kaynaklıdır, brine devresi yoktur; okunan değer eşanjör orta sıcaklığına (25) çok yakın — muhtemelen onun kopyası.",
    "105": "ESPAltherma 'Brine outlet'. Hava kaynaklı cihazda brine yok; değer likit boru sıcaklığına (33) çok yakın — muhtemelen onun kopyası.",
    "106": "4-yollu vana bayrağı (defrost ve yağ dönüşünde soğutucu yönü ters çevrilir). DİKKAT: 18.11.2026'daki 1088 örnekte, iki olay sırasında bile hep OFF kaldı — bu ünite bu baytı doldurmuyor olabilir; yön değişimi eşanjör sıcaklığının aniden yükselmesinden anlaşılıyor.",
    "107": "Kompresör karter ısıtıcısı (soğuk havada beklerken yağı ısıtır). Bu cihazda şimdiye kadar hep OFF.",
    "108": "Dış ünite solenoid valfi 1. Bu cihazda şimdiye kadar hep OFF.",
    "109": "Dış ünite solenoid valfi 2. Bu cihazda şimdiye kadar hep OFF.",
    "110": "İç ünitenin hata kodu (Daikin kod biçimi, ör. 7H = düşük debi, AA = ısıtıcı termik). 0 = hata yok.",
    "111": "İç ünite kapasite sınıfı kodu (ESPAltherma tablosu). '---' kod tanımsız demektir.",
    "112": "İç ünitede tanımlı opsiyon/donanım kodu (sabit).",
    "113": "İç ünite kontrol kartı yazılım kimliği (onaltılık).",
    "114": "İç ünite EEPROM sürüm numarası.",
    "115": "Ek bölge oda termostatı soğutma talebi (bağlı değilse hep OFF).",
    "116": "Ek bölge oda termostatı ısıtma talebi (bağlı değilse hep OFF).",
    "117": "Ana bölge oda termostatı soğutma talebi (harici termostat yoksa hep OFF).",
    "118": "Ana bölge oda termostatı ısıtma talebi (harici termostat yoksa hep OFF — bu evde oda termostatı yok).",
    "119": "Dijital güç tüketim sınırı girişi 4 (harici kontakla kapasite kısma). ON ise kompresör bilerek kısılıyordur.",
    "120": "Dijital güç tüketim sınırı girişi 3.",
    "121": "Dijital güç tüketim sınırı girişi 2.",
    "122": "Dijital güç tüketim sınırı girişi 1. Dört giriş de OFF ise güç sınırlaması YOK demektir.",
    "123": "3-yollu karışım vanası 1 konumu ('ileride kullanılacak' alan; karışım kiti yoksa 0).",
    "124": "3-yollu karışım vanası 2 konumu ('ileride kullanılacak' alan; karışım kiti yoksa 0).",
    "125": "İç ünite EEPROM (yazılım/parça) kodu ve revizyon harfi.",
    "126": "Hibrit sistem modu: yalnız ısı pompası / hibrit / yalnız kazan. Bu evde kazan yok, 'Yalnız ısı pompası' olmalı.",
    "127": "Hibrit sistemde kazana ısıtma talebi (kazan yoksa anlamsız).",
    "128": "Hibrit sistemde kazana boyler talebi.",
    "129": "Bypass vanası çıkışı (hibrit/kazan devresi). Kazan olmayan sistemde ON görünmesi kart varsayılanıdır.",
    "130": "Hibrit sistemlerde ısı pompası ile kazan arasında geçiş eşiği (COP / fiyat oranı). Kazan yoksa 0.",
    "131": "Hibrit ısıtma için hesaplanan su hedefi (kazan yoksa 0).",
    "132": "Isıtma hedef sıcaklığı (0x64 kopyası). Bu cihazda su çıkış hedefiyle (10) aynı değeri gösteriyor.",
    "133": "Ek (ikinci bölge) sirkülasyon pompası.",
    "134": "Ana sirkülasyon pompası (0x64 kaydındaki bit).",
    "135": "Karışım kiti sonrası su sıcaklığı (R7T). Karışım kiti yoksa 0.",
    "136": "İkinci boyler sıcaklık değeri (başka Altherma modellerinde '2nd DHW temperature'). Bu modelin tanımında yok; değer boyler sıcaklığına (02) yakın — DOĞRULANMADI.",
    "137": "Isıtmada hedeflenen giriş-çıkış su farkı (ΔT), kumandadaki [9-09] ayarı. Pompa debisini bu farka göre ayarlar. Bu modelin ESPAltherma tanımında yok; panelde 3 K ayarlı ve buradan da 3 okunuyor → doğrulandı.",
    "138": "Soğutmada hedeflenen su farkı (ΔT). Panelde 'Delta T soğutma 3' ile aynı → doğrulandı.",
}

LABELS = {s[S_NO]: s[S_LABEL] for s in SENSORS}
UNITS = {s[S_NO]: s[S_UNIT] for s in SENSORS}
CATS = {s[S_NO]: s[S_CAT] for s in SENSORS}
CAT_ORDER = [KAT_SICAKLIK, KAT_SU, KAT_KOMP, KAT_ELEK, KAT_DURUM, KAT_KORUMA, KAT_HATA, KAT_KIMLIK]

# Kullanıcı için en önemli parametreler — kamera ekranında (2 sütun, tek sayfa)
# yalnızca bunlar gösterilir; web'de en üste "ÖNEMLİ" bölümü olarak taşınır.
# Kamera ekranı düzeni (ev sahibi'nın seçimi): SOL sütun ve SAĞ sütun ayrı ayrı,
# her biri 13 satır. Web'de de bu parametreler en üste alınır.
# 2026-12-01 ev sahibi: "Boyler takviye ısıtıcı, fan 2 hızı, tank ön ısıtma, basınç eşitleme çıkar,
# 13'e 13 ayarla; Tuya'dan da çıkar" (Ev sahibi: "her nerede varsa sil") -> HIDDEN_NOS: kamera, web,
# data.json (HA + Pi Tuya köprüsü) hiçbirinde görünmez. Register yine okunur (ham veri bölümü).
HIDDEN_NOS = ("13", "30", "67", "41")
LEFT_NOS = [
    "01", "02", "03", "04", "05", "06", "07", "08", "09", "10",
    "11", "12", "20",
]
RIGHT_NOS = [
    "35", "PWR", "27", "17", "16", "36",
    "21", "62", "15", "40", "55", "14", "23",
]
IMPORTANT_NOS = LEFT_NOS + RIGHT_NOS
SENSOR_BY_NO = {x[0]: x for x in SENSORS}

# 2026-11-18 (ev sahibi istegi: "alinabilen tum veri sitede olsun"): tam taramada yanit veren 11 register'in
# hepsi (0x11, 0x63, 0x64 dahil) artik SENSORS'ta. Ileride yeni bir register bulunursa buraya eklenir;
# her turda okunur, sitede "TUM HAM VERI" bolumunde gorunur.
EXTRA_REGS = ()
_RAW_COVER = {}


def build_raw_registers():
    """Okunan her register'in tum veri baytlari + hangi bayt bir sensore bagli (mapped).
    Yalniz gosterim icindir; sensor hesabina karismaz."""
    if not _RAW_COVER:
        for s in SENSORS:
            if s[S_REG] >= 0:
                for i in range(s[S_OFF], s[S_OFF] + max(s[S_SIZE], 1)):
                    _RAW_COVER.setdefault(s[S_REG], set()).add(i)
    out = []
    for reg, hx in sorted(list(raw_frames.items())):
        try:
            b = bytes.fromhex(hx)
        except ValueError:
            continue
        payload = b[3:-1]       # 0x40, reg, uzunluk | veri | CRC
        cov = _RAW_COVER.get(reg, set())
        out.append({"reg": "0x%02X" % reg, "bytes": list(payload),
                    "mapped": [i in cov for i in range(len(payload))]})
    return out

# ----------------------------------------------------------------- durum
data = {}                 # no -> {"value","unit","age_ok"}
last_good = {}            # no -> son akıl-sınırı geçen değer
raw_frames = {}           # reg -> hex string (keşif)
scan_result = {}          # reg -> hex (tam tarama)
scan_lock = threading.Lock()
last_scan_time = 0
last_update = 0
serial_reconnects = 0
frames_ok = 0
frames_fail = 0
defrost_suppressed = 0   # bayat/imkansız DEFROST ON kaç kez OFF'a çevrildi
oil_suppressed = 0       # bayat/imkansız YAĞ DÖNÜŞÜ ON kaç kez OFF'a çevrildi

# Olay hafızası (2026-09-22, kullanıcı: "yağ dönüşü hiç ON olmadı, girdiyse göster"):
# 40=YAĞ DÖNÜŞÜ, 15=DEFROST için son ON anı, son ON süresi ve 24 saatlik sayaç. Servis
# yeniden başlasa da kaybolmasın diye küçük bir dosyada tutulur (yalnız olay anında yazılır).
EVENT_NOS = ("40", "15")
EVENT_STATE_FILE = os.environ.get("DAIKIN_EVENTS_STATE", "/home/pi/daikin_events_state.json")
event_state = {no: {"last_on": None, "last_off": None, "on_since": None, "times": []} for no in EVENT_NOS}
event_prev = {}


def _events_load():
    try:
        with open(EVENT_STATE_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        for no in EVENT_NOS:
            if no in saved:
                event_state[no].update(saved[no])
                event_state[no]["on_since"] = None
    except Exception:
        pass


def _events_save():
    try:
        tmp = EVENT_STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(event_state, f)
        os.replace(tmp, EVENT_STATE_FILE)
    except Exception as e:
        print(f"[olay] durum yazılamadı: {e}", flush=True)


def track_events(new_data):
    """Kapılardan geçmiş (fiziksel olarak mümkün) ON/OFF geçişlerini kaydeder."""
    now = time.time()
    changed = False
    for no in EVENT_NOS:
        val = new_data.get(no, {}).get("value")
        if val not in ("ON", "OFF"):
            continue
        prev = event_prev.get(no)
        st = event_state[no]
        if val == "ON" and prev != "ON":
            st["last_on"] = now
            st["last_kind"] = new_data.get(no, {}).get("kind", "")
            st["on_since"] = now
            st["times"] = [t for t in st["times"] if now - t < 86400] + [now]
            changed = True
        elif val == "OFF" and prev == "ON":
            st["last_off"] = now
            st["on_since"] = None
            changed = True
        event_prev[no] = val
    if changed:
        _events_save()


def event_summary(no):
    """Web/kamera için: son görülme metni ve 24 saatlik sayı."""
    st = event_state.get(no) or {}
    now = time.time()
    n24 = len([t for t in st.get("times", []) if now - t < 86400])
    last = st.get("last_on")
    if not last:
        return {"last_on": None, "last_text": "hiç görülmedi", "short": "yok", "count24": 0, "dur_s": None}
    dur = None
    if st.get("last_off") and st["last_off"] >= last:
        dur = int(st["last_off"] - last)
    lt = time.localtime(last)
    # 2026-12-01 ev sahibi: "saatini düzeltsin, gün 24 saat" -> takvim günü değil SON 24 SAAT ölçütü;
    # daha eskiyse tarih + saat (saat hiç kaybolmaz).
    short = time.strftime("%H:%M", lt) if now - last < 86400 else time.strftime("%d.%m %H:%M", lt)
    kind = st.get("last_kind") or ""
    text = time.strftime("%d.%m %H:%M", lt) + (f" · {dur // 60} dk {dur % 60} sn" if dur is not None else "")
    if kind:
        text += f" · {kind}"
    return {"last_on": last, "last_text": text, "short": short, "count24": n24, "dur_s": dur}
last_error = ""
started = time.time()

# --- systemd watchdog (bağımlılıksız sd_notify) + kalp atışı ---
import socket as _socket
HB = {"read": 0.0, "main": 0.0}
MAIN_STALE = 60      # ana (render/ffmpeg) döngüsü bu kadar susarsa donmuş say
READ_STALE = 300     # okuma döngüsü bu kadar susarsa donmuş say


def sd_notify(state):
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr[0] == "@":
        addr = chr(0) + addr[1:]
    try:
        sk = _socket.socket(_socket.AF_UNIX, _socket.SOCK_DGRAM)
        sk.connect(addr)
        sk.sendall(state.encode())
        sk.close()
    except Exception:
        pass


def watchdog_loop():
    """Kritik döngüler canlı olduğu sürece systemd'yi besler; biri donarsa
    beslemeyi keser -> systemd süreci öldürüp yeniden başlatır."""
    while not stop_event.is_set():
        now = time.time()
        main_ok = HB["main"] and (now - HB["main"] < MAIN_STALE)
        read_ok = (not HB["read"]) or (now - HB["read"] < READ_STALE)
        if main_ok and read_ok:
            sd_notify("WATCHDOG=1")
        stop_event.wait(30)


stop_event = threading.Event()
lock = threading.Lock()
serial_lock = threading.Lock()   # read_loop ve /scan.json aynı hattı paylaşır
ser = None


# ------------------------------------------------------------------ protokol
def crc(buf):
    return (~sum(buf)) & 0xFF


def open_serial():
    global serial_reconnects, last_error
    last_err = None
    backoff = 5
    while not stop_event.is_set():
        for port in SERIAL_CANDIDATES:
            if not Path(port).exists():
                continue
            try:
                print(f"[seri] açılıyor: {port}", flush=True)
                s = serial.Serial(port, 9600, bytesize=8, parity="E",
                                  stopbits=1, timeout=1)
                serial_reconnects += 1
                return s
            except Exception as e:
                last_err = e
        last_error = f"seri açılamadı: {last_err}"
        print(f"[seri] {last_error}", flush=True)
        time.sleep(backoff)
        backoff = min(backoff * 2, 60)  # üstel geri çekilme, port fiziksel kopuksa CPU'yu meşgul etmesin


def clean_frame(raw, reg):
    b = bytes(raw)
    for i in range(len(b) - 4):
        if b[i] == 0x40 and b[i + 1] == reg:
            length = b[i + 2]
            total = length + 2
            frame = b[i:i + total]
            if len(frame) == total and crc(frame[:-1]) == frame[-1]:
                return frame
    return None


def query(reg, retries=2):
    """Bir register'ı sorgular, geçerli çerçeveyi döndürür (yoksa None).
    Seri hat tek kilit altında kullanılır (okuma döngüsü + /scan.json)."""
    with serial_lock:
        return _query_unlocked(reg, retries)


def _query_unlocked(reg, retries):
    global ser, last_error
    for _ in range(retries):
        try:
            if ser is None or not ser.is_open:
                ser = open_serial()
            if ser is None:
                return None
            ser.reset_input_buffer()
            cmd = [0x03, 0x40, reg]
            cmd.append(crc(cmd))
            ser.write(bytearray(cmd))
            ser.flush()
            time.sleep(0.16)
            raw = ser.read(120)
            frame = clean_frame(raw, reg)
            if frame:
                return frame
        except Exception as e:
            last_error = f"seri okuma 0x{reg:02X}: {e}"
            print(f"[seri] {last_error}", flush=True)
            try:
                if ser:
                    ser.close()
            except Exception:
                pass
            ser = None
            time.sleep(1)
    return None


def uval(raw, order):
    return int.from_bytes(raw, byteorder=order, signed=False)


def sval(raw, order):
    return int.from_bytes(raw, byteorder=order, signed=True)


def fmt(x, decimals=1):
    if isinstance(x, float):
        return f"{x:.{decimals}f}"
    return str(x)


def convert(conv, raw):
    if not raw:
        return "--"
    if conv == 101:
        return fmt(sval(raw, "little"), 0)
    if conv == 105:   # ESPAltherma getSignedValue: 1 baytlık değer işaretsiz (short'a genişler)
        return fmt((raw[0] if len(raw) == 1 else sval(raw, "little")) * 0.1, 1)
    if conv == 151:
        return fmt(uval(raw, "little"), 0)
    if conv == 152:
        return fmt(uval(raw, "big"), 0)
    if conv == 156:
        return fmt(uval(raw, "big") * 0.1, 1)
    if conv == 203:
        return {0: "NORMAL", 1: "HATA", 2: "UYARI", 3: "DİKKAT"}.get(raw[0], "-")
    if conv == 211:
        return fmt(raw[0] * 10, 0)
    if conv in (300, 301, 302, 303, 304, 305, 306, 307):
        bit = 1 << (conv % 10)
        return "ON" if raw[0] & bit else "OFF"
    if conv == 315:
        mode = raw[0] >> 4
        return {0: "KAPALI", 1: "ISITMA", 2: "SOĞUTMA", 4: "BOYLER",
                5: "ISITMA+BOYLER", 6: "SOĞUTMA+BOYLER"}.get(mode, "-")
    # --- 2026-11-18: ESPAltherma converters.h karşılıkları ---
    if conv == 114:   # hedef sıcaklık: 8.8 sabit nokta x10, 00 80 = tanımsız
        if raw[0] == 0 and raw[1] == 0x80:
            return "YOK"
        n = (raw[1] << 8) | raw[0]
        neg = bool(raw[1] & 0x80)
        if neg:
            n = (~(n - 1)) & 0xFFFF
        v = ((n & 0xFF00) >> 8) + (n & 0xFF) / 256.0
        return fmt(-v * 10 if neg else v * 10, 1)
    if conv == 118:
        return fmt(sval(raw, "big") * 0.01, 1)
    if conv == 204:   # Daikin hata kodu (ör. E7, U4)
        if raw[0] == 0:
            return "0"
        return (" ACEHFJLPU987654"[raw[0] >> 4] + "0123456789AHCJEF"[raw[0] & 15]).strip()
    if conv == 217:
        names = ["FAN", "ISITMA", "SOĞUTMA", "OTOMATİK", "HAVALANDIRMA", "OTO SOĞUTMA",
                 "OTO ISITMA", "NEM ALMA", "YARDIMCI", "SOĞUTMA DEPOLAMA", "ISITMA DEPOLAMA"]
        return names[raw[0]] if raw[0] < len(names) else str(raw[0])
    if conv == 219:
        table = {17: "15", 22: "20", 28: "25", 36: "32", 45: "40", 56: "50", 71: "63", 80: "71",
                 90: "80", 112: "100", 125: "112", 140: "125", 160: "140", 180: "160", 224: "200"}
        if raw[0] in (0, 50, 63):
            return "---"
        return table.get(raw[0], str(raw[0]))
    if conv == 310:
        return str((raw[0] & 0x70) >> 4)
    if conv == 311:
        return str(raw[0] & 0x07)
    if conv == 316:
        return {0: "YALNIZ ISI POMPASI", 1: "HİBRİT", 2: "YALNIZ KAZAN"}.get(raw[0] >> 4, "BİLİNMİYOR")
    if conv == 405:   # basınç -> R410A doyma sıcaklığı (ESPAltherma press2tempR410A)
        d = sval(raw, "little") * 0.1
        t = (-8.4448460086362E-07 * d ** 6 + 0.000112833751855216 * d ** 5
             - 0.00584955138495273 * d ** 4 + 0.149130933664499 * d ** 3
             - 1.99373679674187 * d ** 2 + 16.0504901396224 * d - 53.2854030662239)
        return fmt(t, 1)
    if conv == 905:   # kimlik baytları (onaltılık, ESPAltherma sırası: yüksek bayt sonda)
        return " ".join(f"{b:02X}" for b in reversed(raw))
    if conv in (906, 907):   # EEPROM kodu: rakam çiftleri (conv 215) + revizyon harfi (conv 214)
        def dg(b, two=True):
            return f"{b >> 4}{b & 15}" if two else f"{b & 15}"
        rev = "" if raw[5] == 0 else (chr(ord("A") + raw[5] - 1) if raw[5] <= 24 else str(raw[5]))
        if conv == 906:   # 0x11: 1. | 3-4 | 5-6 | 7-8 | 10. | 11.(rev)
            return f"{dg(raw[0], False)}·{dg(raw[1])}{dg(raw[2])}{dg(raw[3])}-{dg(raw[4], False)}{rev}"
        # 0x63: 3. | 4-5 | 6-7 | 8-9 | 11. | 12.(rev)
        return f"{dg(raw[0], False)}{dg(raw[1])}{dg(raw[2])}{dg(raw[3])}-{dg(raw[4], False)}{rev}"
    return raw.hex(" ")


def normalize(label, val):
    s = str(val).strip()
    low = s.lower()
    if "ÇEVİRİCİ VANA" in label.upper():
        if low == "off":
            return "A.ISITMA"
        if low == "on":
            return "BOYLER"
    return s.upper()


def sane(no, value):
    """Sayısal alanlarda akıl-sınırı; dışındaysa son geçerli değere düş."""
    smin = CATS and None
    sensor = next((s for s in SENSORS if s[S_NO] == no), None)
    if not sensor or sensor[S_MIN] is None:
        return value, True
    try:
        f = float(value)
    except (TypeError, ValueError):
        return value, True
    if sensor[S_MIN] <= f <= sensor[S_MAX]:
        return value, True
    return last_good.get(no, "--"), False


last_comp_run = 0.0   # kompresörün en son dönerken görüldüğü an (bayat bayrak kapısı için)
coil_hist = collections.deque()   # (zaman, dış eşanjör °C) — yalnız olay DIŞINDA kaydedilir
event_kind = None                 # aktif olayın kilitli türü: "defrost" / "oil"
event_reason = ""                 # ...ve neden (web açıklamasında gösterilir)


def reset_event_classifier():
    """Testler için: geçmişi ve kilitli olay türünü sıfırla."""
    global event_kind, event_reason
    coil_hist.clear()
    event_kind = None
    event_reason = ""


def _num(new_data, no):
    try:
        return float(new_data[no]["value"])
    except (KeyError, ValueError, TypeError):
        return None


def classify_event(now, tout, raw_oil_bit=False):
    """Olay BAŞLADIĞI anda bir kez çağrılır; ("defrost"|"oil", neden) döndürür."""
    if raw_oil_bit:
        return "oil", "dış ünite ayrı yağ dönüşü bitini (bit3) gönderdi"
    pts = [(t, h) for t, h in coil_hist if now - t <= FROST_LOOKBACK_S]
    if len(pts) >= 2 and pts[-1][0] - pts[0][0] >= 300:
        cold = 0.0
        for (t0, h0), (t1, _h1) in zip(pts, pts[1:]):
            if h0 <= FROST_COIL_C:
                cold += min(t1 - t0, 60.0)
        mn = min(h for _, h in pts)
        span = (pts[-1][0] - pts[0][0]) / 60
        if cold >= FROST_MIN_COLD_S:
            return "defrost", (f"olaydan önceki {span:.0f} dk'da dış eşanjör {cold / 60:.0f} dk ≤0 °C "
                               f"(en düşük {mn:+.1f} °C) → buzlanma mümkün → BUZ ÇÖZME")
        return "oil", (f"olaydan önceki {span:.0f} dk'da dış eşanjör en düşük {mn:+.1f} °C, "
                       f"≤0 °C süresi {cold / 60:.0f} dk → buz oluşamaz → YAĞ DÖNÜŞÜ")
    if tout is not None:
        if tout <= FALLBACK_DEFROST_OUTDOOR_C:
            return "defrost", f"eşanjör geçmişi yok; dış hava {tout:+.1f} °C ≤ {FALLBACK_DEFROST_OUTDOOR_C:.0f} → buz çözme varsayıldı"
        return "oil", f"eşanjör geçmişi yok; dış hava {tout:+.1f} °C → buz oluşamaz → yağ dönüşü"
    return "oil", "sıcaklık verisi yok; yağ dönüşü varsayıldı"


def apply_physical_gates(new_data, now=None):
    """DEFROST (15) ve YAĞ DÖNÜŞÜ (40) satırlarını BAĞIMSIZ ON/OFF olarak üretir.

    Geçmiş: 2026-09-15 "dış hava <= 15 C" kapısı gerçek olayları gizledi; 2026-09-22 panel
    fotoğrafı + olay kaydı: dış ünite iki işlemi AYNI bitle (0x10 off1 bit4) bildiriyor,
    bit3 hiç set edilmiyor. 2026-09-25: 15 ve 40 ayrı satırlar, tür dış havaya göre.
    2026-11-18: dış havaya göre ayrım YANLIŞTI (14 °C'de, eşanjör +8 °C iken olan yağ
    dönüşleri defrost görünüyordu) -> tür artık olay öncesi DIŞ EŞANJÖR geçmişinden
    belirleniyor (classify_event) ve olay boyunca kilitli kalıyor (olay sırasında
    eşanjör sıcak gazla ısındığı için anlık değer kullanılamaz).
    Zaman tabanlı bayatlık kapısı: kompresör EVENT_STALE_IDLE_S'den uzun süredir duruyorsa
    bayrak bayattır (gerçek olayda kompresör yalnız ~1 dk durur). İkisi ASLA aynı anda ON olmaz.
    """
    global last_comp_run, event_kind, event_reason
    now = time.time() if now is None else now
    comp = _num(new_data, "35")
    tout = _num(new_data, "01")
    coil = _num(new_data, "31")
    if comp is not None and comp > 0:
        last_comp_run = now
    idle = now - last_comp_run if last_comp_run else 1e9
    stale = idle > EVENT_STALE_IDLE_S

    raw_def = new_data.get("15", {}).get("value") == "ON"
    raw_oil = new_data.get("40", {}).get("value") == "ON"
    raw_event = raw_def or raw_oil

    d_sup = o_sup = 0
    if raw_event and stale:
        kind = event_kind or classify_event(now, tout, raw_oil and not raw_def)[0]
        if kind == "defrost":
            d_sup = 1
        else:
            o_sup = 1
        raw_event = False   # bayat - ikisi de OFF'a düşecek

    if raw_event:
        if event_kind is None:   # olayın ilk anı: türü bir kez belirle ve kilitle
            event_kind, event_reason = classify_event(now, tout, raw_oil and not raw_def)
    else:
        event_kind, event_reason = None, ""
        if coil is not None:
            coil_hist.append((now, coil))
            while coil_hist and now - coil_hist[0][0] > FROST_LOOKBACK_S + 120:
                coil_hist.popleft()

    is_defrost = raw_event and event_kind == "defrost"
    is_oil = raw_event and event_kind == "oil"
    new_data["15"] = {"value": "ON" if is_defrost else "OFF", "unit": ""}
    new_data["40"] = {"value": "ON" if is_oil else "OFF", "unit": ""}
    if raw_event:
        new_data["15" if is_defrost else "40"]["kind"] = event_reason
    return d_sup, o_sup


def compute_power(new_data):
    """Şebekeden çekilen güç (W) = N fazı voltajı × inverter primer akım."""
    try:
        v = float(new_data["29"]["value"])
        a = float(new_data["27"]["value"])
        new_data["PWR"] = {"value": str(int(round(v * a))), "unit": "W"}
    except (KeyError, ValueError, TypeError):
        pass


# ------------------------------------------------------------------ okuma
def read_loop():
    global last_error
    while not stop_event.is_set():
        try:
            read_once()
        except Exception as e:  # döngü hiçbir hatada ölmez
            last_error = f"okuma döngüsü: {e}"
            print(f"[okuma] {last_error}", flush=True)
            HB["read"] = time.time()
            stop_event.wait(READ_INTERVAL_SECONDS)


def read_once():
    global last_update, frames_ok, frames_fail, defrost_suppressed, oil_suppressed
    regs = sorted({s[S_REG] for s in SENSORS if s[S_REG] >= 0} | set(EXTRA_REGS))
    if True:
        frames = {}
        for reg in regs:
            f = query(reg)
            if f:
                frames[reg] = f
                raw_frames[reg] = f.hex(" ")
            time.sleep(0.03)

        new_data = {}
        ok_any = False
        for s in SENSORS:
            no = s[S_NO]
            frame = frames.get(s[S_REG])
            if not frame:
                continue
            raw = frame[s[S_OFF] + 3:s[S_OFF] + 3 + s[S_SIZE]]
            if len(raw) != s[S_SIZE]:
                continue
            val = convert(s[S_CONV], raw)
            val, ok = sane(no, val)
            if ok and val not in ("--", "-"):
                last_good[no] = val
            new_data[no] = {"value": val, "unit": s[S_UNIT]}
            ok_any = True

        d_sup, o_sup = apply_physical_gates(new_data)
        defrost_suppressed += d_sup
        oil_suppressed += o_sup
        track_events(new_data)
        compute_power(new_data)

        with lock:
            if new_data:
                data.clear()
                data.update(new_data)
            if ok_any:
                last_update = time.time()
                frames_ok += 1
            else:
                frames_fail += 1

        HB["read"] = time.time()
        write_json()
        stop_event.wait(READ_INTERVAL_SECONDS)


def full_scan():
    """Tüm 0x00-0xFF register'larını bir kez tarar; cevap verenleri kaydeder.
    Seri hattı ve Pi Zero'yu yormamak için en fazla 60 sn'de bir çalışır."""
    global last_scan_time
    with scan_lock:
        if time.time() - last_scan_time < 60 and scan_result:
            return scan_result
        # Geçerli register'lar bu bloklarda; tüm 0x00-0xFF Pi Zero'da çok yavaş.
        scan_regs = (list(range(0x00, 0x12)) + list(range(0x20, 0x31)) +
                     list(range(0x60, 0x67)))
        found = {}
        for reg in scan_regs:
            if stop_event.is_set():
                break
            f = query(reg, retries=1)
            if f:
                found[f"0x{reg:02X}"] = f.hex(" ")
            time.sleep(0.02)
        scan_result.clear()
        scan_result.update(found)
        last_scan_time = time.time()
        return scan_result


# ------------------------------------------------------------------ payload
def make_payload():
    with lock:
        items = []
        for s in SENSORS:
            no = s[S_NO]
            if no in HIDDEN_NOS:
                continue
            if no not in data:
                items.append({"no": no, "label": s[S_LABEL], "value": "--",
                              "unit": s[S_UNIT], "cat": s[S_CAT],
                              "desc": DESCRIPTIONS.get(no, "")})
                continue
            val = normalize(s[S_LABEL], data[no]["value"])
            item = {"no": no, "label": s[S_LABEL], "value": val,
                    "unit": s[S_UNIT], "cat": s[S_CAT],
                    "desc": DESCRIPTIONS.get(no, "")}
            if no in EVENT_NOS:
                ev = event_summary(no)
                item["last_on_text"] = ev["last_text"]
                item["count24"] = ev["count24"]
                item["desc"] = (item["desc"] + f" — Son ON: {ev['last_text']}; son 24 saatte {ev['count24']} kez.").strip(" —")
                if data[no].get("kind"):
                    item["reason"] = data[no]["kind"]
                    item["desc"] += f" — ŞU AN: {data[no]['kind']}."
            items.append(item)
        online = time.time() - last_update < STALE_SECONDS
        age = int(time.time() - last_update) if last_update else -1
        return {
            "online": online,
            "clock": time.strftime("%H:%M:%S"),
            "items": items,
            "important": IMPORTANT_NOS,
            "raw": build_raw_registers(),
            "health": {
                "age": age,
                "frames_ok": frames_ok,
                "frames_fail": frames_fail,
                "reconnects": serial_reconnects,
                "uptime": int(time.time() - started),
                "last_error": last_error,
                "sensor_count": len(SENSORS),
                "defrost_suppressed": defrost_suppressed,
                "oil_suppressed": oil_suppressed,
            },
        }


def write_json():
    payload = make_payload()
    tmp = JSON_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, JSON_FILE)
    except Exception as e:
        print(f"[json] yazma hatası: {e}", flush=True)


# ------------------------------------------------------------------ video
def start_ffmpeg():
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-y",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{WIDTH}x{HEIGHT}",
        "-r", str(FPS), "-i", "-",
        "-vf", "format=yuv420p",
        "-c:v", "libx264", "-profile:v", "baseline", "-level", "3.0",
        "-preset", "ultrafast", "-tune", "zerolatency", "-threads", "1",
        "-g", "10", "-keyint_min", "10", "-sc_threshold", "0", "-bf", "0",
        "-x264-params", "keyint=10:min-keyint=10:scenecut=0:repeat-headers=1:bframes=0",
        "-b:v", "1200k", "-maxrate", "1200k", "-bufsize", "2400k",
        "-an", "-f", "rtsp", "-rtsp_transport", "tcp", RTSP_URL,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def load_fonts():
    sizes = {"title": 21, "top": 14, "header": 15, "row": 15, "value": 17, "foot": 13}
    try:
        return {k: ImageFont.truetype(FONT_PATH, v) for k, v in sizes.items()}
    except Exception as e:  # font paketi yoksa servis çökmesin, varsayılan fontla devam
        print(f"[font] {FONT_PATH} yüklenemedi ({e}), varsayılan font", flush=True)
        try:
            return {k: ImageFont.load_default(size=v) for k, v in sizes.items()}
        except TypeError:
            f = ImageFont.load_default()
            return {k: f for k in sizes}


def value_color(label, value):
    v = str(value).upper().strip()
    if v in ("ON", "BOYLER", "ISITMA", "NORMAL", "A.ISITMA", "ISITMA+BOYLER",
             "SOĞUTMA", "SOĞUTMA+BOYLER"):
        return (0, 255, 80)
    if v in ("OFF", "KAPALI"):
        return (255, 45, 45)
    if "HATA" in label and v not in ("0", "0.0", "--", "NORMAL"):
        return (255, 45, 45)
    return (0, 230, 255)


# Son cizilen kare (PIL Image). /frame.jpg bunu JPEG olarak verir: HA 'generic' kamera icin ucuz
# still_image_url -> HA (Pi 3B) RTSP'yi PyAV ile cozmek zorunda kalmaz (2026-09-19: bu cozumleme
# Pi 3B'de bellek sicramasi + 500 yapiyordu).
LAST_IMG = None
LAST_IMG_LOCK = threading.Lock()


def render_frame(fonts):
    img = Image.new("RGB", (WIDTH, HEIGHT), (10, 10, 10))
    d = ImageDraw.Draw(img)

    with lock:
        snap = {s[S_NO]: data.get(s[S_NO], {"value": "--", "unit": s[S_UNIT]})
                for s in SENSORS}
        online = time.time() - last_update < STALE_SECONDS
        age = int(time.time() - last_update) if last_update else -1
        err = last_error

    # Kamera ekranı: SOL ve SAĞ sütun ev sahibi'nın belirlediği sırayla, sabit.
    left_items = [SENSOR_BY_NO[n] for n in LEFT_NOS if n in SENSOR_BY_NO]
    right_items = [SENSOR_BY_NO[n] for n in RIGHT_NOS if n in SENSOR_BY_NO]
    page_items = left_items + right_items

    # üst şerit
    d.rectangle((0, 0, WIDTH, 34), fill=(28, 28, 28))
    d.text((8, 8), "ONLINE" if online else "OFFLINE", font=fonts["top"],
           fill=(0, 255, 0) if online else (255, 0, 0))
    d.text((150, 4), "EVIM DAİKİN İZLEME", font=fonts["title"], fill=(255, 220, 0))
    d.text((520, 6), time.strftime("%H:%M:%S"), font=fonts["value"], fill=(255, 255, 255))

    col_w, value_x = 314, 222
    rows = max(len(left_items), len(right_items), 1)
    row_h = max(26, min(32, (HEIGHT - 18 - 36 - 24 - 4) // rows))   # 13 satırda 30 px
    gap = 4
    top = 36
    left_x = (WIDTH - ((col_w * COLS) + gap)) // 2
    right_x = left_x + col_w + gap

    # sütunlar sabit (sol / sağ)
    columns = [left_items, right_items]

    def draw_column(x, col_items):
        d.rectangle((x, top, x + col_w, top + 24), fill=(55, 55, 55), outline=(170, 170, 170))
        d.text((x + 6, top + 5), "PARAMETRE", font=fonts["header"], fill=(255, 220, 0))
        d.text((x + value_x, top + 5), "DEĞER", font=fonts["header"], fill=(0, 220, 255))
        y = top + 24
        # 2026-09-25: ev sahibi "parametreleri birbirinden ayır" dedi - ince 1px kenarlık
        # düşük bit hızında (RTSP, ultrafast/1200k) videoda kayboluyordu. Şimdi her
        # satırın altında GERÇEK bir boşluk (row_gap) bırakılıyor - satır kutusu
        # tam yer kaplamaz, aradaki koyu şerit sıkıştırmadan etkilenmeden hep görünür.
        row_gap = 3
        for i, s in enumerate(col_items):
            bg = (24, 24, 24) if i % 2 == 0 else (48, 48, 48)
            d.rectangle((x, y, x + col_w, y + row_h - row_gap), fill=bg, outline=(150, 150, 150))
            item = snap.get(s[S_NO], {"value": "--", "unit": s[S_UNIT]})
            value = normalize(s[S_LABEL], item.get("value", "--"))
            unit = item.get("unit", "")
            shown = f"{value} {unit}".strip() if unit and unit not in str(value) else value
            if s[S_NO] in EVENT_NOS and str(value).upper() == "OFF":
                ev = event_summary(s[S_NO])["short"]
                shown = "OFF" if ev == "yok" else f"OFF {ev}"   # hiç görülmediyse sade OFF
            color = value_color(s[S_LABEL], value)
            ty = y + (row_h - row_gap - 17) // 2
            d.text((x + 5, ty + 1), s[S_LABEL][:27], font=fonts["row"], fill=(240, 240, 240))
            if s[S_NO] in EVENT_NOS and len(shown) > 11:
                # "OFF 29.11 20:07": etiket kısa (DEFROST İŞLEMİ / YAĞ DÖNÜŞ İŞLEMİ), değeri sağa yaslı yaz
                vw = d.textlength(shown, font=fonts["value"])
                d.text((x + col_w - 5 - vw, ty), shown, font=fonts["value"], fill=color)
            else:
                d.text((x + value_x, ty), shown[:11], font=fonts["value"], fill=color)
            y += row_h

    draw_column(left_x, columns[0])
    draw_column(right_x, columns[1])

    # alt şerit: sayfa / sağlık
    d.rectangle((0, HEIGHT - 18, WIDTH, HEIGHT), fill=(20, 20, 20))
    foot = "ÖNEMLİ PARAMETRELER"
    if age >= 0:
        foot += f"  ·  güncel {age} sn önce"
    foot += "  ·  tüm veriler: web arayüzü"
    if err:
        foot += f"  ·  {err[:30]}"
    d.text((8, HEIGHT - 16), foot, font=fonts["foot"], fill=(150, 150, 150))

    # RGB -> BGR (cv2 yerine numpy)
    return np.array(img)[:, :, ::-1].copy()


# ------------------------------------------------------------------ web
HTML = '''<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>EVIM DAİKİN İZLEME</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#070a0f;--card:#0f1622;--card2:#131c29;--line:#20303f;--txt:#e8eef5;
 --mut:#8095a9;--accent:#22d3ee;--ok:#22c55e;--err:#ef4444;--gold:#ffd21a}
body{background:radial-gradient(1100px 560px at 12% -10%,#122234 0%,transparent 55%),var(--bg);
 color:var(--txt);font:400 15px/1.4 -apple-system,"Segoe UI",Roboto,system-ui,Arial,sans-serif;
 -webkit-font-smoothing:antialiased;padding-bottom:40px;min-height:100vh}
.wrap{max-width:1200px;margin:0 auto;padding:0 12px}
header{position:sticky;top:0;z-index:20;backdrop-filter:blur(14px);
 background:rgba(8,11,16,.85);border-bottom:1px solid var(--line)}
.hbar{display:flex;align-items:center;gap:12px;padding:12px 0}
.logo{width:38px;height:38px;border-radius:11px;flex:0 0 auto;display:grid;place-items:center;
 background:linear-gradient(145deg,#22d3ee,#0ea5e9);color:#04222b;font-size:20px;font-weight:800;
 box-shadow:0 0 20px rgba(34,211,238,.4)}
h1{font-size:18px;font-weight:800;letter-spacing:.5px}
h1 small{display:block;font-size:10px;font-weight:600;color:var(--mut);letter-spacing:1.3px;text-transform:uppercase}
.spacer{flex:1}
.pill{display:inline-flex;align-items:center;gap:7px;background:var(--card);border:1px solid var(--line);
 border-radius:999px;padding:6px 12px;font-size:13px;font-weight:700}
.dot{width:9px;height:9px;border-radius:50%;background:var(--mut)}
.dot.on{background:var(--ok);box-shadow:0 0 10px var(--ok);animation:pulse 2s infinite}
.dot.off{background:var(--err);box-shadow:0 0 10px var(--err)}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
.clock{font-variant-numeric:tabular-nums;font-weight:700;font-size:16px}
.health{display:flex;flex-wrap:wrap;gap:7px;margin:14px 0 4px}
.chip{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:5px 10px;font-size:12px;color:var(--mut)}
.chip b{color:var(--txt);font-weight:700}
.chip.err{border-color:#5a2b2b;color:#ffb4b4}
.sec{display:flex;align-items:center;gap:9px;margin:22px 2px 9px}
.sec .ico{font-size:18px}
.sec h2{font-size:13.5px;font-weight:800;letter-spacing:1px;text-transform:uppercase;color:var(--gold)}
.sec.imp h2{color:var(--accent)}
.sec .cn{margin-left:auto;font-size:12px;color:var(--mut);font-weight:700}
.sec .ln{flex:1;height:1px;background:linear-gradient(90deg,var(--line),transparent);margin-left:6px}
.tables{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(340px,1fr))}
.tables.one{grid-template-columns:1fr;max-width:720px;margin:0 auto}
.ttable{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.trow{display:grid;grid-template-columns:1fr auto;gap:10px;align-items:center;
 padding:9px 12px;border-bottom:1px solid rgba(255,255,255,.14)}
.trow:last-child{border-bottom:none}
.trow:nth-child(even){background:rgba(255,255,255,.045)}
.tp{min-width:0}
.tn{font-size:14px;font-weight:600;color:#dfe8f1}
.td{display:block;font-size:11px;line-height:1.45;color:var(--mut);margin-top:2px}
.tv{font-size:19px;font-weight:800;font-variant-numeric:tabular-nums;white-space:nowrap;text-align:right}
.tv .u{font-size:12px;color:var(--mut);font-weight:600;margin-left:2px}
.trow.stale .tv{color:var(--mut)!important;opacity:.5}
.imp .ttable{border-color:#274b57}
.foot{margin-top:26px;padding-top:14px;border-top:1px solid var(--line);color:var(--mut);font-size:12px;line-height:1.7}
.foot a{color:var(--accent);text-decoration:none}
.rbs{display:flex;flex-wrap:wrap;gap:3px;justify-content:flex-end;max-width:64%}
.rb{font:600 12px ui-monospace,Consolas,monospace;padding:2px 5px;border-radius:5px;background:rgba(255,255,255,.06);color:#8a97a8}
.rb.u{background:rgba(80,160,255,.18);color:var(--accent)}
@media(max-width:560px){.tables{grid-template-columns:1fr}.h1 small{display:none}}
</style></head><body>
<header><div class="wrap"><div class="hbar">
  <div class="logo">❄</div>
  <h1>EVIM DAİKİN<small>Isı Pompası İzleme</small></h1>
  <div class="spacer"></div>
  <span class="pill"><i class="dot" id="dot"></i><span id="st">BAĞLANIYOR</span></span>
  <span class="clock" id="cl">--:--:--</span>
</div></div></header>
<div class="wrap">
  <div class="health" id="health"></div>
  <div id="imp"></div>
  <div id="body"></div>
  <div id="raw"></div>
  <div class="foot">
    Ham register verisi: <a href="/raw.json">/raw.json</a> &middot;
    Register taraması: <a href="/scan.json">/scan.json</a> &middot;
    JSON API: <a href="/data.json">/data.json</a><br>
    Aynı veriler kamera kayıt cihazına (NVR) RTSP video kanalı olarak da işlenir
    (kamerada yalnız önemli parametreler, 2 sütun).
  </div>
</div>
<script>
const CATMETA={"SICAKLIK / ORTAM":"🌡️","SU DEVRESİ":"💧","KOMPRESÖR / SOĞUTUCU":"⚙️",
 "ELEKTRİK / FAN":"⚡","DURUM / KONTROL":"🎛️","KORUMA / KISITLAMA":"🚦","HATA / SAĞLIK":"🛡️","CİHAZ BİLGİSİ":"🏷️"};
const CATORDER=["SICAKLIK / ORTAM","SU DEVRESİ","KOMPRESÖR / SOĞUTUCU","ELEKTRİK / FAN","DURUM / KONTROL","KORUMA / KISITLAMA","HATA / SAĞLIK","CİHAZ BİLGİSİ"];
function esc(s){return String(s??"").replace(/[&<>"']/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#039;"}[m]))}
function col(v,l){v=String(v).toUpperCase().trim();
 if(["ON","NORMAL","ISITMA","A.ISITMA","BOYLER","SOĞUTMA","ISITMA+BOYLER","SOĞUTMA+BOYLER","ÇALIŞIYOR"].includes(v))return"var(--ok)";
 if(["OFF","KAPALI"].includes(v))return"var(--err)";
 if(String(l).toUpperCase().includes("HATA")&&!["0","0.0","--","NORMAL"].includes(v))return"var(--err)";
 if(String(l).toUpperCase().includes("ACİL")&&v==="ON")return"var(--err)";
 return"var(--accent)"}
function hms(x){x=+x||0;let h=(x/3600)|0,m=((x%3600)/60)|0;return (h?h+"s ":"")+m+"d"}
function chip(l,v){return `<span class="chip">${l}: <b>${esc(v)}</b></span>`}
function rowHtml(i){let x=String(i.value).split(" ")[0];let stale=(i.value==="--")?" stale":"";
 return `<div class="trow${stale}"><div class="tp"><span class="tn">${esc(i.label)}</span>`+
  (i.desc?`<span class="td">${esc(i.desc)}</span>`:'')+`</div>`+
  `<div class="tv" style="color:${col(x,i.label)}">${esc(String(i.value))}<span class="u">${esc(i.unit||'')}</span></div></div>`}
function singleTable(items){ // TEK sütun - kamera ekranındaki sırayla
 return `<div class="tables one"><div class="ttable">${items.map(rowHtml).join('')}</div></div>`}
function tablesFromItems(items){ // iki tabloya böl (satır/sütun düzeni)
 let half=Math.ceil(items.length/2);
 return `<div class="tables"><div class="ttable">${items.slice(0,half).map(rowHtml).join('')}</div>`+
  `<div class="ttable">${items.slice(half).map(rowHtml).join('')}</div></div>`}
async function load(){try{
 let j=await fetch('/data.json?t='+Date.now(),{cache:'no-store'}).then(x=>x.json());
 document.getElementById('st').textContent=j.online?'ONLINE':'ÇEVRİMDIŞI';
 document.getElementById('dot').className='dot '+(j.online?'on':'off');
 document.getElementById('cl').textContent=j.clock||'--:--:--';
 let m={};for(const i of j.items)m[i.no]=i;
 let h=j.health||{};
 document.getElementById('health').innerHTML=
  chip('Sensör',h.sensor_count)+chip('Güncel',(h.age>=0?h.age+' sn önce':'—'))+
  chip('Başarılı okuma',h.frames_ok)+chip('Hatalı',h.frames_fail)+
  chip('Yeniden bağlanma',h.reconnects)+chip('Çalışma süresi',hms(h.uptime))+
  (h.defrost_suppressed?chip('Bayat defrost biti',h.defrost_suppressed):'')+
  (h.oil_suppressed?chip('Bayat yağ dönüşü biti',h.oil_suppressed):'')+
  (h.last_error?`<span class="chip err">⚠ ${esc(h.last_error)}</span>`:'');
 // ÖNEMLİ (üstte)
 let imp=(j.important||[]).map(n=>m[n]).filter(Boolean);
 let ih=`<div class="sec imp"><span class="ico">⭐</span><h2>ÖNEMLİ PARAMETRELER (KAMERA SIRASI)</h2>`+
  `<span class="cn">${imp.length}</span><span class="ln"></span></div>`+singleTable(imp);
 document.getElementById('imp').innerHTML=ih;
 // TÜM parametreler (kategorilere göre)
 let impSet=new Set(j.important||[]);let byCat={};for(const it of j.items){if(impSet.has(it.no))continue;(byCat[it.cat]=byCat[it.cat]||[]).push(it);}
 let html="";
 for(const c of CATORDER){let items=byCat[c];if(!items)continue;
  html+=`<div class="sec"><span class="ico">${CATMETA[c]||'•'}</span><h2>${esc(c)}</h2>`+
   `<span class="cn">${items.length}</span><span class="ln"></span></div>`+tablesFromItems(items);}
 document.getElementById('body').innerHTML=html;
 // TÜM HAM VERİ: her register'ın bütün baytları (mavi = henüz hiçbir parametreye bağlı olmayan bayt)
 let rw=j.raw||[];let nb=0,nu=0;
 let rh=rw.map(r=>{nb+=r.bytes.length;
  let cells=r.bytes.map((b,i)=>{let mp=r.mapped[i];if(!mp)nu++;let hx=b.toString(16).padStart(2,'0').toUpperCase();
   return `<span class="rb${mp?'':' u'}" title="bayt ${i} = ${b}${mp?' (bir parametreye bağlı)':' (haritalanmamış)'}">${hx}</span>`}).join('');
  let u16=[];for(let i=0;i+1<r.bytes.length;i+=2){if(!r.mapped[i]&&!r.mapped[i+1])u16.push(i+':'+(r.bytes[i]+(r.bytes[i+1]<<8)))}
  return `<div class="trow"><div class="tp"><span class="tn">Kayıt ${esc(r.reg)}</span><span class="td">${r.bytes.length} bayt`+
   (u16.length?` · haritalanmamış 16-bit çiftler (bayt:değer): ${esc(u16.join(', '))}`:'')+`</span></div><div class="rbs">${cells}</div></div>`}).join('');
 document.getElementById('raw').innerHTML=rw.length?`<div class="sec"><span class="ico">🔬</span><h2>TÜM HAM VERİ</h2>`+
  `<span class="cn">${rw.length} kayıt · ${nb} bayt · ${nu} yeni</span><span class="ln"></span></div>`+
  `<div class="tables one"><div class="ttable">${rh}</div></div>`:'';
}catch(e){}}
setInterval(load,2000);load();
</script></body></html>'''


class Handler(BaseHTTPRequestHandler):
    # Takili kalan bir istemci (yarim istek, kopan WiFi) is parcacigini sonsuza kadar
    # tutmasin: 15 sn okuma/yazma zaman asimi. (2026-09-18 web-eriselemiyor sikayeti)
    timeout = 15
    protocol_version = "HTTP/1.0"
    _last_log = {}

    def log_message(self, fmt, *a):
        # Erisim gunlugu: istemci basina 60 sn'de en fazla 1 satir (journal sismesin).
        ip = self.client_address[0]
        now = time.time()
        if now - self._last_log.get(ip, 0) >= 60:
            self._last_log[ip] = now
            print(f"[web] {ip} {self.command} {self.path.split('?')[0]}", flush=True)

    def log_error(self, *a):
        return

    def _send(self, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")  # HA tablet karti /data.json cekiyor
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/data.json":
            self._send(json.dumps(make_payload(), ensure_ascii=False))
        elif p == "/frame.jpg":
            with LAST_IMG_LOCK:
                img = LAST_IMG
            if img is None:
                self.send_response(503); self.end_headers(); return
            # render_frame BGR numpy dondurur (ffmpeg icin); JPEG icin RGB'ye cevir
            buf = io.BytesIO(); Image.fromarray(img[:, :, ::-1]).save(buf, "JPEG", quality=80)
            self._send(buf.getvalue(), "image/jpeg")
        elif p == "/raw.json":
            self._send(json.dumps({"frames": raw_frames,
                                   "clock": time.strftime("%H:%M:%S")},
                                  ensure_ascii=False, indent=1))
        elif p == "/scan.json":
            res = full_scan()
            self._send(json.dumps({"responded": res, "count": len(res),
                                   "note": "0x00-0xFF taramasi; cevap veren tum registerlar"},
                                  ensure_ascii=False, indent=1))
        else:
            self._send(HTML, "text/html; charset=utf-8")


def http_loop():
    # Sunucu herhangi bir nedenle duserse (soket hatasi vb.) 5 sn sonra yeniden kurulur;
    # daemon is parcaciklari: kapanista asili istemciler sureci tutmaz.
    while not stop_event.is_set():
        try:
            srv = ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), Handler)
            # Kopan istemci (ConnectionReset/BrokenPipe/timeout) journal'a 10 satir traceback
            # basmasin (2026-09-19: journal'da gereksiz gurultu); diger hatalar yine yazilir.
            def _quiet_error(request, addr, _srv=srv):
                import sys as _s
                et = _s.exc_info()[0]
                if et and issubclass(et, (ConnectionError, TimeoutError, OSError)):
                    return
                ThreadingHTTPServer.handle_error(_srv, request, addr)
            srv.handle_error = _quiet_error
            srv.daemon_threads = True
            srv.request_queue_size = 32
            srv.serve_forever(poll_interval=1)
        except Exception as e:
            print(f"[web] sunucu hatasi: {e} - 5 sn sonra yeniden", flush=True)
            time.sleep(5)


# ------------------------------------------------------------------ main
def shutdown(signum, frame):
    stop_event.set()


signal.signal(signal.SIGTERM, shutdown)
signal.signal(signal.SIGINT, shutdown)

if __name__ == "__main__":
    threading.Thread(target=read_loop, daemon=True).start()
    threading.Thread(target=http_loop, daemon=True).start()
    threading.Thread(target=watchdog_loop, daemon=True).start()

    _events_load()
    fonts = load_fonts()
    ffmpeg = start_ffmpeg()
    HB["main"] = time.time()
    sd_notify("READY=1")

    last_sec, frame_bytes = None, None
    while not stop_event.is_set():
        HB["main"] = time.time()
        # Kare icerigi saniyede bir degisir (saat + veri). Ayni saniyede tekrar cizmek
        # Pi Zero 2 W'de bosa CPU/isi: onbellekten ayni baytlar gonderilir.
        sec = int(time.time())
        if frame_bytes is None or sec != last_sec:
            img = render_frame(fonts)
            frame_bytes = img.tobytes()
            with LAST_IMG_LOCK:
                LAST_IMG = img
            last_sec = sec
        try:
            ffmpeg.stdin.write(frame_bytes)
            ffmpeg.stdin.flush()
        except Exception as e:
            print(f"[ffmpeg] yenileniyor: {e}", flush=True)
            try:
                ffmpeg.kill()
                ffmpeg.wait(timeout=5)   # zombi süreç bırakma
            except Exception:
                pass
            time.sleep(2)
            ffmpeg = start_ffmpeg()
        stop_event.wait(1 / FPS)

    try:
        ffmpeg.kill()
    except Exception:
        pass
    try:
        if ser:
            ser.close()
    except Exception:
        pass

// ÜRETİLDİ: Pi tablosundan. [no, etiket, birim, kategori, açıklama, önemli_mi] (gizli 4 değer hariç).
// İlk 26 satır = kameradaki ÖNEMLİ PARAMETRELER.
const HP_ONEMLI_SAYI = 26;
const HP_KAT = ["SICAKLIK / ORTAM", "SU DEVRESİ", "KOMPRESÖR / SOĞUTUCU", "ELEKTRİK / FAN", "DURUM / KONTROL", "KORUMA / KISITLAMA", "HATA / SAĞLIK", "CİHAZ BİLGİSİ"];
const HP_VERI = [["01","DIŞ HAVA SICAKLIĞI","°C","SICAKLIK / ORTAM","Dış ünitenin ölçtüğü ortam hava sıcaklığı. Isı pompasının verimini (COP) doğrudan etkiler; düştükçe ısıtma verimi azalır.",true],["02","BOYLER TANK SICAKLIĞI","°C","SU DEVRESİ","Sıcak kullanım suyu (boyler/DHW) deposunun anlık sıcaklığı.",true],["03","ÇIKIŞ SUYU SICAKLIĞI - YIS","°C","SU DEVRESİ","Yedek ısıtıcı SONRASI tesisata giden su sıcaklığı (R2T). Radyatör/yerden ısıtmaya giden gerçek sıcaklık.",true],["04","ÇIKIŞ SUYU SICAKLIĞI - YIÖ","°C","SU DEVRESİ","Isı pompasının ürettiği, yedek ısıtıcı ÖNCESİ çıkış suyu sıcaklığı (R1T).",true],["05","LİKİT HATTI SICAKLIĞI","°C","KOMPRESÖR / SOĞUTUCU","Soğutucu akışkanın sıvı hattı sıcaklığı (R3T). Şarj miktarı ve genleşme durumunu yansıtır.",true],["06","GİRİŞ SUYU SICAKLIĞI","°C","SU DEVRESİ","Tesisattan dönen (ısı pompasına giren) su sıcaklığı (R4T). Çıkış-giriş farkı üretilen ısıyı verir.",true],["07","SU AKIŞ HIZI DEBİ","l/min","SU DEVRESİ","Su devresindeki debi (l/dk). Düşük debi hava/kirlilik/pompa sorununun işaretidir.",true],["08","SU BASINCI BAR","bar","SU DEVRESİ","Kapalı su devresinin basıncı. Normal aralık ~1.5-2.5 bar; düşükse su takviyesi gerekir.",true],["09","BOYLER HEDEF SICAKLIĞI","°C","SU DEVRESİ","Boyler (sıcak kullanım suyu) için ayarlanan hedef sıcaklık.",true],["10","SU ÇIKIŞ HEDEF SICAKLIĞI","°C","SU DEVRESİ","Tesisat çıkış suyu için hedeflenen sıcaklık. Hava koşuluna göre otomatik değişebilir (hava kompanzasyonu).",true],["11","YEDEK ISITICI KADEMESİ 1","","DURUM / KONTROL","Elektrikli yedek ısıtıcının 1. kademesi. Isı pompası tek başına yetmezse devreye girer (fatura artırır).",true],["12","YEDEK ISITICI KADEMESİ 2","","DURUM / KONTROL","Elektrikli yedek ısıtıcının 2. kademesi.",true],["20","HIZLI BOYLER ISITMA","","DURUM / KONTROL","Boyleri hızlı ısıtma (powerful) modu aktif mi.",true],["35","KOMPRESÖR FREKANSI","rps","KOMPRESÖR / SOĞUTUCU","Kompresörün anlık dönüş frekansı (rps). İnverter kompresörün ne kadar yüklendiğini gösterir; ısı talebiyle artar.",true],["PWR","ŞEBEKEDEN ÇEKİLEN GÜÇ","W","ELEKTRİK / FAN","Isı pompasının şebekeden çektiği anlık güç (W) — voltaj × inverter primer akım ile hesaplanır.",true],["27","İNVERTER PRİMER AKIM","A","ELEKTRİK / FAN","İnverterin şebekeden çektiği birincil (primer) akım. Güç tüketimini yansıtır.",true],["17","SU POMPASI SİNYALİ","","ELEKTRİK / FAN","Sirkülasyon pompası PWM sinyali (ölçek: 0=tam güç ... 100=durma).",true],["16","FAN 1 HIZI","","ELEKTRİK / FAN","Dış ünite 1. fan devri. Eşanjör hava akışını sağlar.",true],["36","GENLEŞME VALFİ (EEV)","pls","KOMPRESÖR / SOĞUTUCU","Elektronik genleşme valfinin (EEV) açıklık adımı. Soğutucu akışını ve aşırı kızdırmayı ayarlar.",true],["21","ÇALIŞMA MODU","","DURUM / KONTROL","Sistemin ana çalışma modu: Isıtma / Soğutma / Boyler / Kapalı.",true],["62","MEKAN ISITMA ÇALIŞIYOR","","DURUM / KONTROL","Mahal (mekan) ısıtma şu an aktif mi.",true],["15","DEFROST İŞLEMİ","","DURUM / KONTROL","Dış eşanjörde biriken BUZUN eritilmesi (defrost). Dış ünite bunu ve yağ dönüşünü AYNI bitle bildirir; ayrımı fizik yapar: olaydan önceki 30 dakikada dış eşanjör en az 10 dakika 0 °C'nin altında kaldıysa buz oluşabilir → BUZ ÇÖZME. Kışın normaldir; saatte birden sık olması eşanjör/fan sorununa işaret eder. YAĞ DÖNÜŞÜ ile asla aynı anda ON olmaz.",true],["40","YAĞ DÖNÜŞ İŞLEMİ","","KOMPRESÖR / SOĞUTUCU","Kompresör yağının devreden geri toplanması (yağ dönüşü). Uzun düşük devirli çalışmada boruda kalan yağı kompresöre geri getirir; vana ters döner, kompresör ~1 dk durur, sonra yüksek devirde (~55 rps) birkaç dakika çalışır. Olaydan önce dış eşanjör 0 °C'nin üstündeyse buz oluşamaz → olay YAĞ DÖNÜŞÜ sayılır (2026-11-18: 11:45 ve 17:47'deki olaylar böyle; eşanjör +8 °C). Bu cihazda yaklaşık 6 saatte bir görülüyor. DEFROST ile asla aynı anda ON olmaz.",true],["55","SU POMPASI ÇALIŞMA","","ELEKTRİK / FAN","Ana sirkülasyon pompası çalışıyor mu.",true],["14","ÇEVİRİCİ VANA","","DURUM / KONTROL","3-yollu çevirici vana. Üretilen ısıyı mahal ısıtma ile boyler arasında yönlendirir.",true],["23","HATA TİPİ","","HATA / SAĞLIK","Genel durum özeti: NORMAL / UYARI / HATA / DİKKAT.",true],["00","DIŞ ÜNİTE KAPASİTESİ","kW","CİHAZ BİLGİSİ","Dış ünitenin bildirdiği kapasite değeri (ESPAltherma 'O/U capacity', 1 bayt × 0,1). Bu 8 kW sınıfı ünitede 16,0 okunuyor — ölçek modele göre farklı olabilir, gerçek kW yerine sınıf kodu gibi düşünün.",false],["42","DEMAND SİNYALİ","","DURUM / KONTROL","Dış üniteye gelen kapasite kısıtlama (demand) sinyali aktif mi.",false],["43","DÜŞÜK GÜRÜLTÜ MODU","","DURUM / KONTROL","Sessiz/gece (düşük gürültü) çalışma modu aktif mi.",false],["44","DIŞ ÜNİTE HATA TİPİ","","HATA / SAĞLIK","Dış ünitenin genel arıza durumu.",false],["31","O/Ü EŞANJÖR SICAKLIĞI","°C","KOMPRESÖR / SOĞUTUCU","Dış ünite ısı eşanjörü (buharlaştırıcı/yoğuşturucu) sıcaklığı.",false],["24","KOMP. BASMA BORU SICAK","°C","KOMPRESÖR / SOĞUTUCU","Kompresör çıkışı (deşarj) boru sıcaklığı. Aşırı yükseklik kompresörün zorlandığını gösterir.",false],["32","EMME BORU SICAKLIĞI","°C","KOMPRESÖR / SOĞUTUCU","Kompresör girişi (emme/suction) soğutucu sıcaklığı. Aşırı kızdırma hesabında kullanılır.",false],["25","EŞANJÖR ORTA SICAKLIĞI","°C","KOMPRESÖR / SOĞUTUCU","Dış ünite ısı eşanjörünün orta nokta sıcaklığı.",false],["33","LİKİT BORU SICAKLIĞI","°C","KOMPRESÖR / SOĞUTUCU","Dış ünite sıvı hattı soğutucu sıcaklığı (R6T).",false],["26","SOĞUTUCU BLOK SICAKLIĞI","°C","KOMPRESÖR / SOĞUTUCU","İnverter/güç kartı soğutucu bloğu (heat sink) sıcaklığı. Yükseklik elektronik zorlanmasıdır.",false],["34","SOĞUTUCU BASINCI","bar","KOMPRESÖR / SOĞUTUCU","Soğutucu akışkan devresinin yüksek basıncı. Çevrimin sağlığını ve dolgu durumunu gösterir.",false],["28","İNVERTER SEKONDER AKIM","A","ELEKTRİK / FAN","İnverterin kompresöre verdiği ikincil (sekonder) akım.",false],["29","N FAZI VOLTAJI","V","ELEKTRİK / FAN","Şebeke besleme voltajı (nötr faz). Aşırı düşük/yüksek voltaj arıza yapabilir.",false],["37","GENLEŞME VALFİ 2 (EEV)","pls","KOMPRESÖR / SOĞUTUCU","İkinci elektronik genleşme valfi adımı (varsa).",false],["18","TERMOSTAT DURUMU","","DURUM / KONTROL","Oda/su termostatı ısı çağırıyor mu (ON=talep var).",false],["19","DONMA KORUMASI","","DURUM / KONTROL","Düşük sıcaklıkta suyun donmasını önleyen koruma aktif mi.",false],["45","SESSİZ MOD","","DURUM / KONTROL","İç ünite sessiz mod isteği.",false],["46","SU BORUSU DONMA KOR.","","DURUM / KONTROL","Su borularının donmaya karşı korunması aktif mi.",false],["22","DETAYLI HATA KODU","","HATA / SAĞLIK","Arıza durumunda cihazın verdiği detay hata kodu (0 = sorun yok).",false],["47","SU AKIŞ SWİTCH","","SU DEVRESİ","Akış anahtarı; suyun gerçekten aktığını doğrular. Kapalıysa pompa/debi sorunu vardır.",false],["48","TERMİK KORUYUCU Q1L","","HATA / SAĞLIK","Yedek ısıtıcı termik koruması (Q1L). Aşırı ısınmada ısıtıcıyı keser.",false],["49","TERMİK KORUYUCU BSH","","HATA / SAĞLIK","Boyler ısıtıcısı termik koruması (BSH).",false],["50","KWh TARİFE BESLEMESİ","","DURUM / KONTROL","Ucuz elektrik tarifesi (benefit kWh) sinyali aktif mi.",false],["51","SOLAR GİRİŞ","","DURUM / KONTROL","Güneş enerjisi girişi bağlı/aktif mi.",false],["52","BİVALENT ÇALIŞMA","","DURUM / KONTROL","İkincil ısı kaynağıyla (kazan vb.) ortak (bivalent) çalışma.",false],["53","2-YOLLU VANA","","DURUM / KONTROL","Isıtma/soğutma yönlendiren 2-yollu vana durumu.",false],["54","PAN ISITICI (BPH)","","DURUM / KONTROL","Dış ünite tavası yoğuşma suyu donma önleyici ısıtıcı (BPH).",false],["56","SOLAR POMPA ÇALIŞMA","","ELEKTRİK / FAN","Güneş enerjisi devresi pompası çalışıyor mu.",false],["57","İÇ ORTAM SICAKLIĞI","°C","SICAKLIK / ORTAM","Oda termostatının ölçtüğü iç ortam sıcaklığı.",false],["58","HARİCİ ORTAM SENSÖRÜ","°C","SICAKLIK / ORTAM","Harici oda sıcaklık sensörü değeri (varsa).",false],["59","REHEAT (YENİDEN ISITMA)","","DURUM / KONTROL","Boyler yeniden ısıtma (reheat) fonksiyonu.",false],["60","DEPOLAMA EKO","","DURUM / KONTROL","Boyler ekonomik depolama modu.",false],["61","DEPOLAMA KONFOR","","DURUM / KONTROL","Boyler konfor depolama modu.",false],["63","SİSTEM KAPALI","","DURUM / KONTROL","Sistem komple kapalı durumda mı.",false],["64","ACİL DURUM","","HATA / SAĞLIK","Acil durum modu — ısı pompası devre dışı, yalnız yedek ısıtıcı çalışır.",false],["65","EK BÖLGE SU HEDEF","°C","SU DEVRESİ","İkinci ısıtma bölgesi için su hedef sıcaklığı.",false],["66","ODA HEDEF SICAKLIĞI","°C","SU DEVRESİ","Oda için ayarlanan hedef sıcaklık.",false],["68","SİRKÜLASYON POMPASI","","ELEKTRİK / FAN","Sıcak su resirkülasyon (sirkülasyon) pompası durumu.",false],["69","ALARM ÇIKIŞI","","HATA / SAĞLIK","Harici alarm çıkış rölesi aktif mi.",false],["70","MEKAN ISITMA ÇIKIŞI","","DURUM / KONTROL","Mahal ısıtma talep çıkışı aktif mi.",false],["71","SENSÖR VERİ ADEDİ","","CİHAZ BİLGİSİ","Dış ünitenin bildirdiği sensör veri adedi (yapılandırma sabiti, değişmez).",false],["72","İNVERTER KOMPRESÖR ADEDİ","","CİHAZ BİLGİSİ","Dış ünitedeki inverter (değişken devirli) kompresör sayısı. Bu cihazda 1.",false],["73","SABİT HIZLI KOMP. ADEDİ","","CİHAZ BİLGİSİ","Sabit devirli kompresör sayısı. Bu cihazda 0.",false],["74","DIŞ FAN ADEDİ","","CİHAZ BİLGİSİ","Dış ünite fan sayısı. Kompresör/fan baytlarının yerini belirler.",false],["75","GENLEŞME VALFİ ADEDİ","","CİHAZ BİLGİSİ","Elektronik genleşme valfi (EEV) sayısı.",false],["76","4-YOLLU VANA ADEDİ","","CİHAZ BİLGİSİ","4-yollu (ısıtma/soğutma/defrost yön değiştirme) vana sayısı.",false],["77","KARTER ISITICI ADEDİ","","CİHAZ BİLGİSİ","Kompresör karter ısıtıcısı sayısı (soğukta yağın soğutucuyla karışmasını önler).",false],["78","SOLENOİD VALF ADEDİ","","CİHAZ BİLGİSİ","Solenoid valf sayısı.",false],["79","MAKS. BAĞLANABİLİR İÇ ÜNİTE","","CİHAZ BİLGİSİ","Dış üniteye bağlanabilecek en fazla iç ünite sayısı.",false],["80","BAĞLI İÇ ÜNİTE ADEDİ","","CİHAZ BİLGİSİ","Şu an bağlı iç ünite sayısı. 1 dışı bir değer iletişim sorununa işaret eder.",false],["81","DIŞ ÜNİTE İŞLEMCİ (MPU) KİMLİĞİ","","CİHAZ BİLGİSİ","Dış ünite ana işlemci (MPU) kimliği (onaltılık). Servis/yazılım sürümünü tanımlar.",false],["82","DIŞ ÜNİTE ÇALIŞMA MODU","","DURUM / KONTROL","Dış ünitenin kendi çalışma modu (ısıtma / soğutma / fan vb.). İç ünite modundan bağımsız, dış ünitenin o an yaptığını gösterir.",false],["83","DIŞ ÜNİTE TERMOSTATI","","DURUM / KONTROL","Dış ünite termostatı: ON = dış ünite kompresörü çalıştırma izni/talebi alıyor.",false],["84","YENİDEN KALKIŞ BEKLEMESİ","","KOMPRESÖR / SOĞUTUCU","Kompresör durduktan sonra tekrar kalkmadan önceki zorunlu bekleme (kompresörü korur, birkaç dakika sürer).",false],["85","KALKIŞ KONTROLÜ","","KOMPRESÖR / SOĞUTUCU","Kompresörün kalkış (start-up) kontrol aşaması — yağ ve basınç dengelenene kadar devir sınırlı tutulur.",false],["86","DIŞ ÜNİTE HATA KODU","","HATA / SAĞLIK","Dış ünitenin kendi hata kodu (Daikin kod biçimi, ör. E7, U4). 0 = hata yok.",false],["87","HEDEF BUHARLAŞMA SICAKLIĞI","°C","KOMPRESÖR / SOĞUTUCU","Kontrol kartının hedeflediği buharlaşma sıcaklığı (soğutmada geçerli). Isıtmada 'YOK' görünmesi normaldir.",false],["88","HEDEF YOĞUŞMA SICAKLIĞI","°C","KOMPRESÖR / SOĞUTUCU","Kontrol kartının hedeflediği yoğuşma sıcaklığı (ısıtmada geçerli). Su çıkış hedefinin birkaç derece üstünde olmalıdır; kompresör devri buna göre ayarlanır.",false],["89","BASMA SICAKLIĞI DÜŞÜRME","","KORUMA / KISITLAMA","Kompresör basma sıcaklığı çok yükseldiği için devir düşürülüyor mu (koruma). ON ise kompresör kendini kısıyor.",false],["90","BASMA KORUMA TEKRAR SAYISI","","KORUMA / KISITLAMA","Basma sıcaklığı korumasının son dönemde kaç kez yeniden denendiği (0-7).",false],["91","İNVERTER AKIM DÜŞÜRME","","KORUMA / KISITLAMA","İnverter akımı sınırı aşıldığı için kompresör devri düşürülüyor mu (koruma).",false],["92","AKIM KORUMA TEKRAR SAYISI","","KORUMA / KISITLAMA","Akım korumasının tekrar sayısı (0-7).",false],["93","YÜKSEK BASINÇ DÜŞÜRME","","KORUMA / KISITLAMA","Yüksek basınç (HP) sınırına yaklaşıldığı için devir düşürülüyor mu. Düşük su debisi/kirli filtrede görülebilir.",false],["94","YÜKSEK BASINÇ TEKRAR SAYISI","","KORUMA / KISITLAMA","Yüksek basınç korumasının tekrar sayısı (0-7).",false],["95","ALÇAK BASINÇ DÜŞÜRME","","KORUMA / KISITLAMA","Alçak basınç (LP) sınırı nedeniyle devir düşürülüyor mu. Gaz eksikliği veya dış eşanjör buzlanmasında görülebilir.",false],["96","ALÇAK BASINÇ TEKRAR SAYISI","","KORUMA / KISITLAMA","Alçak basınç korumasının tekrar sayısı (0-7).",false],["97","SOĞUTUCU BLOK (FİN) DÜŞÜRME","","KORUMA / KISITLAMA","İnverter soğutucu bloğu (fin/heat sink) aşırı ısındığı için devir düşürülüyor mu.",false],["98","FİN KORUMA TEKRAR SAYISI","","KORUMA / KISITLAMA","Fin sıcaklığı korumasının tekrar sayısı (0-7).",false],["99","DİĞER DÜŞÜRME KONTROLÜ","","KORUMA / KISITLAMA","Yukarıdakiler dışındaki bir nedenle (ör. akım/voltaj dengesizliği) kompresör kısıtlaması aktif mi. Kompresör neden düşük devirde kalıyor sorusunun cevabı koruma bayraklarındadır — hepsi OFF ise kısıtlama koruma kaynaklı DEĞİLDİR.",false],["100","DIŞ ÜNİTE EEPROM KODU","","CİHAZ BİLGİSİ","Dış ünite EEPROM (yazılım/parça) kodu. Servis kaydı ve yazılım güncellemesi kontrolü için.",false],["101","BASINCA KARŞILIK DOYMA SIC.","°C","KOMPRESÖR / SOĞUTUCU","Soğutucu basıncının (34) R410A doyma sıcaklığına çevrilmiş hali (ESPAltherma conv 405). Isıtmada bu, dış eşanjördeki buharlaşma sıcaklığıdır; dış eşanjör sıcaklığına (31) yakın çıkmalıdır.",false],["102","BUHARLAŞTIRICI GİRİŞ SOĞUTUCU","°C","KOMPRESÖR / SOĞUTUCU","Buharlaştırıcıya giren soğutucu sıcaklığı (ESPAltherma 'Refrig. temp. evap. In'). Bu cihazda dış eşanjör sıcaklığına (31) çok yakın okunuyor.",false],["103","BUHARLAŞTIRICI ÇIKIŞ SOĞUTUCU","°C","KOMPRESÖR / SOĞUTUCU","Buharlaştırıcıdan çıkan soğutucu sıcaklığı ('evap. Out'). Bu cihazda emme borusu sıcaklığına (32) çok yakın okunuyor. Çıkış-giriş farkı ≈ aşırı kızdırma.",false],["104","0x21 EK SICAKLIK A (BRINE GİRİŞ)","°C","KOMPRESÖR / SOĞUTUCU","ESPAltherma bu baytı 'Brine inlet' (toprak kaynaklı modellerde tuzlu su girişi) diye tanımlar. Bu cihaz hava kaynaklıdır, brine devresi yoktur; okunan değer eşanjör orta sıcaklığına (25) çok yakın — muhtemelen onun kopyası.",false],["105","0x21 EK SICAKLIK B (BRINE ÇIKIŞ)","°C","KOMPRESÖR / SOĞUTUCU","ESPAltherma 'Brine outlet'. Hava kaynaklı cihazda brine yok; değer likit boru sıcaklığına (33) çok yakın — muhtemelen onun kopyası.",false],["106","4-YOLLU VANA","","KOMPRESÖR / SOĞUTUCU","4-yollu vana bayrağı (defrost ve yağ dönüşünde soğutucu yönü ters çevrilir). DİKKAT: 18.11.2026'daki 1088 örnekte, iki olay sırasında bile hep OFF kaldı — bu ünite bu baytı doldurmuyor olabilir; yön değişimi eşanjör sıcaklığının aniden yükselmesinden anlaşılıyor.",false],["107","KARTER ISITICI","","KOMPRESÖR / SOĞUTUCU","Kompresör karter ısıtıcısı (soğuk havada beklerken yağı ısıtır). Bu cihazda şimdiye kadar hep OFF.",false],["108","SOLENOİD VALF 1","","KOMPRESÖR / SOĞUTUCU","Dış ünite solenoid valfi 1. Bu cihazda şimdiye kadar hep OFF.",false],["109","SOLENOİD VALF 2","","KOMPRESÖR / SOĞUTUCU","Dış ünite solenoid valfi 2. Bu cihazda şimdiye kadar hep OFF.",false],["110","İÇ ÜNİTE HATA KODU","","HATA / SAĞLIK","İç ünitenin hata kodu (Daikin kod biçimi, ör. 7H = düşük debi, AA = ısıtıcı termik). 0 = hata yok.",false],["111","İÇ ÜNİTE KAPASİTE KODU","","CİHAZ BİLGİSİ","İç ünite kapasite sınıfı kodu (ESPAltherma tablosu). '---' kod tanımsız demektir.",false],["112","İÇ ÜNİTE OPSİYON KODU","","CİHAZ BİLGİSİ","İç ünitede tanımlı opsiyon/donanım kodu (sabit).",false],["113","İÇ ÜNİTE YAZILIM KİMLİĞİ","","CİHAZ BİLGİSİ","İç ünite kontrol kartı yazılım kimliği (onaltılık).",false],["114","İÇ ÜNİTE EEPROM SÜRÜMÜ","","CİHAZ BİLGİSİ","İç ünite EEPROM sürüm numarası.",false],["115","EK BÖLGE TERMOSTAT SOĞUTMA","","DURUM / KONTROL","Ek bölge oda termostatı soğutma talebi (bağlı değilse hep OFF).",false],["116","EK BÖLGE TERMOSTAT ISITMA","","DURUM / KONTROL","Ek bölge oda termostatı ısıtma talebi (bağlı değilse hep OFF).",false],["117","ANA TERMOSTAT SOĞUTMA","","DURUM / KONTROL","Ana bölge oda termostatı soğutma talebi (harici termostat yoksa hep OFF).",false],["118","ANA TERMOSTAT ISITMA","","DURUM / KONTROL","Ana bölge oda termostatı ısıtma talebi (harici termostat yoksa hep OFF — bu evde oda termostatı yok).",false],["119","GÜÇ TÜKETİM SINIRI 4","","KORUMA / KISITLAMA","Dijital güç tüketim sınırı girişi 4 (harici kontakla kapasite kısma). ON ise kompresör bilerek kısılıyordur.",false],["120","GÜÇ TÜKETİM SINIRI 3","","KORUMA / KISITLAMA","Dijital güç tüketim sınırı girişi 3.",false],["121","GÜÇ TÜKETİM SINIRI 2","","KORUMA / KISITLAMA","Dijital güç tüketim sınırı girişi 2.",false],["122","GÜÇ TÜKETİM SINIRI 1","","KORUMA / KISITLAMA","Dijital güç tüketim sınırı girişi 1. Dört giriş de OFF ise güç sınırlaması YOK demektir.",false],["123","KARIŞIM VANASI 1","","SU DEVRESİ","3-yollu karışım vanası 1 konumu ('ileride kullanılacak' alan; karışım kiti yoksa 0).",false],["124","KARIŞIM VANASI 2","","SU DEVRESİ","3-yollu karışım vanası 2 konumu ('ileride kullanılacak' alan; karışım kiti yoksa 0).",false],["125","İÇ ÜNİTE EEPROM KODU","","CİHAZ BİLGİSİ","İç ünite EEPROM (yazılım/parça) kodu ve revizyon harfi.",false],["126","HİBRİT ÇALIŞMA MODU","","DURUM / KONTROL","Hibrit sistem modu: yalnız ısı pompası / hibrit / yalnız kazan. Bu evde kazan yok, 'Yalnız ısı pompası' olmalı.",false],["127","KAZAN ÇALIŞMA TALEBİ","","DURUM / KONTROL","Hibrit sistemde kazana ısıtma talebi (kazan yoksa anlamsız).",false],["128","KAZAN BOYLER TALEBİ","","DURUM / KONTROL","Hibrit sistemde kazana boyler talebi.",false],["129","BYPASS VANA ÇIKIŞI","","SU DEVRESİ","Bypass vanası çıkışı (hibrit/kazan devresi). Kazan olmayan sistemde ON görünmesi kart varsayılanıdır.",false],["130","BE_COP (KAZAN/ISI POMPASI EŞİĞİ)","","DURUM / KONTROL","Hibrit sistemlerde ısı pompası ile kazan arasında geçiş eşiği (COP / fiyat oranı). Kazan yoksa 0.",false],["131","HİBRİT ISITMA HEDEFİ","°C","SU DEVRESİ","Hibrit ısıtma için hesaplanan su hedefi (kazan yoksa 0).",false],["132","KAZAN ISITMA HEDEFİ","°C","SU DEVRESİ","Isıtma hedef sıcaklığı (0x64 kopyası). Bu cihazda su çıkış hedefiyle (10) aynı değeri gösteriyor.",false],["133","EK POMPA","","ELEKTRİK / FAN","Ek (ikinci bölge) sirkülasyon pompası.",false],["134","ANA POMPA (0x64)","","ELEKTRİK / FAN","Ana sirkülasyon pompası (0x64 kaydındaki bit).",false],["135","KARIŞIK SU SICAKLIĞI (R7T)","°C","SU DEVRESİ","Karışım kiti sonrası su sıcaklığı (R7T). Karışım kiti yoksa 0.",false],["136","2. BOYLER SICAKLIĞI","°C","SU DEVRESİ","İkinci boyler sıcaklık değeri (başka Altherma modellerinde '2nd DHW temperature'). Bu modelin tanımında yok; değer boyler sıcaklığına (02) yakın — DOĞRULANMADI.",false],["137","HEDEF ΔT ISITMA [9-09]","K","SU DEVRESİ","Isıtmada hedeflenen giriş-çıkış su farkı (ΔT), kumandadaki [9-09] ayarı. Pompa debisini bu farka göre ayarlar. Bu modelin ESPAltherma tanımında yok; panelde 3 K ayarlı ve buradan da 3 okunuyor → doğrulandı.",false],["138","HEDEF ΔT SOĞUTMA","K","SU DEVRESİ","Soğutmada hedeflenen su farkı (ΔT). Panelde 'Delta T soğutma 3' ile aynı → doğrulandı.",false]];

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

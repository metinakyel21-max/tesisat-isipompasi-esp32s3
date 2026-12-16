// ÜRETİLDİ (uret/uret_kamera.py): Pi kamera ekranı LEFT_NOS + RIGHT_NOS. Elle düzenleme.
#pragma once
namespace kamera {
struct Satir { int tab; const char *etiket; const char *birim; uint8_t olay, cevirici, hata; };
static const int NSOL = 13, NSAG = 13;
static const Satir SATIR[26] = {
  {7, "DI\xC5\x9E"" HAVA SICAKLI\xC4\x9E""I", "\xC2\xB0""C", 0, 0, 0},
  {51, "BOYLER TANK SICAKLI\xC4\x9E""I", "\xC2\xB0""C", 0, 0, 0},
  {48, "\xC3\x87""IKI\xC5\x9E"" SUYU SICAKLI\xC4\x9E""I - YIS", "\xC2\xB0""C", 0, 0, 0},
  {47, "\xC3\x87""IKI\xC5\x9E"" SUYU SICAKLI\xC4\x9E""I - YI\xC3\x96""", "\xC2\xB0""C", 0, 0, 0},
  {49, "L\xC4\xB0""K\xC4\xB0""T HATTI SICAKLI\xC4\x9E""I", "\xC2\xB0""C", 0, 0, 0},
  {50, "G\xC4\xB0""R\xC4\xB0""\xC5\x9E"" SUYU SICAKLI\xC4\x9E""I", "\xC2\xB0""C", 0, 0, 0},
  {67, "SU AKI\xC5\x9E"" HIZI DEB\xC4\xB0""", "l/min", 0, 0, 0},
  {68, "SU BASINCI BAR", "bar", 0, 0, 0},
  {31, "BOYLER HEDEF SICAKLI\xC4\x9E""I", "\xC2\xB0""C", 0, 0, 0},
  {32, "SU \xC3\x87""IKI\xC5\x9E"" HEDEF SICAKLI\xC4\x9E""I", "\xC2\xB0""C", 0, 0, 0},
  {42, "YEDEK ISITICI KADEMES\xC4\xB0"" 1", "", 0, 0, 0},
  {43, "YEDEK ISITICI KADEMES\xC4\xB0"" 2", "", 0, 0, 0},
  {54, "HIZLI BOYLER ISITMA", "", 0, 0, 0},
  {19, "KOMPRES\xC3\x96""R FREKANSI", "rps", 0, 0, 0},
  {18, "\xC5\x9E""EBEKEDEN \xC3\x87""EK\xC4\xB0""LEN G\xC3\x9C""\xC3\x87""", "W", 0, 0, 0},
  {15, "\xC4\xB0""NVERTER PR\xC4\xB0""MER AKIM", "A", 0, 0, 0},
  {69, "SU POMPASI S\xC4\xB0""NYAL\xC4\xB0""", "", 0, 0, 0},
  {20, "FAN 1 HIZI", "", 0, 0, 0},
  {22, "GENLE\xC5\x9E""ME VALF\xC4\xB0"" (EEV)", "pls", 0, 0, 0},
  {24, "\xC3\x87""ALI\xC5\x9E""MA MODU", "", 0, 0, 0},
  {58, "MEKAN ISITMA \xC3\x87""ALI\xC5\x9E""IYOR", "", 0, 0, 0},
  {1, "DEFROST \xC4\xB0""\xC5\x9E""LEM\xC4\xB0""", "", 1, 0, 0},
  {2, "YA\xC4\x9E"" D\xC3\x96""N\xC3\x9C""\xC5\x9E"" \xC4\xB0""\xC5\x9E""LEM\xC4\xB0""", "", 1, 0, 0},
  {45, "SU POMPASI \xC3\x87""ALI\xC5\x9E""MA", "", 0, 0, 0},
  {39, "\xC3\x87""EV\xC4\xB0""R\xC4\xB0""C\xC4\xB0"" VANA", "", 0, 1, 0},
  {30, "HATA T\xC4\xB0""P\xC4\xB0""", "", 0, 0, 1},
};
// olay satırları: 15 = DEFROST, 40 = YAĞ DÖNÜŞÜ (Reader ev_last indeksi: 15->0, 40->1)
}  // namespace kamera

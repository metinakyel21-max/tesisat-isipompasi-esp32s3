// PC testi: girdi dosyasından kamera karesi çizer -> PPM. Pi render_frame ile piksel karşılaştırması test_kamera.py'de.
#include <stdio.h>
#include <stdlib.h>
#include <iostream>
#include <fstream>
#include "../kamera_cizim.h"
int main(int argc, char **argv) {
  std::ifstream in(argv[1]); kamera::Girdi g; int on;
  in >> on >> g.yas >> g.saat >> g.simdi >> g.ev_last[0] >> g.ev_last[1]; g.online = on;
  std::string l; std::getline(in, l); std::getline(in, g.hata);
  for (int i = 0; i < 26; i++) std::getline(in, g.deger[i]);
  static uint8_t rgb[640 * 480 * 3]; static kamera::Tuval tv; tv.p = rgb;
  kamera::ciz(tv, g);
  FILE *f = fopen(argv[2], "wb"); fprintf(f, "P6 640 480 255\n"); fwrite(rgb, 1, sizeof rgb, f); fclose(f);
  if (argc > 3) { static uint8_t yuv[640 * 480 * 3 / 2]; kamera::rgb_i420(rgb, yuv); FILE *y = fopen(argv[3], "wb"); fwrite(yuv, 1, sizeof yuv, y); fclose(y); }
  return 0;
}

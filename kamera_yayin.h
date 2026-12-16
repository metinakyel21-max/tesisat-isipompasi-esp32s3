// Kamera yayını (Pi Zero'nun MediaMTX yayınının yerine): rtsp://<ip>:8554/daikin
//  - kamera_cizim.h ile Pi ekranının BİREBİR aynısı (640x480, 26 önemli parametre)
//  - esp_h264 yazılım kodlayıcı: H.264 baseline, 2 kare/sn, GOP 10 (Pi ffmpeg: -r 2 -g 10 -b:v 1200k)
//  - RTSP sunucu: şifresiz (Pi'deki gibi), yalnız RTP/TCP (interleaved); UDP istenirse 461 döner, istemci TCP'ye geçer
//    (UDP, Wi-Fi'da bozuk kare üretiyordu). En çok 4 izleyici (NVR + HA + ...).
// Veri, ESPHome döngüsünde guncelle() ile kopyalanır (Reader'a başka görevden dokunulmaz).
#pragma once
#include <string>
#include <string.h>
#include <time.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "esp_timer.h"
#include "esp_heap_caps.h"
#include "esp_random.h"
#include "esp_log.h"
#include "lwip/sockets.h"
#include "esp_h264_enc_single_sw.h"
extern "C" {   // bu başlıkta C++ sarmalı yok
#include "esp_h264_alloc.h"
}
#include "kamera_cizim.h"
#include "daikin_glue.h"

namespace kamera {

static const char *const TAG = "kamera";
static const int PORT = 8554, FPS = 2, GOP = 10, MAXI = 4, MTU = 1400;

// ---------------- paylaşılan veri ----------------
static SemaphoreHandle_t g_kilit = nullptr;
static Girdi g_girdi;
static volatile bool g_hazir = false;

// ESPHome döngüsünden (Reader'ın sahibi olan görev) çağrılır.
inline void guncelle() {
  if (!g_kilit) return;
  daikin::Reader &r = daikin::inst();
  uint32_t now = millis();
  Girdi g;
  g.online = r.fresh(now);
  g.yas = r.any_ok ? (long long) ((now - r.last_ok_ms) / 1000) : -1;
  time_t t = ::time(nullptr); struct tm lt; localtime_r(&t, &lt); char b[16];
  strftime(b, sizeof b, "%H:%M:%S", &lt); g.saat = b;
  g.simdi = (long long) t;
  for (int i = 0; i < NSOL + NSAG; i++) g.deger[i] = r.tv[SATIR[i].tab];
  g.ev_last[0] = r.ev_last[0]; g.ev_last[1] = r.ev_last[1];
  if (xSemaphoreTake(g_kilit, pdMS_TO_TICKS(50)) == pdTRUE) { g_girdi = g; g_hazir = true; xSemaphoreGive(g_kilit); }
}

// ---------------- RTSP istemcileri ----------------
struct Istemci {
  int sock = -1;
  bool oynuyor = false, idr_bekle = true;
  volatile bool dus = false;   // gönderim hatası: RTSP görevi kapatır
  int ch = 0;                 // TCP interleaved RTP kanalı
  uint16_t seq = 0; uint32_t ssrc = 0, oturum = 0;
  std::string gelen;
  int64_t son_us = 0;
};
static Istemci g_ist[MAXI];
static SemaphoreHandle_t g_ist_kilit = nullptr;
static std::string g_sps, g_pps;   // SDP için (başlangıç kodu olmadan)
static volatile int g_izleyen = 0;
static esp_h264_enc_param_handle_t g_param = nullptr;
static volatile bool g_idr_iste = false;

inline std::string b64(const std::string &s) {
  static const char *t = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  std::string o; int i = 0; unsigned v = 0;
  for (unsigned char c : s) { v = (v << 8) | c; if (++i == 3) { o += t[(v >> 18) & 63]; o += t[(v >> 12) & 63]; o += t[(v >> 6) & 63]; o += t[v & 63]; i = 0; v = 0; } }
  if (i == 1) { v <<= 16; o += t[(v >> 18) & 63]; o += t[(v >> 12) & 63]; o += "=="; }
  if (i == 2) { v <<= 8; o += t[(v >> 18) & 63]; o += t[(v >> 12) & 63]; o += t[(v >> 6) & 63]; o += '='; }
  return o;
}

inline bool tam_gonder(int s, const uint8_t *p, size_t n) {
  while (n) { int k = ::send(s, p, n, 0); if (k <= 0) return false; p += k; n -= k; }
  return true;
}

inline void kapat(Istemci &c) {
  if (c.sock >= 0) ::close(c.sock);
  c = Istemci();
}

// Tek RTP paketi (12 bayt başlık + yük)
inline bool rtp_gonder(Istemci &c, const uint8_t *h2, int h2n, const uint8_t *yuk, int n, bool marker, uint32_t ts) {
  uint8_t pk[4 + 12 + 2 + MTU];
  uint8_t *r = pk + 4;
  r[0] = 0x80; r[1] = (marker ? 0x80 : 0) | 96;
  r[2] = c.seq >> 8; r[3] = c.seq & 0xFF; c.seq++;
  r[4] = ts >> 24; r[5] = ts >> 16; r[6] = ts >> 8; r[7] = ts;
  r[8] = c.ssrc >> 24; r[9] = c.ssrc >> 16; r[10] = c.ssrc >> 8; r[11] = c.ssrc;
  memcpy(r + 12, h2, h2n); memcpy(r + 12 + h2n, yuk, n);
  int rl = 12 + h2n + n;
  pk[0] = '$'; pk[1] = c.ch; pk[2] = rl >> 8; pk[3] = rl & 0xFF;
  return tam_gonder(c.sock, pk, rl + 4);
}

// Bir NAL'ı (başlangıç kodu yok) RTP ile gönder: küçükse tek paket, büyükse FU-A.
inline bool nal_gonder(Istemci &c, const uint8_t *nal, int n, bool son, uint32_t ts) {
  if (n <= MTU) return rtp_gonder(c, nullptr, 0, nal, n, son, ts);
  uint8_t hdr = nal[0]; const uint8_t *p = nal + 1; int kalan = n - 1; bool ilk = true;
  while (kalan > 0) {
    int k = kalan > MTU - 2 ? MTU - 2 : kalan;
    uint8_t fu[2] = {(uint8_t) ((hdr & 0xE0) | 28), (uint8_t) ((hdr & 0x1F) | (ilk ? 0x80 : 0) | (k == kalan ? 0x40 : 0))};
    if (!rtp_gonder(c, fu, 2, p, k, son && k == kalan, ts)) return false;
    p += k; kalan -= k; ilk = false;
  }
  return true;
}

// Annex-B çıktısını NAL'lara böl, SPS/PPS'i sakla, oynayan istemcilere gönder.
inline void kare_dagit(const uint8_t *b, int n, bool idr) {
  struct N { const uint8_t *p; int n; } nal[16]; int nn = 0;
  int i = 0;
  auto bas = [&](int j) -> int { if (j + 3 <= n && b[j] == 0 && b[j + 1] == 0 && b[j + 2] == 1) return 3;
                                  if (j + 4 <= n && b[j] == 0 && b[j + 1] == 0 && b[j + 2] == 0 && b[j + 3] == 1) return 4; return 0; };
  while (i < n && !bas(i)) i++;
  while (i < n && nn < 16) {
    int s = i + bas(i), j = s;
    while (j < n && !bas(j)) j++;
    if (j > s) nal[nn++] = {b + s, j - s};
    i = j;
  }
  if (nn == 0) return;
  uint32_t ts = (uint32_t) (esp_timer_get_time() * 9 / 100);   // 90 kHz
  xSemaphoreTake(g_ist_kilit, portMAX_DELAY);
  for (int k = 0; k < nn; k++) {   // SPS/PPS: RTSP görevi (DESCRIBE) aynı kilitle okur
    int t = nal[k].p[0] & 0x1F;
    if (t == 7) g_sps.assign((const char *) nal[k].p, nal[k].n);
    if (t == 8) g_pps.assign((const char *) nal[k].p, nal[k].n);
  }
  for (auto &c : g_ist) {
    if (c.sock < 0 || !c.oynuyor || c.dus) continue;
    if (c.idr_bekle && !idr) continue;
    c.idr_bekle = false;
    bool ok = true;
    const int64_t t0 = esp_timer_get_time();
    if (idr && (nal[0].p[0] & 0x1F) != 7 && !g_sps.empty()) {   // kodlayıcı SPS/PPS koymadıysa biz ekleriz
      ok = nal_gonder(c, (const uint8_t *) g_sps.data(), g_sps.size(), false, ts) && nal_gonder(c, (const uint8_t *) g_pps.data(), g_pps.size(), false, ts);
    }
    for (int k = 0; k < nn && ok; k++) { ok = nal_gonder(c, nal[k].p, nal[k].n, k == nn - 1, ts); if (esp_timer_get_time() - t0 > 2500000) ok = false; }   // bir kare 2,5 sn'den uzun sürerse izleyici düşer (0,6 sn çok kısaydı: yeni izleyiciye giden büyük ilk kare düşüp yeniden bağlanma döngüsü yapıyordu)
    if (!ok) { ESP_LOGW(TAG, "izleyici düştü (gönderim)"); c.dus = true; c.oynuyor = false; }
  }
  int z = 0; for (auto &c : g_ist) if (c.sock >= 0 && c.oynuyor) z++;
  g_izleyen = z;
  xSemaphoreGive(g_ist_kilit);
}

// ---------------- RTSP istek işleme ----------------
inline std::string alan(const std::string &istek, const char *ad) {
  std::string a = std::string("\n") + ad + ":";
  size_t p = istek.find(a);
  if (p == std::string::npos) { // büyük/küçük harf duyarsız ikinci deneme
    std::string lo = istek; for (auto &ch : lo) ch = tolower(ch);
    std::string al = a; for (auto &ch : al) ch = tolower(ch);
    p = lo.find(al); if (p == std::string::npos) return "";
  }
  p += a.size(); while (p < istek.size() && istek[p] == ' ') p++;
  size_t e = istek.find('\r', p); return istek.substr(p, e == std::string::npos ? std::string::npos : e - p);
}

inline std::string yerel_ip(int s) {
  struct sockaddr_in a; socklen_t l = sizeof a; char b[20] = "0.0.0.0";
  if (getsockname(s, (struct sockaddr *) &a, &l) == 0) inet_ntop(AF_INET, &a.sin_addr, b, sizeof b);
  return b;
}

inline void yanit(Istemci &c, const std::string &cseq, const char *durum, const std::string &ek, const std::string &govde = "") {
  std::string r = std::string("RTSP/1.0 ") + durum + "\r\nCSeq: " + cseq + "\r\nServer: EVIM-S3\r\n" + ek;
  if (!govde.empty()) r += "Content-Length: " + std::to_string(govde.size()) + "\r\n";
  r += "\r\n" + govde;
  xSemaphoreTake(g_ist_kilit, portMAX_DELAY);
  bool ok = tam_gonder(c.sock, (const uint8_t *) r.data(), r.size());
  xSemaphoreGive(g_ist_kilit);
  if (!ok) c.gelen.clear();
}

// true: bağlantı kapatılmalı
inline bool istek_isle(Istemci &c, const std::string &q) {
  std::string yontem = q.substr(0, q.find(' '));
  size_t u1 = q.find(' '), u2 = q.find(' ', u1 + 1);
  std::string url = (u1 != std::string::npos && u2 != std::string::npos) ? q.substr(u1 + 1, u2 - u1 - 1) : "";
  std::string cseq = alan(q, "CSeq");
  std::string ip = yerel_ip(c.sock);
  std::string taban = "rtsp://" + ip + ":" + std::to_string(PORT) + "/daikin/";
  std::string ses = "Session: " + std::to_string(c.oturum) + ";timeout=60\r\n";
  c.son_us = esp_timer_get_time();
  if (yontem == "OPTIONS") { yanit(c, cseq, "200 OK", "Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN, GET_PARAMETER, SET_PARAMETER\r\n"); return false; }
  if (yontem == "GET_PARAMETER" || yontem == "SET_PARAMETER") { yanit(c, cseq, "200 OK", ses); return false; }
  if (url.find("/daikin") == std::string::npos && yontem != "TEARDOWN") { yanit(c, cseq, "404 Not Found", ""); return false; }
  if (yontem == "DESCRIBE") {
    if (g_sps.empty()) { g_idr_iste = true; for (int i = 0; i < 30 && g_sps.empty(); i++) vTaskDelay(pdMS_TO_TICKS(100)); }
    if (g_sps.empty()) { yanit(c, cseq, "503 Service Unavailable", ""); return false; }
    char pl[8]; snprintf(pl, sizeof pl, "%02X%02X%02X", (uint8_t) g_sps[1], (uint8_t) g_sps[2], (uint8_t) g_sps[3]);
    std::string sdp = "v=0\r\no=- " + std::to_string(c.oturum) + " 1 IN IP4 " + ip + "\r\ns=EVIM DAIKIN\r\nc=IN IP4 0.0.0.0\r\nt=0 0\r\na=control:*\r\n"
                      "m=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\na=fmtp:96 packetization-mode=1;profile-level-id=" + std::string(pl) +
                      ";sprop-parameter-sets=" + b64(g_sps) + "," + b64(g_pps) + "\r\na=framerate:" + std::to_string(FPS) + "\r\na=control:trackID=0\r\n";
    yanit(c, cseq, "200 OK", "Content-Base: " + taban + "\r\nContent-Type: application/sdp\r\n", sdp);
    return false;
  }
  if (yontem == "SETUP") {
    std::string tr = alan(q, "Transport");
    if (tr.find("TCP") == std::string::npos) { yanit(c, cseq, "461 Unsupported Transport", ""); return false; }   // istemci TCP ile yeniden dener
    c.ch = 0; size_t p = tr.find("interleaved="); if (p != std::string::npos) c.ch = atoi(tr.c_str() + p + 12);
    yanit(c, cseq, "200 OK", "Transport: RTP/AVP/TCP;unicast;interleaved=" + std::to_string(c.ch) + "-" + std::to_string(c.ch + 1) + "\r\n" + ses);
    return false;
  }
  if (yontem == "PLAY") {
    uint32_t ts = (uint32_t) (esp_timer_get_time() * 9 / 100);
    yanit(c, cseq, "200 OK", ses + "Range: npt=0.000-\r\nRTP-Info: url=" + taban + "trackID=0;seq=" + std::to_string(c.seq) + ";rtptime=" + std::to_string(ts) + "\r\n");
    xSemaphoreTake(g_ist_kilit, portMAX_DELAY); c.oynuyor = true; c.idr_bekle = true; xSemaphoreGive(g_ist_kilit);
    g_idr_iste = true;
    ESP_LOGI(TAG, "izleyici başladı (TCP)");
    return false;
  }
  if (yontem == "TEARDOWN") { yanit(c, cseq, "200 OK", ses); return true; }
  yanit(c, cseq, "501 Not Implemented", "");
  return false;
}

inline void rtsp_gorevi(void *) {
  int ls = ::socket(AF_INET, SOCK_STREAM, 0);
  int bir = 1; setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &bir, sizeof bir);
  struct sockaddr_in a = {}; a.sin_family = AF_INET; a.sin_port = htons(PORT); a.sin_addr.s_addr = htonl(INADDR_ANY);
  if (::bind(ls, (struct sockaddr *) &a, sizeof a) != 0 || ::listen(ls, 4) != 0) { ESP_LOGE(TAG, "RTSP %d dinlenemedi", PORT); vTaskDelete(nullptr); return; }
  ESP_LOGI(TAG, "RTSP hazır: rtsp://<ip>:%d/daikin", PORT);
  uint32_t sayac = 1;
  for (;;) {
    fd_set rs; FD_ZERO(&rs); FD_SET(ls, &rs); int mx = ls;
    for (auto &c : g_ist) if (c.sock >= 0) { FD_SET(c.sock, &rs); if (c.sock > mx) mx = c.sock; }
    struct timeval tv = {1, 0};
    int r = select(mx + 1, &rs, nullptr, nullptr, &tv);
    int64_t simdi = esp_timer_get_time();
    if (r > 0 && FD_ISSET(ls, &rs)) {
      int s = ::accept(ls, nullptr, nullptr);
      if (s >= 0) {
        Istemci *bos = nullptr; for (auto &c : g_ist) if (c.sock < 0) { bos = &c; break; }
        if (!bos) { ::close(s); }
        else {
          struct timeval st = {0, 500000}; setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &st, sizeof st);   // yavaş izleyici en çok 0,5 sn bekletir, sonra düşer (kilit tutulurken diğerlerini kilitlemesin)
          int nd = 1; setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &nd, sizeof nd);
          int ka = 1, kid = 30, kin = 10, kcn = 3; setsockopt(s, SOL_SOCKET, SO_KEEPALIVE, &ka, sizeof ka);
          setsockopt(s, IPPROTO_TCP, TCP_KEEPIDLE, &kid, sizeof kid); setsockopt(s, IPPROTO_TCP, TCP_KEEPINTVL, &kin, sizeof kin); setsockopt(s, IPPROTO_TCP, TCP_KEEPCNT, &kcn, sizeof kcn);
          xSemaphoreTake(g_ist_kilit, portMAX_DELAY);
          *bos = Istemci(); bos->sock = s; bos->ssrc = esp_random(); bos->seq = esp_random() & 0xFFFF;
          bos->oturum = 10000000 + (sayac++ * 7919) % 89999999; bos->son_us = simdi;
          xSemaphoreGive(g_ist_kilit);
        }
      }
    }
    for (auto &c : g_ist) {
      if (c.sock < 0) continue;
      bool kapa = false;
      if (r > 0 && FD_ISSET(c.sock, &rs)) {
        char b[512]; int n = ::recv(c.sock, b, sizeof b, 0);
        if (n <= 0) kapa = true;
        else {
          c.gelen.append(b, n); c.son_us = simdi;
          for (;;) {
            if (!c.gelen.empty() && c.gelen[0] == '$') {   // istemcinin RTCP raporu: atla
              if (c.gelen.size() < 4) break;
              size_t l = 4 + (((uint8_t) c.gelen[2] << 8) | (uint8_t) c.gelen[3]);
              if (c.gelen.size() < l) break;
              c.gelen.erase(0, l); continue;
            }
            size_t e = c.gelen.find("\r\n\r\n");
            if (e == std::string::npos) { if (c.gelen.size() > 4096) kapa = true; break; }
            std::string q = c.gelen.substr(0, e + 4); c.gelen.erase(0, e + 4);
            if (istek_isle(c, q)) { kapa = true; break; }
          }
        }
      }
      if (c.dus) kapa = true;
      if (!c.oynuyor && simdi - c.son_us > 30000000LL) kapa = true;   // bağlanıp bir şey yapmayan/çöken istemci yuvayı tutmasın
      if (kapa) { xSemaphoreTake(g_ist_kilit, portMAX_DELAY); kapat(c); xSemaphoreGive(g_ist_kilit); ESP_LOGI(TAG, "izleyici ayrıldı"); }
    }
  }
}

// ---------------- çizim + kodlama ----------------
inline void kodlayici_gorevi(void *) {
  const size_t rgb_n = W * H * 3, yuv_n = W * H * 3 / 2, cik_n = 256 * 1024;
  uint8_t *rgb = (uint8_t *) heap_caps_malloc(rgb_n, MALLOC_CAP_SPIRAM);
  uint32_t gercek = 0;
  uint8_t *yuv = (uint8_t *) esp_h264_aligned_calloc(16, 1, yuv_n, &gercek, ESP_H264_MEM_SPIRAM);
  uint8_t *cik = (uint8_t *) esp_h264_aligned_calloc(16, 1, cik_n, &gercek, ESP_H264_MEM_SPIRAM);
  Tuval *tv = (Tuval *) heap_caps_malloc(sizeof(Tuval), MALLOC_CAP_SPIRAM);
  if (!rgb || !yuv || !cik || !tv) { ESP_LOGE(TAG, "PSRAM ayrılamadı"); vTaskDelete(nullptr); return; }
  tv->p = rgb;
  esp_h264_enc_cfg_sw_t cfg = {};
  cfg.pic_type = ESP_H264_RAW_FMT_I420; cfg.gop = GOP; cfg.fps = FPS;
  cfg.res.width = W; cfg.res.height = H;
  cfg.rc.bitrate = 1200000; cfg.rc.qp_min = 18; cfg.rc.qp_max = 38;
  esp_h264_enc_handle_t enc = nullptr;
  if (esp_h264_enc_sw_new(&cfg, &enc) != ESP_H264_ERR_OK || esp_h264_enc_open(enc) != ESP_H264_ERR_OK) {
    ESP_LOGE(TAG, "H.264 kodlayıcı açılamadı"); vTaskDelete(nullptr); return;
  }
  esp_h264_enc_sw_get_param_hd(enc, &g_param);
  ESP_LOGI(TAG, "kodlayıcı hazır 640x480 %d kare/sn, iç RAM boş %u, PSRAM boş %u", FPS,
           (unsigned) heap_caps_get_free_size(MALLOC_CAP_INTERNAL), (unsigned) heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
  Girdi g; std::string son_saat;
  TickType_t t0 = xTaskGetTickCount();
  uint32_t kare = 0, top_us = 0, en_us = 0, top_bayt = 0;
  for (;;) {
    vTaskDelayUntil(&t0, pdMS_TO_TICKS(1000 / FPS));
    bool lazim = g_izleyen > 0 || g_sps.empty() || g_idr_iste;
    if (!lazim) continue;
    bool yeni = false;
    if (g_hazir && xSemaphoreTake(g_kilit, pdMS_TO_TICKS(20)) == pdTRUE) { g = g_girdi; xSemaphoreGive(g_kilit); yeni = true; }
    int64_t b0 = esp_timer_get_time();
    if (yeni && g.saat != son_saat) {   // Pi gibi: kare yalnız saniye değişince yeniden çizilir
      ciz(*tv, g); rgb_i420(rgb, yuv); son_saat = g.saat;
    }
    g_idr_iste = false;   // yazılım kodlayıcıda force_idr desteklenmiyor: yeni izleyici sonraki IDR'yi (en çok GOP/FPS = 5 sn) bekler
    esp_h264_enc_in_frame_t in = {}; in.raw_data.buffer = yuv; in.raw_data.len = yuv_n; in.pts = kare * (90000 / FPS);
    esp_h264_enc_out_frame_t out = {}; out.raw_data.buffer = cik; out.raw_data.len = cik_n;
    esp_h264_err_t e = esp_h264_enc_process(enc, &in, &out);
    uint32_t us = (uint32_t) (esp_timer_get_time() - b0);
    if (e != ESP_H264_ERR_OK) { ESP_LOGW(TAG, "kodlama hatası %d", (int) e); continue; }
    bool idr = out.frame_type == ESP_H264_FRAME_TYPE_IDR || out.frame_type == ESP_H264_FRAME_TYPE_I;
    kare_dagit(cik, out.length, idr);
    kare++; top_us += us; if (us > en_us) en_us = us; top_bayt += out.length;
    if (kare % 60 == 0) {
      ESP_LOGI(TAG, "60 kare: ort %u ms, en çok %u ms, ort %u bayt/kare, izleyici %d, iç RAM boş %u | en büyük iç blok %u, kod yığını boş %u bayt | ısı pompası: ok=%u hata=%u taze=%d",
               (unsigned) (top_us / 60000), (unsigned) (en_us / 1000), (unsigned) (top_bayt / 60), (int) g_izleyen,
               (unsigned) heap_caps_get_free_size(MALLOC_CAP_INTERNAL),
               (unsigned) heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL), (unsigned) uxTaskGetStackHighWaterMark(nullptr),
               (unsigned) daikin::inst().frames_ok, (unsigned) daikin::inst().frames_fail, (int) daikin::inst().fresh(millis()));
      top_us = en_us = top_bayt = 0;
    }
  }
}

inline void baslat() {
  if (g_kilit) return;
  // openh264 düz malloc kullanır (~2,5 MB): 16 KB üstü malloc'lar PSRAM'e gitsin (ESPHome psram 'caps' kipinde açıyor)
  heap_caps_malloc_extmem_enable(16384);
  g_kilit = xSemaphoreCreateMutex();
  g_ist_kilit = xSemaphoreCreateMutex();
  // ESPHome ana döngüsü (loopTask: ısı pompası okuma 20 ms, Tuya) esp32/core.cpp'de ÇEKİRDEK 1'e sabit -> kamera çekirdek 0'da (Wi-Fi/lwIP ile; onlar daha yüksek öncelikli).
  xTaskCreatePinnedToCore(kodlayici_gorevi, "kamera_kod", 24576, nullptr, 1, nullptr, 0);
  xTaskCreatePinnedToCore(rtsp_gorevi, "kamera_rtsp", 8192, nullptr, 2, nullptr, 0);
}

}  // namespace kamera

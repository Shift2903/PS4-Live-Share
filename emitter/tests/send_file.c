/* Outil de test sur le PC : joue un fichier H.264 Annex B en temps réel (60 i/s) à travers
 * l'émetteur complet (assemblage, MPEG-TS, SRT chiffré, reconnexion).
 *
 * Usage : send_file reglages.ini entree.h264 secondes
 *   reglages.ini : même format que sur la console (voir src/config.h)
 *   secondes     : durée totale ; le fichier est rejoué en boucle.
 * Journal sur stderr, statistiques JSON sur stdout. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../src/emitter.h"

#ifdef _WIN32
#include <windows.h>
#endif

static void on_log(void *user, const char *msg) {
  (void)user;
  fprintf(stderr, "[%.3f] %s\n", (double)plat_now_us() / 1e6, msg);
  fflush(stderr);
}

/* Index des débuts d'images pour rejouer à 60 i/s : on coupe avant chaque AUD/SPS/tranche
 * dont first_mb == 0, comme l'assembleur. Plus simple : on coupe tous les N octets au
 * rythme du fichier ; ici on découpe aux codes de début des NAL de tranche première. */
static size_t next_frame(const uint8_t *d, size_t n, size_t pos) {
  int seen_vcl = 0;
  for (size_t i = pos; i + 4 < n; ++i) {
    if (d[i] == 0 && d[i + 1] == 0 && d[i + 2] == 1) {
      int t = d[i + 3] & 0x1f;
      size_t start = (i > 0 && d[i - 1] == 0) ? i - 1 : i;
      if ((t == 7 || t == 8 || t == 9 || t == 6) && seen_vcl) return start;
      if (t == 1 || t == 5) {
        unsigned first_mb_zero = (d[i + 4] & 0x80) != 0;   /* ue(v) = 0 -> premier bit 1 */
        if (seen_vcl && first_mb_zero) return start;
        seen_vcl = 1;
      }
      i += 2;
    }
  }
  return n;
}

static emitter g_e;

int main(int argc, char **argv) {
  if (argc < 4) { fprintf(stderr, "usage: %s reglages.ini entree.h264 secondes\n", argv[0]); return 2; }
#ifdef _WIN32
  timeBeginPeriod(1);
#endif
  if (plat_init()) return 2;
  emitter_config cfg;
  char err[200];
  if (config_load(argv[1], &cfg, err, sizeof err)) { fprintf(stderr, "%s\n", err); return 2; }
  FILE *f = fopen(argv[2], "rb");
  if (!f) { perror(argv[2]); return 2; }
  fseek(f, 0, SEEK_END);
  size_t n = (size_t)ftell(f);
  fseek(f, 0, SEEK_SET);
  uint8_t *d = malloc(n);
  if (!d || fread(d, 1, n, f) != n) return 2;
  fclose(f);
  double seconds = atof(argv[3]);

  if (emitter_init(&g_e, &cfg, on_log, NULL)) return 3;
  config_wipe(&cfg);
  uint64_t t0 = plat_now_us(), frame = 0, keyframe_requests = 0;
  size_t pos = 0;
  while (plat_now_us() - t0 < (uint64_t)(seconds * 1e6)) {
    uint64_t due = t0 + frame * 1000000u / 60u;
    while (plat_now_us() < due) {
      uint64_t left = due - plat_now_us();
      emitter_tick(&g_e, left > 4000 ? 2 : 0);
    }
    size_t end = next_frame(d, n, pos + 3);
    emitter_push(&g_e, d + pos, end - pos);
    pos = end >= n ? 0 : end;
    frame++;
    if (emitter_wants_keyframe(&g_e)) keyframe_requests++;
  }
  h264_asm_flush(&g_e.h264);
  emitter_tick(&g_e, 50);
  printf("{\"frames_read\":%llu,\"frames_sent\":%llu,\"frames_dropped\":%llu,\"idrs_sent\":%llu,"
         "\"connects\":%llu,\"disconnects\":%llu,\"keyframe_requests\":%llu,\"srt_sent\":%llu,"
         "\"retransmitted\":%llu,\"acks\":%llu,\"naks\":%llu,\"last_error\":%d,\"reject_code\":%d,"
         "\"b_frames\":%llu,\"send_full\":%llu,\"lost_unrecoverable\":%llu}\n",
         (unsigned long long)frame, (unsigned long long)g_e.frames_sent,
         (unsigned long long)g_e.frames_dropped, (unsigned long long)g_e.idrs_sent,
         (unsigned long long)g_e.connects, (unsigned long long)g_e.disconnects,
         (unsigned long long)keyframe_requests, (unsigned long long)g_e.srt.sent,
         (unsigned long long)g_e.srt.retransmitted, (unsigned long long)g_e.srt.acks,
         (unsigned long long)g_e.srt.naks, g_e.last_error, g_e.srt.reject_code,
         (unsigned long long)g_e.b_frames, (unsigned long long)g_e.srt.send_full,
         (unsigned long long)g_e.srt.lost_unrecoverable);
  emitter_stop(&g_e);
  free(d);
  return 0;
}

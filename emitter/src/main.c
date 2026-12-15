/* PS4 Live Share — programme de l'émetteur : PBS (H.264 local) -> MPEG-TS -> SRT chiffré.
 *
 * Usage : ps4-live-share [fichier-de-reglages]
 *   par défaut /data/ps4-live-share/config.ini sur la console (voir src/config.h).
 *
 * Un seul fil, sans allocation : lit le flux de PBS, le passe à l'émetteur, fait tourner
 * SRT (ACK, retransmissions, keepalive, reconnexion) et demande une image clé à PBS à
 * chaque (re)connexion puis toutes les KEYFRAME_MS (1 s par défaut, SPEC-SOURCE §2).
 * Arrêt : fichier STOP_FILE créé (console) ou Ctrl+C (PC) ; la session SRT est fermée
 * proprement. Le journal ne contient jamais PUBLISH_PASS, SRT_PASSPHRASE ni le streamid. */
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "emitter.h"
#include "pbs.h"

#ifdef _WIN32
#include <windows.h>
#endif

#ifndef PLS_DEFAULT_CONFIG
#define PLS_DEFAULT_CONFIG "/data/ps4-live-share/config.ini"
#endif
/* Journal de secours, utilisé seulement quand les réglages ne peuvent pas être lus (et ne
 * donnent donc pas LOG_FILE) et que le programme est lancé sans argument, comme sur la
 * console : le chargeur de GoldHEN n'affiche pas la sortie standard. */
#ifndef PLS_FALLBACK_LOG
#define PLS_FALLBACK_LOG "/data/ps4-live-share/emitter.log"
#endif
#define PLS_VERSION "0.2"

static emitter g_em;         /* gros (tampons d'images) : jamais sur la pile */
static pbs_reader g_pbs;
static FILE *g_logf;
static volatile sig_atomic_t g_stop;

static void on_signal(int sig) { (void)sig; g_stop = 1; }

static void vlog(const char *fmt, va_list ap) {
  char msg[400];
  vsnprintf(msg, sizeof msg, fmt, ap);
  double t = (double)plat_now_us() / 1e6;
  printf("[%.3f] %s\n", t, msg);
  fflush(stdout);
  if (g_logf) { fprintf(g_logf, "[%.3f] %s\n", t, msg); fflush(g_logf); }
}

static void logm(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vlog(fmt, ap);
  va_end(ap);
}

static void on_emitter_log(void *user, const char *msg) { (void)user; logm("srt: %s", msg); }
static void on_pbs_log(void *user, const char *msg) { (void)user; logm("pbs: %s", msg); }
static void on_pbs_data(void *user, const uint8_t *d, size_t n) { (void)user; emitter_push(&g_em, d, n); }
static void on_pbs_cut(void *user, const char *msg) { (void)user; (void)msg; emitter_source_reset(&g_em); }

static int file_exists(const char *path) {
  FILE *f = fopen(path, "rb");
  if (!f) return 0;
  fclose(f);
  return 1;
}

static void stats(const char *what) {
  logm("%s : images envoyées %llu, écartées %llu, IDR %llu, connexions %llu, coupures %llu, "
       "retransmis %llu, flux PBS %llu (occupé %llu), images clés %llu ok / %llu échec",
       what, (unsigned long long)g_em.frames_sent, (unsigned long long)g_em.frames_dropped,
       (unsigned long long)g_em.idrs_sent, (unsigned long long)g_em.connects,
       (unsigned long long)g_em.disconnects, (unsigned long long)g_em.srt.retransmitted,
       (unsigned long long)g_pbs.streams, (unsigned long long)g_pbs.busy,
       (unsigned long long)g_pbs.keyframe_ok, (unsigned long long)g_pbs.keyframe_fail);
}

int main(int argc, char **argv) {
  const char *cfg_path = argc > 1 ? argv[1] : PLS_DEFAULT_CONFIG;
#ifdef _WIN32
  timeBeginPeriod(1);
#endif
  signal(SIGINT, on_signal);
  signal(SIGTERM, on_signal);
  if (plat_init()) { fprintf(stderr, "initialisation réseau impossible\n"); return 2; }

  static emitter_config cfg;
  char err[200];
  if (config_load(cfg_path, &cfg, err, sizeof err)) {
    if (argc <= 1) g_logf = fopen(PLS_FALLBACK_LOG, "a");
    logm("réglages (%s) : %s", cfg_path, err);
    if (g_logf) fclose(g_logf);
    return 2;
  }
  if (cfg.log_file[0] && !(g_logf = fopen(cfg.log_file, "a")))
    logm("attention : impossible d'ouvrir le journal %s (le dossier existe-t-il ?)", cfg.log_file);
  logm("PS4 Live Share, émetteur %s : PBS %s:%d -> SRT %s:%d (AES-%d, latence %d ms)", PLS_VERSION,
       cfg.pbs_host, cfg.pbs_port, cfg.server_host, cfg.server_port, cfg.key_len * 8, cfg.latency_ms);
  if (cfg.stop_file[0]) remove(cfg.stop_file);   /* un ancien fichier d'arrêt ne doit pas bloquer le départ */

  if (emitter_init(&g_em, &cfg, on_emitter_log, NULL)) { config_wipe(&cfg); return 3; }
  pbs_init(&g_pbs, cfg.pbs_host, cfg.pbs_port, on_pbs_data, on_pbs_cut, on_pbs_log, NULL);
  const int keyframe_ms = cfg.keyframe_ms;
  char stop_file[sizeof cfg.stop_file];
  memcpy(stop_file, cfg.stop_file, sizeof stop_file);
  config_wipe(&cfg);                              /* l'émetteur garde sa propre copie */

  uint64_t last_kf = 0, last_check = 0, last_stats = plat_now_us();
  while (!g_stop) {
    int streaming = pbs_poll(&g_pbs, 2);
    emitter_tick(&g_em, 0);
    uint64_t now = plat_now_us();
    int want = emitter_wants_keyframe(&g_em);
    if (streaming && g_em.connected &&
        (want || now - last_kf >= (uint64_t)keyframe_ms * 1000u)) {
      pbs_request_keyframe(&g_pbs, 300);
      last_kf = plat_now_us();
    } else if (want) {
      g_em.want_keyframe = 1;                     /* redemandée dès que PBS répond */
    }
    if (now - last_check >= 1000000u) {
      last_check = now;
      if (stop_file[0] && file_exists(stop_file)) { logm("fichier d'arrêt trouvé"); break; }
    }
    if (now - last_stats >= 60000000u) { last_stats = now; stats("bilan"); }
  }
  logm("arrêt demandé : fermeture de la session SRT");
  emitter_stop(&g_em);
  pbs_close(&g_pbs);
  stats("fin");
  if (stop_file[0]) remove(stop_file);
  if (g_logf) fclose(g_logf);
  return 0;
}

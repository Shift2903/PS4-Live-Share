/* PS4 Live Share — émetteur : chaîne complète et reconnexion. Voir emitter.h. */
#include "emitter.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static const unsigned kBackoffS[] = {1, 2, 4, 8, 10};

static void logf_(emitter *e, const char *fmt, ...) {
  if (!e->log) return;
  char msg[300];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(msg, sizeof msg, fmt, ap);
  va_end(ap);
  e->log(e->log_user, msg);
}

static void schedule_retry(emitter *e) {
  unsigned n = sizeof kBackoffS / sizeof kBackoffS[0];
  unsigned delay = kBackoffS[e->attempt < (int)n ? e->attempt : (int)n - 1];
  e->attempt++;
  e->next_try_us = plat_now_us() + (uint64_t)delay * 1000000u;
  logf_(e, "nouvel essai dans %u s", delay);
}

static void drop_connection(emitter *e, int status) {
  if (!e->connected) return;
  logf_(e, "coupure : %s (envoyés %llu, retransmis %llu)", srt_status_text(status),
        (unsigned long long)e->srt.sent, (unsigned long long)e->srt.retransmitted);
  srt_close(&e->srt);
  e->connected = 0;
  e->disconnects++;
  e->last_error = status;
  e->group_len = 0;
  e->attempt = 0;
  schedule_retry(e);
}

static void flush_group(emitter *e) {
  if (!e->group_len) return;
  if (e->connected) {
    int rc = srt_send(&e->srt, e->group, e->group_len);
    if (rc) drop_connection(e, rc);
  }
  e->group_len = 0;
}

static void on_ts(void *user, const uint8_t pkt[TS_PACKET]) {
  emitter *e = user;
  memcpy(e->group + e->group_len, pkt, TS_PACKET);
  e->group_len += TS_PACKET;
  if (e->group_len == SRT_MAX_PAYLOAD) flush_group(e);
}

static void on_au(void *user, const h264_au *au) {
  emitter *e = user;
  if (au->has_b) {
    e->b_frames++;
    if (!e->warned_b) { e->warned_b = 1; logf_(e, "attention : la source contient des images B (interdites par la spec)"); }
  }
  if (au->idr && e->h264.info.valid &&
      (e->h264.info.width != e->src_width || e->h264.info.height != e->src_height)) {
    e->src_width = e->h264.info.width;
    e->src_height = e->h264.info.height;
    logf_(e, "source : %dx%d, profil %d, niveau %d.%d%s", e->src_width, e->src_height,
          e->h264.info.profile_idc, e->h264.info.level_idc / 10, e->h264.info.level_idc % 10,
          (e->src_width == 1280 && e->src_height == 720) ? "" : " (la spec demande 1280x720)");
  }
  if (!e->connected || (e->wait_idr && !au->idr)) { e->frames_dropped++; return; }
  e->wait_idr = 0;
  /* Horodatage : la source sort du 60 i/s (SPEC §2). On cale chaque image sur la grille
   * de 1500 tops à 90 kHz la plus proche de l'heure d'arrivée, et on avance toujours
   * d'au moins une image : PTS (= DTS, sans images B) strictement croissante même si deux
   * images arrivent collées (rafale réseau), et sans dérive par rapport à l'horloge. */
  uint64_t now = plat_now_us();
  if (!e->pts_base_us) e->pts_base_us = now;
  uint64_t slot = ((now - e->pts_base_us) * 60u + 500000u) / 1000000u;
  if (e->frames_sent && slot <= e->last_slot) slot = e->last_slot + 1;
  e->last_slot = slot;
  uint64_t pts = 90000u + slot * 1500u;
  ts_mux_write_au(&e->mux, au->data, au->len, pts, au->idr);
  flush_group(e);          /* fin d'image : on n'attend pas l'image suivante */
  e->frames_sent++;
  if (au->idr) e->idrs_sent++;
}

int emitter_init(emitter *e, const emitter_config *cfg, emitter_log_fn log, void *user) {
  memset(e, 0, sizeof *e);
  e->cfg = *cfg;
  e->log = log;
  e->log_user = user;
  e->srt.sock = PLAT_BAD_SOCK;
  h264_asm_init(&e->h264, on_au, e);
  ts_mux_init(&e->mux, on_ts, e);
  e->next_try_us = 0;   /* premier essai tout de suite */
  if (crypto_selftest()) {
    logf_(e, "auto-test du chiffrement en échec : émission refusée");
    return -1;
  }
  return 0;
}

void emitter_push(emitter *e, const uint8_t *data, size_t len) { h264_asm_push(&e->h264, data, len); }

void emitter_tick(emitter *e, int wait_ms) {
  if (e->connected) {
    int rc = srt_poll(&e->srt, wait_ms);
    if (rc) drop_connection(e, rc);
    return;
  }
  if (plat_now_us() < e->next_try_us) {
    if (wait_ms > 0) plat_sleep_us((uint64_t)wait_ms * 1000u);
    return;
  }
  srt_config sc = {e->cfg.server_host, (uint16_t)e->cfg.server_port, e->cfg.streamid,
                   e->cfg.srt_passphrase, e->cfg.key_len, e->cfg.latency_ms, 3000};
  char err[200];
  logf_(e, "connexion SRT à %s:%d…", e->cfg.server_host, e->cfg.server_port);
  int rc = srt_connect(&e->srt, &sc, err, sizeof err);
  if (rc) {
    e->last_error = rc;
    logf_(e, "échec : %s", err);
    schedule_retry(e);
    return;
  }
  logf_(e, "connecté (chiffrement AES-%d)", e->cfg.key_len * 8);
  e->connected = 1;
  e->connects++;
  e->attempt = 0;
  e->wait_idr = 1;
  e->want_keyframe = 1;
  e->mux.tables_sent = 0;
}

int emitter_wants_keyframe(emitter *e) {
  int w = e->want_keyframe;
  e->want_keyframe = 0;
  return w;
}

void emitter_source_reset(emitter *e) {
  h264_asm_reset(&e->h264);
  e->wait_idr = 1;
  e->want_keyframe = 1;
}

void emitter_stop(emitter *e) {
  if (e->connected) srt_close(&e->srt);
  e->connected = 0;
  config_wipe(&e->cfg);
}

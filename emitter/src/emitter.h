/* PS4 Live Share — émetteur : chaîne complète H.264 -> MPEG-TS -> SRT, avec reconnexion.
 *
 * On lui pousse des octets H.264 Annex B (n'importe quel découpage) ; il assemble les
 * images, les multiplexe, groupe les paquets TS par 7 (1316 octets) et les envoie.
 * Reconnexion (docs/SPEC-SOURCE.md §3) : nouvel essai après 1, 2, 4, 8 puis 10 s, et
 * ensuite toutes les 10 s, sans fin. Après chaque (re)connexion, rien n'est envoyé avant
 * le prochain IDR ; emitter_wants_keyframe() dit à l'appelant d'en demander un à PBS. */
#pragma once
#include <stdint.h>

#include "config.h"
#include "h264.h"
#include "srt.h"
#include "tsmux.h"

typedef void (*emitter_log_fn)(void *user, const char *msg);

typedef struct {
  emitter_config cfg;
  srt_conn srt;
  h264_assembler h264;
  ts_mux mux;
  uint8_t group[SRT_MAX_PAYLOAD];
  size_t group_len;
  int connected, wait_idr, want_keyframe;
  int attempt;               /* échecs consécutifs */
  uint64_t next_try_us;
  uint64_t pts_base_us, last_slot;   /* PTS = 90000 + last_slot * 1500 */
  uint64_t frames_sent, frames_dropped, idrs_sent, connects, disconnects, b_frames;
  int last_error;
  int src_width, src_height;          /* dernière définition annoncée par le SPS */
  int warned_b;
  emitter_log_fn log;
  void *log_user;
} emitter;

/* 0 = OK ; -1 si l'auto-test du chiffrement échoue (rien ne doit alors être émis). */
int emitter_init(emitter *e, const emitter_config *cfg, emitter_log_fn log, void *user);
void emitter_push(emitter *e, const uint8_t *data, size_t len);
/* À appeler souvent (au moins toutes les 50 ms) : ACK/NAK, keepalive, reconnexion. */
void emitter_tick(emitter *e, int wait_ms);
int emitter_wants_keyframe(emitter *e);   /* vrai une fois par demande */
/* La source a été coupée (PBS fermé ou relancé) : oublier l'image en cours, repartir sur
 * le prochain IDR et demander une image clé. */
void emitter_source_reset(emitter *e);
void emitter_stop(emitter *e);

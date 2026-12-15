/* PS4 Live Share — émetteur : lecteur du flux local de PBS-Payload.
 *
 * PBS-Payload (seregonwar, GPL-3.0-or-later) tourne tel quel sur la console ; on ne le
 * modifie pas, on lit seulement son interface HTTP locale (payload/src/common/http/server.c) :
 *   GET  /video.h264      -> 200, H.264 Annex B sans longueur, « Connection: close »,
 *                            commence sur un IDR, SPS/PPS devant chaque IDR ;
 *                            PBS ferme quand l'encodeur redémarre ou si le lecteur traîne ;
 *                            503 Busy si ses 8 places de lecteur sont prises.
 *   POST /video/keyframe  -> {} ; demande un IDR à l'encodeur.
 *   Port 7520, ou l'un des 9 suivants si 7520 était pris au démarrage de PBS.
 *
 * Fonctionnement : un seul fil, sans allocation. pbs_poll() lit ce qui est arrivé et le
 * passe au rappel ; si la lecture s'arrête (fermeture, erreur, 503), il se reconnecte
 * seul après 0,25, 0,5, 1 puis 2 s, en essayant les 10 ports, et signale la coupure par
 * le rappel de discontinuité (l'image en cours doit être oubliée). */
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "plat.h"

#define PBS_PORT_SCAN 10

typedef void (*pbs_data_fn)(void *user, const uint8_t *data, size_t len);
typedef void (*pbs_event_fn)(void *user, const char *msg);

enum { PBS_IDLE, PBS_HEADER, PBS_STREAM };

typedef struct {
  char host[64];
  int base_port, port;            /* port de base (réglage) et port qui a répondu */
  plat_sock sock;
  int state;
  char hdr[2048];
  size_t hdr_len;
  uint8_t buf[65536];
  int attempt;
  uint64_t next_try_us, last_data_us;
  int stall_ms;                   /* aucun octet pendant ce délai : on relance */
  pbs_data_fn on_data;
  pbs_event_fn on_discontinuity, on_log;
  void *user;
  /* compteurs */
  uint64_t bytes, streams, busy, errors, keyframe_ok, keyframe_fail, stalls;
} pbs_reader;

void pbs_init(pbs_reader *r, const char *host, int port, pbs_data_fn on_data,
              pbs_event_fn on_discontinuity, pbs_event_fn on_log, void *user);
/* Lit pendant au plus wait_ms. Se reconnecte si besoin. 1 = en lecture, 0 = pas encore. */
int pbs_poll(pbs_reader *r, int wait_ms);
/* POST /video/keyframe sur le port qui a répondu (délai court : PBS est local). 0 = OK. */
int pbs_request_keyframe(pbs_reader *r, int timeout_ms);
void pbs_close(pbs_reader *r);

/* PS4 Live Share — émetteur : réglages lus dans un fichier « clé=valeur ».
 *
 * Les secrets (PUBLISH_PASS, SRT_PASSPHRASE) ne sont jamais dans le code : ils sont lus
 * dans ce fichier, déposé à la main sur la console (ex. /data/ps4-live-share/config.ini)
 * ou passé aux tests sur le PC. Les noms de clés reprennent ceux de secrets.txt.
 *
 *   SERVER_HOST=stream.ondewave.fr
 *   SERVER_PORT=8890
 *   PUBLISH_PASS=...
 *   SRT_PASSPHRASE=...
 *   SRT_KEY_LEN=16          (facultatif : 16, 24 ou 32)
 *   SRT_LATENCY_MS=200      (facultatif)
 *   PBS_PORT=7520           (facultatif ; les 9 ports suivants sont aussi essayés)
 *   PBS_HOST=127.0.0.1      (facultatif ; autre valeur seulement pour les tests sur le PC)
 *   KEYFRAME_MS=1000        (facultatif : image clé demandée à PBS toutes les N ms, 250 à 2000)
 *   LOG_FILE=/data/ps4-live-share/emitter.log   (facultatif ; jamais de secret dedans)
 *   STOP_FILE=/data/ps4-live-share/stop         (facultatif ; créer ce fichier arrête l'émetteur) */
#pragma once
#include <stddef.h>

typedef struct {
  char server_host[128];
  int server_port;
  char publish_pass[128];
  char srt_passphrase[96];
  int key_len;
  int latency_ms;
  int pbs_port;
  char pbs_host[64];
  int keyframe_ms;
  char log_file[192];
  char stop_file[192];
  char streamid[200];        /* publish:live:ps4:<PUBLISH_PASS>, construit au chargement */
} emitter_config;

/* 0 = OK. err : message lisible, sans aucune valeur secrète. */
int config_load(const char *path, emitter_config *cfg, char *err, size_t errlen);
void config_wipe(emitter_config *cfg);

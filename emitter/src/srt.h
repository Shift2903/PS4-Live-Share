/* PS4 Live Share — émetteur : appelant SRT minimal, chiffré, mode « live ».
 *
 * Juste ce qu'il faut pour publier vers MediaMTX (docs/SPEC-SOURCE.md §1) :
 *   - poignée de main SRT v5 (induction puis conclusion) avec HSREQ, KMREQ et streamid ;
 *   - chiffrement obligatoire : AES-CTR, clé de session aléatoire emballée (RFC 3394)
 *     par une clé dérivée de la passphrase (PBKDF2-HMAC-SHA1, 2048 tours) ;
 *   - envoi de paquets de données (≤ 1316 octets), ACKACK en réponse aux ACK,
 *     retransmission sur NAK, keepalive, fin de session propre ;
 *   - détection de coupure : rien reçu du serveur pendant SRT_PEER_IDLE_US.
 * Format relevé sur une session réelle ffmpeg/libsrt -> MediaMTX 1.9.3 et sur le
 * brouillon IETF draft-sharabayko-srt. Pas de renouvellement de clé : à 10 Mb/s la
 * limite de 2^25 paquets d'une clé est atteinte après ~9 h ; la session se reconnecte
 * avant (SRT_MAX_PACKETS_PER_KEY). */
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "crypto.h"
#include "plat.h"

#define SRT_MAX_PAYLOAD 1316
#define SRT_HDR 16
#define SRT_REXMIT_SLOTS 4096          /* ~4 s à 10 Mb/s */
/* 3 s sans nouvelles du serveur = coupure. MediaMTX (gosrt) ferme de son côté une session
 * muette depuis ~2 s (SPEC-SOURCE §3, relevé en test) : attendre plus ne ferait qu'allonger
 * le trou d'image après une micro-coupure. En marche normale le serveur envoie un ACK
 * toutes les 10 ms. */
#define SRT_PEER_IDLE_US 3000000u
#define SRT_MAX_PACKETS_PER_KEY (1u << 25)

typedef struct {
  const char *host;
  uint16_t port;
  const char *streamid;      /* publish:live:ps4:<PUBLISH_PASS> */
  const char *passphrase;    /* 10 à 79 caractères ; obligatoire */
  int key_len;               /* 16, 24 ou 32 octets (AES-128/192/256) */
  int latency_ms;            /* 200 conseillé */
  int timeout_ms;            /* délai de la poignée de main */
} srt_config;

typedef enum {
  SRT_OK = 0,
  SRT_ERR_NETWORK = -1,      /* DNS, socket, serveur muet */
  SRT_ERR_REJECTED = -2,     /* le serveur refuse (identifiants, déjà publié…) */
  SRT_ERR_BADSECRET = -3,    /* passphrase refusée par le serveur */
  SRT_ERR_PEER_CLOSED = -4,  /* le serveur a fermé la session */
  SRT_ERR_CONFIG = -5,
  SRT_ERR_REKEY = -6,        /* 2^25 paquets avec la même clé : reconnexion pour en changer */
} srt_status;

typedef struct {
  uint8_t pkt[SRT_HDR + SRT_MAX_PAYLOAD];
  uint16_t len;
  uint32_t seq;
  uint64_t sent_us;
  int used;
} srt_slot;

typedef struct {
  plat_sock sock;
  uint32_t peer_ip;          /* ordre réseau */
  uint32_t my_id, peer_id;
  uint32_t next_seq, msgno;
  uint64_t start_us, last_rx_us, last_tx_us;
  int latency_ms;
  aes_ctx sek;
  uint8_t salt[16];
  int connected;
  srt_slot slots[SRT_REXMIT_SLOTS];
  /* statistiques */
  uint64_t sent, retransmitted, acks, naks, lost_unrecoverable, bytes, send_full;
  int reject_code;           /* code de refus SRT reçu (1000+), 0 sinon */
} srt_conn;

const char *srt_status_text(int status);

/* Connexion complète (bloquante, au plus cfg->timeout_ms). err : message lisible,
 * jamais la passphrase ni le streamid. */
int srt_connect(srt_conn *c, const srt_config *cfg, char *err, size_t errlen);

/* Chiffre et envoie une charge utile (≤ 1316 octets, en pratique 1 à 7 paquets TS). */
int srt_send(srt_conn *c, const uint8_t *payload, size_t len);

/* Traite ce que le serveur a envoyé (ACK, NAK, keepalive, fin), attend au plus wait_ms.
 * Renvoie SRT_OK ou une erreur qui impose de se reconnecter. */
int srt_poll(srt_conn *c, int wait_ms);

void srt_close(srt_conn *c);   /* envoie la fin de session puis ferme */

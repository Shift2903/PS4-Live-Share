/* PS4 Live Share — émetteur : appelant SRT. Voir srt.h. */
#include "srt.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum {
  CTL_HANDSHAKE = 0, CTL_KEEPALIVE = 1, CTL_ACK = 2, CTL_NAK = 3, CTL_SHUTDOWN = 5, CTL_ACKACK = 6,
  HS_INDUCTION = 1, HS_CONCLUSION = -1,
  EXT_HSREQ = 1, EXT_HSRSP = 2, EXT_KMREQ = 3, EXT_KMRSP = 4, EXT_SID = 5,
  HS_EXT_HSREQ = 1, HS_EXT_KMREQ = 2, HS_EXT_CONFIG = 4,
  HS_MAGIC = 0x4a17,
  SRT_VERSION = 0x010501,          /* 1.5.1 */
  /* TSBPDSND | TSBPDRCV | CRYPT | TLPKTDROP | PERIODICNAK | REXMITFLG */
  SRT_FLAGS = 0x01 | 0x02 | 0x04 | 0x08 | 0x10 | 0x20,
  KM_S_BADSECRET = 4,
};

static void put32(uint8_t *p, uint32_t v) {
  p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v;
}
static uint32_t get32(const uint8_t *p) {
  return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

const char *srt_status_text(int s) {
  switch (s) {
    case SRT_OK: return "OK";
    case SRT_ERR_NETWORK: return "réseau ou serveur injoignable";
    case SRT_ERR_REJECTED: return "connexion refusée par le serveur";
    case SRT_ERR_BADSECRET: return "passphrase refusée";
    case SRT_ERR_PEER_CLOSED: return "session fermée par le serveur";
    case SRT_ERR_CONFIG: return "réglages invalides";
    case SRT_ERR_REKEY: return "clé usée : nouvelle session pour une nouvelle clé";
    default: return "erreur inconnue";
  }
}

static uint32_t now_ts(const srt_conn *c) { return (uint32_t)(plat_now_us() - c->start_us); }

static int send_ctl(srt_conn *c, int type, uint32_t info, const uint8_t *body, size_t body_len) {
  uint8_t p[SRT_HDR + 64];
  if (body_len > 64) return -1;
  put32(p, 0x80000000u | ((uint32_t)type << 16));
  put32(p + 4, info);
  put32(p + 8, now_ts(c));
  put32(p + 12, c->peer_id);
  if (body_len) memcpy(p + SRT_HDR, body, body_len);
  c->last_tx_us = plat_now_us();
  return plat_send(c->sock, p, SRT_HDR + body_len);
}

/* ---------------------------------------------------------------- poignée de main */
typedef struct {
  uint8_t buf[1024];   /* en-têtes 64 + HSREQ 16 + streamid 4+512 + KM 4+72 = 672 au plus */
  size_t len;
} hs_packet;

static void hs_header(srt_conn *c, hs_packet *h, uint32_t version, uint16_t enc, uint16_t ext,
                      int32_t type, uint32_t cookie) {
  uint8_t *p = h->buf;
  memset(p, 0, 64);
  put32(p, 0x80000000u);                 /* contrôle, type 0 = handshake */
  put32(p + 8, now_ts(c));
  put32(p + 12, 0);                      /* destination : 0 pendant la poignée de main */
  p += SRT_HDR;
  put32(p, version);
  put32(p + 4, ((uint32_t)enc << 16) | ext);
  put32(p + 8, c->next_seq);
  put32(p + 12, 1500);                   /* MTU */
  put32(p + 16, 8192);                   /* fenêtre */
  put32(p + 20, (uint32_t)type);
  put32(p + 24, c->my_id);
  put32(p + 28, cookie);
  /* Adresse du pair : IPv4 en mot petit-boutiste, comme libsrt (relevé sur une session réelle) */
  uint32_t ip = c->peer_ip;              /* ordre réseau : a.b.c.d en mémoire */
  memcpy(p + 32, &ip, 4);
  {
    uint8_t t = p[32]; p[32] = p[35]; p[35] = t;
    t = p[33]; p[33] = p[34]; p[34] = t;
  }
  h->len = SRT_HDR + 48;
}

static int hs_ext(hs_packet *h, uint16_t type, const uint8_t *data, size_t words) {
  if (h->len + 4 + words * 4 > sizeof h->buf) return -1;
  uint8_t *p = h->buf + h->len;
  put32(p, ((uint32_t)type << 16) | (uint32_t)words);
  memcpy(p + 4, data, words * 4);
  h->len += 4 + words * 4;
  return 0;
}

/* Attend une réponse de poignée de main du type attendu. Pendant la conclusion, une
 * réponse d'induction en double (paquet retardé ou renvoyé) est ignorée ; un code de
 * refus (≥ 1000) est rendu tel quel. */
static int wait_handshake(srt_conn *c, hs_packet *out, int timeout_ms, int resend_ms,
                          const hs_packet *req, int32_t expect) {
  uint64_t deadline = plat_now_us() + (uint64_t)timeout_ms * 1000u;
  uint64_t next_send = 0;
  while (plat_now_us() < deadline) {
    if (plat_now_us() >= next_send) {
      if (plat_send(c->sock, req->buf, req->len) < 0) return SRT_ERR_NETWORK;
      next_send = plat_now_us() + (uint64_t)resend_ms * 1000u;
    }
    int n = plat_recv_dgram(c->sock, out->buf, sizeof out->buf, 50);
    if (n < 0) return SRT_ERR_NETWORK;
    if (n >= SRT_HDR + 48 && (out->buf[0] & 0x80) && (get32(out->buf) & 0x7fff0000u) == 0) {
      int32_t type = (int32_t)get32(out->buf + SRT_HDR + 20);
      if (type == expect || type >= 1000) {
        out->len = (size_t)n;
        return SRT_OK;
      }
    }
  }
  return SRT_ERR_NETWORK;
}

int srt_connect(srt_conn *c, const srt_config *cfg, char *err, size_t errlen) {
  memset(c, 0, sizeof *c);
  c->sock = PLAT_BAD_SOCK;
  size_t plen = cfg->passphrase ? strlen(cfg->passphrase) : 0;
  size_t sid_len = cfg->streamid ? strlen(cfg->streamid) : 0;
  if (plen < 10 || plen > 79) { snprintf(err, errlen, "passphrase absente ou hors de 10 à 79 caractères"); return SRT_ERR_CONFIG; }
  if (cfg->key_len != 16 && cfg->key_len != 24 && cfg->key_len != 32) { snprintf(err, errlen, "longueur de clé invalide"); return SRT_ERR_CONFIG; }
  if (sid_len == 0 || sid_len > 512) { snprintf(err, errlen, "streamid absent ou trop long"); return SRT_ERR_CONFIG; }
  uint8_t passkey[32], sek[32], wrapped[40], km[16 + 16 + 40], sid[516];
  hs_packet req, resp;
  aes_ctx kek;
  int rc;

  c->sock = plat_udp_connect(cfg->host, cfg->port, &c->peer_ip, err, errlen);
  if (c->sock == PLAT_BAD_SOCK) return SRT_ERR_NETWORK;
  c->start_us = plat_now_us();
  /* L'horodatage part de 0 à la création de la connexion, comme libsrt : MediaMTX (gosrt)
   * prend celui de la poignée de main comme base de temps. Il déborde après 71,6 min ;
   * le récepteur gère ce passage (vérifié : tests/test_srt_long.py). */
  c->latency_ms = cfg->latency_ms;
  uint8_t rnd[8];
  if (plat_random(rnd, sizeof rnd)) {
    snprintf(err, errlen, "pas de source de hasard");
    plat_close(c->sock);
    c->sock = PLAT_BAD_SOCK;
    return SRT_ERR_CONFIG;
  }
  c->my_id = get32(rnd) & 0x3fffffffu;
  if (!c->my_id) c->my_id = 1;
  c->next_seq = get32(rnd + 4) & 0x7fffffffu;
#ifdef SRT_TEST_HOOKS
  /* Tests seulement : faire passer le numéro de paquet par 2^31 - 1 puis 0. */
  if (getenv("SRT_TEST_FIRST_SEQ")) c->next_seq = (uint32_t)strtoul(getenv("SRT_TEST_FIRST_SEQ"), NULL, 10) & 0x7fffffffu;
#endif
  c->msgno = 1;

  /* 1. Induction */
  hs_header(c, &req, 4, 0, 2, HS_INDUCTION, 0);
  rc = wait_handshake(c, &resp, cfg->timeout_ms, 250, &req, HS_INDUCTION);
  if (rc) { snprintf(err, errlen, "aucune réponse SRT de %s:%u", cfg->host, cfg->port); goto fail; }
  const uint8_t *r = resp.buf + SRT_HDR;
  if (get32(r) != 5 || (get32(r + 4) & 0xffff) != HS_MAGIC || (int32_t)get32(r + 20) != HS_INDUCTION) {
    snprintf(err, errlen, "réponse d'induction inattendue (version %u)", get32(r));
    rc = SRT_ERR_REJECTED;
    goto fail;
  }
  uint32_t cookie = get32(r + 28);

  /* 2. Conclusion avec HSREQ, KMREQ et streamid */
  if (plat_random(c->salt, 16) || plat_random(sek, (size_t)cfg->key_len)) {
    snprintf(err, errlen, "pas de source de hasard"); rc = SRT_ERR_CONFIG; goto fail;
  }
  /* Comme libsrt : PBKDF2 sur les 8 derniers octets du sel, 2048 tours */
  if (pbkdf2_hmac_sha1((const uint8_t *)cfg->passphrase, plen, c->salt + 8, 8, 2048, passkey,
                       (size_t)cfg->key_len)) {
    snprintf(err, errlen, "dérivation de clé impossible"); rc = SRT_ERR_CONFIG; goto fail;
  }
  aes_init(&kek, passkey, (size_t)cfg->key_len);
  aes_key_wrap(&kek, sek, (size_t)cfg->key_len, wrapped);
  aes_init(&c->sek, sek, (size_t)cfg->key_len);
  crypto_wipe(passkey, sizeof passkey);
  crypto_wipe(sek, sizeof sek);
  crypto_wipe(&kek, sizeof kek);

  size_t km_len = 16 + 16 + (size_t)cfg->key_len + 8;
  memset(km, 0, sizeof km);
  km[0] = 0x12;                          /* S=0, V=1, PT=2 (KM) */
  km[1] = 0x20; km[2] = 0x29;            /* signature « HAI » */
  km[3] = 0x01;                          /* KK = clé paire */
  km[8] = 2;                             /* AES-CTR */
  km[10] = 2;                            /* SE = MPEG-TS / SRT */
  km[14] = 16 / 4;                       /* sel de 16 octets */
  km[15] = (uint8_t)(cfg->key_len / 4);
  memcpy(km + 16, c->salt, 16);
  memcpy(km + 32, wrapped, (size_t)cfg->key_len + 8);

  uint8_t hsreq[12];
  put32(hsreq, SRT_VERSION);
  put32(hsreq + 4, SRT_FLAGS);
  put32(hsreq + 8, ((uint32_t)cfg->latency_ms << 16) | (uint32_t)cfg->latency_ms);

  /* streamid : complété par des zéros, octets inversés dans chaque mot de 32 bits */
  memset(sid, 0, sizeof sid);
  size_t sid_words = (sid_len + 3) / 4;
  for (size_t i = 0; i < sid_len; ++i) sid[(i & ~(size_t)3) + 3 - (i & 3)] = (uint8_t)cfg->streamid[i];

  /* Champ « chiffrement » = taille de clé annoncée (2/3/4 = AES-128/192/256). Sans lui,
   * MediaMTX suppose AES-128 et ignore en silence une clé plus longue (relevé en test). */
  hs_header(c, &req, 5, (uint16_t)(cfg->key_len / 8), HS_EXT_HSREQ | HS_EXT_KMREQ | HS_EXT_CONFIG,
            HS_CONCLUSION, cookie);
  if (hs_ext(&req, EXT_HSREQ, hsreq, 3) || hs_ext(&req, EXT_SID, sid, sid_words) ||
      hs_ext(&req, EXT_KMREQ, km, km_len / 4)) {
    snprintf(err, errlen, "poignée de main trop grande");
    rc = SRT_ERR_CONFIG;
    goto fail;
  }

  rc = wait_handshake(c, &resp, cfg->timeout_ms, 250, &req, HS_CONCLUSION);
  crypto_wipe(req.buf, sizeof req.buf);
  if (rc) { snprintf(err, errlen, "pas de réponse à la conclusion SRT"); goto fail; }
  r = resp.buf + SRT_HDR;
  int32_t type = (int32_t)get32(r + 20);
  if (type != HS_CONCLUSION) {
    c->reject_code = (int)type;
    /* 1000 + code : SRT_REJ_BADSECRET (10) ou les codes 1400+ de MediaMTX (auth) */
    rc = (type == 1010) ? SRT_ERR_BADSECRET : SRT_ERR_REJECTED;
    /* MediaMTX 1.9.3 répond 1002 aussi bien pour une mauvaise passphrase que pour un
     * mauvais mot de passe de publication (relevé en test, comme libsrt/ffmpeg). */
    snprintf(err, errlen, "refus du serveur (code SRT %d) : vérifier SRT_PASSPHRASE et PUBLISH_PASS",
             (int)type);
    goto fail;
  }
  c->peer_id = get32(r + 24);
  /* Extensions de la réponse : KMRSP doit renvoyer notre clé (sinon : état d'erreur) */
  int km_ok = 0;
  for (size_t i = SRT_HDR + 48; i + 4 <= resp.len;) {
    uint32_t h = get32(resp.buf + i);
    size_t words = h & 0xffff, et = h >> 16;
    if (i + 4 + words * 4 > resp.len) break;
    if (et == EXT_KMRSP) {
      if (words == 1) {
        rc = get32(resp.buf + i + 4) == KM_S_BADSECRET ? SRT_ERR_BADSECRET : SRT_ERR_REJECTED;
        snprintf(err, errlen, "chiffrement refusé (état KM %u)", get32(resp.buf + i + 4));
        goto fail;
      }
      km_ok = words * 4 == km_len && memcmp(resp.buf + i + 4, km, km_len) == 0;
    }
    i += 4 + words * 4;
  }
  if (!km_ok) { snprintf(err, errlen, "le serveur n'a pas confirmé le chiffrement"); rc = SRT_ERR_BADSECRET; goto fail; }
  c->connected = 1;
  c->last_rx_us = c->last_tx_us = plat_now_us();
  rc = SRT_OK;
  goto wipe;

fail:
  crypto_wipe(&c->sek, sizeof c->sek);
  plat_close(c->sock);
  c->sock = PLAT_BAD_SOCK;
wipe:
  /* Rien de la poignée de main ne reste en mémoire (clés, streamid, KM). */
  crypto_wipe(passkey, sizeof passkey);
  crypto_wipe(sek, sizeof sek);
  crypto_wipe(wrapped, sizeof wrapped);
  crypto_wipe(km, sizeof km);
  crypto_wipe(sid, sizeof sid);
  crypto_wipe(&kek, sizeof kek);
  crypto_wipe(req.buf, sizeof req.buf);
  return rc;
}

/* ---------------------------------------------------------------- données */
int srt_send(srt_conn *c, const uint8_t *payload, size_t len) {
  if (!c->connected) return SRT_ERR_NETWORK;
  if (len == 0 || len > SRT_MAX_PAYLOAD) return SRT_ERR_CONFIG;
  if (c->sent >= SRT_MAX_PACKETS_PER_KEY) return SRT_ERR_REKEY;   /* reconnexion = nouvelle clé */
  uint32_t seq = c->next_seq;
  c->next_seq = (c->next_seq + 1) & 0x7fffffffu;
  srt_slot *s = &c->slots[seq % SRT_REXMIT_SLOTS];
  uint8_t *p = s->pkt;
  put32(p, seq);
  /* PP=11 (paquet seul), O=1 (dans l'ordre), KK=01 (clé paire), R=0, numéro de message */
  put32(p + 4, 0xe8000000u | (c->msgno & 0x03ffffffu));
  c->msgno = (c->msgno + 1) & 0x03ffffffu;
  if (!c->msgno) c->msgno = 1;
  put32(p + 8, now_ts(c));
  put32(p + 12, c->peer_id);
  memcpy(p + SRT_HDR, payload, len);
  /* IV = sel[0..13] XOR (numéro de paquet aux octets 10..13), compteur de bloc à 0 */
  uint8_t iv[16] = {0};
  put32(iv + 10, seq);
  for (int i = 0; i < 14; ++i) iv[i] ^= c->salt[i];
  aes_ctr_srt(&c->sek, iv, p + SRT_HDR, len);
  s->len = (uint16_t)(SRT_HDR + len);
  s->seq = seq;
  s->sent_us = plat_now_us();
  s->used = 1;
  c->last_tx_us = s->sent_us;
  c->sent++;
  c->bytes += len;
  int n = plat_send(c->sock, p, s->len);
  if (n == 0) c->send_full++;           /* tampon plein : le serveur le réclamera par NAK */
  return n < 0 ? SRT_ERR_NETWORK : SRT_OK;
}

static void retransmit(srt_conn *c, uint32_t seq) {
  srt_slot *s = &c->slots[seq % SRT_REXMIT_SLOTS];
  uint64_t max_age = (uint64_t)(c->latency_ms + 1000) * 1000u;
  if (!s->used || s->seq != seq || plat_now_us() - s->sent_us > max_age) {
    c->lost_unrecoverable++;           /* trop vieux : le serveur le sautera (TLPKTDROP) */
    return;
  }
  s->pkt[4] |= 0x04;                    /* R : retransmis */
  plat_send(c->sock, s->pkt, s->len);
  c->retransmitted++;
}

int srt_poll(srt_conn *c, int wait_ms) {
  if (!c->connected) return SRT_ERR_NETWORK;
  uint8_t p[1500];
  int first = 1;
  for (;;) {
    int n = plat_recv_dgram(c->sock, p, sizeof p, first ? wait_ms : 0);
    first = 0;
    if (n < 0) return SRT_ERR_NETWORK;
    if (n == 0) break;
    if (n < SRT_HDR) continue;
    c->last_rx_us = plat_now_us();
    if (!(p[0] & 0x80)) continue;       /* données : un appelant n'en reçoit pas */
    int type = (int)((get32(p) >> 16) & 0x7fff);
    switch (type) {
      case CTL_ACK: {
        c->acks++;
        uint32_t ack_no = get32(p + 4);
        if (ack_no) {                   /* 0 = « light ACK », sans réponse attendue */
          uint8_t body[4] = {0};
          send_ctl(c, CTL_ACKACK, ack_no, body, 4);
        }
        break;
      }
      case CTL_NAK: {
        c->naks++;
        for (int i = SRT_HDR; i + 4 <= n; i += 4) {
          uint32_t v = get32(p + i);
          if ((v & 0x80000000u) && i + 8 <= n) {
            uint32_t a = v & 0x7fffffffu, b = get32(p + i + 4) & 0x7fffffffu;
            for (uint32_t s = a, k = 0; k < SRT_REXMIT_SLOTS; s = (s + 1) & 0x7fffffffu, ++k) {
              retransmit(c, s);
              if (s == b) break;
            }
            i += 4;
          } else {
            retransmit(c, v & 0x7fffffffu);
          }
        }
        break;
      }
      case CTL_SHUTDOWN:
        c->connected = 0;
        return SRT_ERR_PEER_CLOSED;
      default:                          /* keepalive et autres : seule la date compte */
        break;
    }
  }
  uint64_t now = plat_now_us();
  if (now - c->last_rx_us > SRT_PEER_IDLE_US) return SRT_ERR_NETWORK;
  if (now - c->last_tx_us > 1000000u) send_ctl(c, CTL_KEEPALIVE, 0, NULL, 0);
  return SRT_OK;
}

void srt_close(srt_conn *c) {
  if (c->sock != PLAT_BAD_SOCK) {
    if (c->connected) {
      uint8_t body[4] = {0};
      send_ctl(c, CTL_SHUTDOWN, 0, body, 4);
    }
    plat_close(c->sock);
  }
  c->sock = PLAT_BAD_SOCK;
  c->connected = 0;
  crypto_wipe(&c->sek, sizeof c->sek);
  crypto_wipe(c->salt, sizeof c->salt);
}

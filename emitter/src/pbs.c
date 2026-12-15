/* PS4 Live Share — émetteur : lecteur du flux local de PBS-Payload. Voir pbs.h. */
#include "pbs.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const unsigned kRetryMs[] = {250, 500, 1000, 2000};

static void logf_(pbs_reader *r, const char *fmt, ...) {
  if (!r->on_log) return;
  char msg[240];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(msg, sizeof msg, fmt, ap);
  va_end(ap);
  r->on_log(r->user, msg);
}

void pbs_init(pbs_reader *r, const char *host, int port, pbs_data_fn on_data,
              pbs_event_fn on_discontinuity, pbs_event_fn on_log, void *user) {
  memset(r, 0, sizeof *r);
  snprintf(r->host, sizeof r->host, "%s", host);
  r->base_port = r->port = port;
  r->sock = PLAT_BAD_SOCK;
  r->state = PBS_IDLE;
  r->stall_ms = 5000;
  r->on_data = on_data;
  r->on_discontinuity = on_discontinuity;
  r->on_log = on_log;
  r->user = user;
}

static void next_port(pbs_reader *r) {
  int i = r->port - r->base_port;
  r->port = r->base_port + (i + 1) % PBS_PORT_SCAN;
}

/* Lecture arrêtée : on ferme, on prévient (image en cours à oublier), on replanifie. */
static void stop_reading(pbs_reader *r, int was_streaming) {
  plat_close(r->sock);
  r->sock = PLAT_BAD_SOCK;
  r->state = PBS_IDLE;
  r->hdr_len = 0;
  if (was_streaming && r->on_discontinuity) r->on_discontinuity(r->user, "flux PBS interrompu");
  unsigned n = sizeof kRetryMs / sizeof kRetryMs[0];
  unsigned ms = kRetryMs[r->attempt < (int)n ? r->attempt : (int)n - 1];
  r->attempt++;
  r->next_try_us = plat_now_us() + (uint64_t)ms * 1000u;
}

static int send_text(plat_sock s, const char *t) {
  size_t n = strlen(t), off = 0;
  uint64_t end = plat_now_us() + 1000000u;
  while (off < n) {
    int k = plat_send(s, t + off, n - off);
    if (k < 0) return -1;
    if (k == 0) {
      if (plat_now_us() > end) return -1;
      plat_sleep_us(1000);
    }
    off += (size_t)k;
  }
  return 0;
}

static void start_request(pbs_reader *r) {
  char err[160];
  plat_sock s = plat_tcp_connect(r->host, (uint16_t)r->port, 300, err, sizeof err);
  if (s == PLAT_BAD_SOCK) {
    r->errors++;
    next_port(r);                         /* PBS a peut-être pris un des ports suivants */
    if (r->port == r->base_port) stop_reading(r, 0);   /* tour complet : on patiente */
    return;
  }
  char req[160];
  snprintf(req, sizeof req, "GET /video.h264 HTTP/1.1\r\nHost: %s:%d\r\nConnection: close\r\n\r\n",
           r->host, r->port);
  r->sock = s;
  if (send_text(s, req)) { r->errors++; stop_reading(r, 0); return; }
  r->state = PBS_HEADER;
  r->hdr_len = 0;
  r->last_data_us = plat_now_us();
}

static int header_has(const char *h, const char *needle) {
  /* recherche insensible à la casse, limitée à l'en-tête */
  size_t n = strlen(needle);
  for (const char *p = h; *p; ++p) {
    size_t i = 0;
    while (i < n && p[i] && (p[i] | 0x20) == (needle[i] | 0x20)) ++i;
    if (i == n) return 1;
  }
  return 0;
}

/* En-tête complet : 1 = flux accepté, 0 = refus (traité), -1 = pas encore complet. */
static int parse_header(pbs_reader *r, size_t *body_off) {
  r->hdr[r->hdr_len] = 0;
  char *end = strstr(r->hdr, "\r\n\r\n");
  if (!end) return -1;
  *body_off = (size_t)(end + 4 - r->hdr);
  end[2] = 0;
  int code = 0;
  if (sscanf(r->hdr, "HTTP/1.%*d %d", &code) != 1) code = 0;
  if (code == 200 && header_has(r->hdr, "content-type: video/h264")) return 1;
  if (code == 503) {
    r->busy++;
    logf_(r, "PBS occupé (503 : ses 8 places de lecteur sont prises), nouvel essai");
  } else {
    r->errors++;
    logf_(r, "réponse inattendue sur le port %d (code %d) : ce n'est pas PBS", r->port, code);
    next_port(r);
  }
  return 0;
}

int pbs_poll(pbs_reader *r, int wait_ms) {
  if (r->state == PBS_IDLE) {
    if (plat_now_us() < r->next_try_us) {
      if (wait_ms > 0) plat_sleep_us((uint64_t)wait_ms * 1000u);
      return 0;
    }
    start_request(r);
    if (r->state == PBS_IDLE) return 0;
  }
  int n = plat_recv(r->sock, r->buf, sizeof r->buf, wait_ms);
  uint64_t now = plat_now_us();
  if (n < 0) {
    int streaming = r->state == PBS_STREAM;
    if (streaming) logf_(r, "PBS a fermé le flux (%llu octets reçus en tout)", (unsigned long long)r->bytes);
    else r->errors++;
    stop_reading(r, streaming);
    return 0;
  }
  if (n == 0) {
    if (now - r->last_data_us > (uint64_t)r->stall_ms * 1000u) {
      int streaming = r->state == PBS_STREAM;
      r->stalls++;
      logf_(r, "PBS ne répond plus depuis %d ms : nouvelle connexion", r->stall_ms);
      stop_reading(r, streaming);
    }
    return r->state == PBS_STREAM;
  }
  r->last_data_us = now;
  const uint8_t *data = r->buf;
  size_t len = (size_t)n;
  if (r->state == PBS_HEADER) {
    size_t room = sizeof r->hdr - 1 - r->hdr_len, take = len < room ? len : room;
    memcpy(r->hdr + r->hdr_len, data, take);
    r->hdr_len += take;
    size_t body = 0;
    int ok = parse_header(r, &body);
    if (ok < 0) {
      if (r->hdr_len >= sizeof r->hdr - 1) { r->errors++; stop_reading(r, 0); }
      return 0;
    }
    if (ok == 0) { stop_reading(r, 0); return 0; }
    /* octets du corps arrivés avec l'en-tête */
    size_t already = r->hdr_len - take;          /* en-tête déjà présent avant ce recv */
    size_t used = body - already;                /* part de ce recv qui est de l'en-tête */
    data += used;
    len -= used;
    r->state = PBS_STREAM;
    r->streams++;
    r->attempt = 0;
    logf_(r, "flux PBS ouvert (127.0.0.1:%d/video.h264)", r->port);
  }
  if (len) {
    r->bytes += len;
    r->on_data(r->user, data, len);
  }
  return 1;
}

int pbs_request_keyframe(pbs_reader *r, int timeout_ms) {
  char err[160];
  plat_sock s = plat_tcp_connect(r->host, (uint16_t)r->port, timeout_ms, err, sizeof err);
  if (s == PLAT_BAD_SOCK) { r->keyframe_fail++; return -1; }
  char req[200];
  snprintf(req, sizeof req,
           "POST /video/keyframe HTTP/1.1\r\nHost: %s:%d\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
           r->host, r->port);
  int rc = -1;
  if (!send_text(s, req)) {
    char resp[64];
    size_t got = 0;
    uint64_t end = plat_now_us() + (uint64_t)timeout_ms * 1000u;
    while (got < 12 && plat_now_us() < end) {
      int k = plat_recv(s, resp + got, sizeof resp - 1 - got, 20);
      if (k < 0) break;
      got += (size_t)k;
    }
    resp[got] = 0;
    if (got >= 12 && !strncmp(resp, "HTTP/1.", 7) && !strncmp(resp + 9, "200", 3)) rc = 0;
  }
  plat_close(s);
  if (rc) r->keyframe_fail++; else r->keyframe_ok++;
  return rc;
}

void pbs_close(pbs_reader *r) {
  plat_close(r->sock);
  r->sock = PLAT_BAD_SOCK;
  r->state = PBS_IDLE;
}

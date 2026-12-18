#include "infos.h"
#include <arpa/inet.h>
#include <ctype.h>
#include <netdb.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static void mot(unsigned char *p, unsigned v) { p[0] = (unsigned char)(v >> 24); p[1] = (unsigned char)(v >> 16); p[2] = (unsigned char)(v >> 8); p[3] = (unsigned char)v; }
static unsigned lire_mot(const unsigned char *p) { return (unsigned)p[0] << 24 | (unsigned)p[1] << 16 | (unsigned)p[2] << 8 | p[3]; }

int li_lire_config(const char *t, char *hote, size_t max, int *port) {
  int vu_h = 0, vu_p = 0;
  if (!t || !hote || !max || !port) return -1;
  hote[0] = 0;
  while (*t) {
    const char *fin = strchr(t, '\n'); size_t n = fin ? (size_t)(fin - t) : strlen(t);
    while (n && isspace((unsigned char)*t)) { ++t; --n; }
    while (n && isspace((unsigned char)t[n - 1])) --n;
    if (n > 12 && !strncmp(t, "SERVER_HOST=", 12) && n - 12 < max) { memcpy(hote, t + 12, n - 12); hote[n - 12] = 0; vu_h = hote[0] != 0; }
    else if (n > 12 && !strncmp(t, "SERVER_PORT=", 12)) {
      char b[8] = {0}; if (n - 12 < sizeof b) { memcpy(b, t + 12, n - 12); long v = strtol(b, NULL, 10); if (v > 0 && v < 65536) { *port = (int)v; vu_p = 1; } }
    }
    if (!fin) break;
    t = fin + 1;
  }
  return vu_h && vu_p ? 0 : -1;
}

/* En-tête de contrôle (16 octets) puis la poignée de main (48 octets), comme un appelant SRT : version 4, extension 2. */
void li_paquet(unsigned char p[64], unsigned id, unsigned seq) {
  memset(p, 0, 64);
  mot(p, 0x80000000u);                   /* paquet de contrôle, type 0 : poignée de main */
  mot(p + 16, 4);                        /* version */
  p[22] = 0; p[23] = 2;                  /* chiffrement 0, extension 2 */
  mot(p + 24, seq & 0x7FFFFFFFu);        /* premier numéro de paquet */
  mot(p + 28, 1500);                     /* MTU */
  mot(p + 32, 8192);                     /* fenêtre */
  mot(p + 36, 1);                        /* type : induction */
  mot(p + 40, id);                       /* notre identifiant de socket */
}

/* Réponse d'un serveur SRT : poignée de main adressée à notre identifiant, type induction. */
int li_reponse(const unsigned char *p, long n, unsigned id) {
  return p && n >= 64 && lire_mot(p) == 0x80000000u && lire_mot(p + 12) == id && lire_mot(p + 36) == 1;
}

static int adresse(const char *hote, int port, struct sockaddr_in *a) {
  memset(a, 0, sizeof *a); a->sin_family = AF_INET; a->sin_port = htons((unsigned short)port);
  if (inet_pton(AF_INET, hote, &a->sin_addr) == 1) return 0;
  struct addrinfo q, *r = NULL; memset(&q, 0, sizeof q); q.ai_family = AF_INET; q.ai_socktype = SOCK_DGRAM;
  if (getaddrinfo(hote, NULL, &q, &r) || !r) return -1;
  a->sin_addr = ((struct sockaddr_in *)r->ai_addr)->sin_addr; freeaddrinfo(r); return 0;
}

li_resultat li_tester(const char *hote, int port, int delai_ms, int essais) {
  struct sockaddr_in a; if (!hote || !*hote || port <= 0 || adresse(hote, port, &a)) return LI_NOM;
  int s = socket(AF_INET, SOCK_DGRAM, 0); if (s < 0) return LI_RESEAU;
  struct timeval t; t.tv_sec = delai_ms / 1000; t.tv_usec = (delai_ms % 1000) * 1000; setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t);
  unsigned id = ((unsigned)time(NULL) * 2654435761u ^ (unsigned)getpid()) & 0x7FFFFFFFu; if (!id) id = 1;
  li_resultat r = LI_MUET; unsigned char p[64], b[1500];
  for (int i = 0; i < essais && r == LI_MUET; ++i) {
    li_paquet(p, id, id ^ 0x5A5A5A5Au);
    if (sendto(s, p, sizeof p, 0, (struct sockaddr *)&a, sizeof a) != (long)sizeof p) { r = LI_RESEAU; break; }
    for (;;) {                                  /* ignore ce qui ne vient pas du PC testé */
      struct sockaddr_in d; socklen_t n = sizeof d; long k = recvfrom(s, b, sizeof b, 0, (struct sockaddr *)&d, &n);
      if (k < 0) break;
      if (d.sin_addr.s_addr == a.sin_addr.s_addr && d.sin_port == a.sin_port && li_reponse(b, k, id)) { r = LI_OK; break; }
    }
  }
  close(s); return r;
}

int li_ip_locale(char *ip, size_t max) {
  struct sockaddr_in a, moi; socklen_t n = sizeof moi; memset(&a, 0, sizeof a);
  a.sin_family = AF_INET; a.sin_port = htons(9); inet_pton(AF_INET, "192.0.2.1", &a.sin_addr);   /* adresse de documentation : rien n'est envoyé */
  int s = socket(AF_INET, SOCK_DGRAM, 0); if (s < 0) return -1;
  int rc = connect(s, (struct sockaddr *)&a, sizeof a) || getsockname(s, (struct sockaddr *)&moi, &n) || !moi.sin_addr.s_addr
           || !inet_ntop(AF_INET, &moi.sin_addr, ip, (socklen_t)max) ? -1 : 0;
  close(s); return rc;
}

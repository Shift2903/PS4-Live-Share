#include "lancement.h"
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>
/* OpenOrbis donne à MSG_NOSIGNAL la valeur de Linux (0x4000). Sur la PS4 (FreeBSD 9), 0x4000 veut dire « sans attendre »
 * et coupait les gros envois ; la bonne valeur y est 0x20000. */
#ifndef LS_MSG
#ifdef __FreeBSD__
#define LS_MSG 0x20000
#else
#define LS_MSG MSG_NOSIGNAL
#endif
#endif

static void dormir(int ms) { while (ms > 0) { int p = ms > 500 ? 500 : ms; usleep((unsigned)p * 1000u); ms -= p; } }

static int joindre(int port) {
  struct sockaddr_in a; memset(&a, 0, sizeof a);
  a.sin_family = AF_INET; a.sin_port = htons((unsigned short)port); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  int s = socket(AF_INET, SOCK_STREAM, 0); if (s < 0) return -1;
  struct timeval t; t.tv_sec = 3; t.tv_usec = 0;
  setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t); setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &t, sizeof t);
  if (connect(s, (struct sockaddr *)&a, sizeof a)) { close(s); return -1; }
  return s;
}

static int tout_envoyer(int s, const unsigned char *d, size_t n) {
  for (int attendu = 0; n; ) {                             /* un envoi partiel ou différé continue, 15 s au plus sans progrès */
    ssize_t k = send(s, d, n, LS_MSG);
    if (k > 0) { d += k; n -= (size_t)k; attendu = 0; continue; }
    if (k == 0 || (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) || attendu >= 15000) return -1;
    usleep(10000); attendu += 10;
  }
  return 0;
}

/* Le chargeur de GoldHEN reste bloqué si on s'y connecte sans rien envoyer : jamais de simple sondage ici. */
static int envoyer(const ls_cfg *c, ls_prog p) {
  if (!p.d || !p.n) return -1;
  int s = -1;
  for (int i = 0; i < 3 && s < 0; ++i) { if (i) dormir(c->pas_ms); s = joindre(c->port_chargeur); }   /* un refus ne bloque rien */
  if (s < 0) return -1;
  int rc = tout_envoyer(s, p.d, p.n); shutdown(s, SHUT_WR);
  char b[256]; for (int i = 0; i < 16 && recv(s, b, sizeof b, 0) > 0; ++i) { }
  close(s); dormir(c->pause_envoi_ms); return rc;
}

static int demander(const ls_cfg *c, const char *methode, const char *chemin, char *r, size_t max) {
  int s = joindre(c->port_pbs); if (s < 0) return -1;
  char q[200]; int n = snprintf(q, sizeof q, "%s %s HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 0\r\nConnection: close\r\n\r\n", methode, chemin);
  size_t u = 0; int rc = tout_envoyer(s, (const unsigned char *)q, (size_t)n);
  while (!rc && u + 1 < max) { ssize_t k = recv(s, r + u, max - 1 - u, 0); if (k <= 0) break; u += (size_t)k; }
  r[u] = 0; close(s); return rc || strncmp(r, "HTTP/1.1 2", 10) ? -1 : 0;
}

int ls_lire_etat(const ls_cfg *c, ls_etat *e) {
  char r[2048]; if (demander(c, "GET", "/status.json", r, sizeof r)) return -1;
  const char *i = strstr(r, "\"frames\":"), *k = strstr(r, "\"clients\":"); if (!i || !k) return -1;
  e->images = strtoull(i + 9, NULL, 10); e->clients = (int)strtol(k + 10, NULL, 10); return 0;
}

static int video_avance(const ls_cfg *c, int delai) {       /* PBS répond et compte de nouvelles images */
  ls_etat a, b; int vu = 0;
  for (int t = 0; t <= delai; t += c->pas_ms) {
    if (!ls_lire_etat(c, &b)) { if (vu && b.images > a.images) return 1; a = b; vu = 1; }
    dormir(c->pas_ms);
  }
  return 0;
}

static int emetteur_la(const ls_cfg *c, int voulu, int delai) {   /* deux lectures de suite : la demande d'image clé est brève */
  ls_etat e; int suite = 0;
  for (int t = 0; t <= delai; t += c->pas_ms) {
    if (!ls_lire_etat(c, &e) && (e.clients >= 2) == voulu) { if (++suite == 2) return 1; } else suite = 0;
    dormir(c->pas_ms);
  }
  return 0;
}

ls_ecran ls_demarrer(const ls_cfg *c) {
  if (!c->pbs.n || !c->emetteur.n || !c->arret.n) return LS_FICHIERS;
  ls_etat e;
  if (ls_lire_etat(c, &e)) {
    if (envoyer(c, c->pbs)) return LS_GOLDHEN;
    if (!video_avance(c, c->attente_pbs_ms)) return LS_REDEMARRER;
  } else if (!video_avance(c, c->attente_video_ms)) {
    char r[512]; demander(c, "POST", "/capture/restart", r, sizeof r);
    if (!video_avance(c, c->attente_pbs_ms)) return LS_REDEMARRER;
  } else if (emetteur_la(c, 1, c->pas_ms * 2)) return LS_EN_COURS;
  /* Un ancien émetteur peut survivre à PBS : on l'arrête toujours avant d'en lancer un. */
  if (envoyer(c, c->arret)) return LS_GOLDHEN;
  dormir(c->attente_video_ms);
  if (envoyer(c, c->emetteur)) return LS_GOLDHEN;
  return emetteur_la(c, 1, c->attente_emetteur_ms) ? LS_EN_COURS : LS_EMETTEUR;
}

ls_ecran ls_arreter(const ls_cfg *c) {
  ls_etat e; if (!c->arret.n) return LS_FICHIERS;
  if (envoyer(c, c->arret)) return LS_GOLDHEN;
  return ls_lire_etat(c, &e) || emetteur_la(c, 0, c->attente_emetteur_ms) ? LS_ARRETE : LS_EMETTEUR;
}

ls_ecran ls_surveiller(const ls_cfg *c, ls_ecran actuel) {
  ls_etat e; (void)actuel;
  if (ls_lire_etat(c, &e)) { dormir(c->pas_ms); if (ls_lire_etat(c, &e)) return LS_INTERROMPU; }
  return emetteur_la(c, 1, c->attente_emetteur_ms) ? LS_EN_COURS : LS_EMETTEUR;
}

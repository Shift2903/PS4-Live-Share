/* PS4 Live Share — émetteur : couche système minimale (sockets UDP/TCP, horloge, hasard).
 *
 * Deux implémentations dans plat.c : Windows (tests sur le PC) et POSIX/BSD
 * (console, SDK ps4-payload-dev, base FreeBSD). La partie POSIX n'a pas encore tourné
 * sur la console : DNS, hasard et options de socket y sont à vérifier. */
#pragma once
#include <stddef.h>
#include <stdint.h>

int plat_init(void);                           /* 0 = OK (WSAStartup sous Windows) */
uint64_t plat_now_us(void);                    /* horloge monotone, microsecondes */
void plat_sleep_us(uint64_t us);
int plat_random(void *buf, size_t len);        /* hasard cryptographique ; 0 = OK */

typedef intptr_t plat_sock;
#define PLAT_BAD_SOCK ((plat_sock)-1)

/* UDP « connecté » non bloquant vers host:port. err reçoit un message lisible. */
plat_sock plat_udp_connect(const char *host, uint16_t port, uint32_t *ipv4_out, char *err, size_t errlen);
/* TCP bloquant avec délai (lecture du flux local de PBS). */
plat_sock plat_tcp_connect(const char *host, uint16_t port, int timeout_ms, char *err, size_t errlen);
/* Taille envoyée ; 0 si le tampon d'envoi est plein (rien n'est parti) ; -1 si erreur. */
int plat_send(plat_sock s, const void *buf, size_t len);
/* TCP : attend au plus timeout_ms ; taille lue, 0 si rien, -1 si erreur ou fermeture. */
int plat_recv(plat_sock s, void *buf, size_t len, int timeout_ms);
/* UDP : taille lue, 0 si rien (ou datagramme vide), -1 si erreur réseau. */
int plat_recv_dgram(plat_sock s, void *buf, size_t len, int timeout_ms);
void plat_close(plat_sock s);

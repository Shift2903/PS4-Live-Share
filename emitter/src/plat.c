/* PS4 Live Share — émetteur : couche système. Voir plat.h. */
#include "plat.h"

#include <stdio.h>
#include <string.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
typedef int socklen_t;
#define CLOSESOCK closesocket
#define SOCK_ERR WSAGetLastError()
#else
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include <stdlib.h>
#define CLOSESOCK close
#define SOCK_ERR errno
#endif

int plat_init(void) {
#ifdef _WIN32
  WSADATA w;
  return WSAStartup(MAKEWORD(2, 2), &w) ? -1 : 0;
#else
  return 0;
#endif
}

uint64_t plat_now_us(void) {
#ifdef _WIN32
  static LARGE_INTEGER freq;
  LARGE_INTEGER c;
  if (!freq.QuadPart) QueryPerformanceFrequency(&freq);
  QueryPerformanceCounter(&c);
  return (uint64_t)(c.QuadPart / freq.QuadPart) * 1000000u +
         (uint64_t)(c.QuadPart % freq.QuadPart) * 1000000u / (uint64_t)freq.QuadPart;
#else
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return (uint64_t)t.tv_sec * 1000000u + (uint64_t)t.tv_nsec / 1000u;
#endif
}

void plat_sleep_us(uint64_t us) {
#ifdef _WIN32
  /* Sleep() a une résolution de ~1 ms une fois timeBeginPeriod(1) actif ; le reste en attente active. */
  uint64_t end = plat_now_us() + us;
  if (us > 2000) Sleep((DWORD)((us - 1500) / 1000));
  while (plat_now_us() < end) Sleep(0);
#else
  struct timespec t = {(time_t)(us / 1000000u), (long)(us % 1000000u) * 1000};
  nanosleep(&t, NULL);
#endif
}

int plat_random(void *buf, size_t len) {
#ifdef _WIN32
  return BCryptGenRandom(NULL, buf, (ULONG)len, BCRYPT_USE_SYSTEM_PREFERRED_RNG) == 0 ? 0 : -1;
#else
  arc4random_buf(buf, len);   /* libc FreeBSD ; à vérifier dans le SDK de la console */
  return 0;
#endif
}

static int resolve(const char *host, uint16_t port, int type, struct sockaddr_in *out, char *err, size_t errlen) {
  struct addrinfo hints, *res = NULL;
  memset(&hints, 0, sizeof hints);
  hints.ai_family = AF_INET;
  hints.ai_socktype = type;
  char p[8];
  snprintf(p, sizeof p, "%u", port);
  int rc = getaddrinfo(host, p, &hints, &res);
  if (rc || !res) {
    snprintf(err, errlen, "nom introuvable : %s (code %d)", host, rc);
    return -1;
  }
  memcpy(out, res->ai_addr, sizeof *out);
  freeaddrinfo(res);
  return 0;
}

static void set_nonblock(plat_sock s, int on) {
#ifdef _WIN32
  u_long v = (u_long)on;
  ioctlsocket((SOCKET)s, FIONBIO, &v);
#else
  int f = fcntl((int)s, F_GETFL, 0);
  fcntl((int)s, F_SETFL, on ? (f | O_NONBLOCK) : (f & ~O_NONBLOCK));
#endif
}

plat_sock plat_udp_connect(const char *host, uint16_t port, uint32_t *ipv4_out, char *err, size_t errlen) {
  struct sockaddr_in a;
  if (resolve(host, port, SOCK_DGRAM, &a, err, errlen)) return PLAT_BAD_SOCK;
  plat_sock s = (plat_sock)socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  if (s == PLAT_BAD_SOCK) { snprintf(err, errlen, "socket UDP : erreur %d", SOCK_ERR); return PLAT_BAD_SOCK; }
  int buf = 2 << 20;
  setsockopt(s, SOL_SOCKET, SO_SNDBUF, (const char *)&buf, sizeof buf);
  setsockopt(s, SOL_SOCKET, SO_RCVBUF, (const char *)&buf, sizeof buf);
  if (connect(s, (struct sockaddr *)&a, sizeof a)) {
    snprintf(err, errlen, "connect UDP : erreur %d", SOCK_ERR);
    CLOSESOCK(s);
    return PLAT_BAD_SOCK;
  }
  set_nonblock(s, 1);
  if (ipv4_out) *ipv4_out = a.sin_addr.s_addr;   /* ordre réseau */
  return s;
}

plat_sock plat_tcp_connect(const char *host, uint16_t port, int timeout_ms, char *err, size_t errlen) {
  struct sockaddr_in a;
  if (resolve(host, port, SOCK_STREAM, &a, err, errlen)) return PLAT_BAD_SOCK;
  plat_sock s = (plat_sock)socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  if (s == PLAT_BAD_SOCK) { snprintf(err, errlen, "socket TCP : erreur %d", SOCK_ERR); return PLAT_BAD_SOCK; }
  set_nonblock(s, 1);
  connect(s, (struct sockaddr *)&a, sizeof a);
  fd_set w;
  FD_ZERO(&w);
  FD_SET(s, &w);
  struct timeval tv = {timeout_ms / 1000, (timeout_ms % 1000) * 1000};
  int soerr = 0;
  socklen_t sl = sizeof soerr;
  if (select((int)s + 1, NULL, &w, NULL, &tv) != 1 ||
      getsockopt(s, SOL_SOCKET, SO_ERROR, (char *)&soerr, &sl) || soerr) {
    snprintf(err, errlen, "connexion TCP %s:%u impossible", host, port);
    CLOSESOCK(s);
    return PLAT_BAD_SOCK;
  }
  set_nonblock(s, 0);
  return s;
}

int plat_send(plat_sock s, const void *buf, size_t len) {
  int n = (int)send(s, (const char *)buf, (int)len, 0);
  return n == (int)len ? n : -1;
}

int plat_recv(plat_sock s, void *buf, size_t len, int timeout_ms) {
  fd_set r;
  FD_ZERO(&r);
  FD_SET(s, &r);
  struct timeval tv = {timeout_ms / 1000, (timeout_ms % 1000) * 1000};
  int rc = select((int)s + 1, &r, NULL, NULL, &tv);
  if (rc == 0) return 0;
  if (rc < 0) return -1;
  int n = (int)recv(s, (char *)buf, (int)len, 0);
  if (n > 0) return n;
#ifdef _WIN32
  if (n < 0 && WSAGetLastError() == WSAECONNRESET) return -1;   /* ICMP « port fermé » */
#endif
  return -1;
}

void plat_close(plat_sock s) {
  if (s != PLAT_BAD_SOCK) CLOSESOCK(s);
}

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
#define SOCK_FD(s) ((SOCKET)(s))
#else
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <netdb.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include <stdlib.h>
#if defined(__ORBIS__) || defined(__PS4__) || defined(__FreeBSD__)
#include <sys/types.h>
#include <sys/sysctl.h>
#define PLAT_HAVE_KERN_ARND 1
#endif
#define CLOSESOCK close
#define SOCK_ERR errno
#define SOCK_FD(s) ((int)(s))
#endif

int plat_init(void) {
#ifdef _WIN32
  WSADATA w;
  return WSAStartup(MAKEWORD(2, 2), &w) ? -1 : 0;
#else
  /* Une écriture sur une socket TCP fermée par PBS ne doit pas tuer le payload. */
  signal(SIGPIPE, SIG_IGN);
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
  uint8_t *p = buf;
  size_t off = 0;
#ifdef PLAT_HAVE_KERN_ARND
  /* Générateur du noyau (FreeBSD, donc Orbis), par morceaux : KERN_ARND rend au plus
   * 256 octets par appel. On n'utilise pas arc4random_buf : dans le SDK PS4 c'est
   * l'ancien générateur RC4 de FreeBSD 9, inadapté à la création de clés. */
  int mib[2] = {CTL_KERN, KERN_ARND};
  while (off < len) {
    size_t n = len - off > 256 ? 256 : len - off;
    if (sysctl(mib, 2, p + off, &n, NULL, 0) == -1 || n == 0) break;
    off += n;
  }
  if (off == len) return 0;
  off = 0;
#endif
  int fd = open("/dev/urandom", O_RDONLY);
  if (fd < 0) return -1;
  while (off < len) {
    ssize_t n = read(fd, p + off, len - off);
    if (n < 0 && errno == EINTR) continue;
    if (n <= 0) break;
    off += (size_t)n;
  }
  close(fd);
  return off == len ? 0 : -1;   /* pas de hasard sûr : on refuse plutôt que d'improviser */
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
#ifdef SO_NOSIGPIPE
  int one = 1;
  setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
#endif
  set_nonblock(s, 1);
  connect(s, (struct sockaddr *)&a, sizeof a);
  fd_set w;
  FD_ZERO(&w);
  FD_SET(SOCK_FD(s), &w);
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

static int would_block(void) {
#ifdef _WIN32
  int e = WSAGetLastError();
  return e == WSAEWOULDBLOCK || e == WSAEINTR || e == WSAENOBUFS;
#else
  return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR || errno == ENOBUFS;
#endif
}

int plat_send(plat_sock s, const void *buf, size_t len) {
  int n = (int)send(s, (const char *)buf, (int)len, 0);
  if (n == (int)len) return n;
  if (n < 0 && would_block()) return 0;   /* tampon plein : paquet non envoyé, pas une coupure */
  return -1;
}

static int wait_readable(plat_sock s, int timeout_ms) {
  fd_set r;
  FD_ZERO(&r);
  FD_SET(SOCK_FD(s), &r);
  struct timeval tv = {timeout_ms / 1000, (timeout_ms % 1000) * 1000};
  return select((int)s + 1, &r, NULL, NULL, &tv);
}

int plat_recv(plat_sock s, void *buf, size_t len, int timeout_ms) {
  int rc = wait_readable(s, timeout_ms);
  if (rc == 0) return 0;
  if (rc < 0) return would_block() ? 0 : -1;
  int n = (int)recv(s, (char *)buf, (int)len, 0);
  if (n > 0) return n;
  if (n < 0 && would_block()) return 0;
  return -1;                             /* TCP : 0 = fermé par le pair */
}

int plat_recv_dgram(plat_sock s, void *buf, size_t len, int timeout_ms) {
  int rc = wait_readable(s, timeout_ms);
  if (rc == 0) return 0;
  if (rc < 0) return would_block() ? 0 : -1;
  int n = (int)recv(s, (char *)buf, (int)len, 0);
  if (n >= 0) return n;                  /* datagramme vide : rien à traiter */
#ifdef _WIN32
  if (WSAGetLastError() == WSAEMSGSIZE) return 0;   /* datagramme trop grand : ignoré */
#endif
  return would_block() ? 0 : -1;         /* ICMP « port fermé » : le serveur ne répond plus */
}

void plat_close(plat_sock s) {
  if (s != PLAT_BAD_SOCK) CLOSESOCK(s);
}

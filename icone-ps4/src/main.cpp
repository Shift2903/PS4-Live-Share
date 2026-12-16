// Live Share : écran de l'icône PS4. La logique est dans lancement.c ; ici, seulement l'image, la manette et un fil de travail.
#include "graphics.h"
#include "lancement.h"
#include "log.h"
#include <orbis/Pad.h>
#include <orbis/SystemService.h>
#include <orbis/UserService.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
std::stringstream debugLogStream;

struct Image { unsigned char *d; size_t n; };
static Image images[LS_NB];
static ls_cfg cfg = {7520, 9090, 45000, 4000, 15000, 500, 3000, {0, 0}, {0, 0}, {0, 0}};
static volatile int ecran = LS_DEMARRAGE, demande = 'd';          // 'd' démarrer, 'a' arrêter, 0 surveiller

static void prevenir(const char *t) {                            // message système, utile si l'image ne s'affiche pas
  static OrbisNotificationRequest r; memset(&r, 0, sizeof r); r.type = NotificationRequest; r.targetId = -1;
  snprintf(r.message, sizeof r.message, "Live Share : %s", t); sceKernelSendNotificationRequest(0, &r, sizeof r, 0);
}

static Image lire(const char *nom) {
  char p[128]; snprintf(p, sizeof p, "/app0/assets/%s", nom); Image i = {0, 0}; FILE *f = fopen(p, "rb"); if (!f) return i;
  fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
  if (n > 0 && (i.d = (unsigned char *)malloc((size_t)n)) && fread(i.d, 1, (size_t)n, f) == (size_t)n) i.n = (size_t)n;
  fclose(f); return i;
}

static void *travail(void *) {
  for (;;) {
    int d = demande; demande = 0;
    if (d == 'd') { ecran = LS_DEMARRAGE; ecran = ls_demarrer(&cfg); }
    else if (d == 'a') ecran = ls_arreter(&cfg);
    else if (ecran == LS_EN_COURS) ecran = ls_surveiller(&cfg, LS_EN_COURS);
    for (int i = 0; i < 20 && !demande; ++i) usleep(100000);
  }
  return 0;
}

// Image : 256 couleurs (RVB), puis des suites { longueur sur 2 octets, couleur }, 1920 x 1080.
static void dessiner(Scene2D *s, const Image &i) {
  if (i.n < 768) { s->FrameBufferFill({90, 20, 20}); return; }
  int x = 0, y = 0;
  for (size_t p = 768; p + 3 <= i.n && y < 1080; p += 3) {
    int n = i.d[p] | i.d[p + 1] << 8; const unsigned char *c = i.d + i.d[p + 2] * 3; Color k = {c[0], c[1], c[2]};
    while (n-- > 0 && y < 1080) { s->DrawPixel(x, y, k); if (++x == 1920) { x = 0; ++y; } }
  }
}

int main() {
  setvbuf(stdout, NULL, _IONBF, 0);
  auto *s = new Scene2D(1920, 1080, 4);
  if (!s->Init(0x2000000, 2)) { prevenir("affichage impossible, ferme l'application puis rouvre-la"); usleep(3000000); return 1; }
  for (int k = 0; k < 2; ++k) { s->FrameBufferFill({16, 20, 34}); s->SubmitFlip(k); s->FrameWait(k); s->FrameBufferSwap(); }   // image tout de suite
  sceSystemServiceHideSplashScreen();
  for (int i = 0; i < LS_NB; ++i) { char n[16]; snprintf(n, sizeof n, "ecran%d.img", i); images[i] = lire(n); }
  Image p = lire("pbs.elf"), e = lire("emetteur.elf"), a = lire("arret.elf");
  cfg.pbs = {p.d, p.n}; cfg.emetteur = {e.d, e.n}; cfg.arret = {a.d, a.n};
  if (!images[LS_DEMARRAGE].n || !p.n || !e.n || !a.n) prevenir("fichiers manquants, il faut réinstaller");

  OrbisUserServiceInitializeParams u; u.priority = ORBIS_KERNEL_PRIO_FIFO_LOWEST; int32_t qui = 0, pad = -1;
  sceUserServiceInitialize(&u); sceUserServiceGetInitialUser(&qui); if (!scePadInit()) pad = scePadOpen(qui, 0, 0, NULL);
  pthread_t t; pthread_create(&t, NULL, travail, NULL);

  int montre[2] = {-1, -1}, tampon = 0; unsigned avant = ~0u;      // ~0 : une touche déjà enfoncée à l'ouverture est ignorée
  for (int f = 2;; ++f) {
    int v = ecran; if (montre[tampon] != v) { dessiner(s, images[v]); montre[tampon] = v; }
    s->SubmitFlip(f); s->FrameWait(f); s->FrameBufferSwap(); tampon ^= 1;
    OrbisPadData d;
    if (pad >= 0 && !scePadReadState(pad, &d)) {
      unsigned b = d.buttons, neuf = b & ~avant; avant = b;
      if (v != LS_DEMARRAGE && !demande) {
        if (neuf & ORBIS_PAD_BUTTON_CROSS && v != LS_EN_COURS && v != LS_REDEMARRER) demande = 'd';
        if (neuf & ORBIS_PAD_BUTTON_CIRCLE && v != LS_ARRETE) demande = 'a';
      }
    }
  }
}

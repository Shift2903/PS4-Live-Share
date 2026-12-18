// Live Share Libre : écran de l'icône PS4. La logique est dans lancement.c et infos.c ; ici, l'image, la manette et deux fils de travail.
// Différence avec l'icône d'origine (icone-ps4/) : Triangle montre l'adresse de la console et teste la connexion au PC,
// par des messages système, et les écrans suivent la langue de la console (français, anglais, espagnol).
#include "graphics.h"
#include "infos.h"
#include <errno.h>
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
static volatile int infos_demandees = 0;
static int langue = 0;                                            // 0 français, 1 anglais, 2 espagnol
static const char *L(const char *fr, const char *en, const char *es) { return langue == 1 ? en : langue == 2 ? es : fr; }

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

// Triangle : rien n'est envoyé au chargeur de GoldHEN. Lecture de config.ini, puis un petit paquet UDP vers le PC.
static void *infos(void *) {
  for (;;) {
    while (!infos_demandees) usleep(100000);
    char ip[64], m[160], hote[128], texte[4096]; int port = 0;
    if (li_ip_locale(ip, sizeof ip)) prevenir(L("adresse de la console introuvable : pas de réseau ?", "console address not found: no network?", "dirección de la consola no encontrada: ¿sin red?"));
    else { snprintf(m, sizeof m, L("adresse IP de la console : %s", "console IP address: %s", "dirección IP de la consola: %s"), ip); prevenir(m); }
    usleep(1500000);
    FILE *f = fopen("/data/ps4-live-share/config.ini", "rb"); int e = errno; size_t n = 0;
    if (f) { n = fread(texte, 1, sizeof texte - 1, f); fclose(f); }
    texte[n] = 0;
    if (!f && e == ENOENT) prevenir(L("pas de réglages : dépose config.ini (voir A-LIRE.txt)", "no settings: put config.ini on the console (see READ-ME.txt)", "sin ajustes: pon config.ini en la consola (ver LEEME.txt)"));
    else if (!f) { snprintf(m, sizeof m, L("réglages illisibles depuis l'application (erreur %d)", "settings unreadable from the app (error %d)", "ajustes ilegibles desde la aplicación (error %d)"), e); prevenir(m); }
    else if (li_lire_config(texte, hote, sizeof hote, &port)) prevenir(L("config.ini incomplet : refais le dossier sur le PC", "config.ini incomplete: create the folder again on the PC", "config.ini incompleto: vuelve a crear la carpeta en el PC"));
    else {
      snprintf(m, sizeof m, L("test du PC %s, port UDP %d…", "testing the PC %s, UDP port %d…", "probando el PC %s, puerto UDP %d…"), hote, port); prevenir(m);
      li_resultat r = li_tester(hote, port, 1500, 3); usleep(1500000);
      if (r == LI_OK) prevenir(L("PC joignable : le direct peut passer", "PC reachable: the stream can get through", "PC accesible: el directo puede pasar"));
      else if (r == LI_NOM) prevenir(L("adresse du PC introuvable : vérifie SERVER_HOST dans config.ini", "PC address not found: check SERVER_HOST in config.ini", "dirección del PC no encontrada: revisa SERVER_HOST en config.ini"));
      else if (r == LI_RESEAU) prevenir(L("la console n'a pas accès au réseau", "the console has no network access", "la consola no tiene acceso a la red"));
      else { snprintf(m, sizeof m, L("le PC ne répond pas : direct démarré sur le PC ? port UDP %d redirigé dans sa box ?", "the PC doesn't answer: stream started on the PC? UDP port %d forwarded in its router?", "el PC no responde: ¿directo iniciado en el PC? ¿puerto UDP %d redirigido en su router?"), port); prevenir(m); }
    }
    infos_demandees = 0;
  }
  return 0;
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
  int32_t l = 2; sceSystemServiceParamGetInt(ORBIS_SYSTEM_SERVICE_PARAM_ID_LANG, &l);
  langue = (l == 2 || l == 22) ? 0 : (l == 3 || l == 20) ? 2 : 1;          // codes de langue de la PS4
  const char *suffixe[3] = {"fr", "en", "es"};
  for (int i = 0; i < LS_NB; ++i) {
    char n[24]; snprintf(n, sizeof n, "ecran%d-%s.img", i, suffixe[langue]); images[i] = lire(n);
    if (!images[i].n) { snprintf(n, sizeof n, "ecran%d-fr.img", i); images[i] = lire(n); }
  }
  Image p = lire("pbs.elf"), e = lire("emetteur.elf"), a = lire("arret.elf");
  cfg.pbs = {p.d, p.n}; cfg.emetteur = {e.d, e.n}; cfg.arret = {a.d, a.n};
  if (!images[LS_DEMARRAGE].n || !p.n || !e.n || !a.n) prevenir(L("fichiers manquants, il faut réinstaller", "missing files, reinstall the app", "faltan archivos, reinstala la aplicación"));

  OrbisUserServiceInitializeParams u; u.priority = ORBIS_KERNEL_PRIO_FIFO_LOWEST; int32_t qui = 0, pad = -1;
  sceUserServiceInitialize(&u); sceUserServiceGetInitialUser(&qui); if (!scePadInit()) pad = scePadOpen(qui, 0, 0, NULL);
  pthread_t t, ti; pthread_create(&t, NULL, travail, NULL); pthread_create(&ti, NULL, infos, NULL);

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
      if (neuf & ORBIS_PAD_BUTTON_TRIANGLE && !infos_demandees) infos_demandees = 1;
    }
  }
}

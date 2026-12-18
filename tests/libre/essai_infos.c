/* Pilote de test de libre/src/infos.c sur PC :
 *   essai_infos config <fichier>             -> "hote port" ou "ERREUR"
 *   essai_infos tester <hote> <port> <ms> <n> -> code li_resultat
 *   essai_infos ip                            -> adresse locale ou "ERREUR"
 *   essai_infos paquet <id>                   -> 64 octets en hexadécimal
 *   essai_infos reponse <id> <hex>            -> 1 si réponse valable */
#include "infos.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
  if (argc >= 3 && !strcmp(argv[1], "config")) {
    static char t[65536]; FILE *f = fopen(argv[2], "rb"); if (!f) return 2;
    size_t n = fread(t, 1, sizeof t - 1, f); fclose(f); t[n] = 0;
    char h[128]; int p = 0;
    if (li_lire_config(t, h, sizeof h, &p)) puts("ERREUR"); else printf("%s %d\n", h, p);
  } else if (argc >= 6 && !strcmp(argv[1], "tester")) {
    printf("%d\n", (int)li_tester(argv[2], atoi(argv[3]), atoi(argv[4]), atoi(argv[5])));
  } else if (argc >= 2 && !strcmp(argv[1], "ip")) {
    char ip[64]; if (li_ip_locale(ip, sizeof ip)) puts("ERREUR"); else puts(ip);
  } else if (argc >= 3 && !strcmp(argv[1], "paquet")) {
    unsigned char p[64]; li_paquet(p, (unsigned)strtoul(argv[2], NULL, 10), 12345);
    for (int i = 0; i < 64; ++i) printf("%02x", p[i]);
    puts("");
  } else if (argc >= 4 && !strcmp(argv[1], "reponse")) {
    static unsigned char b[2048]; size_t n = strlen(argv[3]) / 2; if (n > sizeof b) return 2;
    for (size_t i = 0; i < n; ++i) { unsigned v; sscanf(argv[3] + 2 * i, "%2x", &v); b[i] = (unsigned char)v; }
    printf("%d\n", li_reponse(b, (long)n, (unsigned)strtoul(argv[2], NULL, 10)));
  } else return 2;
  return 0;
}

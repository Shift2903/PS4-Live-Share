/* essai <port pbs> <port chargeur> <actions> : d demarrer, a arreter, s surveiller ; affiche le numéro d'écran après chaque action */
#include "lancement.h"
#include <stdio.h>
#include <stdlib.h>
int main(int c, char **v) {
  static const unsigned char p[6000000] = {'P'}, e[70000] = {'E'}, s[5000] = {'S'};
  ls_cfg k = {atoi(v[1]), atoi(v[2]), 3000, 2000, 2000, 100, 500, {p, sizeof p}, {e, sizeof e}, {s, sizeof s}};
  ls_ecran r = LS_DEMARRAGE; (void)c;
  for (char *a = v[3]; *a; ++a) { r = *a == 'd' ? ls_demarrer(&k) : *a == 'a' ? ls_arreter(&k) : ls_surveiller(&k, r); printf("%d ", r); }
  return 0;
}

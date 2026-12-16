/* Logique de l'icône Live Share : aucune dépendance à la PS4, testée sur PC (tests/icone/test_lancement.py).
 * Tout passe par 127.0.0.1 : PBS (état, reprise) et le chargeur de GoldHEN (envoi d'un programme). */
#ifndef LANCEMENT_H
#define LANCEMENT_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef enum { LS_DEMARRAGE, LS_EN_COURS, LS_ARRETE, LS_GOLDHEN, LS_REDEMARRER, LS_EMETTEUR, LS_INTERROMPU, LS_FICHIERS, LS_NB } ls_ecran;
typedef struct { const unsigned char *d; size_t n; } ls_prog;
typedef struct {
  int port_pbs, port_chargeur;             /* 7520 et 9090 sur la console */
  int attente_pbs_ms, attente_video_ms, attente_emetteur_ms, pas_ms, pause_envoi_ms;   /* pause : repos du chargeur entre deux envois */
  ls_prog pbs, emetteur, arret;
} ls_cfg;
typedef struct { unsigned long long images; int clients; } ls_etat;   /* clients compte aussi la question posée */
int ls_lire_etat(const ls_cfg *c, ls_etat *e);       /* 0 si PBS répond */
ls_ecran ls_demarrer(const ls_cfg *c);               /* lance seulement ce qui manque */
ls_ecran ls_arreter(const ls_cfg *c);                /* arrête l'émetteur, jamais PBS */
ls_ecran ls_surveiller(const ls_cfg *c, ls_ecran actuel);   /* à appeler toutes les 2 s environ, quand LS_EN_COURS */
#ifdef __cplusplus
}
#endif
#endif

/* Live Share Libre : touche Triangle. Adresse IP de la console et test de connexion au PC, depuis l'application seule.
 * Aucun programme envoyé au chargeur de GoldHEN : seulement des sockets ordinaires, comme lancement.c.
 * Le test envoie au PC la première demande d'une poignée de main SRT (« induction ») : MediaMTX y répond
 * avant tout mot de passe. Une réponse prouve que la box du PC laisse passer l'UDP jusqu'au serveur vidéo.
 * Sans dépendance à la PS4 : testé sur PC (tests/libre/test_infos.py). */
#ifndef INFOS_H
#define INFOS_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef enum { LI_OK, LI_NOM, LI_RESEAU, LI_MUET } li_resultat;
/* Lit SERVER_HOST et SERVER_PORT dans le texte d'un config.ini. 0 si les deux sont là. */
int li_lire_config(const char *texte, char *hote, size_t max, int *port);
/* Paquet d'induction SRT de 64 octets, et vérification de la réponse du serveur. */
void li_paquet(unsigned char p[64], unsigned id, unsigned seq);
int li_reponse(const unsigned char *p, long n, unsigned id);
/* Teste hote:port (adresse IPv4 ou nom) : `essais` envois, `delai_ms` d'attente chacun. */
li_resultat li_tester(const char *hote, int port, int delai_ms, int essais);
/* Adresse IP de la console sur son réseau (aucun paquet envoyé). 0 si trouvée. */
int li_ip_locale(char *ip, size_t max);
#ifdef __cplusplus
}
#endif
#endif

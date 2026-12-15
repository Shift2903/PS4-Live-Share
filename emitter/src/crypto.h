/* PS4 Live Share — émetteur : primitives cryptographiques du chiffrement SRT.
 *
 * Écrites en C11 sans dépendance (pas d'OpenSSL sur la console) :
 *   - AES-128/192/256, chiffrement seul (CTR et Key Wrap n'utilisent que lui) ;
 *   - AES-CTR à la manière de SRT (compteur sur les 16 bits de poids faible) ;
 *   - AES Key Wrap (RFC 3394) pour envoyer la clé de session ;
 *   - SHA-1, HMAC-SHA1 et PBKDF2-HMAC-SHA1 pour dériver la clé de la passphrase.
 * Vérifiées par les vecteurs officiels : emitter/tests/test_crypto.c.
 * Les tables AES sont construites au premier appel (crypto_selftest au démarrage) :
 * ne pas appeler pour la première fois depuis deux threads à la fois.
 * Ces fonctions ne sont pas à temps constant : sans importance ici (l'attaquant ne
 * peut pas mesurer le temps de calcul sur la console). */
#pragma once
#include <stddef.h>
#include <stdint.h>

typedef struct {
  uint32_t rk[60];
  int rounds;
} aes_ctx;

int aes_init(aes_ctx *c, const uint8_t *key, size_t key_len);   /* 16, 24 ou 32 ; 0 = OK */
void aes_encrypt_block(const aes_ctx *c, const uint8_t in[16], uint8_t out[16]);

/* Chiffre/déchiffre en place. iv = bloc de départ ; seuls ses 2 derniers octets sont
 * incrémentés (big-endian), comme le fait SRT. */
void aes_ctr_srt(const aes_ctx *c, const uint8_t iv[16], uint8_t *data, size_t len);

/* RFC 3394 : out reçoit len + 8 octets. len multiple de 8, ≥ 16. 0 = OK. */
int aes_key_wrap(const aes_ctx *kek, const uint8_t *in, size_t len, uint8_t *out);

typedef struct {
  uint32_t h[5];
  uint64_t total;
  uint8_t block[64];
  size_t used;
} sha1_ctx;

void sha1_init(sha1_ctx *c);
void sha1_update(sha1_ctx *c, const void *data, size_t len);
void sha1_final(sha1_ctx *c, uint8_t out[20]);

void hmac_sha1(const uint8_t *key, size_t key_len, const uint8_t *msg, size_t msg_len, uint8_t out[20]);
int pbkdf2_hmac_sha1(const uint8_t *pass, size_t pass_len, const uint8_t *salt, size_t salt_len,
                     unsigned iterations, uint8_t *out, size_t out_len);   /* 0 = OK */

/* Vérifie AES-128/256, Key Wrap et PBKDF2 sur des vecteurs officiels ; 0 = OK.
 * À appeler au démarrage, avant tout thread : prépare aussi les tables AES. */
int crypto_selftest(void);

void crypto_wipe(void *p, size_t n);   /* effacement qui ne sera pas supprimé par le compilateur */

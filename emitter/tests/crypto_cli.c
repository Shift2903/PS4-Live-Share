/* Outil de test : expose les primitives de crypto.c ligne par ligne sur stdin/stdout,
 * pour les comparer à OpenSSL (test_crypto_diff.py). Une commande par ligne, en hex :
 *   aes KEY PT | ctr KEY IV DATA | wrap KEK KEY | sha1 DATA | hmac KEY MSG
 *   pbkdf2 PASS SALT ITER LEN
 * Réponse : le résultat en hex (« - » pour une donnée vide). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../src/crypto.h"

static size_t unhex(const char *s, uint8_t *out) {
  size_t n = 0;
  if (!strcmp(s, "-")) return 0;
  for (; s[0] && s[1]; s += 2) {
    unsigned v;
    if (sscanf(s, "%2x", &v) != 1) break;
    out[n++] = (uint8_t)v;
  }
  return n;
}

static void put(const uint8_t *p, size_t n) {
  for (size_t i = 0; i < n; ++i) printf("%02x", p[i]);
  printf("\n");
}

static char line[1 << 16];
static uint8_t a[1 << 14], b[1 << 14], c[1 << 14], out[1 << 14];

int main(void) {
  if (crypto_selftest()) { printf("SELFTEST_FAIL\n"); return 1; }
  while (fgets(line, sizeof line, stdin)) {
    char *cmd = strtok(line, " \r\n"), *x = strtok(NULL, " \r\n"), *y = strtok(NULL, " \r\n");
    char *z = strtok(NULL, " \r\n"), *w = strtok(NULL, " \r\n");
    if (!cmd) continue;
    size_t na = x ? unhex(x, a) : 0, nb = y ? unhex(y, b) : 0;
    aes_ctx ctx;
    if (!strcmp(cmd, "aes")) {
      aes_init(&ctx, a, na); aes_encrypt_block(&ctx, b, out); put(out, 16);
    } else if (!strcmp(cmd, "ctr")) {
      size_t nc = unhex(z, c);
      aes_init(&ctx, a, na); aes_ctr_srt(&ctx, b, c, nc); put(c, nc);
    } else if (!strcmp(cmd, "wrap")) {
      aes_init(&ctx, a, na); aes_key_wrap(&ctx, b, nb, out); put(out, nb + 8);
    } else if (!strcmp(cmd, "sha1")) {
      sha1_ctx s; sha1_init(&s);
      /* morceaux irréguliers pour éprouver la mise en tampon */
      for (size_t i = 0, k = 1; i < na; i += k, k = k * 3 % 97 + 1)
        sha1_update(&s, a + i, i + k > na ? na - i : k);
      sha1_final(&s, out); put(out, 20);
    } else if (!strcmp(cmd, "hmac")) {
      hmac_sha1(a, na, b, nb, out); put(out, 20);
    } else if (!strcmp(cmd, "pbkdf2")) {
      unsigned iter = (unsigned)atoi(z); size_t len = (size_t)atoi(w);
      if (pbkdf2_hmac_sha1(a, na, b, nb, iter, out, len)) printf("ERR\n"); else put(out, len);
    } else {
      printf("?\n");
    }
    fflush(stdout);
  }
  return 0;
}

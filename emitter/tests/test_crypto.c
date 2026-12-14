/* Vecteurs de test officiels pour emitter/src/crypto.c.
 * FIPS 197 (AES), NIST SP 800-38A F.5.1 (CTR), RFC 3394 (Key Wrap),
 * FIPS 180 (SHA-1), RFC 2202 (HMAC-SHA1), RFC 6070 (PBKDF2-HMAC-SHA1).
 * Code de sortie = nombre d'échecs. */
#include <stdio.h>
#include <string.h>

#include "../src/crypto.h"

static int fails;

static size_t hex(const char *s, uint8_t *out) {
  size_t n = 0;
  for (; s[0] && s[1]; s += 2) {
    unsigned v;
    sscanf(s, "%2x", &v);
    out[n++] = (uint8_t)v;
  }
  return n;
}

static void expect(const char *name, const uint8_t *got, const char *want_hex) {
  uint8_t want[128];
  size_t n = hex(want_hex, want);
  int ok = memcmp(got, want, n) == 0;
  printf("  [%s] %s\n", ok ? "OK    " : "ECHEC ", name);
  if (!ok) fails++;
}

static void aes_case(const char *name, const char *key, const char *pt, const char *ct) {
  uint8_t k[32], p[16], o[16];
  size_t kl = hex(key, k);
  hex(pt, p);
  aes_ctx c;
  aes_init(&c, k, kl);
  aes_encrypt_block(&c, p, o);
  expect(name, o, ct);
}

int main(void) {
  printf("AES (FIPS 197, annexe C)\n");
  aes_case("AES-128", "000102030405060708090a0b0c0d0e0f", "00112233445566778899aabbccddeeff",
           "69c4e0d86a7b0430d8cdb78070b4c55a");
  aes_case("AES-192", "000102030405060708090a0b0c0d0e0f1011121314151617", "00112233445566778899aabbccddeeff",
           "dda97ca4864cdfe06eaf70a0ec0d7191");
  aes_case("AES-256", "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f",
           "00112233445566778899aabbccddeeff", "8ea2b7ca516745bfeafc49904b496089");

  printf("AES-CTR (SP 800-38A F.5.1, 2 blocs : pas de retenue au-delà de 16 bits)\n");
  {
    uint8_t k[16], iv[16], d[32];
    hex("2b7e151628aed2a6abf7158809cf4f3c", k);
    hex("f0f1f2f3f4f5f6f7f8f9fafbfcfdfeff", iv);
    hex("6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51", d);
    aes_ctx c;
    aes_init(&c, k, 16);
    aes_ctr_srt(&c, iv, d, 32);
    expect("CTR-AES128 chiffrement", d, "874d6191b620e3261bef6864990db6ce9806f66b7970fdff8617187bb9fffdff");
    aes_ctr_srt(&c, iv, d, 32);
    expect("CTR-AES128 aller-retour", d, "6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51");
  }

  printf("AES Key Wrap (RFC 3394, §4.1, §4.3, §4.6)\n");
  {
    uint8_t kek[32], key[32], out[40];
    aes_ctx c;
    hex("000102030405060708090A0B0C0D0E0F", kek);
    hex("00112233445566778899AABBCCDDEEFF", key);
    aes_init(&c, kek, 16);
    aes_key_wrap(&c, key, 16, out);
    expect("clé 128 bits, KEK 128 bits", out, "1FA68B0A8112B447AEF34BD8FB5A7B829D3E862371D2CFE5");
    hex("000102030405060708090A0B0C0D0E0F101112131415161718191A1B1C1D1E1F", kek);
    aes_init(&c, kek, 32);
    aes_key_wrap(&c, key, 16, out);
    expect("clé 128 bits, KEK 256 bits", out, "64E8C3F9CE0F5BA263E9777905818A2A93C8191E7D6E8AE7");
    hex("00112233445566778899AABBCCDDEEFF000102030405060708090A0B0C0D0E0F", key);
    aes_key_wrap(&c, key, 32, out);
    expect("clé 256 bits, KEK 256 bits", out,
           "28C9F404C4B810F4CBCCB35CFB87F8263F5786E2D80ED326CBC7F0E71A99F43BFB988B9B7A02DD21");
  }

  printf("SHA-1 (FIPS 180)\n");
  {
    uint8_t out[20];
    sha1_ctx c;
    sha1_init(&c); sha1_update(&c, "abc", 3); sha1_final(&c, out);
    expect("\"abc\"", out, "a9993e364706816aba3e25717850c26c9cd0d89d");
    const char *m = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
    sha1_init(&c); sha1_update(&c, m, strlen(m)); sha1_final(&c, out);
    expect("448 bits", out, "84983e441c3bd26ebaae4aa1f95129e5e54670f1");
    sha1_init(&c);
    for (int i = 0; i < 1000000; ++i) sha1_update(&c, "a", 1);
    sha1_final(&c, out);
    expect("un million de \"a\"", out, "34aa973cd4c4daa4f61eeb2bdbad27316534016f");
  }

  printf("HMAC-SHA1 (RFC 2202)\n");
  {
    uint8_t k[80], out[20];
    memset(k, 0x0b, 20);
    hmac_sha1(k, 20, (const uint8_t *)"Hi There", 8, out);
    expect("cas 1", out, "b617318655057264e28bc0b6fb378c8ef146be00");
    hmac_sha1((const uint8_t *)"Jefe", 4, (const uint8_t *)"what do ya want for nothing?", 28, out);
    expect("cas 2", out, "effcdf6ae5eb2fa2d27416d5f184df9c259a7c79");
    memset(k, 0xaa, 80);
    const char *m = "Test Using Larger Than Block-Size Key - Hash Key First";
    hmac_sha1(k, 80, (const uint8_t *)m, strlen(m), out);
    expect("cas 6 (clé > 64 octets)", out, "aa4ae5e15272d00e95705637ce8a3b55ed402112");
  }

  printf("PBKDF2-HMAC-SHA1 (RFC 6070)\n");
  {
    uint8_t out[25];
    pbkdf2_hmac_sha1((const uint8_t *)"password", 8, (const uint8_t *)"salt", 4, 1, out, 20);
    expect("1 itération", out, "0c60c80f961f0e71f3a9b524af6012062fe037a6");
    pbkdf2_hmac_sha1((const uint8_t *)"password", 8, (const uint8_t *)"salt", 4, 2, out, 20);
    expect("2 itérations", out, "ea6c014dc72d6f8ccd1ed92ace1d41f0d8de8957");
    pbkdf2_hmac_sha1((const uint8_t *)"password", 8, (const uint8_t *)"salt", 4, 4096, out, 20);
    expect("4096 itérations", out, "4b007901b765489abead49d926f721d065a429c1");
    const char *p = "passwordPASSWORDpassword", *s = "saltSALTsaltSALTsaltSALTsaltSALTsalt";
    pbkdf2_hmac_sha1((const uint8_t *)p, strlen(p), (const uint8_t *)s, strlen(s), 4096, out, 25);
    expect("25 octets (2 blocs)", out, "3d2eec4fe41c849b80c8d83662c0e44a8b291a964cf2f07038");
  }

  printf(fails ? "\nRésultat : %d échec(s).\n" : "\nRésultat : aucun échec.\n", fails);
  return fails;
}

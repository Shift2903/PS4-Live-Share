/* PS4 Live Share — émetteur : primitives cryptographiques. Voir crypto.h. */
#include "crypto.h"

#include <string.h>

/* ------------------------------------------------------------------ AES */
static uint8_t sbox[256];
static uint32_t te[4][256];
static int tables_ready;

static uint8_t xtime(uint8_t x) { return (uint8_t)((x << 1) ^ ((x & 0x80) ? 0x1b : 0)); }

static void build_tables(void) {
  /* S-box calculée (inverse dans GF(2^8) puis transformation affine) */
  uint8_t p = 1, q = 1;
  do {
    p = (uint8_t)(p ^ (p << 1) ^ ((p & 0x80) ? 0x1b : 0));      /* p *= 3 */
    q ^= (uint8_t)(q << 1); q ^= (uint8_t)(q << 2); q ^= (uint8_t)(q << 4);
    if (q & 0x80) q ^= 0x09;                                      /* q /= 3 */
    uint8_t x = (uint8_t)(q ^ (uint8_t)((q << 1) | (q >> 7)) ^ (uint8_t)((q << 2) | (q >> 6)) ^
                          (uint8_t)((q << 3) | (q >> 5)) ^ (uint8_t)((q << 4) | (q >> 4)));
    sbox[p] = (uint8_t)(x ^ 0x63);
  } while (p != 1);
  sbox[0] = 0x63;
  for (int i = 0; i < 256; ++i) {
    uint8_t s = sbox[i], s2 = xtime(s), s3 = (uint8_t)(s2 ^ s);
    uint32_t w = ((uint32_t)s2 << 24) | ((uint32_t)s << 16) | ((uint32_t)s << 8) | s3;
    /* rotation à droite de 8*r bits ; r = 0 traité à part (décaler de 32 bits est indéfini en C) */
    for (int r = 0; r < 4; ++r) te[r][i] = r ? (w >> (8 * r)) | (w << (32 - 8 * r)) : w;
  }
  tables_ready = 1;
}

static uint32_t load32(const uint8_t *p) {
  return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}
static void store32(uint8_t *p, uint32_t v) {
  p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v;
}
static uint32_t sub_word(uint32_t w) {
  return ((uint32_t)sbox[w >> 24] << 24) | ((uint32_t)sbox[(w >> 16) & 0xff] << 16) |
         ((uint32_t)sbox[(w >> 8) & 0xff] << 8) | sbox[w & 0xff];
}

int aes_init(aes_ctx *c, const uint8_t *key, size_t key_len) {
  if (key_len != 16 && key_len != 24 && key_len != 32) return -1;
  if (!tables_ready) build_tables();
  int nk = (int)key_len / 4;
  c->rounds = nk + 6;
  int total = 4 * (c->rounds + 1);
  for (int i = 0; i < nk; ++i) c->rk[i] = load32(key + 4 * i);
  uint8_t rcon = 1;
  for (int i = nk; i < total; ++i) {
    uint32_t t = c->rk[i - 1];
    if (i % nk == 0) {
      t = sub_word((t << 8) | (t >> 24)) ^ ((uint32_t)rcon << 24);
      rcon = xtime(rcon);
    } else if (nk > 6 && i % nk == 4) {
      t = sub_word(t);
    }
    c->rk[i] = c->rk[i - nk] ^ t;
  }
  return 0;
}

void aes_encrypt_block(const aes_ctx *c, const uint8_t in[16], uint8_t out[16]) {
  const uint32_t *rk = c->rk;
  uint32_t s0 = load32(in) ^ rk[0], s1 = load32(in + 4) ^ rk[1];
  uint32_t s2 = load32(in + 8) ^ rk[2], s3 = load32(in + 12) ^ rk[3];
  for (int r = 1; r < c->rounds; ++r) {
    rk += 4;
    uint32_t t0 = te[0][s0 >> 24] ^ te[1][(s1 >> 16) & 0xff] ^ te[2][(s2 >> 8) & 0xff] ^ te[3][s3 & 0xff] ^ rk[0];
    uint32_t t1 = te[0][s1 >> 24] ^ te[1][(s2 >> 16) & 0xff] ^ te[2][(s3 >> 8) & 0xff] ^ te[3][s0 & 0xff] ^ rk[1];
    uint32_t t2 = te[0][s2 >> 24] ^ te[1][(s3 >> 16) & 0xff] ^ te[2][(s0 >> 8) & 0xff] ^ te[3][s1 & 0xff] ^ rk[2];
    uint32_t t3 = te[0][s3 >> 24] ^ te[1][(s0 >> 16) & 0xff] ^ te[2][(s1 >> 8) & 0xff] ^ te[3][s2 & 0xff] ^ rk[3];
    s0 = t0; s1 = t1; s2 = t2; s3 = t3;
  }
  rk += 4;
#define LAST(a, b, cc, d) (((uint32_t)sbox[(a) >> 24] << 24) | ((uint32_t)sbox[((b) >> 16) & 0xff] << 16) | \
                           ((uint32_t)sbox[((cc) >> 8) & 0xff] << 8) | sbox[(d) & 0xff])
  store32(out, LAST(s0, s1, s2, s3) ^ rk[0]);
  store32(out + 4, LAST(s1, s2, s3, s0) ^ rk[1]);
  store32(out + 8, LAST(s2, s3, s0, s1) ^ rk[2]);
  store32(out + 12, LAST(s3, s0, s1, s2) ^ rk[3]);
#undef LAST
}

void aes_ctr_srt(const aes_ctx *c, const uint8_t iv[16], uint8_t *data, size_t len) {
  uint8_t ctr[16], ks[16];
  memcpy(ctr, iv, 16);
  for (size_t off = 0; off < len; off += 16) {
    aes_encrypt_block(c, ctr, ks);
    size_t n = len - off < 16 ? len - off : 16;
    for (size_t i = 0; i < n; ++i) data[off + i] ^= ks[i];
    uint16_t b = (uint16_t)(((ctr[14] << 8) | ctr[15]) + 1);
    ctr[14] = (uint8_t)(b >> 8);
    ctr[15] = (uint8_t)b;
  }
}

int aes_key_wrap(const aes_ctx *kek, const uint8_t *in, size_t len, uint8_t *out) {
  if (len < 16 || len % 8 || len > 64) return -1;
  size_t n = len / 8;
  uint8_t a[8], b[16];
  memset(a, 0xa6, 8);
  memcpy(out + 8, in, len);
  for (unsigned j = 0; j < 6; ++j) {
    for (size_t i = 1; i <= n; ++i) {
      memcpy(b, a, 8);
      memcpy(b + 8, out + 8 * i, 8);
      aes_encrypt_block(kek, b, b);
      uint64_t t = (uint64_t)n * j + i;
      memcpy(a, b, 8);
      for (int k = 0; k < 8; ++k) a[7 - k] ^= (uint8_t)(t >> (8 * k));
      memcpy(out + 8 * i, b + 8, 8);
    }
  }
  memcpy(out, a, 8);
  crypto_wipe(b, sizeof b);
  return 0;
}

/* ------------------------------------------------------------------ SHA-1 */
static uint32_t rol(uint32_t x, int n) { return (x << n) | (x >> (32 - n)); }

static void sha1_block(sha1_ctx *c, const uint8_t *p) {
  uint32_t w[80];
  for (int i = 0; i < 16; ++i) w[i] = load32(p + 4 * i);
  for (int i = 16; i < 80; ++i) w[i] = rol(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
  uint32_t a = c->h[0], b = c->h[1], cc = c->h[2], d = c->h[3], e = c->h[4];
  for (int i = 0; i < 80; ++i) {
    uint32_t f, k;
    if (i < 20) { f = (b & cc) | (~b & d); k = 0x5a827999; }
    else if (i < 40) { f = b ^ cc ^ d; k = 0x6ed9eba1; }
    else if (i < 60) { f = (b & cc) | (b & d) | (cc & d); k = 0x8f1bbcdc; }
    else { f = b ^ cc ^ d; k = 0xca62c1d6; }
    uint32_t t = rol(a, 5) + f + e + k + w[i];
    e = d; d = cc; cc = rol(b, 30); b = a; a = t;
  }
  c->h[0] += a; c->h[1] += b; c->h[2] += cc; c->h[3] += d; c->h[4] += e;
}

void sha1_init(sha1_ctx *c) {
  static const uint32_t init[5] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0};
  memcpy(c->h, init, sizeof init);
  c->total = 0;
  c->used = 0;
}

void sha1_update(sha1_ctx *c, const void *data, size_t len) {
  const uint8_t *p = data;
  c->total += len;
  while (len) {
    size_t n = 64 - c->used < len ? 64 - c->used : len;
    memcpy(c->block + c->used, p, n);
    c->used += n; p += n; len -= n;
    if (c->used == 64) { sha1_block(c, c->block); c->used = 0; }
  }
}

void sha1_final(sha1_ctx *c, uint8_t out[20]) {
  uint64_t bits = c->total * 8;
  uint8_t pad = 0x80;
  sha1_update(c, &pad, 1);
  pad = 0;
  while (c->used != 56) sha1_update(c, &pad, 1);
  uint8_t len[8];
  for (int i = 0; i < 8; ++i) len[i] = (uint8_t)(bits >> (56 - 8 * i));
  sha1_update(c, len, 8);
  for (int i = 0; i < 5; ++i) store32(out + 4 * i, c->h[i]);
  crypto_wipe(c, sizeof *c);
}

void hmac_sha1(const uint8_t *key, size_t key_len, const uint8_t *msg, size_t msg_len, uint8_t out[20]) {
  uint8_t k[64] = {0}, pad[64];
  if (key_len > 64) {
    sha1_ctx c;
    sha1_init(&c); sha1_update(&c, key, key_len); sha1_final(&c, k);
  } else {
    memcpy(k, key, key_len);
  }
  sha1_ctx c;
  for (int i = 0; i < 64; ++i) pad[i] = (uint8_t)(k[i] ^ 0x36);
  sha1_init(&c); sha1_update(&c, pad, 64); sha1_update(&c, msg, msg_len);
  uint8_t inner[20];
  sha1_final(&c, inner);
  for (int i = 0; i < 64; ++i) pad[i] = (uint8_t)(k[i] ^ 0x5c);
  sha1_init(&c); sha1_update(&c, pad, 64); sha1_update(&c, inner, 20); sha1_final(&c, out);
  crypto_wipe(k, sizeof k); crypto_wipe(pad, sizeof pad); crypto_wipe(inner, sizeof inner);
}

int pbkdf2_hmac_sha1(const uint8_t *pass, size_t pass_len, const uint8_t *salt, size_t salt_len,
                     unsigned iterations, uint8_t *out, size_t out_len) {
  uint8_t msg[64 + 4], u[20], t[20];
  if (salt_len > 64 || iterations == 0) return -1;
  memcpy(msg, salt, salt_len);
  for (uint32_t block = 1; out_len; ++block) {
    store32(msg + salt_len, block);
    hmac_sha1(pass, pass_len, msg, salt_len + 4, u);
    memcpy(t, u, 20);
    for (unsigned i = 1; i < iterations; ++i) {
      hmac_sha1(pass, pass_len, u, 20, u);
      for (int k = 0; k < 20; ++k) t[k] ^= u[k];
    }
    size_t n = out_len < 20 ? out_len : 20;
    memcpy(out, t, n);
    out += n; out_len -= n;
  }
  crypto_wipe(u, sizeof u); crypto_wipe(t, sizeof t);
  return 0;
}

static int hexeq(const uint8_t *p, const char *hex) {
  for (size_t i = 0; hex[2 * i]; ++i) {
    unsigned hi = (unsigned)(hex[2 * i] <= '9' ? hex[2 * i] - '0' : hex[2 * i] - 'a' + 10);
    unsigned lo = (unsigned)(hex[2 * i + 1] <= '9' ? hex[2 * i + 1] - '0' : hex[2 * i + 1] - 'a' + 10);
    if (p[i] != (uint8_t)(hi << 4 | lo)) return 0;
  }
  return 1;
}

int crypto_selftest(void) {
  /* Un vecteur officiel par primitive : refuse d'émettre si le code a été mal compilé
   * pour la console (ordre des octets, optimisations…). */
  static const uint8_t k[32] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
                                16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31};
  static const uint8_t pt[16] = {0x00, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77,
                                 0x88, 0x99, 0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff};
  aes_ctx c;
  uint8_t o[24];
  int ok = 1;
  aes_init(&c, k, 16); aes_encrypt_block(&c, pt, o);
  ok &= hexeq(o, "69c4e0d86a7b0430d8cdb78070b4c55a");
  aes_init(&c, k, 32); aes_encrypt_block(&c, pt, o);
  ok &= hexeq(o, "8ea2b7ca516745bfeafc49904b496089");
  aes_init(&c, k, 16); aes_key_wrap(&c, pt, 16, o);
  ok &= hexeq(o, "1fa68b0a8112b447aef34bd8fb5a7b829d3e862371d2cfe5");
  ok &= pbkdf2_hmac_sha1((const uint8_t *)"password", 8, (const uint8_t *)"salt", 4, 2, o, 20) == 0;
  ok &= hexeq(o, "ea6c014dc72d6f8ccd1ed92ace1d41f0d8de8957");
  return ok ? 0 : -1;
}

void crypto_wipe(void *p, size_t n) {
  volatile uint8_t *v = p;
  while (n--) *v++ = 0;
}

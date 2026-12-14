/* Outil de test : H.264 Annex B -> MPEG-TS, avec l'assembleur et le multiplexeur de
 * l'émetteur. Le fichier est lu par morceaux de taille aléatoire pour reproduire un
 * flux réseau découpé n'importe où. Affiche les compteurs en JSON sur stdout.
 *
 * Usage : h264_to_ts entree.h264 sortie.ts [graine] */
#include <stdio.h>
#include <stdlib.h>

#include "../src/h264.h"
#include "../src/tsmux.h"

typedef struct {
  ts_mux mux;
  FILE *out;
  uint64_t frame;
  uint64_t idr_frames[64];
  int n_idr_frames;
  int b_aus, added;
} ctx;

static void on_packet(void *user, const uint8_t pkt[TS_PACKET]) {
  ctx *c = user;
  fwrite(pkt, 1, TS_PACKET, c->out);
}

static void on_au(void *user, const h264_au *au) {
  ctx *c = user;
  /* 60 i/s : 1500 tops de 90 kHz par image, départ à 1 s pour garder PCR > 0 */
  uint64_t pts = 90000 + c->frame * 1500;
  if (au->idr && c->n_idr_frames < 64) c->idr_frames[c->n_idr_frames++] = c->frame;
  if (au->has_b) c->b_aus++;
  if (au->sps_pps_added) c->added++;
  ts_mux_write_au(&c->mux, au->data, au->len, pts, au->idr);
  c->frame++;
}

static h264_assembler g_asm;   /* gros tampons : hors de la pile */

int main(int argc, char **argv) {
  if (argc < 3) { fprintf(stderr, "usage: %s in.h264 out.ts [seed]\n", argv[0]); return 2; }
  FILE *in = fopen(argv[1], "rb");
  ctx c = {0};
  c.out = fopen(argv[2], "wb");
  if (!in || !c.out) { perror("fopen"); return 2; }
  srand(argc > 3 ? (unsigned)atoi(argv[3]) : 1u);
  ts_mux_init(&c.mux, on_packet, &c);
  h264_asm_init(&g_asm, on_au, &c);

  static uint8_t buf[65536];
  for (;;) {
    size_t want = 1 + (size_t)(rand() % 4000);
    size_t n = fread(buf, 1, want, in);
    if (n == 0) break;
    h264_asm_push(&g_asm, buf, n);
  }
  h264_asm_flush(&g_asm);
  fclose(in);
  fclose(c.out);

  printf("{\"aus\":%llu,\"idrs\":%llu,\"b_slices\":%llu,\"b_aus\":%d,\"params_added\":%llu,"
         "\"waiting_drops\":%llu,\"oversize\":%llu,\"packets\":%llu,"
         "\"width\":%d,\"height\":%d,\"profile\":%d,\"level\":%d,\"idr_frames\":[",
         (unsigned long long)g_asm.aus, (unsigned long long)g_asm.idrs,
         (unsigned long long)g_asm.b_slices, c.b_aus, (unsigned long long)g_asm.params_added,
         (unsigned long long)g_asm.waiting_drops, (unsigned long long)g_asm.oversize,
         (unsigned long long)c.mux.packets, g_asm.info.width, g_asm.info.height,
         g_asm.info.profile_idc, g_asm.info.level_idc);
  for (int i = 0; i < c.n_idr_frames; ++i) printf("%s%llu", i ? "," : "", (unsigned long long)c.idr_frames[i]);
  printf("]}\n");
  return 0;
}

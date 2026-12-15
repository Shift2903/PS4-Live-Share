/* PS4 Live Share — émetteur : multiplexeur MPEG-TS minimal pour une seule piste H.264.
 *
 * Un programme, une piste vidéo (type 0x1B), aucun audio (docs/SPEC-SOURCE.md §2).
 * PAT et PMT sont répétées devant chaque IDR et au moins toutes les 100 ms ; la PCR est portée
 * par la piste vidéo, dans le premier paquet de chaque image. Les paquets de 188 octets
 * sortent un par un vers le rappel ; le transport SRT les regroupe par 7 (1316 octets). */
#pragma once
#include <stddef.h>
#include <stdint.h>

#define TS_PACKET 188
#define TS_PID_PMT 0x1000
#define TS_PID_VIDEO 0x0100
#define TS_PCR_DELAY_90K 9000   /* la PCR précède la PTS de 100 ms */
#define TS_TABLES_PERIOD_90K 9000  /* PAT/PMT au moins toutes les 100 ms */

typedef void (*ts_out_cb)(void *user, const uint8_t pkt[TS_PACKET]);

typedef struct {
  uint8_t cc_pat, cc_pmt, cc_video;
  int tables_sent;
  uint64_t last_tables_pts;
  ts_out_cb cb;
  void *user;
  uint64_t packets;
} ts_mux;

void ts_mux_init(ts_mux *m, ts_out_cb cb, void *user);

/* Une image complète (Annex B), sa PTS en 90 kHz (33 bits), et si c'est un IDR.
 * Sans images B, DTS = PTS : seule la PTS est écrite. */
void ts_mux_write_au(ts_mux *m, const uint8_t *au, size_t len, uint64_t pts90k, int idr);

uint32_t ts_crc32(const uint8_t *p, size_t n);   /* CRC MPEG-2 des tables PSI */

/* PS4 Live Share — émetteur : multiplexeur MPEG-TS. Voir tsmux.h. */
#include "tsmux.h"

#include <string.h>

uint32_t ts_crc32(const uint8_t *p, size_t n) {
  uint32_t crc = 0xffffffffu;
  while (n--) {
    crc ^= (uint32_t)*p++ << 24;
    for (int i = 0; i < 8; ++i) crc = (crc & 0x80000000u) ? (crc << 1) ^ 0x04c11db7u : crc << 1;
  }
  return crc;
}

void ts_mux_init(ts_mux *m, ts_out_cb cb, void *user) {
  memset(m, 0, sizeof *m);
  m->cb = cb;
  m->user = user;
}

static void emit(ts_mux *m, const uint8_t *pkt) {
  m->packets++;
  m->cb(m->user, pkt);
}

/* Une table PSI tient dans un paquet : en-tête, pointer_field, section, bourrage 0xff. */
static void write_psi(ts_mux *m, uint16_t pid, uint8_t *cc, const uint8_t *section, size_t len) {
  uint8_t pkt[TS_PACKET];
  memset(pkt, 0xff, sizeof pkt);
  pkt[0] = 0x47;
  pkt[1] = 0x40 | (uint8_t)(pid >> 8);         /* payload_unit_start */
  pkt[2] = (uint8_t)pid;
  pkt[3] = 0x10 | (*cc & 0x0f);                /* charge utile seule */
  *cc = (uint8_t)((*cc + 1) & 0x0f);
  pkt[4] = 0;                                  /* pointer_field */
  memcpy(pkt + 5, section, len);
  emit(m, pkt);
}

static size_t finish_section(uint8_t *s, size_t body_end) {
  /* section_length = octets après le champ longueur, CRC compris */
  size_t section_length = body_end - 3 + 4;
  s[1] = (uint8_t)(0xb0 | (section_length >> 8));
  s[2] = (uint8_t)section_length;
  uint32_t crc = ts_crc32(s, body_end);
  s[body_end] = (uint8_t)(crc >> 24);
  s[body_end + 1] = (uint8_t)(crc >> 16);
  s[body_end + 2] = (uint8_t)(crc >> 8);
  s[body_end + 3] = (uint8_t)crc;
  return body_end + 4;
}

static void write_tables(ts_mux *m) {
  uint8_t pat[16] = {
      0x00, 0, 0,                 /* table_id, longueur (plus tard) */
      0x00, 0x01,                 /* transport_stream_id */
      0xc1, 0x00, 0x00,           /* version 0, current, section 0/0 */
      0x00, 0x01,                 /* program_number 1 */
      (uint8_t)(0xe0 | (TS_PID_PMT >> 8)), (uint8_t)TS_PID_PMT,
  };
  write_psi(m, 0x0000, &m->cc_pat, pat, finish_section(pat, 12));

  uint8_t pmt[24] = {
      0x02, 0, 0,
      0x00, 0x01,                 /* program_number */
      0xc1, 0x00, 0x00,
      (uint8_t)(0xe0 | (TS_PID_VIDEO >> 8)), (uint8_t)TS_PID_VIDEO,   /* PCR_PID */
      0xf0, 0x00,                 /* program_info_length 0 */
      0x1b,                       /* H.264 */
      (uint8_t)(0xe0 | (TS_PID_VIDEO >> 8)), (uint8_t)TS_PID_VIDEO,
      0xf0, 0x00,                 /* ES_info_length 0 */
  };
  write_psi(m, TS_PID_PMT, &m->cc_pmt, pmt, finish_section(pmt, 17));
  m->tables_sent = 1;
}

static void put_ts(uint8_t *p, uint8_t prefix, uint64_t t) {
  t &= 0x1ffffffffull;
  p[0] = (uint8_t)(prefix | ((t >> 29) & 0x0e) | 1);
  p[1] = (uint8_t)(t >> 22);
  p[2] = (uint8_t)(((t >> 14) & 0xfe) | 1);
  p[3] = (uint8_t)(t >> 7);
  p[4] = (uint8_t)(((t << 1) & 0xfe) | 1);
}

void ts_mux_write_au(ts_mux *m, const uint8_t *au, size_t len, uint64_t pts90k, int idr) {
  /* PAT/PMT devant chaque IDR et au moins toutes les 100 ms (comme ffmpeg ; la norme de
   * surveillance TR 101 290 exige au plus 500 ms) : un lecteur qui arrive en cours de
   * route trouve vite le programme. */
  uint64_t since = (pts90k - m->last_tables_pts) & 0x1ffffffffull;
  if (idr || !m->tables_sent || since >= TS_TABLES_PERIOD_90K) {
    write_tables(m);
    m->last_tables_pts = pts90k;
  }

  uint8_t pes[14];
  pes[0] = 0; pes[1] = 0; pes[2] = 1; pes[3] = 0xe0;   /* flux vidéo 0 */
  pes[4] = 0; pes[5] = 0;                               /* longueur 0 : non bornée (vidéo) */
  pes[6] = 0x84;                                        /* '10', data_alignment_indicator */
  pes[7] = 0x80;                                        /* PTS seule */
  pes[8] = 5;
  put_ts(pes + 9, 0x20, pts90k);

  uint64_t pcr = (pts90k - TS_PCR_DELAY_90K) & 0x1ffffffffull;
  size_t total = sizeof pes + len, done = 0;
  int first = 1;
  while (done < total) {
    uint8_t pkt[TS_PACKET];
    size_t left = total - done;
    pkt[0] = 0x47;
    pkt[1] = (uint8_t)((first ? 0x40 : 0) | (TS_PID_VIDEO >> 8));
    pkt[2] = (uint8_t)TS_PID_VIDEO;

    /* Champ d'adaptation : PCR (+ accès aléatoire) dans le 1er paquet de l'image,
     * et bourrage dans le dernier si la charge utile ne remplit pas le paquet. */
    size_t af = first ? 8 : 0;                 /* octets d'adaptation, champ longueur compris */
    if (left < TS_PACKET - 4 - af) af = TS_PACKET - 4 - left;
    size_t pos = 4;
    if (af) {
      pkt[3] = 0x30 | (m->cc_video & 0x0f);
      pkt[4] = (uint8_t)(af - 1);              /* adaptation_field_length */
      pos = 5;
      if (af >= 2) {
        pkt[pos++] = (uint8_t)((first ? 0x10 : 0) | (first && idr ? 0x40 : 0));
        if (first) {
          pkt[pos++] = (uint8_t)(pcr >> 25);
          pkt[pos++] = (uint8_t)(pcr >> 17);
          pkt[pos++] = (uint8_t)(pcr >> 9);
          pkt[pos++] = (uint8_t)(pcr >> 1);
          pkt[pos++] = (uint8_t)(((pcr & 1) << 7) | 0x7e);
          pkt[pos++] = 0x00;
        }
        while (pos < 4 + af) pkt[pos++] = 0xff;
      }
    } else {
      pkt[3] = 0x10 | (m->cc_video & 0x0f);
    }
    m->cc_video = (uint8_t)((m->cc_video + 1) & 0x0f);

    size_t n = TS_PACKET - pos;                /* = left dans le dernier paquet */
    for (size_t i = 0; i < n; ++i) {
      size_t k = done + i;
      pkt[pos + i] = k < sizeof pes ? pes[k] : au[k - sizeof pes];
    }
    done += n;
    emit(m, pkt);
    first = 0;
  }
}

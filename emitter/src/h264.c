/* PS4 Live Share — émetteur : analyse H.264 (Annex B). Voir h264.h. */
#include "h264.h"

#include <string.h>

/* ---------- lecture de bits (RBSP, octets d'émulation retirés) ---------- */
typedef struct {
  uint8_t rbsp[H264_MAX_PARAM];
  size_t len, pos;  /* pos en bits */
  int err;
} bits;

static void bits_init(bits *b, const uint8_t *nal, size_t len, size_t max_bytes) {
  b->len = b->pos = 0;
  b->err = 0;
  int zeros = 0;
  for (size_t i = 1; i < len && b->len < sizeof b->rbsp && b->len < max_bytes; ++i) {
    if (zeros >= 2 && nal[i] == 3) { zeros = 0; continue; }  /* 00 00 03 -> 00 00 */
    zeros = nal[i] == 0 ? zeros + 1 : 0;
    b->rbsp[b->len++] = nal[i];
  }
}

static unsigned bit1(bits *b) {
  if (b->pos >= b->len * 8) { b->err = 1; return 0; }
  unsigned v = (b->rbsp[b->pos >> 3] >> (7 - (b->pos & 7))) & 1u;
  b->pos++;
  return v;
}

static unsigned bitsn(bits *b, int n) {
  unsigned v = 0;
  while (n--) v = (v << 1) | bit1(b);
  return v;
}

static unsigned ue(bits *b) {
  int lz = 0;
  while (!bit1(b)) {
    if (b->err || ++lz > 31) { b->err = 1; return 0; }
  }
  return lz ? ((1u << lz) - 1u + bitsn(b, lz)) : 0u;
}

static int se(bits *b) {
  unsigned k = ue(b);
  return (k & 1) ? (int)((k + 1) / 2) : -(int)(k / 2);
}

static void skip_scaling_list(bits *b, int size) {
  int last = 8, next = 8;
  for (int j = 0; j < size && !b->err; ++j) {
    if (next) next = (last + se(b) + 256) % 256;
    last = next ? next : last;
  }
}

int h264_parse_sps(const uint8_t *nal, size_t len, h264_sps_info *out) {
  memset(out, 0, sizeof *out);
  if (len < 4 || (nal[0] & 0x1f) != H264_NAL_SPS) return -1;
  bits b;
  bits_init(&b, nal, len, sizeof b.rbsp);
  out->profile_idc = (int)bitsn(&b, 8);
  bitsn(&b, 8);                         /* constraint_set flags */
  out->level_idc = (int)bitsn(&b, 8);
  ue(&b);                               /* seq_parameter_set_id */
  unsigned chroma = 1;
  switch (out->profile_idc) {
    case 100: case 110: case 122: case 244: case 44: case 83: case 86:
    case 118: case 128: case 138: case 139: case 134: case 135:
      chroma = ue(&b);
      if (chroma == 3) bit1(&b);         /* separate_colour_plane_flag */
      ue(&b); ue(&b);                   /* bit_depth_luma/chroma_minus8 */
      bit1(&b);                         /* qpprime_y_zero_transform_bypass */
      if (bit1(&b)) {                   /* seq_scaling_matrix_present */
        for (int i = 0; i < (chroma == 3 ? 12 : 8); ++i)
          if (bit1(&b)) skip_scaling_list(&b, i < 6 ? 16 : 64);
      }
      break;
    default: break;
  }
  ue(&b);                               /* log2_max_frame_num_minus4 */
  unsigned poc_type = ue(&b);
  if (poc_type == 0) {
    ue(&b);
  } else if (poc_type == 1) {
    bit1(&b); se(&b); se(&b);
    unsigned n = ue(&b);
    if (n > 255) return -1;
    for (unsigned i = 0; i < n; ++i) se(&b);
  }
  ue(&b);                               /* max_num_ref_frames */
  bit1(&b);                             /* gaps_in_frame_num_allowed */
  unsigned w_mbs = ue(&b) + 1, h_units = ue(&b) + 1;
  out->frame_mbs_only = (int)bit1(&b);
  if (!out->frame_mbs_only) bit1(&b);   /* mb_adaptive_frame_field */
  bit1(&b);                             /* direct_8x8_inference */
  unsigned cl = 0, cr = 0, ct = 0, cb = 0;
  if (bit1(&b)) { cl = ue(&b); cr = ue(&b); ct = ue(&b); cb = ue(&b); }
  if (b.err || w_mbs > 1024 || h_units > 1024) return -1;
  unsigned cx = (chroma == 0 || chroma == 3) ? 1 : 2;
  unsigned cy = (chroma == 1 ? 2u : 1u) * (2u - (unsigned)out->frame_mbs_only);
  long w = (long)w_mbs * 16 - (long)cx * (cl + cr);
  long h = (long)(2 - out->frame_mbs_only) * h_units * 16 - (long)cy * (ct + cb);
  if (w <= 0 || h <= 0) return -1;
  out->width = (int)w;
  out->height = (int)h;
  out->valid = 1;
  return 0;
}

int h264_slice_type(const uint8_t *nal, size_t len, unsigned *first_mb) {
  bits b;
  bits_init(&b, nal, len, 16);          /* les premiers octets suffisent */
  unsigned mb = ue(&b), t = ue(&b);
  if (b.err) return -1;
  if (first_mb) *first_mb = mb;
  return (int)(t % 5);
}

/* ---------- assembleur d'unités d'accès ---------- */
static const uint8_t kStart[4] = {0, 0, 0, 1};
static const uint8_t kAud[6] = {0, 0, 0, 1, H264_NAL_AUD, 0xf0};

void h264_asm_init(h264_assembler *a, h264_au_cb cb, void *user) {
  memset(a, 0, sizeof *a);
  a->cb = cb;
  a->user = user;
  a->buf_len = (size_t)-1;  /* pas encore de code de début vu */
}

static void au_clear(h264_assembler *a) {
  a->au_len = 0;
  a->au_has_vcl = a->au_idr = a->au_has_b = a->au_has_sps = a->au_has_pps = 0;
  a->au_params_added = 0;
}

void h264_asm_reset(h264_assembler *a) {
  au_clear(a);
  a->buf_len = (size_t)-1;
  a->started = 0;           /* repartir sur un IDR */
}

static int au_append(h264_assembler *a, const uint8_t *p, size_t n) {
  if (a->au_len + n > sizeof a->au) return -1;
  memcpy(a->au + a->au_len, p, n);
  a->au_len += n;
  return 0;
}

static int au_append_nal(h264_assembler *a, const uint8_t *nal, size_t len) {
  if (a->au_len == 0 && au_append(a, kAud, sizeof kAud)) return -1;
  if (au_append(a, kStart, sizeof kStart)) return -1;
  return au_append(a, nal, len);
}

static void au_finish(h264_assembler *a) {
  if (!a->au_has_vcl) { au_clear(a); return; }
  if (!a->started) {
    if (!a->au_idr) { a->waiting_drops++; au_clear(a); return; }
    a->started = 1;
  }
  h264_au au = {a->au, a->au_len, a->au_idr, a->au_has_b, a->au_params_added};
  a->aus++;
  if (a->au_idr) a->idrs++;
  if (a->cb) a->cb(a->user, &au);
  au_clear(a);
}

static void on_nal(h264_assembler *a, const uint8_t *nal, size_t len) {
  if (len == 0) return;
  a->nals++;
  int type = nal[0] & 0x1f;
  int vcl = type == H264_NAL_SLICE || type == H264_NAL_IDR;
  unsigned first_mb = 0;
  int st = vcl ? h264_slice_type(nal, len, &first_mb) : -1;

  /* Début d'une nouvelle image (H.264 §7.4.1.2.3) */
  if (a->au_has_vcl &&
      ((!vcl && (type == H264_NAL_AUD || type == H264_NAL_SPS || type == H264_NAL_PPS ||
                 type == H264_NAL_SEI || (type >= 14 && type <= 18))) ||
       (vcl && first_mb == 0))) {
    au_finish(a);
  }

  int bad = 0;
  switch (type) {
    case H264_NAL_AUD:
    case 12:                                   /* bourrage : inutile */
      return;
    case H264_NAL_SPS:
      if (len <= H264_MAX_PARAM) {
        memcpy(a->sps, nal, len);
        a->sps_len = len;
        h264_parse_sps(nal, len, &a->info);
      }
      a->au_has_sps = 1;
      bad = au_append_nal(a, nal, len);
      break;
    case H264_NAL_PPS:
      if (len <= H264_MAX_PARAM) { memcpy(a->pps, nal, len); a->pps_len = len; }
      a->au_has_pps = 1;
      bad = au_append_nal(a, nal, len);
      break;
    default:
      if (vcl) {
        if (type == H264_NAL_IDR && !a->au_idr && (!a->au_has_sps || !a->au_has_pps) &&
            a->sps_len && a->pps_len) {
          /* SPS/PPS manquants devant l'IDR : on remet ceux du cache (spec §2). */
          if (!a->au_has_sps) bad |= au_append_nal(a, a->sps, a->sps_len);
          if (!a->au_has_pps) bad |= au_append_nal(a, a->pps, a->pps_len);
          a->au_has_sps = a->au_has_pps = 1;
          a->params_added++;
          a->au_params_added = 1;
        }
        if (type == H264_NAL_IDR) a->au_idr = 1;
        if (st == 1) { a->au_has_b = 1; a->b_slices++; }
        a->au_has_vcl = 1;
      }
      bad |= au_append_nal(a, nal, len);
  }
  if (bad) {                                   /* image trop grosse : abandon propre */
    a->oversize++;
    au_clear(a);
    a->started = 0;
  }
}

void h264_asm_push(h264_assembler *a, const uint8_t *data, size_t len) {
  for (size_t i = 0; i < len; ++i) {
    uint8_t c = data[i];
    if (a->buf_len == (size_t)-1) {            /* recherche du premier code de début */
      a->buf[0] = a->buf[1];
      a->buf[1] = a->buf[2];
      a->buf[2] = c;
      if (a->buf[0] == 0 && a->buf[1] == 0 && a->buf[2] == 1) a->buf_len = 0;
      continue;
    }
    if (a->buf_len >= sizeof a->buf) {         /* NAL démesuré : on le jette */
      a->oversize++;
      a->buf_len = (size_t)-1;
      a->buf[0] = a->buf[1] = a->buf[2] = 0xff;
      au_clear(a);
      a->started = 0;
      continue;
    }
    a->buf[a->buf_len++] = c;
    size_t n = a->buf_len;
    if (c == 1 && n >= 3 && a->buf[n - 2] == 0 && a->buf[n - 3] == 0) {
      size_t end = n - 3;
      while (end > 0 && a->buf[end - 1] == 0) --end;   /* zéros du code de début long */
      on_nal(a, a->buf, end);
      a->buf_len = 0;
    }
  }
}

void h264_asm_flush(h264_assembler *a) {
  if (a->buf_len != (size_t)-1 && a->buf_len > 0) {
    size_t end = a->buf_len;
    while (end > 0 && a->buf[end - 1] == 0) --end;
    on_nal(a, a->buf, end);
  }
  a->buf_len = (size_t)-1;
  au_finish(a);
}

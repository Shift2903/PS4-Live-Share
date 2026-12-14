/* PS4 Live Share — émetteur : analyse H.264 (Annex B).
 *
 * Découpe un flux Annex B en NAL, regroupe les NAL en unités d'accès (une image),
 * lit les SPS (profil, niveau, définition) et le type des tranches (I/P/B),
 * et garde en mémoire le dernier SPS/PPS pour les remettre devant chaque IDR
 * si la source les a omis (docs/SPEC-SOURCE.md §2 et §3.3).
 *
 * Code C11 portable, sans allocation dynamique : il tourne tel quel sur le PC
 * (tests) et sur la console (SDK ps4-payload-dev). */
#pragma once
#include <stddef.h>
#include <stdint.h>

enum {
  H264_NAL_SLICE = 1,
  H264_NAL_IDR = 5,
  H264_NAL_SEI = 6,
  H264_NAL_SPS = 7,
  H264_NAL_PPS = 8,
  H264_NAL_AUD = 9,
};

#define H264_MAX_PARAM 256        /* taille max d'un SPS ou d'un PPS gardé */
#define H264_MAX_AU (2u << 20)    /* 2 Mio : une image 720p à 10 Mb/s fait ~20 Kio */

typedef struct {
  int profile_idc, level_idc;
  int width, height;
  int frame_mbs_only;
  int valid;
} h264_sps_info;

/* Lit un SPS (NAL complet, en-tête compris, sans code de début). 0 = OK. */
int h264_parse_sps(const uint8_t *nal, size_t len, h264_sps_info *out);

/* Type de tranche d'un NAL 1 ou 5 : 0=P, 1=B, 2=I, 3=SP, 4=SI ; -1 si illisible.
 * first_mb reçoit first_mb_in_slice (0 = première tranche de l'image). */
int h264_slice_type(const uint8_t *nal, size_t len, unsigned *first_mb);

/* Unité d'accès terminée, prête à être multiplexée. */
typedef struct {
  const uint8_t *data;   /* Annex B, AUD en tête, SPS/PPS devant chaque IDR */
  size_t len;
  int idr;               /* contient une tranche IDR */
  int has_b;             /* contient une tranche B (interdit par la spec) */
  int sps_pps_added;     /* SPS/PPS absents devant l'IDR : remis depuis le cache */
} h264_au;

typedef void (*h264_au_cb)(void *user, const h264_au *au);

/* Assembleur : on lui donne des octets Annex B dans n'importe quel découpage
 * (paquets réseau), il rend les unités d'accès complètes au rappel. */
typedef struct {
  uint8_t buf[H264_MAX_AU];      /* NAL en cours de réception */
  size_t buf_len;
  uint8_t au[H264_MAX_AU + 2 * H264_MAX_PARAM + 16];
  size_t au_len;
  int au_has_vcl, au_idr, au_has_b, au_has_sps, au_has_pps, au_params_added;
  uint8_t sps[H264_MAX_PARAM], pps[H264_MAX_PARAM];
  size_t sps_len, pps_len;
  h264_sps_info info;
  h264_au_cb cb;
  void *user;
  /* compteurs utiles aux tests et au journal */
  uint64_t nals, aus, idrs, b_slices, oversize, params_added, waiting_drops;
  int started;                   /* 1 dès la première unité commençant par un IDR */
} h264_assembler;

void h264_asm_init(h264_assembler *a, h264_au_cb cb, void *user);
void h264_asm_push(h264_assembler *a, const uint8_t *data, size_t len);
void h264_asm_flush(h264_assembler *a);   /* fin de flux : rend la dernière image */
void h264_asm_reset(h264_assembler *a);   /* coupure : oublie l'image en cours */

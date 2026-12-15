/* PS4 Live Share — émetteur : lecture des réglages. Voir config.h. */
#include "config.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "crypto.h"

#define PBS_SCAN_EXTRA 9

static void trim(char *s) {
  size_t n = strlen(s);
  while (n && (s[n - 1] == '\r' || s[n - 1] == '\n' || s[n - 1] == ' ' || s[n - 1] == '\t')) s[--n] = 0;
  size_t i = 0;
  while (s[i] == ' ' || s[i] == '\t') ++i;
  if (i) memmove(s, s + i, n - i + 1);
}

static int copy(char *dst, size_t cap, const char *v) {
  size_t n = strlen(v);
  if (n >= cap) return -1;
  memcpy(dst, v, n + 1);
  return 0;
}

int config_load(const char *path, emitter_config *cfg, char *err, size_t errlen) {
  memset(cfg, 0, sizeof *cfg);
  cfg->server_port = 8890;
  cfg->key_len = 16;
  cfg->latency_ms = 200;
  cfg->pbs_port = 7520;
  cfg->keyframe_ms = 1000;
  snprintf(cfg->pbs_host, sizeof cfg->pbs_host, "127.0.0.1");
  FILE *f = fopen(path, "rb");
  if (!f) { snprintf(err, errlen, "fichier de réglages illisible : %s", path); return -1; }
  char line[512];
  int lineno = 0, rc = 0;
  while (fgets(line, sizeof line, f)) {
    ++lineno;
    if (lineno == 1 && (unsigned char)line[0] == 0xef && (unsigned char)line[1] == 0xbb &&
        (unsigned char)line[2] == 0xbf)
      memmove(line, line + 3, strlen(line + 3) + 1);       /* BOM UTF-8 de Windows */
    trim(line);
    if (!line[0] || line[0] == '#') continue;
    char *eq = strchr(line, '=');
    if (!eq) continue;
    *eq = 0;
    char *k = line, *v = eq + 1;
    trim(k); trim(v);
    int bad = 0;
    if (!strcmp(k, "SERVER_HOST")) bad = copy(cfg->server_host, sizeof cfg->server_host, v);
    else if (!strcmp(k, "SERVER_PORT")) cfg->server_port = atoi(v);
    else if (!strcmp(k, "PUBLISH_PASS")) bad = copy(cfg->publish_pass, sizeof cfg->publish_pass, v);
    else if (!strcmp(k, "SRT_PASSPHRASE")) bad = copy(cfg->srt_passphrase, sizeof cfg->srt_passphrase, v);
    else if (!strcmp(k, "SRT_KEY_LEN")) cfg->key_len = atoi(v);
    else if (!strcmp(k, "SRT_LATENCY_MS")) cfg->latency_ms = atoi(v);
    else if (!strcmp(k, "PBS_PORT")) cfg->pbs_port = atoi(v);
    else if (!strcmp(k, "PBS_HOST")) bad = copy(cfg->pbs_host, sizeof cfg->pbs_host, v);
    else if (!strcmp(k, "KEYFRAME_MS")) cfg->keyframe_ms = atoi(v);
    else if (!strcmp(k, "LOG_FILE")) bad = copy(cfg->log_file, sizeof cfg->log_file, v);
    else if (!strcmp(k, "STOP_FILE")) bad = copy(cfg->stop_file, sizeof cfg->stop_file, v);
    if (bad) { snprintf(err, errlen, "valeur trop longue pour %s (ligne %d)", k, lineno); rc = -1; break; }
  }
  crypto_wipe(line, sizeof line);
  fclose(f);
  if (rc) { config_wipe(cfg); return rc; }
  const char *missing = !cfg->server_host[0] ? "SERVER_HOST" : !cfg->publish_pass[0] ? "PUBLISH_PASS"
                        : !cfg->srt_passphrase[0] ? "SRT_PASSPHRASE" : NULL;
  if (missing) { snprintf(err, errlen, "réglage manquant : %s", missing); config_wipe(cfg); return -1; }
  size_t pl = strlen(cfg->srt_passphrase);
  if (pl < 10 || pl > 79) { snprintf(err, errlen, "SRT_PASSPHRASE doit faire 10 à 79 caractères"); config_wipe(cfg); return -1; }
  if (cfg->key_len != 16 && cfg->key_len != 24 && cfg->key_len != 32) { snprintf(err, errlen, "SRT_KEY_LEN doit valoir 16, 24 ou 32"); config_wipe(cfg); return -1; }
  if (cfg->server_port <= 0 || cfg->server_port > 65535 || cfg->pbs_port <= 0 || cfg->pbs_port > 65535 - PBS_SCAN_EXTRA) { snprintf(err, errlen, "port invalide"); config_wipe(cfg); return -1; }
  if (cfg->keyframe_ms < 250 || cfg->keyframe_ms > 2000) { snprintf(err, errlen, "KEYFRAME_MS hors de 250 à 2000"); config_wipe(cfg); return -1; }
  if (!cfg->pbs_host[0]) { snprintf(err, errlen, "PBS_HOST vide"); config_wipe(cfg); return -1; }
  if (cfg->latency_ms < 20 || cfg->latency_ms > 8000) { snprintf(err, errlen, "SRT_LATENCY_MS hors de 20 à 8000"); config_wipe(cfg); return -1; }
  snprintf(cfg->streamid, sizeof cfg->streamid, "publish:live:ps4:%s", cfg->publish_pass);
  return 0;
}

void config_wipe(emitter_config *cfg) { crypto_wipe(cfg, sizeof *cfg); }

/* Petit programme envoyé au chargeur : demande l'arrêt de l'émetteur (fichier « stop » de config.ini). */
#include <fcntl.h>
#include <unistd.h>
int main(void) {
  int f = open("/data/ps4-live-share/stop", O_WRONLY | O_CREAT, 0666);
  if (f < 0) return 1;
  close(f); return 0;
}

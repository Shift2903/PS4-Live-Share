#!/usr/bin/env bash
# Exploitation du serveur, à lancer sur le VPS dans le dossier d'installation.
#   ./serveur.sh demarrer | arreter | redemarrer     (arrêté, il le reste même si le VPS redémarre)
#   sudo ./serveur.sh diagnostic                     contrôle tout, ne change rien ; code 0 si tout va bien
#   sudo ./serveur.sh suivre [minutes]               note la liaison de la console toutes les 5 s dans suivi-*.csv
# Aucun secret n'est affiché ; les adresses des spectateurs sont masquées.
set -uo pipefail
cd "$(dirname "$0")"
H="${PLS_HOTE:-stream.ondewave.fr}"; KO=0
ok()  { echo "  [OK]        $1"; }
att() { echo "  [ATTENTION] $1"; [[ -z "${2:-}" ]] || echo "              -> $2"; KO=$((KO+1)); }
info() { echo "              $1"; }
root() { [[ $EUID -eq 0 ]] || { echo "À lancer avec sudo." >&2; exit 2; }; }
# L'API n'écoute que dans le conteneur : on y entre pour la lire.
api() { local pid; pid=$(docker inspect -f '{{.State.Pid}}' mediamtx 2>/dev/null) && [[ "$pid" -gt 0 ]] && nsenter -t "$pid" -n curl -s -m 4 "http://127.0.0.1:9997/v3/$1"; }
# Une ligne par source SRT : débit, aller-retour (ms), reçus, perdus, renvoyés, abandonnés, réserve (ms)
source_srt() { api srtconns/list | python3 -c '
import json,sys
try: L=json.load(sys.stdin)["items"]
except Exception: sys.exit(0)
for c in L:
    if c.get("state")=="publish": print(*[round(c.get(k) or 0,1) for k in ("mbpsReceiveRate","msRTT","packetsReceived","packetsReceivedLoss","packetsReceivedRetrans","packetsReceivedDrop","msReceiveTsbPdDelay")],sep=",")'; }

diagnostic() {
  root
  echo "1. Programmes"
  for c in mediamtx caddy; do
    e=$(docker inspect -f '{{.State.Status}} {{.RestartCount}}' $c 2>/dev/null || echo "absent 0")
    [[ "$e" == running* ]] && ok "$c tourne" || att "$c : ${e% *}" "./serveur.sh demarrer, puis : docker logs --tail 50 $c"
    (( ${e##* } < 3 )) || att "$c a redémarré ${e##* } fois tout seul" "docker logs --tail 100 $c"
  done
  echo "2. Réseau"
  for p in udp:8890:console udp:8189:vidéo tcp:8189:"vidéo (repli)" tcp:443:HTTPS tcp:80:certificat; do IFS=: read -r t n q <<<"$p"
    [[ -n "$(ss -H -ln"${t:0:1}" "sport = :$n")" ]] && ok "port $n/$t ouvert ($q)" || att "rien n'écoute sur $n/$t ($q)"; done
  IP=$(. ./secrets.env; echo "$PUBLIC_IP"); D=$(getent ahostsv4 "$H" | awk 'NR==1{print $1}')
  [[ "$D" == "$IP" ]] && ok "$H mène à ce serveur" || att "$H mène à « ${D:-rien} », pas à ce serveur" "Cloudflare : enregistrement A stream, nuage gris"
  F=$(openssl s_client -connect 127.0.0.1:443 -servername "$H" </dev/null 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2)
  if [[ -z "$F" ]]; then att "pas de certificat HTTPS" "DNS et port 80 d'abord, puis : docker logs caddy | grep -i error"
  else J=$(( ($(date -d "$F" +%s) - $(date +%s)) / 86400 )); if (( J > 14 )) || docker exec caddy printenv PLS_TLS 2>/dev/null | grep -q internal; then ok "certificat valable encore $J jour(s)"; else att "certificat expiré dans $J jour(s)" "docker compose restart caddy"; fi; fi
  E=$(awk '/^Udp:/{n++; if(n==1){for(i=2;i<=NF;i++)k[i]=$i}else for(i=2;i<=NF;i++)if(k[i]=="RcvbufErrors")print $i}' /proc/net/snmp); (( E < 100 )) && ok "aucun engorgement UDP ($E)" || att "$E paquets UDP jetés faute de place depuis le démarrage" "relancer setup-vps.sh (tampons réseau)"
  echo "3. Direct"
  api config/global/get | grep -q logLevel && ok "mesures de MediaMTX lisibles" || att "MediaMTX ne répond pas à ses mesures"
  S=$(source_srt)
  if [[ -z "$S" ]]; then info "aucune source en ce moment. Si la console devrait émettre : vérifier SERVER_HOST, les deux secrets, puis emitter.log"
  else IFS=, read -r mb rtt rx perdu ren drop res <<<"${S%%$'\n'*}"; ok "console connectée : $mb Mb/s, aller-retour $rtt ms, réserve $res ms"
    P=$(awk -v a="$drop" -v b="$rx" 'BEGIN{printf "%.2f", b? 100*a/b : 0}'); info "paquets : $perdu manquants, $ren renvoyés, $drop abandonnés ($P %)"
    awk -v p="$P" 'BEGIN{exit !(p<0.5)}' && ok "pertes définitives faibles" || att "$P % de paquets perdus pour de bon" "Wi-Fi de la console, ou réserve SRT trop courte"; fi
  N=$(api webrtcsessions/list | python3 -c 'import json,sys; print(sum(x.get("state")=="read" for x in json.load(sys.stdin)["items"]))' 2>/dev/null); info "spectateurs connectés : ${N:-?}"
  A=$(docker logs --since 24h mediamtx 2>&1 | grep -ciE "authentication (failed|error)|failed to authenticate"); (( A < 50 )) && ok "codes refusés en 24 h : $A" || att "$A codes refusés en 24 h" "quelqu'un essaie des codes, ou un ancien lien circule"
  info "derniers événements :"; docker logs --tail 400 mediamtx 2>&1 | grep -E "is publishing|closed:|ERR" | grep -v "no stream is available" | tail -5 | sed -E 's/([0-9]{1,3}\.[0-9]{1,3})\.[0-9]{1,3}\.[0-9]{1,3}/\1.x.x/g; s/^/                /'
  echo "4. Machine"
  U=$(df --output=pcent . | tail -1 | tr -dc 0-9); (( U < 85 )) && ok "disque utilisé à $U %" || att "disque utilisé à $U %" "docker system prune"
  M=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo); (( M > 150 )) && ok "mémoire disponible : $M Mo" || att "mémoire disponible : $M Mo"
  ok "charge : $(cut -d' ' -f1-3 /proc/loadavg) pour $(nproc) cœur(s)"
  [[ ! -f /var/run/reboot-required ]] || att "mise à jour de sécurité en attente d'un redémarrage" "hors direct : sudo reboot"
  I=$(ip -4 route show default | awk '{print $5; exit}'); [[ -z "$I" ]] || info "trafic sorti depuis le démarrage : $(( $(cat "/sys/class/net/$I/statistics/tx_bytes") / 1000000000 )) Go"
  echo; echo "Résultat : $KO point(s) à regarder."; (( KO == 0 ))
}

suivre() {
  root; local f fin; f="suivi-$(date +%F_%Hh%M).csv"; fin=$(( $(date +%s) + ${1:-30} * 60 ))
  echo "heure_unix,mbps,aller_retour_ms,recus,manquants,renvoyes,abandonnes,reserve_ms" > "$f"; echo "Suivi dans $f (Ctrl+C pour arrêter)"
  while (( $(date +%s) < fin )); do S=$(source_srt); echo "$(date +%s),${S%%$'\n'*}" | tee -a "$f"; sleep 5; done
}

case "${1:-}" in
  demarrer) docker compose up -d;;
  arreter) docker compose stop;;
  redemarrer) docker compose restart;;
  diagnostic) diagnostic;;
  suivre) suivre "${2:-30}";;
  *) sed -n '2,7p' "$0"; exit 1;;
esac

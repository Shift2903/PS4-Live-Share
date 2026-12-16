#!/usr/bin/env bash
# Essai du serveur installé, sur la machine même (root). Vérifie accès, refus, révocation et vidéo en WebRTC.
# Usage : sudo ./essai-serveur.sh <dossier du serveur> <video.h264>
[[ -f "${1:-}/secrets.env" && -s "${2:-}" ]] || { echo "Dossier du serveur ou vidéo introuvable. Usage : sudo $0 <dossier du serveur> <video.h264>" >&2; exit 2; }
V="$(realpath "$2")"; cd "$1"; KO=0
ok() { if [[ "$1" == "$2" ]]; then echo "  [OK]     $3 ($1)"; else echo "  [ECHEC]  $3 (obtenu $1, attendu $2)"; KO=$((KO+1)); fi; }
H=stream.ondewave.fr; IP=$(. ./secrets.env; echo "$PUBLIC_IP"); [[ -f a-recuperer.txt ]] && . ./a-recuperer.txt
W() { curl -sk -o /dev/null -w '%{http_code}' --resolve $H:443:$IP "$@"; }
SDP=$'v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=-\r\nt=0 0\r\na=group:BUNDLE 0\r\na=fingerprint:sha-256 00:11:22:33:44:55:66:77:88:99:AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99:AA:BB:CC:DD:EE:FF\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\nc=IN IP4 0.0.0.0\r\na=mid:0\r\na=recvonly\r\na=ice-ufrag:abcd\r\na=ice-pwd:abcdefghijklmnopqrstuvwx\r\na=setup:actpass\r\na=rtcp-mux\r\na=rtpmap:96 H264/90000\r\na=fmtp:96 level-asymmetry-allowed=1;packetization-mode=1;profile-level-id=42e01f\r\n'
whep() { W -X POST -u "viewer:$1" -H 'Content-Type: application/sdp' --data-binary "$SDP" https://$H/live/whep; }
lien() { sed -n 's/.*#token=//p'; }
pub() { ffmpeg -v error -re -r 60 -i /tmp/long.h264 -c copy -f mpegts "srt://$IP:8890?streamid=publish:live:ps4:$1&passphrase=$2&pkt_size=1316&latency=500000" 2>/tmp/pub.err & PUB=$!; }
journal() { docker logs mediamtx 2>&1 | grep -c "$1"; }

for _ in $(seq 20); do cat "$V"; done > /tmp/long.h264      # ffmpeg ne boucle pas un fichier H.264 brut

echo "1. Spectateurs"
for n in essai1 essai2; do ./spectateurs.sh retirer $n >/dev/null 2>&1; done
C1=$(./spectateurs.sh ajouter essai1 | lien); C2=$(./spectateurs.sh ajouter essai2 | lien); sleep 2
ok ${#C1} 24 "code de 24 caractères"; ok "$(grep -c "$C1" conf/mediamtx.yml spectateurs.txt | grep -vc ':0')" 0 "code absent des fichiers du serveur"
ok "$(stat -c %a secrets.env)$(stat -c %a spectateurs.txt)$(stat -c %a .)" 600600700 "droits des fichiers"
echo "2. Publication"
n=$(journal "is publishing"); pub mauvais "$SRT_PASSPHRASE"; sleep 4; ok "$(journal 'is publishing')" $n "mauvais mot de passe de publication refusé"; kill $PUB 2>/dev/null; wait $PUB 2>/dev/null
pub "$PUBLISH_PASS" mauvaisephrasedepasse; sleep 4; ok "$(journal 'is publishing')" $n "mauvaise passphrase refusée"; kill $PUB 2>/dev/null; wait $PUB 2>/dev/null
pub "$PUBLISH_PASS" "$SRT_PASSPHRASE"; sleep 5; ok "$(journal 'is publishing')" $((n+1)) "bonne source acceptée"
n=$(journal "is publishing"); P1=$PUB; pub "$PUBLISH_PASS" "$SRT_PASSPHRASE"; sleep 4; ok "$(journal 'is publishing')" $n "seconde source refusée pendant le direct"; kill $PUB 2>/dev/null; PUB=$P1
echo "3. Lecture"
ok $(whep "$C1") 201 "essai1 accepté"; ok $(whep "$C2") 201 "essai2 accepté"; ok $(whep fauxcode) 401 "faux code refusé"
ok $(W -X POST -H 'Content-Type: application/sdp' --data-binary "$SDP" https://$H/live/whep) 401 "sans code : refusé"
ok $(W https://$H/live) 404 "page intégrée de MediaMTX cachée"; ok $(W https://$H/) 404 "racine cachée"; ok $(W -X POST -u "viewer:$C1" https://$H/autre/whep) 404 "autre chemin caché"
ok "$(curl -sk -D - -o /dev/null --resolve $H:443:$IP -X OPTIONS -H 'Origin: https://live.ondewave.fr' -H 'Access-Control-Request-Method: POST' https://$H/live/whep | tr -d '\r' | sed -n 's/^access-control-allow-origin: //Ip')" https://live.ondewave.fr "CORS : notre site"
ok "$(curl -sk -D - -o /dev/null --resolve $H:443:$IP -X OPTIONS -H 'Origin: https://pirate.example' -H 'Access-Control-Request-Method: POST' https://$H/live/whep | tr -d '\r' | grep -ic 'allow-origin: https://pirate')" 0 "CORS : autre site refusé"
timeout 6 ffmpeg -v error -i "srt://$IP:8890?streamid=read:live:viewer:$C1" -t 1 -f null - >/dev/null 2>&1; ok $([[ $? -ne 0 ]] && echo refus) refus "lecture SRT directe fermée"
echo "4. Révocation à chaud"
n=$(journal "is publishing"); ./spectateurs.sh retirer essai1 >/dev/null; sleep 2
ok $(whep "$C1") 401 "essai1 retiré : refusé"; ok $(whep "$C2") 201 "essai2 toujours accepté"; ok "$(journal 'is publishing')$(kill -0 $PUB && echo vif)" "${n}vif" "direct non coupé"
echo "5. Vidéo en WebRTC, de bout en bout (un second MediaMTX joue le spectateur)"
FP=$(openssl s_client -connect $IP:443 -servername $H </dev/null 2>/dev/null | openssl x509 -fingerprint -sha256 -noout | sed 's/.*=//; s/://g' | tr 'A-F' 'a-f')
mkdir -p /tmp/spect; cat > /tmp/spect/c.yml <<F
srt: no
webrtc: no
hls: no
rtmp: no
moq: no
rtspAddress: 127.0.0.1:18554
rtspTransports: [tcp]
paths:
  vu:
    source: wheps://$H/live/whep
    sourceFingerprint: $FP
    whepBearerToken: ''
F
sed -i "s#wheps://#wheps://viewer:$C2@#" /tmp/spect/c.yml
docker rm -f spect >/dev/null 2>&1; docker run -d --name spect --network host --add-host $H:$IP -v /tmp/spect:/c:ro bluenviron/mediamtx:1.22.1 /c/c.yml >/dev/null
sleep 6; timeout 40 ffmpeg -v error -rtsp_transport tcp -i rtsp://127.0.0.1:18554/vu -t 15 -c copy -y /tmp/vu.ts 2>/dev/null
I=$(ffprobe -v error -count_frames -select_streams v -show_entries stream=width,height,nb_read_frames -of csv=p=0 /tmp/vu.ts | head -1 | tr -d '\r'); echo "      image reçue : $I ; erreurs de décodage : $(ffmpeg -v error -i /tmp/vu.ts -f null - 2>&1 | wc -l)"
ok "$([[ "$(echo "$I" | cut -d, -f3)" -ge 850 && "$I" == 1280,720* ]] && echo oui)" oui "15 s de vidéo 720p60 reçues en WebRTC"
echo "6. Redémarrage et secrets"
kill $PUB 2>/dev/null; docker logs spect 2>&1 | tail -3 | sed "s/$C2/***/g"; docker rm -f spect >/dev/null; rm -rf /tmp/spect /tmp/long.h264
ok "$( (docker logs mediamtx; docker logs caddy) 2>&1 | grep -cE "$C1|$C2|$PUBLISH_PASS|$SRT_PASSPHRASE")" 0 "aucun secret dans les journaux"
docker stats --no-stream --format '      {{.Name}} : CPU {{.CPUPerc}}, mémoire {{.MemUsage}}'
./spectateurs.sh retirer essai2 >/dev/null
echo; echo "Résultat : $KO échec(s)."; exit $KO

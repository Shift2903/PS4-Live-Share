/*
 * PS4 Live Share — lecteur WebRTC (WHEP) pour MediaMTX
 *
 * Fonctionnement :
 *  1. Le spectateur saisit son code (ou arrive via un lien  …/#token=XXXX).
 *  2. Le navigateur envoie une offre SDP en POST à  /live/whep (même adresse que la page)
 *     avec l'en-tête  Authorization: Basic viewer:<code>.
 *  3. MediaMTX vérifie le code, répond avec son SDP, et la vidéo arrive en WebRTC.
 *
 * La sécurité repose sur MediaMTX (qui refuse toute lecture sans le bon code),
 * pas sur cette page : elle ne contient aucun secret.
 */
'use strict';

(() => {
  const T = (s) => (window.Langue ? Langue.t(s) : s);
  const CONFIG = {
    whepUrl: new URL('/live/whep', location.href).href,   // même serveur que la page (application Windows)
    viewerUser: 'viewer',
    retryDelayMs: 4000,        // attente avant une nouvelle tentative
    iceGatherTimeoutMs: 2500,  // collecte des candidats ICE avant l'envoi de l'offre
    disconnectGraceMs: 2000,   // tolérance à une coupure réseau brève
    slowMs: 1500,              // aucune image décodée pendant ce temps => on prévient, sans rien couper
    // Le serveur garde la session de la console pendant 10 s de silence (readTimeout) : un Wi-Fi
    // qui se tait 3 ou 4 s revient tout seul. On n'abandonne donc qu'après ce délai. Un vrai arrêt
    // se voit bien avant : le serveur ferme la connexion.
    stallTimeoutMs: 12000,
  };

  const STORAGE_KEY = 'pls_token';

  const $ = (id) => document.getElementById(id);
  const ui = {
    login: $('login'),
    form: $('login-form'),
    tokenInput: $('token'),
    remember: $('remember'),
    loginError: $('login-error'),
    player: $('player'),
    stage: $('stage'),
    video: $('video'),
    status: $('status'),
    statusText: $('status-text'),
    overlay: $('overlay'),
    overlayText: $('overlay-text'),
    stats: $('stats'),
    btnFullscreen: $('btn-fullscreen'),
    btnStats: $('btn-stats'),
    btnShare: $('btn-share'),
    btnLogout: $('btn-logout'),
  };

  const state = {
    token: null,
    pc: null,
    sessionUrl: null,
    generation: 0,        // invalide les callbacks d'une ancienne connexion
    retryTimer: null,
    disconnectTimer: null,
    statsTimer: null,
    live: false,
    slow: false,          // image figée, message affiché
    everConnected: false, // la vidéo est déjà passée sur ce réseau
    showStats: false,
    lastFrames: 0,
    lastFramesAt: 0,
    lastBytes: 0,
    lastBytesAt: 0,
  };

  /* ------------------------------------------------------------------ */
  /* Jeton                                                               */
  /* ------------------------------------------------------------------ */

  function readTokenFromHash() {
    if (!location.hash) return null;
    const params = new URLSearchParams(location.hash.slice(1));
    const token = params.get('token');
    // Retire le jeton de la barre d'adresse et de l'historique.
    history.replaceState(null, '', location.pathname + location.search);
    return token ? token.trim() : null;
  }

  function loadToken() {
    return readTokenFromHash()
      || sessionStorage.getItem(STORAGE_KEY)
      || localStorage.getItem(STORAGE_KEY);
  }

  function saveToken(token, remember) {
    sessionStorage.setItem(STORAGE_KEY, token);
    if (remember) localStorage.setItem(STORAGE_KEY, token);
    else localStorage.removeItem(STORAGE_KEY); // « Se souvenir de moi » décoché : on oublie l'ancien code
  }

  function clearToken() {
    sessionStorage.removeItem(STORAGE_KEY);
    localStorage.removeItem(STORAGE_KEY);
  }

  function authHeader() {
    const bytes = new TextEncoder().encode(`${CONFIG.viewerUser}:${state.token}`);
    let bin = '';
    bytes.forEach((b) => { bin += String.fromCharCode(b); });
    return `Basic ${btoa(bin)}`;
  }

  /* ------------------------------------------------------------------ */
  /* Interface                                                           */
  /* ------------------------------------------------------------------ */

  function setStatus(kind, text) {
    ui.status.className = `status status-${kind}`;
    ui.statusText.textContent = text;
  }

  function showOverlay(text, { spinner = true } = {}) {
    ui.overlayText.textContent = text;
    ui.overlay.classList.toggle('no-spin', !spinner);
    ui.overlay.classList.remove('is-hidden');
  }

  function hideOverlay() {
    ui.overlay.classList.add('is-hidden');
  }

  function showLogin(errorText) {
    ui.player.hidden = true;
    ui.login.hidden = false;
    ui.loginError.hidden = !errorText;
    ui.loginError.textContent = errorText || '';
    ui.tokenInput.value = '';
    ui.tokenInput.focus();
  }

  function showPlayer() {
    ui.login.hidden = true;
    ui.player.hidden = false;
  }

  /* ------------------------------------------------------------------ */
  /* WebRTC / WHEP                                                       */
  /* ------------------------------------------------------------------ */

  function waitIceGathering(pc) {
    if (pc.iceGatheringState === 'complete') return Promise.resolve();
    return new Promise((resolve) => {
      const done = () => {
        pc.removeEventListener('icegatheringstatechange', onChange);
        clearTimeout(timer);
        resolve();
      };
      const onChange = () => { if (pc.iceGatheringState === 'complete') done(); };
      const timer = setTimeout(done, CONFIG.iceGatherTimeoutMs);
      pc.addEventListener('icegatheringstatechange', onChange);
    });
  }

  function teardown() {
    clearTimeout(state.retryTimer);
    clearTimeout(state.disconnectTimer);
    clearInterval(state.statsTimer);
    state.retryTimer = state.disconnectTimer = state.statsTimer = null;
    state.live = state.slow = false;

    if (state.sessionUrl) {
      // Libère la session côté serveur ; on n'attend pas la réponse.
      fetch(state.sessionUrl, {
        method: 'DELETE',
        headers: { Authorization: authHeader() },
        keepalive: true,
      }).catch(() => {});
      state.sessionUrl = null;
    }
    if (state.pc) {
      state.pc.ontrack = null;
      state.pc.onconnectionstatechange = null;
      state.pc.close();
      state.pc = null;
    }
    ui.video.srcObject = null;
  }

  function scheduleRetry(kind, statusText, overlayText, delayMs = CONFIG.retryDelayMs) {
    teardown();
    state.generation += 1;
    setStatus(kind, statusText);
    showOverlay(overlayText, { spinner: kind !== 'offline' });
    state.retryTimer = setTimeout(connect, delayMs);
  }

  function goOffline() {
    scheduleRetry('offline', T('Hors ligne'),
      T("Le stream n'est pas lancé pour l'instant. Garde la page ouverte : elle se connecte toute seule dès qu'il démarre."));
  }

  function goInterrupted() {
    scheduleRetry('connecting', T('Reconnexion…'), T('Flux interrompu, reconnexion…'), 500); // vite : on saura si c'est fini
  }

  // Le serveur répond, mais la vidéo n'a jamais pu passer : réseau qui bloque (entreprise, hôtel, VPN…).
  function goBlocked() {
    scheduleRetry('error', T('Vidéo bloquée'),
      T("Le serveur répond, mais la vidéo ne passe pas sur ce réseau. Essaie en 4G/5G ou sur un autre Wi-Fi. Nouvel essai en cours…"));
  }

  function goError() {
    scheduleRetry('error', T('Serveur injoignable'),
      T('Impossible de joindre le serveur. Nouvelle tentative dans quelques secondes…'));
  }

  function logout(errorText) {
    teardown();
    state.generation += 1;
    state.token = null;
    clearToken();
    showLogin(errorText);
  }

  async function connect() {
    teardown();
    const gen = ++state.generation;
    const stale = () => gen !== state.generation;

    setStatus('connecting', T('Connexion…'));
    showOverlay(T('Connexion au serveur…'));

    let pc;
    try {
      pc = new RTCPeerConnection({ bundlePolicy: 'max-bundle' });
    } catch (err) {
      setStatus('error', T('Navigateur incompatible'));
      showOverlay(T("Ce navigateur ne prend pas en charge WebRTC. Essaie Chrome, Firefox, Edge ou Safari à jour."), { spinner: false });
      return;
    }
    state.pc = pc;
    pc.addTransceiver('video', { direction: 'recvonly' });

    pc.ontrack = (ev) => {
      if (stale()) return;
      ui.video.srcObject = ev.streams[0] || new MediaStream([ev.track]);
      ui.video.play().catch(() => {});
    };

    pc.onconnectionstatechange = () => {
      if (stale()) return;
      switch (pc.connectionState) {
        case 'connected':
          clearTimeout(state.disconnectTimer);
          onConnected(gen);
          break;
        case 'disconnected':
          setStatus('connecting', T('Signal instable…'));
          clearTimeout(state.disconnectTimer);
          state.disconnectTimer = setTimeout(() => {
            if (!stale() && pc.connectionState !== 'connected') goInterrupted();
          }, CONFIG.disconnectGraceMs);
          break;
        case 'failed':
        case 'closed':
          if (state.everConnected) goInterrupted();
          else goBlocked();
          break;
        default:
          break;
      }
    };

    try {
      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);
      await waitIceGathering(pc);
      if (stale()) return;

      const res = await fetch(CONFIG.whepUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/sdp',
          Authorization: authHeader(),
        },
        body: pc.localDescription.sdp,
      });
      if (stale()) return;

      if (res.status === 404) {
        goOffline();
        return;
      }
      if (!res.ok) {
        // MediaMTX 1.9.3 renvoie 400 + {"error":"authentication failed: …"} sur
        // un mauvais code WHEP (et 401 sur d'autres routes) : on gère les deux.
        const body = await res.text().catch(() => '');
        if (stale()) return;
        if (res.status === 401 || res.status === 403 || /authentication failed/i.test(body)) {
          logout(T("Code d'accès incorrect ou révoqué."));
          return;
        }
        throw new Error(`WHEP HTTP ${res.status} ${body.slice(0, 200)}`);
      }

      const sessionPath = res.headers.get('Location');
      if (sessionPath) state.sessionUrl = new URL(sessionPath, CONFIG.whepUrl).href;

      const answer = await res.text();
      if (stale()) return;
      await pc.setRemoteDescription({ type: 'answer', sdp: answer });
      showOverlay(T('Réception de la vidéo…'));
    } catch (err) {
      if (stale()) return;
      console.warn('[live-share]', err);
      goError();
    }
  }

  function onConnected(gen) {
    if (state.live) return;
    state.live = state.everConnected = true;
    state.lastFrames = 0;
    state.lastFramesAt = performance.now();
    state.lastBytes = 0;
    state.lastBytesAt = 0;
    setStatus('live', T('En direct'));
    clearInterval(state.statsTimer);
    state.statsTimer = setInterval(() => pollStats(gen), 1000);
  }

  /* ------------------------------------------------------------------ */
  /* Statistiques + détection de flux figé                               */
  /* ------------------------------------------------------------------ */

  async function pollStats(gen) {
    const pc = state.pc;
    if (!pc || gen !== state.generation) return;

    let report;
    try { report = await pc.getStats(); } catch { return; }
    if (gen !== state.generation) return;

    let inbound = null;
    let rtt = null;
    report.forEach((s) => {
      if (s.type === 'inbound-rtp' && s.kind === 'video') inbound = s;
      if (s.type === 'candidate-pair' && s.nominated && s.state === 'succeeded'
          && typeof s.currentRoundTripTime === 'number') {
        rtt = s.currentRoundTripTime;
      }
    });
    if (!inbound) return;

    const now = performance.now();
    const frames = inbound.framesDecoded || 0;

    if (frames > state.lastFrames) {
      state.lastFrames = frames;
      state.lastFramesAt = now;
      if (state.slow) {
        state.slow = false;
        setStatus('live', T('En direct'));
      }
      hideOverlay();
    } else if (now - state.lastFramesAt > CONFIG.stallTimeoutMs) {
      // Trop long : on repart de zéro. Si la source est arrêtée, le serveur répondra 404 (« Hors ligne »).
      goInterrupted();
      return;
    } else if (frames && !state.slow && now - state.lastFramesAt > CONFIG.slowMs) {
      state.slow = true;
      setStatus('connecting', T('Signal faible…'));
      showOverlay(T("La console ne répond plus pour l'instant (Wi-Fi faible ?). L'image revient toute seule."));
    }

    if (!state.showStats) {
      state.lastBytes = inbound.bytesReceived || 0;
      state.lastBytesAt = now;
      return;
    }

    let kbps = 0;
    if (state.lastBytesAt) {
      const dt = (now - state.lastBytesAt) / 1000;
      kbps = dt > 0 ? ((inbound.bytesReceived - state.lastBytes) * 8) / 1000 / dt : 0;
    }
    state.lastBytes = inbound.bytesReceived || 0;
    state.lastBytesAt = now;

    const jitterMs = inbound.jitterBufferEmittedCount
      ? (inbound.jitterBufferDelay / inbound.jitterBufferEmittedCount) * 1000
      : null;

    const lines = [
      `${T('résolution').padEnd(12)}${inbound.frameWidth || '?'}×${inbound.frameHeight || '?'}`,
      `${T('images/s').padEnd(12)}${inbound.framesPerSecond != null ? Math.round(inbound.framesPerSecond) : '?'}`,
      `${T('débit').padEnd(12)}${(kbps / 1000).toFixed(2)} Mb/s`,
      `${T('perdues').padEnd(12)}${inbound.packetsLost ?? 0} ${T('paquets')}`,
      `${T('tampon').padEnd(12)}${jitterMs != null ? Math.round(jitterMs) + ' ms' : '?'}`,
      `${T('gels').padEnd(12)}${inbound.freezeCount ?? 0} (${(inbound.totalFreezesDuration ?? 0).toFixed(0)} s)`,
      `${T('ping').padEnd(12)}${rtt != null ? Math.round(rtt * 1000) + ' ms' : '?'}`,
    ];
    ui.stats.textContent = lines.join('\n');
  }

  /* ------------------------------------------------------------------ */
  /* Commandes                                                           */
  /* ------------------------------------------------------------------ */

  function toggleFullscreen() {
    const el = ui.stage;
    if (document.fullscreenElement || document.webkitFullscreenElement) {
      (document.exitFullscreen || document.webkitExitFullscreen).call(document);
      return;
    }
    if (el.requestFullscreen) {
      el.requestFullscreen().catch(() => {});
    } else if (el.webkitRequestFullscreen) {
      el.webkitRequestFullscreen();
    } else if (ui.video.webkitEnterFullscreen) {
      ui.video.webkitEnterFullscreen(); // iPhone
    }
  }

  function toggleStats() {
    state.showStats = !state.showStats;
    ui.stats.hidden = !state.showStats;
    ui.btnStats.setAttribute('aria-pressed', String(state.showStats));
    if (state.showStats) ui.stats.textContent = T('mesure en cours…');
  }

  async function copyShareLink() {
    const link = `${location.origin}${location.pathname}#token=${encodeURIComponent(state.token)}`;
    const original = ui.btnShare.textContent;
    try {
      await navigator.clipboard.writeText(link);
      ui.btnShare.textContent = T('Lien copié ✓');
    } catch {
      window.prompt(T('Copie ce lien :'), link);
    }
    setTimeout(() => { ui.btnShare.textContent = original; }, 2000);
  }

  /* ------------------------------------------------------------------ */
  /* Démarrage                                                           */
  /* ------------------------------------------------------------------ */

  function start(token) {
    state.token = token;
    showPlayer();
    connect();
  }

  ui.form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const token = ui.tokenInput.value.trim();
    if (!token) return;
    saveToken(token, ui.remember.checked);
    start(token);
  });

  ui.btnFullscreen.addEventListener('click', toggleFullscreen);
  ui.btnStats.addEventListener('click', toggleStats);
  ui.btnShare.addEventListener('click', copyShareLink);
  ui.btnLogout.addEventListener('click', () => logout(''));
  ui.stage.addEventListener('dblclick', toggleFullscreen);

  // Retour du réseau : on retente tout de suite au lieu d'attendre le minuteur.
  window.addEventListener('online', () => {
    if (state.token && !state.live) connect();
  });

  // Fermeture de l'onglet : on libère la session côté serveur.
  window.addEventListener('pagehide', () => {
    if (state.token) teardown();
  });

  // Lien d'invitation collé dans un onglet déjà ouvert sur le site (seul le # change).
  window.addEventListener('hashchange', () => {
    const fromLink = readTokenFromHash();
    if (fromLink && fromLink !== state.token) {
      saveToken(fromLink, false);
      start(fromLink);
    }
  });

  // Retour sur la page via le bouton Précédent (cache du navigateur) : on relance.
  window.addEventListener('pageshow', (ev) => {
    if (ev.persisted && state.token) connect();
  });

  const pret = window.Langue ? Langue.preparer() : Promise.resolve();
  pret.finally(demarrer);
  function demarrer() {
  if (!('RTCPeerConnection' in window)) {
    showPlayer();
    setStatus('error', T('Navigateur incompatible'));
    showOverlay(T("Ce navigateur ne prend pas en charge WebRTC. Essaie Chrome, Firefox, Edge ou Safari à jour."), { spinner: false });
    return;
  }

  const token = loadToken();
  if (token) {
    saveToken(token, localStorage.getItem(STORAGE_KEY) === token); // garde le code s'il était mémorisé
    start(token);
  } else {
    showLogin('');
  }
  }
})();

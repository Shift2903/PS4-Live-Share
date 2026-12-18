'use strict';
// Interface de PS4 Live Share. Parle seulement à l'application locale (127.0.0.1), avec le jeton de ce lancement.
(() => {
  const JETON = document.querySelector('meta[name=jeton]').content;
  const $ = (id) => document.getElementById(id);
  let etat = null, lecteurPort = null;

  async function api(action, donnees) {
    const r = await fetch('/api/' + action, {method: 'POST', headers: {'X-Jeton': JETON, 'Content-Type': 'application/json'},
      body: JSON.stringify(donnees || {})});
    const j = await r.json().catch(() => ({erreur: 'Réponse illisible.'}));
    if (!r.ok) throw new Error(j.erreur || 'Erreur ' + r.status);
    return j;
  }
  function dire(texte, erreur) {
    const t = $('toast'); t.textContent = texte; t.className = 'toast' + (erreur ? ' erreur' : ''); t.hidden = false;
    clearTimeout(dire.m); dire.m = setTimeout(() => { t.hidden = true; }, erreur ? 9000 : 5000);
  }
  const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
  function ligneEtat(cls, titre, detail) { const li = el('li', cls, titre); if (detail) li.append(el('small', null, detail)); return li; }

  // ---------------------------------------------------------------- onglets
  $('onglets').addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    document.querySelectorAll('nav button, .onglet').forEach((x) => x.classList.remove('actif'));
    b.classList.add('actif'); $(b.dataset.onglet).classList.add('actif');
    if (b.dataset.onglet === 'avancement') avancement();
    if (b.dataset.onglet === 'reglages') remplirReglages();
  });

  // ---------------------------------------------------------------- actions des boutons
  const ACTIONS = {
    async preparer() { const r = await api('preparer'); dire(r.message); await rafraichir(); },
    async verifier() {
      const r = await api('verifier'); const ul = $('verif-liste'); ul.replaceChildren();
      r.liste.forEach((x) => ul.append(ligneEtat(x.etat, `${x.nom} : ${x.detail}`, x.solution)));
      $('verif').hidden = false; $('verif').scrollIntoView({behavior: 'smooth'});
    },
    async demarrer() { await api('demarrer'); await rafraichir(); },
    async arreter() { await api('arreter'); await rafraichir(); },
    async detecter() {
      const r = await api('detecter'); const ul = $('consoles'); ul.replaceChildren();
      r.consoles.forEach((c) => {
        const li = ligneEtat('ok', `${c.nom} : ${c.ip}`, `firmware ${c.firmware}, ${c.etat === 'repos' ? 'en mode repos' : 'allumée'}`);
        li.style.cursor = 'pointer'; li.onclick = () => { $('ip-console').value = c.ip; }; ul.append(li);
      });
      if (r.consoles.length) $('ip-console').value = r.consoles[0].ip;
      $('detect-expl').hidden = !r.explication; $('detect-expl').textContent = r.explication;
    },
    async tester() {
      const r = await api('tester', {ip: $('ip-console').value.trim()}); const ul = $('test-console'); ul.replaceChildren();
      const mot = {ouvert: 'ouvert', ferme: 'fermé', muet: 'pas de réponse', active: 'active, l\'image avance', figee: 'répond mais l\'image ne bouge pas'};
      ul.append(ligneEtat(r.ftp === 'ouvert' ? 'ok' : 'attention', 'FTP de GoldHEN (2121) : ' + mot[r.ftp]));
      ul.append(ligneEtat(r.capture === 'active' ? 'ok' : 'attention', 'Capture (7520) : ' + (mot[r.capture] || r.capture)));
      r.conseils.forEach((c) => ul.append(ligneEtat('erreur', c)));
    },
    async envoyer() { const r = await api('envoyer', {ip: $('ip-console').value.trim()}); dire(r.message); },
    async lien() {
      const r = await api('lien'); const p = $('lien'); p.hidden = false;
      p.textContent = `${r.attention}\n${r.lien}`; p.style.whiteSpace = 'pre-wrap'; p.style.wordBreak = 'break-all';
      try { await navigator.clipboard.writeText(r.lien); dire('Lien copié.'); } catch { /* copie refusée : le lien reste affiché */ }
    },
    async journaux() { await api('journaux'); },
    async donnees() { await api('donnees'); },
    async importer() { const r = await api('importer', {texte: $('import').value}); $('import').value = ''; dire(r.message); },
    async diagnostic(b) { await api('diagnostic', {mode: b.dataset.mode}); suivreDiag(); },
  };
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-action]'); if (!b || b.disabled) return;
    b.disabled = true; b.classList.add('occupe');
    try { await ACTIONS[b.dataset.action](b); } catch (err) { dire(err.message, true); }
    finally { b.classList.remove('occupe'); b.disabled = false; majBoutons(); }
  });

  // ---------------------------------------------------------------- réglages
  function remplirReglages() {
    if (!etat) return; const f = $('form-reglages'); const r = etat.reglages;
    for (const k of ['console_a_distance', 'spectateurs_a_distance']) f[k].checked = r[k];
    for (const k of ['hote_public', 'delai_ms', 'max_spectateurs', 'port_srt', 'port_page', 'port_video']) f[k].value = r[k];
  }
  $('form-reglages').addEventListener('submit', async (e) => {
    e.preventDefault(); const f = e.target;
    const d = {console_a_distance: f.console_a_distance.checked, spectateurs_a_distance: f.spectateurs_a_distance.checked, hote_public: f.hote_public.value.trim()};
    for (const k of ['delai_ms', 'max_spectateurs', 'port_srt', 'port_page', 'port_video']) d[k] = parseInt(f[k].value, 10);
    try { dire((await api('reglages', d)).message); await rafraichir(); } catch (err) { dire(err.message, true); }
  });

  // ---------------------------------------------------------------- état du direct
  const PHASES = {arrete: 'Arrêté', attente: 'En attente de la console', direct: 'En direct', fige: 'Image figée', erreur: 'Erreur'};
  function majBoutons() {
    if (!etat) return; const marche = !['arrete', 'erreur'].includes(etat.direct.phase);
    $('b-demarrer').disabled = marche; $('b-arreter').disabled = !marche;
  }
  function afficher(e) {
    etat = e; const d = e.direct;
    $('version').textContent = 'v' + e.version;
    $('pastille').className = 'pastille ' + d.phase; $('pastille').lastChild.textContent = PHASES[d.phase] || d.phase;
    $('m-etat').textContent = PHASES[d.phase] || d.phase; $('ecran-texte').textContent = d.message;
    $('m-debit').textContent = d.debit != null ? d.debit.toFixed(1) + ' Mb/s' : '–';
    $('m-rtt').textContent = d.rtt != null ? Math.round(d.rtt) + ' ms' : '–';
    $('m-pertes').textContent = d.paquets ? `${d.pertes} / ${d.paquets}` : '–';
    $('m-spect').textContent = d.spectateurs != null ? d.spectateurs : '–';
    $('m-duree').textContent = d.duree ? new Date(d.duree * 1000).toISOString().slice(11, 19) : '–';
    const marche = !['arrete', 'erreur'].includes(d.phase);
    const port = e.reglages.port_page;
    if (marche && lecteurPort !== port) { $('lecteur').src = `http://127.0.0.1:${port}/voir`; lecteurPort = port; }
    if (!marche && lecteurPort) { $('lecteur').src = 'about:blank'; lecteurPort = null; }
    $('lecteur').hidden = !marche || d.phase === 'attente'; $('ecran-vide').hidden = !$('lecteur').hidden;
    $('e-preparer').style.opacity = e.prepare ? .6 : 1;
    $('avis').hidden = !e.avis; $('avis').textContent = e.avis || '';
    graphe(d.historique || []); majBoutons();
    if (e.diagnostic && e.diagnostic.etat === 'en_cours') suivreDiag();
  }
  function graphe(h) {
    const c = $('graphe'), g = c.getContext('2d'), w = c.width, ht = c.height; g.clearRect(0, 0, w, ht);
    if (h.length < 2) return; const max = Math.max(8, ...h);
    g.strokeStyle = '#3d7bff'; g.lineWidth = 2; g.beginPath();
    h.forEach((v, i) => { const x = i * w / (h.length - 1), y = ht - 4 - v / max * (ht - 8); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke();
  }
  async function rafraichir() { try { afficher(await api('etat')); } catch { /* application en cours d'arrêt */ } }
  setInterval(rafraichir, 1000); rafraichir();

  // ---------------------------------------------------------------- diagnostic
  let suivi = null;
  function suivreDiag() {
    if (suivi) return;
    suivi = setInterval(async () => {
      const d = (await api('etat')).diagnostic; $('diag-barre').style.width = (d.progres || 0) + '%';
      $('diag-etape').textContent = d.etat === 'en_cours' ? d.etape + '…' : (d.message || '');
      if (d.etat === 'en_cours') return;
      clearInterval(suivi); suivi = null; if (d.etat === 'fini') montrerDiag(d);
    }, 700);
  }
  function montrerDiag(d) {
    $('diag-res').hidden = false; $('diag-note').textContent = d.note; $('diag-etape').textContent = `Test ${d.mode} fini à ${d.heure}.`;
    $('diag-avis').replaceChildren(...d.avis.map((a) => el('li', null, a)));
    const t = $('diag-table'); t.replaceChildren();
    const tr = t.insertRow(); ['Vers', 'Habituel', '95 % sous', 'Gigue', 'Pertes', 'Coupures'].forEach((x) => tr.append(el('th', null, x)));
    const noms = {box: 'la box', internet: 'Internet', console: 'la console (ping)'};
    for (const [k, v] of Object.entries(d.resultats)) {
      if (typeof v !== 'object' || v === null) continue; const r = t.insertRow();
      [noms[k] || k, v.mediane_ms != null ? v.mediane_ms + ' ms' : 'pas de réponse', v.p95_ms != null ? v.p95_ms + ' ms' : '–',
        v.gigue_ms != null ? v.gigue_ms + ' ms' : '–', v.perdus_pct + ' %', v.coupures].forEach((x) => r.insertCell().textContent = x);
    }
    const r = t.insertRow(); r.insertCell().textContent = 'Débits';
    const c = r.insertCell(); c.colSpan = 5;
    c.textContent = `descendant ${d.resultats.descendant ?? 'non mesuré'} Mb/s, montant ${d.resultats.montant ?? 'non mesuré'} Mb/s`;
  }

  // ---------------------------------------------------------------- avancement
  async function avancement() {
    const a = await api('avancement'); $('av-pct').textContent = `: ${a.pourcentage} %`; $('av-barre').style.width = a.pourcentage + '%';
    const t = $('av-table'); t.replaceChildren(); const h = t.insertRow();
    ['Fonction', 'État', 'Il faut', 'Note'].forEach((x) => h.append(el('th', null, x)));
    a.fonctions.forEach((f) => {
      const r = t.insertRow(); r.insertCell().textContent = f.nom; r.insertCell().append(el('span', 'etiquette ' + f.etat, f.libelle));
      r.insertCell().textContent = f.besoin || '–'; r.insertCell().textContent = f.note;
    });
  }
})();

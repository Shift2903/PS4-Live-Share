'use strict';
// Traduction de l'interface. Le français est la langue source : chaque phrase française sert de clé
// dans langues/<code>.json. Une clé peut contenir {} pour une valeur (adresse, nombre…), remise à sa place.
// Une phrase sans traduction reste en français : rien ne casse.
window.Langue = (() => {
  const LANGUES = {fr: 'Français', en: 'English', es: 'Español'};
  const INLINE = new Set(['B', 'I', 'EM', 'STRONG', 'CODE', 'A', 'SMALL', 'KBD', 'SPAN', 'BR']);
  const ATTRIBUTS = ['placeholder', 'title', 'aria-label', 'alt'];
  let dico = {}, modeles = [];

  function choisie() {
    const url = new URLSearchParams(location.search).get('langue');
    const meta = document.querySelector('meta[name=langue]');
    let l = null;
    try { l = localStorage.getItem('langue'); } catch { /* stockage refusé */ }
    for (const x of [url, meta && meta.content, l]) if (LANGUES[x]) return x;
    const n = (navigator.language || 'en').slice(0, 2).toLowerCase();
    return LANGUES[n] ? n : 'en';
  }
  const code = choisie();
  const propre = (s) => s.replace(/\s+/g, ' ').trim();

  function charger(d) {
    dico = d || {};
    modeles = Object.keys(dico).filter((k) => k.includes('{}')).map((k) => {
      const re = new RegExp('^' + k.split('{}').map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('(.+?)') + '$', 's');
      return [re, dico[k]];
    });
  }
  function t(s) {
    if (code === 'fr' || typeof s !== 'string' || !s) return s;
    if (dico[s] != null) return dico[s];
    for (const [re, v] of modeles) {
      const m = s.match(re);
      if (m) { let i = 1; return v.replace(/\{(\d*)\}/g, (_, n) => t(m[n === '' ? i++ : Number(n) + 1])); }
    }
    return s;
  }
  // Parcours commun : traduction de la page, et liste des clés pour les tests.
  function parcourir(racine, faire) {
    const melange = (e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
      && [...e.children].every((c) => INLINE.has(c.tagName)) && e.children.length > 0;
    const a_lettres = (s) => /[A-Za-zÀ-ÿ]{2}/.test(s);
    const visiter = (e) => {
      if (e.tagName === 'SCRIPT' || e.tagName === 'STYLE') return;
      if (e.id === 'langue' || e.tagName === 'NOSCRIPT' || e.getAttribute('translate') === 'no') return;
      for (const a of ATTRIBUTS) if (e.getAttribute && a_lettres(e.getAttribute(a) || '')) faire('attr', e, a, propre(e.getAttribute(a)));
      if (melange(e)) { faire('html', e, null, propre(e.innerHTML)); return; }
      for (const n of [...e.childNodes]) {
        if (n.nodeType === 3 && a_lettres(n.textContent)) faire('texte', n, null, propre(n.textContent));
        else if (n.nodeType === 1) visiter(n);
      }
    };
    visiter(racine);
  }
  function appliquer(racine) {
    if (code === 'fr') return;
    parcourir(racine, (type, n, a, cle) => {
      const v = t(cle); if (v === cle) return;
      if (type === 'attr') n.setAttribute(a, v);
      else if (type === 'html') n.innerHTML = v;
      else n.textContent = n.textContent.replace(n.textContent.trim(), v);
    });
  }
  // Phrase avec des valeurs : f('Débit {} Mb/s', 12) traduit le modèle puis remet les valeurs dans l'ordre.
  function f(cle, ...vals) { let i = 0; return t(cle).replace(/\{(\d*)\}/g, (_, n) => String(vals[n === '' ? i++ : Number(n)])); }
  function cles(racine) { const L = []; parcourir(racine, (type, n, a, cle) => L.push(cle)); return L; }

  async function preparer(changer) {
    document.documentElement.lang = code;
    if (code !== 'fr') {
      try { charger(await (await fetch('langues/' + code + '.json')).json()); } catch { charger({}); }
      appliquer(document.body);
    }
    const s = document.getElementById('langue');
    if (s) {
      for (const [k, v] of Object.entries(LANGUES)) s.append(new Option(v, k, k === code, k === code));
      s.onchange = async () => {
        try { localStorage.setItem('langue', s.value); } catch { /* stockage refusé */ }
        if (changer) await changer(s.value);
        const u = new URL(location.href); u.searchParams.delete('langue');   // le choix enregistré passe avant
        location.replace(u.href);
      };
    }
  }
  return {code, t, f, cles, charger, appliquer, preparer, LANGUES};
})();

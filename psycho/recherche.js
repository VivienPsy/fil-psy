// Recherche dans le navigateur : tous les mots demandés doivent commencer un mot de l'article.
(() => {
  const zone = document.querySelector('.recherche-page'), champ = zone.querySelector('input');
  const bilan = zone.querySelector('.bilan'), liste = zone.querySelector('.liste');
  const vides = new Set('a au aux avec ce ces chez d dans de des du elle en et il l la le les leur mais ou par pas pour qu que qui s sa se ses son sur un une'.split(' '));
  const mots = t => t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/œ/g, 'oe').split(/[^a-z0-9]+/).filter(Boolean);
  const termes = t => {
    const tous = mots(t), utiles = tous.filter(m => !vides.has(m));
    return (utiles.length ? utiles : tous).map(m => m.length > 3 ? m.replace(/[sx]$/, '') : m);
  };
  const el = (nom, classe, texte) => {
    const e = document.createElement(nom);
    if (classe) e.className = classe;
    if (texte) e.textContent = texte;
    return e;
  };
  const carte = a => {
    const c = el('article', 'carte'), meta = el('p', 'meta'), h = el('h2', 't'), lien = el('a', '', a.t);
    meta.append(el('b', '', a.r), ' - ' + a.m);
    lien.href = '../' + a.u;
    h.append(lien);
    c.append(meta, h, el('p', '', a.c));
    return c;
  };
  let articles = null;
  const afficher = () => {
    if (!articles) return;
    const q = champ.value.trim(), ts = termes(q);
    history.replaceState(null, '', q ? '?q=' + encodeURIComponent(q) : location.pathname);
    liste.replaceChildren();
    if (!ts.length) { bilan.textContent = 'Tapez un ou plusieurs mots, par exemple : sommeil, enfants, anxiété.'; return; }
    const dans = (texte, t) => texte.includes(' ' + t);
    const trouves = articles.filter(a => ts.every(t => dans(a.x, t)))
      .map(a => [ts.filter(t => dans(a.titre, t)).length, a]).sort((a, b) => b[0] - a[0]).map(p => p[1]);
    const n = trouves.length;
    bilan.textContent = !n ? 'Aucun article trouvé. Essayez un mot plus court ou plus général.'
      : n > 60 ? n + ' articles trouvés, les 60 premiers sont affichés.' : n + (n > 1 ? ' articles trouvés' : ' article trouvé');
    liste.append(...trouves.slice(0, 60).map(carte));
  };
  champ.value = new URLSearchParams(location.search).get('q') || '';
  if (!champ.value) champ.focus();
  champ.addEventListener('input', afficher);
  zone.querySelector('form').addEventListener('submit', e => { e.preventDefault(); afficher(); champ.blur(); });
  fetch('../recherche.json').then(r => { if (!r.ok) throw r; return r.json(); }).then(donnees => {
    articles = donnees.map(a => ({ ...a, x: ' ' + a.x, titre: ' ' + mots(a.t).join(' ') }));
    afficher();
  }).catch(() => { bilan.textContent = 'La recherche ne répond pas. Rechargez la page pour réessayer.'; });
})();

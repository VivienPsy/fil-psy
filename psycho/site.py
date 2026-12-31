"""Fabrique le site statique à partir des fiches JSON."""
import base64
import datetime
import json
import re
import shutil
import unicodedata
from html import escape
from pathlib import Path

ICI = Path(__file__).resolve().parent
PAR_PAGE = 30
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()

# Une figure de perception par rubrique : le lecteur complète, compare, regroupe.
FIGURES = {
    # Vase de Rubin : deux profils ou un vase
    "sante-mentale": '<path fill="currentColor" d="M40 20H160C158 34 146 42 134 50C126 56 126 62 130 68C136 76 130 82 124 86C130 92 126 98 120 104C114 112 118 122 130 134C140 144 156 150 160 180H40C44 150 60 144 70 134C82 122 86 112 80 104C74 98 70 92 76 86C70 82 64 76 70 68C74 62 74 56 66 50C54 42 42 34 40 20Z"/>',
    # Deux arcs qui se font face
    "psychotherapies": '<g fill="none" stroke="currentColor" stroke-width="9"><path d="M92 30A70 70 0 0 0 92 170M74 58A46 46 0 0 0 74 142M108 30A70 70 0 0 1 108 170M126 58A46 46 0 0 1 126 142"/></g>',
    # Triangle de Kanizsa : un triangle qui n'est pas dessiné
    "cognition": '<g fill="currentColor"><path d="M100 48L88.5 67.9A23 23 0 1 1 111.500 67.9Z"/><path d="M42 148L53.5 128.1A23 23 0 1 0 65 148Z"/><path d="M158 148L146.500 128.1A23 23 0 1 1 135 148Z"/></g>',
    # Cercles d'Ebbinghaus : les deux disques du centre sont égaux
    "neuropsychologie": '<g fill="none" stroke="currentColor" stroke-width="4"><circle cx="58" cy="46" r="18"/><circle cx="22" cy="100" r="18"/><circle cx="94" cy="100" r="18"/><circle cx="58" cy="154" r="18"/><circle cx="150" cy="78" r="5"/><circle cx="150" cy="122" r="5"/><circle cx="128" cy="100" r="5"/><circle cx="172" cy="100" r="5"/><circle cx="134" cy="84" r="5"/><circle cx="166" cy="84" r="5"/><circle cx="134" cy="116" r="5"/><circle cx="166" cy="116" r="5"/></g><g fill="currentColor"><circle cx="58" cy="100" r="13"/><circle cx="150" cy="100" r="13"/></g>',
    # Cercles emboîtés qui grandissent depuis un même point
    "developpement": '<g fill="none" stroke="currentColor" stroke-width="6"><circle cx="100" cy="158" r="18"/><circle cx="100" cy="138" r="38"/><circle cx="100" cy="118" r="58"/><circle cx="100" cy="98" r="78"/></g>',
    # Loi de proximité : des points qui deviennent des groupes
    "social": '<g fill="currentColor">' + "".join(
        f'<circle cx="{x}" cy="{y}" r="8"/>' for x in (28, 52, 88, 112, 148, 172) for y in (40, 80, 120, 160)) + "</g>",
    # Müller-Lyer : deux segments de même longueur
    "travail": '<g fill="none" stroke="currentColor" stroke-width="7"><path d="M40 66H160M60 46L40 66L60 86M140 46L160 66L140 86M40 142H160M20 122L40 142L20 162M180 122L160 142L180 162"/></g>',
    # Mouvement apparent : la même balle vue à cinq instants forme un rebond
    "sport": '<path d="M20 168H180" stroke="currentColor" stroke-width="5"/><g fill="currentColor"><circle cx="30" cy="60" r="7"/><circle cx="52" cy="106" r="9"/><circle cx="82" cy="151" r="12"/><circle cx="116" cy="88" r="14"/><circle cx="160" cy="48" r="17"/></g>',
    # Recherche visuelle : un seul trait diffère, l'oeil le trouve aussitôt
    "psychocriminologie": '<g stroke="currentColor" stroke-width="9">' + "".join(
        f'<path d="M{x} {y - 15}V{y + 15}"' + (f' transform="rotate(45 {x} {y})"' if (x, y) == (135, 78) else "") + "/>"
        for x in (30, 65, 100, 135, 170) for y in (34, 78, 122, 166)) + "</g>",
    # Une onde qui se calme
    "emotions": '<g fill="none" stroke="currentColor" stroke-width="7" stroke-linecap="round"><path d="M16 100C24 20 36 20 44 100S64 180 72 100S90 48 98 100S114 140 122 100S136 80 144 100S158 106 184 100"/></g>',
}


def date_fr(iso):
    try:
        d = datetime.date.fromisoformat(iso)
    except ValueError:
        return ""
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def figure(slug):
    return f'<div class="figure" aria-hidden="true"><svg viewBox="0 0 200 200">{FIGURES.get(slug, FIGURES["social"])}</svg></div>'


# Placé dans l'en-tête de page pour appliquer le bon mode avant l'affichage.
THEME = """<script>{const r=document.documentElement,lire=()=>{try{return localStorage.getItem('theme')}catch{return null}};
r.dataset.theme=lire()||r.dataset.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
addEventListener('click',e=>{if(!e.target.closest('.theme'))return;r.dataset.theme=r.dataset.theme==='dark'?'light':'dark';
try{localStorage.setItem('theme',r.dataset.theme)}catch{}})}</script>"""

BOUTON_THEME = """<button class="theme" type="button"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><path class="lune" d="M20 14.5A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500Z" stroke-linejoin="round"/><g class="soleil"><circle cx="12" cy="12" r="4"/><path d="M12 2.500v2M12 19.500v2M2.500 12h2M19.500 12h2M5.300 5.300l1.400 1.400M17.300 17.300l1.400 1.400M5.300 18.700l1.400-1.400M17.300 6.700l1.400-1.400"/></g></svg><span class="lune">Mode sombre</span><span class="soleil">Mode clair</span></button>"""


LOUPE = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="10.500" cy="10.500" r="6.500"/><path d="M15.500 15.500L20.500 20.500"/></svg>'


def mots(texte):
    """Mots sans accents ni majuscules, comme dans recherche.js."""
    plat = unicodedata.normalize("NFD", texte.lower().replace("\u0153", "oe"))
    return re.findall("[a-z0-9]+", "".join(c for c in plat if not unicodedata.combining(c)))


class Rendu:
    """Produit les pages. `lien(cle)` donne l'adresse d'une page depuis la page en cours."""

    def __init__(self, config, articles, lien):
        self.c, self.lien = config, lien
        self.rub = {r["slug"]: r for r in config["rubriques"]}
        self.articles = sorted(articles, key=lambda a: (a["ajoute_le"], a.get("date_pubmed", ""), a["pmid"]), reverse=True)

    def nav(self, actif=""):
        liens = "".join(
            f'<a href="{self.lien("r-" + s)}"{" aria-current=page" if s == actif else ""}>{escape(r.get("court", r["nom"]))}</a>'
            for s, r in self.rub.items())
        return f'<nav aria-label="Rubriques"><div class="large">{liens}</div></nav>'

    def formulaire(self):
        adresse = self.lien("recherche")
        return (f'<form class="recherche" role="search" action="{adresse}"><input type="search" name="q" aria-label="Rechercher un article" '
                f'placeholder="Rechercher" autocomplete="off"><button type="submit" aria-label="Rechercher">{LOUPE}</button></form>') if adresse else ""

    def recherche(self):
        return self.cadre(f"""<div class="recherche-page"><h1>Rechercher un article</h1>{self.formulaire()}
<p class="bilan" role="status"></p><noscript><p>La recherche a besoin de JavaScript. Les rubriques restent accessibles dans le menu.</p></noscript><div class="liste"></div></div>
<script src="{self.lien('recherche.js')}"></script>""", recherche=False)

    def index(self):
        """Données de la recherche : de quoi afficher chaque article, et ses mots sans répétition."""
        lignes = []
        for a in self.articles:
            rubrique = self.rub[a["rubrique"]]["nom"]
            tout = [a["titre"], a["chapo"], *a["paragraphes"], *a["a_retenir"], a["limites"], rubrique, a["type_etude"],
                    a["titre_original"], a["revue"], a.get("revue_complete") or "", *a["auteurs"], a["pmid"]]
            lignes.append({"u": chemin("a-" + a["pmid"]), "t": a["titre"], "c": a["chapo"], "r": rubrique,
                           "m": f"{a['type_etude'][:1].upper()}{a['type_etude'][1:]}, {a['revue']}",
                           "x": " ".join(dict.fromkeys(mots(" ".join(tout))))})
        return lignes

    def cadre(self, contenu, actif="", recherche=True):
        c = self.c
        return f"""<a class="saut" href="#contenu">Aller au contenu</a>
<header><div class="large"><a class="nom" href="{self.lien('accueil')}">{escape(c['nom'])}</a><p class="devise">{escape(c['devise'])}</p>{self.formulaire() if recherche else ""}{BOUTON_THEME}</div></header>
{self.nav(actif)}
<main id="contenu" class="large">{contenu}</main>
<footer><div class="large"><p>Articles rédigés automatiquement par une IA à partir des résumés publiés sur PubMed. Ils informent et ne remplacent pas l'avis d'un professionnel de santé.</p><nav aria-label="Informations"><a class="lien" href="{self.lien('a-propos')}">Comment ce site est fait</a>{self.lien_flux()}</nav></div></footer>"""

    def lien_flux(self):
        flux = self.lien("flux")
        return f'<a class="lien" href="{flux}">Flux RSS</a>' if flux else ""

    def meta(self, a, rubrique=True):
        nom = f"<b>{escape(self.rub[a['rubrique']]['nom'])}</b> - " if rubrique else ""
        return f'<p class="meta">{nom}{escape(a["type_etude"][:1].upper() + a["type_etude"][1:])}, {escape(a["revue"])}</p>'

    def carte(self, a, rubrique=True):
        return (f'<article class="carte">{self.meta(a, rubrique)}<h3 class="t"><a href="{self.lien("a-" + a["pmid"])}">'
                f'{escape(a["titre"])}</a></h3><p>{escape(a["chapo"])}</p></article>')

    def accueil(self):
        if not self.articles:
            return self.cadre('<div class="texte"><h1>Les premiers articles arrivent</h1></div>')
        une, reste = self.articles[0], self.articles[1:13]
        reste = reste[: len(reste) // 3 * 3] or reste  # des rangées complètes
        tuiles = "".join(
            f'<a href="{self.lien("r-" + s)}">{figure(s)}<span class="t">{escape(r["nom"])}</span>'
            f'<span class="meta">{escape(r["resume"])}</span></a>' for s, r in self.rub.items())
        suite = f'<h2 class="partie">Dernières études</h2><div class="liste">{"".join(map(self.carte, reste))}</div>' if reste else ""
        return self.cadre(f"""<article class="une"><div class="mots">{self.meta(une)}<h1><a class="t" href="{self.lien('a-' + une['pmid'])}">{escape(une['titre'])}</a></h1><p class="chapo">{escape(une['chapo'])}</p><p class="meta">Mis en ligne le {date_fr(une['ajoute_le'])}</p></div>{figure(une['rubrique'])}</article>
{suite}<h2 class="partie">Toutes les rubriques</h2><div class="rubriques">{tuiles}</div>""")

    def de_rubrique(self, slug):
        return [a for a in self.articles if a["rubrique"] == slug]

    def rubrique(self, slug, page=1):
        r, tous = self.rub[slug], self.de_rubrique(slug)
        lot = tous[(page - 1) * PAR_PAGE: page * PAR_PAGE]
        nb = nb_pages(tous)
        cle = lambda p: self.lien(f"r-{slug}" + (f"-{p}" if p > 1 else ""))
        pages = ""
        if nb > 1:
            avant = f'<a href="{cle(page - 1)}">Plus récents</a>' if page > 1 else "<span></span>"
            apres = f'<a href="{cle(page + 1)}">Plus anciens</a>' if page < nb else ""
            pages = f'<div class="pages">{avant}{apres}</div>'
        liste = "".join(self.carte(a, False) for a in lot) or '<p class="carte">Pas encore d\'article dans cette rubrique.</p>'
        return self.cadre(f'<div class="entete">{figure(slug)}<div><h1>{escape(r["nom"])}</h1><p>{escape(r["resume"])}</p></div></div>'
                          f'<div class="liste">{liste}</div>{pages}', slug)

    def article(self, a):
        aut = a["auteurs"]
        auteurs = ", ".join(aut[:4]) + (f" et {len(aut) - 4} autres" if len(aut) > 5 else ", " + aut[4] if len(aut) == 5 else "")
        fiche = [("Titre original", f'<span lang="en">{escape(a["titre_original"])}</span>'), ("Auteurs", escape(auteurs)),
                 ("Revue", escape(a.get("revue_complete") or a["revue"])), ("Type d'étude", escape(a["type_etude"])),
                 ("Entrée dans PubMed", date_fr(a["date_pubmed"])), ("PMID", escape(a["pmid"]))]
        if a["doi"]:
            fiche.append(("DOI", f'<a class="lien" href="https://doi.org/{escape(a["doi"])}">{escape(a["doi"])}</a>'))
        fiche = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in fiche if v)
        corps = "".join(f"<p>{escape(p)}</p>" for p in a["paragraphes"])
        retenir = "".join(f"<li>{escape(p)}</li>" for p in a["a_retenir"])
        return self.cadre(f"""<article class="article"><header><p class="meta"><a href="{self.lien('r-' + a['rubrique'])}"><b>{escape(self.rub[a['rubrique']]['nom'])}</b></a> - {date_fr(a['ajoute_le'])}</p><h1>{escape(a['titre'])}</h1><p class="chapo">{escape(a['chapo'])}</p></header>
<div class="corps">{corps}<h2>À retenir</h2><ul>{retenir}</ul><h2>Les limites</h2><p>{escape(a['limites'])}</p><a class="bouton" href="{escape(a['url'])}" rel="noopener">Lire l'étude sur PubMed</a></div>
<aside><dl>{fiche}</dl></aside></article>""", a["rubrique"])

    def a_propos(self):
        return self.cadre(f"""<div class="texte"><h1>Comment ce site est fait</h1>
<p>{escape(self.c['nom'])} suit les nouvelles études de psychologie référencées sur PubMed, la base de données de la Bibliothèque nationale de médecine des États-Unis.</p>
<h2>Le choix des études</h2><p>Chaque jour, un programme cherche les nouveautés de chaque rubrique. Il leur donne une note selon la méthode, la réputation de la revue et le nombre de participants, puis garde les mieux classées, toutes rubriques confondues. Une rubrique peut donc rester sans nouveauté certains jours. Quand les nouveautés solides manquent, il complète avec des études plus anciennes, publiées à partir de {self.c['annee_minimale']}. Les méta-analyses, les essais randomisés et les revues scientifiques reconnues sont favorisés. Il écarte les études retirées, les protocoles sans résultat, les éditoriaux et les cas isolés.</p>
<h2>La rédaction</h2><p>Une intelligence artificielle (Claude, d'Anthropic) lit le résumé en anglais et rédige un mini article en français. Un contrôle automatique refuse tout texte contenant un chiffre absent du résumé. Personne ne relit les articles avant leur mise en ligne : une erreur d'interprétation reste possible.</p>
<h2>Avant de s'y fier</h2><p>Les articles reposent sur le résumé, pas sur l'étude complète. Le lien vers PubMed permet de vérifier à la source. Rien ici ne constitue un conseil médical ou psychologique.</p>
<p>Ce site n'est ni affilié à PubMed ni approuvé par la Bibliothèque nationale de médecine.</p></div>""")


def nb_pages(articles):
    return max(1, -(-len(articles) // PAR_PAGE))


def polices(url):
    return (f'@font-face{{font-family:"Spectral";font-weight:500;font-display:swap;src:url({url("spectral.woff2")}) format("woff2")}}'
            f'@font-face{{font-family:"Libre Franklin";font-weight:100 900;font-display:swap;src:url({url("franklin.woff2")}) format("woff2")}}\n')


def chemin(cle):
    """Adresse d'une page depuis la racine du site."""
    if cle == "accueil":
        return ""
    if cle in ("flux",):
        return "flux.xml"
    if cle == "recherche.js":
        return cle
    if cle in ("a-propos", "recherche"):
        return cle + "/"
    if cle.startswith("a-"):
        return f"etude/{cle[2:]}/"
    slug, _, page = cle[2:].rpartition("-")
    return f"rubrique/{slug}/{page}/" if slug and page.isdigit() else f"rubrique/{cle[2:]}/"


def construire(config, articles, sortie, url_site=""):
    url_site = url_site.rstrip("/")
    if sortie.exists():
        shutil.rmtree(sortie)
    (sortie / "polices").mkdir(parents=True)
    for f in (ICI / "polices").iterdir():
        shutil.copy(f, sortie / "polices" / f.name)
    (sortie / "style.css").write_text(polices(lambda f: f"polices/{f}") + (ICI / "style.css").read_text("utf-8"), "utf-8")
    shutil.copy(ICI / "recherche.js", sortie / "recherche.js")
    prefixe = [""]
    r = Rendu(config, articles, lambda cle: prefixe[0] + chemin(cle) or "./")

    def ecrire(cle, titre, description, rendu):
        rel = chemin(cle)
        prefixe[0] = "../" * rel.count("/")
        canon = f'<link rel="canonical" href="{escape(url_site)}/{rel}">' if url_site else ""
        page = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(titre)}</title><meta name="description" content="{escape(description)}">
<meta property="og:title" content="{escape(titre)}"><meta property="og:description" content="{escape(description)}">{canon}
<link rel="alternate" type="application/rss+xml" title="{escape(config['nom'])}" href="{prefixe[0]}flux.xml">
<link rel="stylesheet" href="{prefixe[0]}style.css">{THEME}</head><body>
{rendu()}
</body></html>
"""
        dossier = sortie / rel
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "index.html").write_text(page, "utf-8")

    (sortie / "recherche.json").write_text(json.dumps(r.index(), ensure_ascii=False, separators=(",", ":")), "utf-8")
    nom, cles = config["nom"], []
    pages = [("accueil", f"{nom} - {config['devise']}", config["devise"], r.accueil),
             ("a-propos", f"Comment ce site est fait - {nom}", "Sélection, rédaction et limites", r.a_propos),
             ("recherche", f"Rechercher un article - {nom}", "Recherche par mots-clés dans tous les articles", r.recherche)]
    for s, rub in r.rub.items():
        for p in range(1, nb_pages(r.de_rubrique(s)) + 1):
            pages.append((f"r-{s}" + (f"-{p}" if p > 1 else ""), f"{rub['nom']} - {nom}", rub["resume"],
                          lambda s=s, p=p: r.rubrique(s, p)))
    for a in r.articles:
        pages.append((f"a-{a['pmid']}", f"{a['titre']} - {nom}", a["chapo"], lambda a=a: r.article(a)))
    for p in pages:
        ecrire(*p)
        cles.append(p[0])

    def absolu(cle):
        return f"{url_site}/{chemin(cle)}"

    def rfc(iso):
        d = datetime.datetime.fromisoformat(iso + "T06:00:00+00:00")
        return d.strftime("%a, %d %b %Y %H:%M:%S +0000")

    items = "".join(
        f"<item><title>{escape(a['titre'])}</title><link>{escape(absolu('a-' + a['pmid']))}</link>"
        f"<guid isPermaLink=\"false\">pmid-{a['pmid']}</guid><category>{escape(r.rub[a['rubrique']]['nom'])}</category>"
        f"<pubDate>{rfc(a['ajoute_le'])}</pubDate><description>{escape(a['chapo'])}</description></item>"
        for a in r.articles[:40])
    (sortie / "flux.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>{escape(nom)}</title>'
        f"<link>{escape(url_site or '/')}</link><description>{escape(config['devise'])}</description>"
        f"<language>fr</language>{items}</channel></rss>\n", "utf-8")
    if url_site:
        urls = "".join(f"<url><loc>{escape(absolu(c))}</loc></url>" for c in cles)
        (sortie / "sitemap.xml").write_text(
            f'<?xml version="1.0" encoding="utf-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', "utf-8")
    print(f"site construit : {len(pages)} pages, {len(r.articles)} articles")


def apercu(config, articles, sortie):
    """Tout le site dans un seul fichier, pour le montrer avant la mise en ligne."""
    r = Rendu(config, articles, lambda cle: "" if cle in ("flux", "recherche") else "#" + cle)
    vues = {"accueil": r.accueil(), "a-propos": r.a_propos()}
    vues.update({f"r-{s}": r.rubrique(s) for s in r.rub})
    vues.update({f"a-{a['pmid']}": r.article(a) for a in r.articles})
    vues = {k: v.replace('<a class="saut" href="#contenu">Aller au contenu</a>\n', "").replace(' id="contenu"', "") for k, v in vues.items()}
    b64 = lambda f: "data:font/woff2;base64," + base64.b64encode((ICI / "polices" / f).read_bytes()).decode()
    css = polices(b64) + (ICI / "style.css").read_text("utf-8")
    donnees = json.dumps(vues, ensure_ascii=False).replace("</", "<\\/")
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(config['nom'])}</title>
<meta name="claude:search" content="Aperçu d'un site français d'actualités en psychologie : mini articles rédigés depuis des résumés PubMed, classés par rubrique, avec un lien vers chaque étude. Mise en page de journal, tons sable.">
<style>{css}</style>{THEME}</head><body><div id="page">{vues['accueil']}</div>
<script type="application/json" id="vues">{donnees}</script>
<script>{{const v=JSON.parse(document.getElementById('vues').textContent),p=document.getElementById('page');
const montrer=()=>{{p.innerHTML=v[location.hash.slice(1)]||v.accueil;scrollTo(0,0);p.querySelector('nav [aria-current]')?.scrollIntoView({{inline:'center',block:'nearest'}})}};
addEventListener('hashchange',montrer);if(location.hash)montrer()}}</script></body></html>
""", "utf-8")
    print(f"aperçu : {sortie / 'index.html'}")

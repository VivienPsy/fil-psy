"""Collecte des nouveaux articles sur PubMed par l'API officielle E-utilities."""
import datetime
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .texte import nombre_entier, propre

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
# Types de publication sans résultat nouveau, ou retirés : jamais publiés.
EXCLUS = {"Editorial", "Comment", "Letter", "Published Erratum", "Retracted Publication",
          "Retraction of Publication", "Case Reports", "News", "Clinical Trial Protocol",
          "Expression of Concern", "Preprint"}
POIDS = {"Meta-Analysis": 4, "Systematic Review": 2, "Randomized Controlled Trial": 3,
         "Multicenter Study": 1, "Review": 1}


def _appel(outil, **params):
    params.update(db="pubmed", tool="fil-psy")
    if os.environ.get("NCBI_API_KEY"):
        params["api_key"] = os.environ["NCBI_API_KEY"]
    donnees = urllib.parse.urlencode(params).encode()
    for essai in range(4):
        time.sleep(0.4)  # la règle du NCBI est de 3 requêtes par seconde au plus
        try:
            with urllib.request.urlopen(BASE + outil, donnees, timeout=60) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError) as e:
            code = getattr(e, "code", None)
            if essai == 3 or (code and code < 500 and code != 429):
                raise
            time.sleep(3 * 2 ** essai)


def periode(config, aujourdhui=None):
    """Dates d'entrée dans PubMed à couvrir : les derniers jours, jamais avant date_debut."""
    fin = aujourdhui or datetime.date.today()
    debut = max(fin - datetime.timedelta(days=config["jours_de_recherche"]),
                datetime.date.fromisoformat(config["date_debut"]))
    return min(debut, fin), fin


def periode_ancienne(config, aujourdhui=None):
    """Du début de annee_minimale à la veille de la période récente, ou None si elle est vide."""
    debut = datetime.date(config["annee_minimale"], 1, 1)
    fin = periode(config, aujourdhui)[0] - datetime.timedelta(days=1)
    return (debut, fin) if debut <= fin else None


def chercher(requete, config, dates=None, maximum=400):
    debut, fin = dates or periode(config)
    terme = (f"({requete}) AND hasabstract AND {config['annee_minimale']}:3000[dp]"
             " NOT (mice[ti] OR rats[ti] OR rat[ti] OR mouse[ti])")
    rep = json.loads(_appel("esearch.fcgi", term=terme, datetype="edat", mindate=f"{debut:%Y/%m/%d}",
                            maxdate=f"{fin:%Y/%m/%d}", retmax=maximum, retmode="json", sort="relevance"))
    return rep["esearchresult"].get("idlist", [])


def _texte(noeud):
    return propre("".join(noeud.itertext())) if noeud is not None else ""


def lire(xml):
    """Transforme la réponse XML d'efetch en liste d'articles."""
    articles = []
    for pa in ET.fromstring(xml).iter("PubmedArticle"):
        cit = pa.find("MedlineCitation")
        art = cit.find("Article")
        sections = []
        for a in art.findall("Abstract/AbstractText"):
            etiquette = propre(a.get("Label", ""))
            sections.append((etiquette + ": " if etiquette else "") + _texte(a))
        auteurs = []
        for a in art.findall("AuthorList/Author"):
            nom = _texte(a.find("LastName")) or _texte(a.find("CollectiveName"))
            if nom:
                auteurs.append(" ".join(x for x in (nom, _texte(a.find("Initials"))) if x))
        entree = pa.find("PubmedData/History/PubMedPubDate[@PubStatus='entrez']")
        date = "-".join(_texte(entree.find(k)).zfill(2) for k in ("Year", "Month", "Day")) if entree is not None else ""
        doi = next((_texte(i) for i in pa.findall("PubmedData/ArticleIdList/ArticleId") if i.get("IdType") == "doi"), "")
        pmid = _texte(cit.find("PMID"))
        articles.append({
            "pmid": pmid,
            "titre_original": _texte(art.find("ArticleTitle")).rstrip("."),
            "revue": _texte(art.find("Journal/ISOAbbreviation")) or _texte(art.find("Journal/Title")),
            "revue_complete": _texte(art.find("Journal/Title")),
            "auteurs": auteurs,
            "types": [_texte(t) for t in art.findall("PublicationTypeList/PublicationType")],
            "langue": _texte(art.find("Language")),
            "date_pubmed": date,
            "doi": doi,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "resume": "\n".join(sections),
        })
    return articles


def nom_revue(nom):
    """Nom de revue comparable : "The lancet. Psychiatry" et "Lancet Psychiatry" deviennent identiques."""
    nom = re.split(r" [:=] |; | \(", nom.lower())[0]
    nom = re.sub(r"[^\w ]", " ", nom.replace("&", "and").replace("-", " "))
    return re.sub(r"^the ", "", " ".join(nom.split()))


_GENS = (r"(?:participants?|adults?|patients?|students?|adolescents?|children|individuals|people|persons|women|men|"
         r"employees|workers|nurses|teachers|parents|mothers|respondents|undergraduates|youths?|couples|"
         r"caregivers|veterans|physicians|infants|volunteers|clients|subjects|residents)")
_NOMBRE = r"(\d{1,3}(?:[, ]\d{3})+|\d+)"
_EFFECTIFS = [re.compile(rf"\bn ?= ?{_NOMBRE}", re.I),
              re.compile(rf"(?<![\d.,%-]){_NOMBRE} (?!%)(?:[a-z][\w-]* ){{0,3}}{_GENS}\b", re.I)]


def participants(resume):
    """Plus grand effectif annoncé dans le résumé, ou 0 si aucun n'est trouvé."""
    trouves = [nombre_entier(m[1]) for motif in _EFFECTIFS for m in motif.finditer(resume)]
    return max((n for n in trouves if not 1900 <= n <= 2100), default=0)


def score(article, majeures=(), specialisees=()):
    """Note de solidité et d'intérêt, calculée sans IA. -1 : jamais publié."""
    titre, resume = article["titre_original"].lower(), article["resume"].lower()
    if EXCLUS & set(article["types"]) or len(resume) < 700 or "protocol" in titre:
        return -1
    methode = max((POIDS.get(t, 0) for t in article["types"]), default=0)
    if "meta-analysis" in titre:
        methode = max(methode, 4)
    elif "systematic review" in titre:
        methode = max(methode, 2)
    elif "randomized" in titre or "randomised" in titre:
        methode = max(methode, 3)
    elif re.search(r"longitudinal|prospective|cohort|preregistered|pre-registered", titre + " " + resume):
        methode = max(methode, 1)

    nom = nom_revue(article["revue_complete"])
    if nom in majeures:
        revue = 5
    elif nom in specialisees:
        revue = 3
    else:
        revue = 1 if re.search(r"psych|behavio|cognit|emotion|mental", nom) else 0

    # 100 participants : 1 point, 1 000 : 2 points, 10 000 et plus : 3 points.
    n = participants(article["resume"])
    effectif = min(3, max(0, round(math.log10(n) - 1, 1))) if n else 0

    malus = 0
    if re.search(r"psychometric|validation of|validity|factor structure|bibliometric|scoping review", titre):
        malus += 2  # utile aux chercheurs, peu parlant pour le public
    if re.search(r"\bpilot\b|feasibility", titre):
        malus += 1
    if not re.search(r"psycholog|emotion|cognit|mental|behavio|depress|anxi|stress|motivat|well-?being", titre + " " + nom):
        malus += 3  # sans doute plus médical que psychologique
    return max(0, round(methode + revue + effectif - malus, 1))


def classer(notes, config):
    """Garde les études les mieux notées, toutes rubriques confondues.

    `notes` contient des (note, rang PubMed, rubrique, article). Une rubrique sans étude assez
    solide reste vide, et aucune ne prend toute la place (un remplaçant de plus que le maximum publié).
    """
    choisis, par_rubrique = [], {}
    for note, _, rubrique, article in sorted(notes, key=lambda n: (-n[0], n[1])):
        if note < config["note_minimale"] or len(choisis) >= config["candidats_par_jour"]:
            break
        if par_rubrique.get(rubrique, 0) <= config["maximum_par_rubrique"]:
            par_rubrique[rubrique] = par_rubrique.get(rubrique, 0) + 1
            choisis.append({**article, "rubrique_proposee": rubrique, "note": note})
    return choisis


def limite_du_jour(candidats, config):
    """Nombre maximal d'articles : plus élevé si assez de nouveautés solides pour remplir un jour riche."""
    solides = sum(a["note"] >= config["note_jour_riche"] and not a.get("ancienne") for a in candidats)
    return config["articles_jour_riche"] if solides >= config["articles_jour_riche"] else config["articles_par_jour"]


def noter(config, deja_vus, dates, maximum=400):
    """Cherche dans toutes les rubriques sur la période donnée et note chaque étude."""
    revues = [{nom_revue(r) for r in config[cle]} for cle in ("revues_majeures", "revues_specialisees")]
    trouves = {r["slug"]: chercher(r["requete"], config, dates, maximum) for r in config["rubriques"]}
    # Une étude trouvée par plusieurs rubriques va à la moins fournie.
    place = {}
    for slug in sorted(trouves, key=lambda s: len(trouves[s])):
        for rang, pmid in enumerate(trouves[slug]):
            if pmid not in deja_vus:
                place.setdefault(pmid, (slug, rang))
    ids, notes = list(place), []
    for debut in range(0, len(ids), 200):
        for a in lire(_appel("efetch.fcgi", id=",".join(ids[debut:debut + 200]), retmode="xml")):
            # La recherche PubMed peut renvoyer des études entrées un peu avant la date demandée.
            if a["pmid"] in place and a["date_pubmed"] >= dates[0].isoformat():
                slug, rang = place[a["pmid"]]
                notes.append((score(a, *revues), rang, slug, a))
    return notes


def collecter(config, deja_vus):
    """Renvoie les meilleures nouveautés, puis une réserve d'études plus anciennes pour compléter la journée."""
    nouvelles = classer(noter(config, deja_vus, periode(config)), config)
    dates = periode_ancienne(config)
    if not dates:
        return nouvelles
    # La réserve grandit quand les nouveautés manquent. Une seule étude par rubrique, pour varier.
    reserve = max(config["reserve_ancienne"], config["articles_par_jour"] + 2 - len(nouvelles))
    vus = set(deja_vus) | {a["pmid"] for a in nouvelles}
    anciennes = classer(noter(config, vus, dates, 200),
                        {**config, "candidats_par_jour": reserve, "maximum_par_rubrique": 0})
    return nouvelles + [{**a, "ancienne": True} for a in anciennes]

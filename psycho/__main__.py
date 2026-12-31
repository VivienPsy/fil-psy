"""Commandes : collecter, consignes, rediger, importer, construire, tout."""
import argparse
import datetime
import json
import os
import sys
from collections import Counter
from pathlib import Path

from . import pubmed, redaction, site

RACINE = Path(__file__).resolve().parent.parent
ARTICLES = RACINE / "data" / "articles"
ECARTES = RACINE / "data" / "ecartes.json"
ATTENTE = RACINE / "a_rediger.json"


def lire_json(chemin, defaut=None):
    return json.loads(chemin.read_text("utf-8")) if chemin.exists() else defaut


def ecrire_json(chemin, donnees):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", "utf-8")


def ecarter(pmid, motif):
    ecartes = lire_json(ECARTES, {})
    ecartes[pmid] = motif
    ecrire_json(ECARTES, ecartes)
    print(f"  écarté {pmid} : {motif}")


def publier(article, red):
    if not red["publiable"]:
        ecarter(article["pmid"], red["motif"] or "hors sujet")
        return False
    # Le résumé d'origine appartient à son éditeur : il n'est ni gardé ni republié.
    fiche = {k: v for k, v in article.items() if k not in ("resume", "rubrique_proposee", "note", "ancienne")}
    fiche.update({k: v for k, v in red.items() if k not in ("publiable", "motif")})
    fiche["ajoute_le"] = datetime.date.today().isoformat()
    ecrire_json(ARTICLES / f"{article['pmid']}.json", fiche)
    print(f"  publié {article['pmid']} [{red['rubrique']}] {red['titre']}")
    return True


def cmd_collecter(config):
    vus = {p.stem for p in ARTICLES.glob("*.json")} | set(lire_json(ECARTES, {}))
    choisis = pubmed.collecter(config, vus)
    ecrire_json(ATTENTE, choisis)
    print(f"{len(choisis)} candidats, dont {sum('ancienne' in a for a in choisis)} en réserve :", dict(Counter(a["rubrique_proposee"] for a in choisis)))


def cmd_rediger(config):
    import anthropic
    client = anthropic.Anthropic(max_retries=4)
    erreurs, publies = 0, Counter()
    attente = lire_json(ATTENTE, [])
    limite = pubmed.limite_du_jour(attente, config)
    for article in attente:
        if publies.total() >= limite:
            break
        if article.get("ancienne") and publies.total() >= config["articles_par_jour"]:
            break
        if publies[article["rubrique_proposee"]] >= config["maximum_par_rubrique"]:
            continue
        try:
            red = redaction.rediger(client, config, article, article["rubrique_proposee"])
        except redaction.RedactionRefusee as e:
            ecarter(article["pmid"], f"contrôle : {e}")
            continue
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            raise
        except anthropic.APIError as e:
            erreurs += 1  # sera retenté à la prochaine exécution
            print(f"  erreur {article['pmid']} : {e}", file=sys.stderr)
            continue
        if publier(article, red):
            publies[red["rubrique"]] += 1
    print(f"{publies.total()} article(s) publié(s), {erreurs} erreur(s)")
    if erreurs and not publies:
        sys.exit("aucun article n'a pu être rédigé")


def cmd_consignes(config):
    """Affiche tout ce qu'il faut pour rédiger sans API : règles, format attendu et notices."""
    attente = lire_json(ATTENTE, [])
    print(redaction.CONSIGNES)
    print("\nFORMAT : un fichier JSON {numéro PubMed: rédaction}, chaque rédaction suivant ce schéma :")
    print(json.dumps(redaction.schema(config), ensure_ascii=False))
    print(f"""
CHOIX : les nouveautés viennent d'abord, de la plus solide à la moins solide, toutes rubriques confondues. Les études marquées RÉSERVE sont plus anciennes.
- Publier au plus {pubmed.limite_du_jour(attente, config)} articles aujourd'hui, et au plus {config['maximum_par_rubrique']} par rubrique finale.
- Suivre l'ordre, sauf si une étude manque de poids ou d'intérêt pour le public face à une autre, même d'une autre rubrique.
- Si les nouveautés retenues sont moins de {config['articles_par_jour']}, compléter jusqu'à {config['articles_par_jour']} avec la RÉSERVE, dans l'ordre. Ne jamais dépasser {config['articles_par_jour']} grâce à la réserve.
- Ne jamais remplir une rubrique pour la remplir : elle peut rester vide. Une étude faible reste de côté, nouvelle ou ancienne.
- Ne pas rédiger les études laissées de côté : elles restent en course quelques jours. Ne mettre publiable à false que pour une étude à écarter définitivement.""")
    for article in attente:
        print(f"\n=== {article['pmid']} ({'RÉSERVE, ' if article.get('ancienne') else ''}note {article['note']})\n{redaction.notice(article, article['rubrique_proposee'])}")


def cmd_importer(config, fichier):
    """Importe des rédactions préparées hors API : {pmid: rédaction}, avec les mêmes contrôles."""
    attente = {a["pmid"]: a for a in lire_json(ATTENTE, [])}
    refus = 0
    for pmid, red in lire_json(Path(fichier)).items():
        try:
            publier(attente[pmid], redaction.verifier(red, attente[pmid], config))
        except redaction.RedactionRefusee as e:
            refus += 1
            print(f"  refusé {pmid} : {e}", file=sys.stderr)
    if refus:
        sys.exit(1)


def cmd_construire(config, apercu=False):
    articles = [lire_json(p) for p in ARTICLES.glob("*.json")]
    if apercu:
        site.apercu(config, articles, RACINE / "apercu")
    else:
        site.construire(config, articles, RACINE / "sortie", os.environ.get("URL_SITE", ""))


def main():
    p = argparse.ArgumentParser(prog="python -m psycho")
    p.add_argument("commande", choices=["collecter", "consignes", "rediger", "importer", "construire", "apercu", "tout"])
    p.add_argument("fichier", nargs="?")
    a = p.parse_args()
    config = lire_json(RACINE / "config.json")
    if a.commande in ("collecter", "tout"):
        cmd_collecter(config)
    if a.commande in ("rediger", "tout"):
        cmd_rediger(config)
    if a.commande == "consignes":
        cmd_consignes(config)
    if a.commande == "importer":
        cmd_importer(config, a.fichier)
    if a.commande in ("construire", "tout"):
        cmd_construire(config)
    if a.commande == "apercu":
        cmd_construire(config, apercu=True)


main()

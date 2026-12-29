"""Commandes : collecter, consignes, rediger, importer, construire, tout."""
import argparse
import datetime
import json
import os
import sys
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
    fiche = {k: v for k, v in article.items() if k != "resume"}
    fiche.update({k: v for k, v in red.items() if k not in ("publiable", "motif")})
    fiche["ajoute_le"] = datetime.date.today().isoformat()
    ecrire_json(ARTICLES / f"{article['pmid']}.json", fiche)
    print(f"  publié {article['pmid']} [{red['rubrique']}] {red['titre']}")
    return True


def cmd_collecter(config):
    vus = {p.stem for p in ARTICLES.glob("*.json")} | set(lire_json(ECARTES, {}))
    choisis = pubmed.collecter(config, vus)
    ecrire_json(ATTENTE, choisis)
    print("candidats :", {k: len(v) for k, v in choisis.items()})


def cmd_rediger(config):
    import anthropic
    client = anthropic.Anthropic(max_retries=4)
    publies = erreurs = 0
    for rubrique, candidats in lire_json(ATTENTE, {}).items():
        reste = config["articles_par_rubrique"]
        for article in candidats:
            if not reste:
                break
            try:
                red = redaction.rediger(client, config, article, rubrique)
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
                reste -= 1
                publies += 1
    print(f"{publies} article(s) publié(s), {erreurs} erreur(s)")
    if erreurs and not publies:
        sys.exit("aucun article n'a pu être rédigé")


def cmd_consignes(config):
    """Affiche tout ce qu'il faut pour rédiger sans API : règles, format attendu et notices."""
    print(redaction.CONSIGNES)
    print("\nFORMAT : un fichier JSON {numéro PubMed: rédaction}, chaque rédaction suivant ce schéma :")
    print(json.dumps(redaction.schema(config), ensure_ascii=False))
    print(f"\nPublier au plus {config['articles_par_rubrique']} article(s) par rubrique proposée, les suivants sont des remplaçants.")
    for rubrique, lot in lire_json(ATTENTE, {}).items():
        for article in lot:
            print(f"\n=== {article['pmid']}\n{redaction.notice(article, rubrique)}")


def cmd_importer(config, fichier):
    """Importe des rédactions préparées hors API : {pmid: rédaction}, avec les mêmes contrôles."""
    attente = {a["pmid"]: a for lot in lire_json(ATTENTE, {}).values() for a in lot}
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

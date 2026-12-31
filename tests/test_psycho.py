import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from psycho import pubmed, redaction, site
from psycho.texte import nombres, propre

CONFIG = json.loads((Path(__file__).parent.parent / "config.json").read_text("utf-8"))
XML = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID><Article>
<Journal><Title>Emotion (Washington, D.C.)</Title><ISOAbbreviation>Emotion</ISOAbbreviation></Journal>
<ArticleTitle>Sleep and <i>mood</i>: a meta-analysis.</ArticleTitle>
<Abstract><AbstractText Label="METHODS">We pooled 1,234 adults (45.5%%).</AbstractText><AbstractText Label="RESULTS">%s</AbstractText></Abstract>
<AuthorList><Author><LastName>Kovačević</LastName><Initials>A</Initials></Author></AuthorList><Language>eng</Language>
<PublicationTypeList><PublicationType>Meta-Analysis</PublicationType></PublicationTypeList></Article></MedlineCitation>
<PubmedData><History><PubMedPubDate PubStatus="entrez"><Year>2026</Year><Month>12</Month><Day>5</Day></PubMedPubDate></History>
<ArticleIdList><ArticleId IdType="doi">10.1/x</ArticleId></ArticleIdList>
<ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.9/autre</ArticleId></ArticleIdList></Reference></ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>""" % ("Sleep helps. " * 70)
RED = {"publiable": True, "motif": "", "rubrique": "emotions", "type_etude": "méta-analyse", "titre": "Le sommeil <aide>",
       "chapo": "Chez 1 234 adultes\u2026", "paragraphes": ["Soit 45,5 % des cas."], "a_retenir": ["Oui."], "limites": "Aucune."}


class Tests(unittest.TestCase):
    def setUp(self):
        self.article = pubmed.lire(XML)[0]

    def test_typographie(self):
        self.assertEqual(propre("\u201ca\u201d\u00a0\u2014 l\u2019\u0153il\u2026 \u200bβ é"), '"a" - l\'oeil... beta é')

    def test_nombres(self):
        self.assertEqual(nombres("1,234 et 45.5"), nombres("1 234 et 45,5"))
        self.assertEqual(nombres("p = .05"), nombres("0,05"))

    def test_lecture(self):
        a = self.article
        self.assertEqual((a["pmid"], a["doi"], a["date_pubmed"]), ("123", "10.1/x", "2026-12-05"))
        self.assertEqual(a["titre_original"], "Sleep and mood: a meta-analysis")
        self.assertEqual(pubmed.score(a, (), {"emotion"}), 9.1)
        self.assertEqual(pubmed.score({**a, "types": ["Retracted Publication"]}), -1)

    def test_periode(self):
        jour = __import__("datetime").date
        self.assertEqual(pubmed.periode(CONFIG, jour(2026, 12, 30)), (jour(2026, 12, 29), jour(2026, 12, 30)))
        self.assertEqual(pubmed.periode(CONFIG, jour(2027, 2, 10)), (jour(2027, 2, 3), jour(2027, 2, 10)))

    def test_selection(self):
        self.assertEqual(pubmed.nom_revue("The lancet. Psychiatry"), pubmed.nom_revue("Lancet Psychiatry"))
        self.assertEqual(pubmed.nom_revue("Cortex; a journal devoted to the study"), "cortex")
        self.assertEqual(pubmed.participants("In 2024, we studied 1,234 older adults (n = 600 women; 45% adults)."), 1234)
        self.assertEqual(pubmed.participants("Twelve women were interviewed in 2020."), 0)
        petit = {**self.article, "types": [], "resume": "We tested 40 students. " + "Sleep helps. " * 70}
        grand = {**petit, "resume": petit["resume"].replace("40", "4,000")}
        self.assertGreater(pubmed.score(grand), pubmed.score(petit))
        self.assertGreater(pubmed.score(petit, {"emotion"}), pubmed.score(grand, (), {"autre"}))

    def test_classement_entre_rubriques(self):
        notes = [(9 - i / 10, i, "sante-mentale", {"pmid": f"s{i}"}) for i in range(8)]
        notes += [(5, 0, "travail", {"pmid": "t"}), (2.9, 0, "social", {"pmid": "faible"})]
        choisis = [a["pmid"] for a in pubmed.classer(notes, CONFIG)]
        self.assertEqual(choisis, ["s0", "s1", "s2", "t"])

    def test_limite_du_jour(self):
        solides = [{"note": 4.5}] * 10
        self.assertEqual(pubmed.limite_du_jour(solides, CONFIG), 10)
        self.assertEqual(pubmed.limite_du_jour(solides[1:] + [{"note": 4.4}] * 3, CONFIG), 8)

    def test_date_debut(self):
        config = {**CONFIG, "note_minimale": 0}
        with mock.patch.object(pubmed, "chercher", return_value=["123"]), mock.patch.object(pubmed, "_appel", return_value=XML):
            self.assertEqual(pubmed.collecter({**config, "date_debut": "2026-12-05"}, [])[0]["pmid"], "123")
            avant = pubmed.collecter({**config, "date_debut": "2026-12-06"}, [])
            self.assertEqual([a.get("ancienne") for a in avant], [True])
            self.assertEqual(pubmed.collecter({**config, "date_debut": "2026-12-06"}, ["123"]), [])

    def test_controle_des_chiffres(self):
        self.assertEqual(redaction.verifier(RED, self.article, CONFIG)["chapo"], "Chez 1 234 adultes...")
        with self.assertRaises(redaction.RedactionRefusee):
            redaction.verifier({**RED, "limites": "Seulement 87 cas."}, self.article, CONFIG)

    def test_seconde_chance(self):
        def reponse(red):
            return types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text=json.dumps(red))])
        client = mock.Mock()
        client.beta.messages.create.side_effect = [reponse({**RED, "titre": "99 cas"}), reponse(RED)]
        self.assertTrue(redaction.rediger(client, CONFIG, self.article, "emotions")["publiable"])
        client.beta.messages.create.side_effect = [types.SimpleNamespace(stop_reason="refusal", content=[])] * 2
        with self.assertRaises(redaction.RedactionRefusee):
            redaction.rediger(client, CONFIG, self.article, "emotions")

    def test_site(self):
        base = {**self.article, **redaction.verifier(RED, self.article, CONFIG), "ajoute_le": "2026-12-29"}
        articles = [{**base, "pmid": str(i)} for i in range(65)]
        with tempfile.TemporaryDirectory() as d:
            sortie = Path(d) / "s"
            site.construire(CONFIG, articles, sortie, "https://exemple.fr/psy/")
            for page in sortie.rglob("*.html"):
                html = page.read_text("utf-8")
                self.assertNotIn("<aide>", html)
                for lien in __import__("re").findall(r'(?:href|src)="([^"#]+)"', html):
                    if not lien.startswith("http"):
                        cible = (page.parent / lien).resolve()
                        self.assertTrue((cible / "index.html").exists() if cible.is_dir() else cible.exists(), f"{page} -> {lien}")
            index = json.loads((sortie / "recherche.json").read_text("utf-8"))
            self.assertEqual(len(index), 65)
            self.assertTrue((sortie / index[0]["u"] / "index.html").exists())
            self.assertEqual(site.mots("L'Été, c\u0153ur"), ["l", "ete", "coeur"])
            self.assertTrue((sortie / "rubrique/emotions/3/index.html").exists())
            self.assertIn("https://exemple.fr/psy/etude/1/", (sortie / "sitemap.xml").read_text())


if __name__ == "__main__":
    unittest.main()

"""Nettoyage typographique : le site n'emploie que des caractères de clavier standards."""
import re
import unicodedata

_REMPLACEMENTS = {
    "\u2014": "-", "\u2013": "-", "\u2012": "-", "\u2011": "-", "\u2010": "-", "\u2015": "-",
    "\u2212": "-", "\u2026": "...", "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u02bc": "'",
    "\u2032": "'", "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2033": '"',
    "\u2022": "-", "\u25aa": "-", "\u00b7": "-", "\u2192": "->", "\u2264": "<=", "\u2265": ">=",
    "\u00d7": "x", "\u00b1": "+/-", "\u2248": "~", "\u2260": "!=", "\u0153": "oe", "\u0152": "Oe",
    "\u00e6": "ae", "\u00c6": "Ae", "\u00ae": "", "\u2122": "", "\u00a9": "",
    "\u00b2": "2", "\u00b3": "3", "\u00bd": "1/2",
}
_GREC = {
    "α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "Δ": "delta", "ε": "epsilon",
    "η": "eta", "θ": "theta", "κ": "kappa", "λ": "lambda", "μ": "mu", "µ": "mu", "π": "pi",
    "ρ": "rho", "σ": "sigma", "τ": "tau", "φ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega",
}


def propre(texte):
    """Renvoie le texte sans caractère typographique spécial ni caractère invisible."""
    texte = unicodedata.normalize("NFC", texte or "")
    sortie = []
    for c in texte:
        if c in _REMPLACEMENTS:
            sortie.append(_REMPLACEMENTS[c])
        elif c in _GREC:
            sortie.append(_GREC[c])
        elif c.isspace():
            sortie.append(" ")
        elif c in "«»°€£" or c.isascii() and c.isprintable():
            sortie.append(c)
        elif unicodedata.category(c)[0] == "L":
            sortie.append(c)  # lettres accentuées, noms propres
        else:
            simple = unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode()
            sortie.append(simple if simple.isprintable() else "")
    return re.sub(r" {2,}", " ", "".join(sortie)).strip()


def nombres(texte):
    """Ensemble des nombres d'un texte, sous une forme comparable entre français et anglais."""
    t = propre(texte)
    t = re.sub(r"(?<![\d.,])(\d{1,3})((?:[ ,]\d{3})+)(?![\d])", lambda m: m[1] + re.sub(r"[ ,]", "", m[2]), t)
    trouves = set()
    for n in re.findall(r"\d+(?:[.,]\d+)?|(?<![\d.])\.\d+", t):
        n = n.replace(",", ".")
        trouves.add(f"{float(n):g}" if len(n) < 15 else n)
    return trouves


def nombre_entier(texte):
    """"1,234" ou "1 234" devient 1234."""
    return int(re.sub(r"[ ,]", "", texte))

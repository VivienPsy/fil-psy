# Le Fil Psy

Site d'actualités en psychologie, mis à jour chaque jour sans intervention.

1. `collecter` : cherche sur PubMed les nouveautés de chaque rubrique et garde les études les plus solides.
2. `rediger` : Claude lit le résumé anglais et écrit un mini article en français. Un contrôle refuse tout chiffre absent du résumé.
3. `construire` : fabrique le site dans `sortie/`.

## Mise à jour quotidienne

Une tâche planifiée Claude lance `collecter`, lit `consignes`, écrit les articles dans un fichier JSON, puis lance `importer` sur ce fichier et envoie le dossier `data` sur la branche `main`. GitHub reconstruit alors le site et le met en ligne.

La commande `rediger` fait la même chose par l'API Claude, avec une clé `ANTHROPIC_API_KEY` payante.

## Choix des études

Chaque étude reçoit une note calculée sans IA : méthode (jusqu'à 4 points), revue (jusqu'à 5), nombre de participants (jusqu'à 3). Les études de validation de questionnaires, les essais pilotes et les sujets surtout médicaux perdent des points. À égalité, l'ordre de pertinence de PubMed départage. Les études sont ensuite comparées entre toutes les rubriques : une rubrique peut rester vide au profit d'une autre. Une étude non retenue reste en course pendant `jours_de_recherche` jours.

## Recherche

La barre de recherche fonctionne dans le navigateur, sans service extérieur : `construire` écrit `recherche.json`, lu par `recherche.js`.

## Réglages (`config.json`)

- `nom`, `devise` : le titre du site et sa phrase d'accroche.
- `articles_par_jour` : nombre maximal d'articles un jour ordinaire.
- `articles_jour_riche` et `note_jour_riche` : quand au moins 10 études proposées atteignent 4,5, le maximum passe à 10.
- `maximum_par_rubrique` : nombre maximal d'articles d'une même rubrique par jour.
- `note_minimale` : une étude moins bien notée n'est jamais proposée, même si sa rubrique reste vide.
- `date_debut` : une étude entrée dans PubMed avant cette date n'est jamais une nouveauté, elle ne peut venir que de la réserve.
- `annee_minimale` : aucune étude publiée avant cette année n'est collectée.
- `jours_de_recherche` : nombre de jours récents couverts à chaque passage.
- `candidats_par_jour` : nombre de nouveautés lues par jour, remplaçants compris.
- `reserve_ancienne` : nombre d'études plus anciennes (depuis `annee_minimale`) lues en plus, pour compléter jusqu'à `articles_par_jour` les jours creux.
- `modele` : modèle Claude utilisé par la commande `rediger`.
- `rubriques` : nom, nom `court` pour le menu (facultatif), description et recherche PubMed de chaque rubrique.
- `revues_majeures` et `revues_specialisees` : revues mises en avant dans la sélection, 5 et 3 points.

Pour retirer un article, supprimer son fichier dans `data/articles` et ajouter son numéro PubMed dans `data/ecartes.json`, par exemple `{"43227012": "retiré"}`.

## Sur son ordinateur

    pip install -r requirements.txt
    python -m psycho tout      # demande ANTHROPIC_API_KEY
    python -m unittest discover -s tests

Les polices Spectral et Libre Franklin sont sous licence libre OFL.

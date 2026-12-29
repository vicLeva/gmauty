"""Gmauty : télécharge et renomme automatiquement les pièces jointes Gmail.

  reglages.py        gmauty_config.json, mot de passe, vérification des réglages
  gmail.py           tout ce qui parle à Gmail (un autre fournisseur irait dans un fichier voisin)
  mails.py           lecture d'un mail : objet, expéditeur, date, texte, pièces jointes
  nommage.py         nom des fichiers enregistrés
  telechargement.py  bouton « Télécharger » : mails déjà traités, journal
  tri.py             bouton « Trier » : range les fichiers dans le dossier de chaque majeur
  mise_a_jour.py     une nouvelle version est-elle publiée ?
  fenetre.py         la fenêtre
  traces.py          fichier gmauty.log, pour l'aide à distance
"""

import logging

# Remplacé par le tag (ex. "v1.4.0") lors de la construction de l'exe par GitHub Actions
VERSION = "dev"

# Rien n'est écrit tant que traces.start() n'a pas été appelé (par la fenêtre)
logging.getLogger("gmauty").addHandler(logging.NullHandler())

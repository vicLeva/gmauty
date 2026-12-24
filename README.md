# Classer les pièces jointes Gmail

Un petit programme Windows qui récupère les pièces jointes des mails Gmail d'un libellé
(par exemple **0-Auto**), les enregistre dans un dossier et les renomme :

```
2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf
  date    expéditeur        objet         nom d'origine
```

Gmail n'est jamais modifié : les mails restent dans leur libellé, et les mails non lus restent non lus.
Les mails déjà traités sont ignorés aux lancements suivants.

---

## Installation

**1. Créer un mot de passe d'application Gmail**

- Aller sur <https://myaccount.google.com/apppasswords> (connecté au bon compte Gmail).
- Taper un nom, par exemple `Pieces jointes`, puis **Créer**.
- Garder de côté le code de 16 lettres affiché.

> La page n'existe pas ? Il faut d'abord activer la
> [validation en deux étapes](https://myaccount.google.com/signinoptions/twosv).

**2. Télécharger le programme**

- Télécharger [**ClasserPiecesJointes.zip**](../../releases/latest/download/ClasserPiecesJointes.zip).
- Clic droit sur le zip > **Extraire tout**, vers un dossier **hors de OneDrive**,
  par exemple `C:\Users\<votre nom>\ClasserPiecesJointes`.

**3. Premier lancement**

- Double-cliquer sur **ClasserPiecesJointes.exe**.
- Si Windows affiche « Windows a protégé votre ordinateur » :
  **Informations complémentaires** > **Exécuter quand même**.
- Répondre aux 3 questions :
  1. l'adresse Gmail, puis le mot de passe d'application (rien ne s'affiche pendant la saisie, c'est normal) ;
  2. le libellé Gmail des mails à traiter ;
  3. le dossier où enregistrer les pièces jointes.

Le programme montre alors ce qu'il ferait, sans rien télécharger. C'est prêt.

**4. Raccourci sur le Bureau (facultatif)**

Clic droit sur **ClasserPiecesJointes.exe** > **Afficher d'autres options** > **Envoyer vers** >
**Bureau (créer un raccourci)**.

---

## Utilisation

1. Dans Gmail, mettre le libellé sur les mails dont on veut les pièces jointes.
2. Double-cliquer sur **ClasserPiecesJointes.exe** (ou son raccourci).

Les fichiers arrivent dans le dossier choisi, avec un `journal_pieces_jointes.csv` qui liste tout.

> **Premier vrai lancement :** tous les mails déjà dans le libellé sont traités. Retirer d'abord le libellé
> des mails dont les pièces jointes ont déjà été classées à la main, pour éviter les doublons.

| Fichier du dossier                 | Rôle                                              |
|------------------------------------|---------------------------------------------------|
| `ClasserPiecesJointes.exe`         | classe les pièces jointes des nouveaux mails      |
| `Essai (ne telecharge rien).bat`   | montre ce qui serait fait, sans rien télécharger  |
| `Modifier les reglages.bat`        | change l'adresse, le libellé ou le dossier        |

---

## En cas de problème

| Message                          | Que faire                                                                 |
|----------------------------------|---------------------------------------------------------------------------|
| *Mot de passe refusé*            | Utiliser le mot de passe d'application (16 lettres), pas celui de Gmail. S'il a été supprimé, en créer un nouveau (étape 1). |
| *Le libellé … est introuvable*   | Lancer `Modifier les reglages.bat` : le programme liste les libellés existants. |
| L'antivirus bloque le programme  | Autoriser `ClasserPiecesJointes.exe` dans l'antivirus.                    |
| Retraiter tous les mails         | Supprimer `mails_deja_traites.txt` dans le dossier du programme.          |

---

## Confidentialité

Tout reste sur l'ordinateur. Le programme ne parle qu'à Gmail.
Le mot de passe d'application est gardé dans le gestionnaire d'identifiants de Windows,
les réglages dans `config.json` à côté du programme. Pour couper l'accès :
supprimer le mot de passe d'application sur <https://myaccount.google.com/apppasswords>.

---

<details>
<summary>Pour les développeurs</summary>

```
pip install -r requirements.txt pyinstaller
python classer_pieces_jointes.py --essai          # lancer depuis les sources
python -m unittest discover -s tests -v           # tests hors connexion
```

Publier une version : `git tag v1.1.0 && git push origin v1.1.0`. GitHub Actions construit l'exe
et ajoute `ClasserPiecesJointes.zip` aux Releases.

Réglages avancés, à ajouter à la main dans `config.json` :
`modele_nom` (par défaut `{date}_{expediteur}_{objet}_{original}`), `longueur_max_nom`,
`ignorer_images_integrees`, `regles` (extraire un champ de l'objet ou du corps avec une expression
régulière, par exemple `{"champ": "ref", "motif": "facture n°\\s*(\\d+)"}`, puis `{ref}` dans `modele_nom`).
</details>

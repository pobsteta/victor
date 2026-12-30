# 🎩 VICTOR Local

[![Méthode](https://img.shields.io/badge/m%C3%A9thode-Imp%C3%A9ratrice-8d6e63)](https://pobsteta.github.io/methode-imperatrice/)

**Ton assistant vocal personnel, façon majordome numérique, qui tourne sur ton PC.**

Tu parles à une orbe futuriste. VICTOR te répond à la voix (avec un flegme
impeccable), et il sait vraiment faire des choses :

- 🗣️ **Conversation vocale en temps réel**, en français, avec une détection
  intelligente de fin de phrase (il ne te coupe pas quand tu marques une pause)
  et la possibilité de **l'interrompre** en parlant
- 🛠️ **Vraies tâches sur ta machine** : il lance des sessions **Claude Code**
  (chercher sur internet, analyser des fichiers, écrire du code, créer des
  documents...) et te résume le résultat à voix haute
- 🚀 **Lancer tes applications** : « Ouvre Discord », « Mets Spotify sur
  l'écran de gauche » (multi-écrans géré sous Windows)
- 🌐 **Ouvrir des sites** : « Ouvre mes emails » → Gmail s'ouvre dans ton navigateur
- 📊 **Afficher des rapports** : cartes, indicateurs, graphiques interactifs et
  tableaux directement sur l'interface
- ⌨️ **Écrire au lieu de parler** dans le champ de saisie
- 🗂️ **Plusieurs conversations**, rangées par projet
- ❌ **Annuler une tâche** à la voix ou d'un clic

### Comment c'est construit

| Rôle | Service | Pourquoi |
|---|---|---|
| 👂 Oreille (transcription) | **Gradium** (Paris, équipe Kyutai) | VAD sémantique : comprend quand tu as fini ta phrase |
| 🧠 Cerveau (conversation + outils) | **Claude Haiku** (API Anthropic) | rapide, très bon pour appeler les outils |
| 🗣️ Voix (synthèse) | **Gradium** | ~50 ms avant le premier son, voix françaises naturelles |
| 🛠️ Bras (vraies tâches) | **Claude Code** (ton abonnement) | fichiers, code, recherches web |

Tout passe par le petit serveur local : **tes clés ne quittent jamais ton PC**.
Par défaut, l'audio est traité sur les serveurs européens de Gradium.

> Le lancement d'applications marche sous Windows (et basiquement sur macOS /
> Linux) ; le placement multi-écrans est **Windows uniquement**. Tout le reste
> (voix, tâches Claude, rapports) marche partout.

---

## 💰 Combien ça coûte ?

| Service | Sert à | Coût approximatif |
|---|---|---|
| **Gradium** | Oreille + voix | Offre gratuite : 1 h d'utilisation par mois. Ensuite dès ~13 $/mois |
| **API Anthropic** | Le cerveau | Paiement à l'usage, quelques centimes pour une conversation (Haiku est le modèle le moins cher). 5 $ de crédit suffisent largement pour découvrir |
| **Claude Pro** | Les tâches Claude Code | ~20 $/mois — si tu utilises déjà Claude Code, tu l'as déjà |

💡 Pour économiser l'heure gratuite de Gradium, VICTOR ne transcrit que
quand ton micro capte un son, et met son « oreille » en veille après 8 secondes
de silence (indiqué en bas de l'écran : *OREILLE ACTIVE / EN VEILLE*).

---

## 📋 Étape 0 — Les prérequis

### uv (gère Python et les dépendances pour toi)

[uv](https://docs.astral.sh/uv/) installe tout seul la bonne version de Python
et les dépendances de VICTOR, dans un environnement isolé : **pas besoin
d'installer Python toi-même**.

1. Installe uv :
   - **Windows** : ouvre PowerShell (touche Windows → tape `powershell` → Entrée) et colle :
     ```
     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
     ```
   - **macOS / Linux** : dans un terminal :
     ```
     curl -LsSf https://astral.sh/uv/install.sh | sh
     ```
2. **Ferme et rouvre** ton terminal, puis vérifie :
   ```
   uv --version
   ```

### Node.js (nécessaire pour installer Claude Code)

1. Va sur https://nodejs.org et télécharge la version **LTS**
2. Installe en cliquant Suivant partout
3. Vérifie dans un **nouveau** terminal :
   ```
   node --version
   ```

---

## 🧠 Étape 1 — Installer Claude Code (pour les tâches)

1. **Crée un compte Claude** sur https://claude.ai et prends un abonnement
   **Claude Pro** (paramètres → *Upgrade*)
2. **Installe Claude Code** — dans un terminal :
   ```
   npm install -g @anthropic-ai/claude-code
   ```
3. **Connecte-le à ton compte** :
   ```
   claude
   ```
   La première fois, il ouvre ton navigateur pour te connecter. Suis les
   instructions, puis tape `/exit` pour quitter.
4. **Vérifie** :
   ```
   claude -p "Dis bonjour"
   ```
   Si Claude te répond dans le terminal, c'est gagné. ✅

---

## 🔑 Étape 2 — Clé API Anthropic (le cerveau)

⚠️ C'est **différent** de ton abonnement Claude Pro : l'API est un compte
développeur, facturé à l'usage.

1. Va sur https://console.anthropic.com et connecte-toi (même e-mail que
   claude.ai si tu veux)
2. **Ajoute du crédit** : *Settings → Billing* → achète du crédit (5 $ suffisent
   pour commencer). Sans crédit, VICTOR affichera une erreur « credit balance ».
3. **Crée ta clé** : *Settings → API Keys → Create Key* → nomme-la « victor »
4. **Copie la clé immédiatement** (elle commence par `sk-ant-...`) : elle ne
   sera plus jamais affichée. Garde-la secrète, c'est comme un mot de passe.

---

## 🎙️ Étape 3 — Clé API Gradium (l'oreille et la voix)

1. Crée un compte sur https://gradium.ai (offre gratuite, sans carte)
2. Dans ton espace, va dans la section des **clés API** et crée une clé
3. Copie-la et garde-la secrète

---

## ⚙️ Étape 4 — Installer VICTOR

1. **Décompresse ce dossier** où tu veux

2. **Ouvre un terminal dans le dossier** : dans l'Explorateur Windows, ouvre le
   dossier, clique dans la barre d'adresse, tape `cmd` et appuie sur Entrée

3. **Configure tes clés** :
   - Fais une copie du fichier `.env.example` et renomme-la `.env`
     (dans le terminal : `copy .env.example .env`)
   - Ouvre `.env` avec le Bloc-notes et colle tes deux clés (sans espaces, sans
     guillemets) :
     ```
     GRADIUM_API_KEY=ta-cle-gradium
     ANTHROPIC_API_KEY=sk-ant-ta-cle-anthropic
     ```
   - (Fortement conseillé) Décommente `VICTOR_WORKDIR` et mets un dossier dédié
     où VICTOR aura le droit de travailler sur tes fichiers

---

## 🚀 Étape 5 — Lancer VICTOR

Dans le terminal, toujours dans le dossier :

```
uv run server.py
```

La première fois, uv télécharge Python si besoin et installe les dépendances
dans un dossier `.venv` (quelques secondes) ; les fois suivantes, ça démarre
directement.

Puis ouvre ton navigateur (Chrome ou Edge conseillés) sur **http://127.0.0.1:8788**

1. Clique sur l'orbe
2. **Autorise le micro** quand le navigateur le demande
3. Parle !

Une fois connectée, l'orbe rétrécit et se range dans le champ de saisie. La page
se lit en trois colonnes :
- **à gauche**, tes projets (les espaces de `VICTOR_ESPACES`), leurs
  conversations et les **Réglages** (taille du texte, thème clair ou sombre,
  plein écran, voix, réactivité...) ;
- **au milieu**, la conversation, avec les tâches, fiches et rapports à leur place ;
- **à droite**, les tâches, le contexte utilisé, l'environnement (dossier,
  branche Git, modèle) et le harnais (permissions, serveurs MCP, outils).

Tes conversations sont enregistrées sur ton PC, dans
`~/.local/share/victor/conversations` : un fichier par conversation, avec tout ce
que tu dis, les réponses et les résultats de tâches, en clair. La corbeille en
haut de la page en supprime une. Pour ne rien écrire, mets
`VICTOR_CONVERSATIONS=0` dans `.env`.

### Exemples de commandes vocales

- « Bonjour Victor, présente-toi. »
- « Ouvre Discord. » / « Mets Chrome sur l'écran de droite. »
- « Ouvre mes emails. »
- « Liste les fichiers de mon dossier de travail et dis-moi ce qu'il y a dedans. »
- « Cherche les dernières actus IA et fais-moi un résumé. »
- « Affiche-moi un comparatif des 3 meilleurs GPU du moment dans un rapport. »
- « Annule la tâche. »

Pour couper VICTOR au milieu d'une phrase : parle-lui, ou appuie sur **Échap**.
Pour couper ton micro sans couper sa voix : le bouton micro en haut, ou la touche **M** (au rechargement de la page, le micro est de nouveau actif).
Pour l'arrêter : reclique sur l'orbe, et ferme le terminal (ou Ctrl+C dedans).

🎧 **Conseil** : avec un casque, tout est parfait. Avec des haut-parleurs, le
navigateur supprime l'écho de VICTOR, mais si VICTOR s'interrompt tout seul,
mets `VICTOR_BARGE_IN=0` dans `.env` (tu ne pourras plus le couper à la voix,
seulement avec Échap).

---

## 🌅 Lancer VICTOR au démarrage du PC (Linux)

Une fois que VICTOR marche avec `uv run server.py`, arrête-le (Ctrl+C) puis,
dans le dossier :

```
./installer-demarrage.sh
```

Le script trouve tout seul `uv`, `claude` et `node`, vérifie ton `.env`, puis :
- crée un **service** (`~/.config/systemd/user/victor.service`) qui démarre le
  serveur à l'ouverture de ta session et le relance s'il plante ;
- ajoute une **ouverture automatique** de la page dans ton navigateur
  (`~/.config/autostart/victor.desktop`).

Il te restera à **cliquer sur l'orbe** : les navigateurs exigent un geste de ta
part pour activer le micro et le son. L'autorisation du micro, elle, est
retenue.

| Pour… | Commande |
|---|---|
| voir s'il tourne | `systemctl --user status victor` |
| lire ses messages | `journalctl --user -u victor -f` |
| le relancer (après une modif de `.env`) | `systemctl --user restart victor` |
| retirer le démarrage automatique | `./installer-demarrage.sh --desinstaller` |

> Si tu déplaces le dossier `victor-local`, relance `./installer-demarrage.sh`.
>
> **Windows** : crée un fichier `victor.bat` contenant
> `cd /d "C:\chemin\vers\victor-local" && uv run server.py`, puis place un
> raccourci vers ce fichier dans le dossier de démarrage (touche Windows + R →
> `shell:startup` → Entrée).

---

## 🗂️ Plusieurs assistants AIGORA

Un seul VICTOR peut lancer ses tâches Claude Code dans plusieurs dossiers
(par exemple un espace « business » et un espace « dev »), chacun avec son
propre `CLAUDE.md`, ses skills et ses connecteurs. Déclare-les dans `.env` :

```
VICTOR_ESPACES=business:~/dev/aigora/aigora-business;dev:~/dev/aigora/aigora-dev
VICTOR_ESPACES_DESC=business:mails kSuite, agenda, Odoo, prospection;dev:code R et Python, QGIS, revue de code
```

Dis « côté dev, … » ou « dans l'aigora business, … » ; sinon VICTOR choisit
l'espace d'après le sujet, et te le demande en cas de doute. Le nom de
l'espace s'affiche sur chaque tâche, à droite de l'interface. Le projet ouvert à
gauche sert d'indice quand ta demande n'en évoque aucun.
`VICTOR_WORKDIR` reste l'espace par défaut (nommé « defaut » s'il ne fait pas
partie de la liste). Un espace dont le dossier n'existe pas est ignoré, avec
un avertissement dans la console au démarrage.

### Néméton

Si un espace s'appelle `nemeton` (celui qui porte le serveur MCP Néméton),
VICTOR sait piloter les diagnostics forestiers :

- « Où en est le projet Couchey ? », « ses points faibles ? » → **voie
  rapide** : VICTOR lit lui-même la fiche du projet (`fiche.json`, écrite par
  l'outil `fiche_projet` de nemetonmcp) et l'état du calcul, sans Claude Code
  ni R. Réponse en quelques millisecondes, tableau de bord à l'écran. Il
  signale une fiche périmée et la fait refaire par Claude Code si besoin ;
  après chaque calcul terminé, il la refait seul en tâche de fond
  (`Rscript`). La voie rapide ne reconnaît que l'**identifiant** ou le **nom
  exact** du projet (accents, casse et ponctuation ignorés). Un nom partiel ou
  mal dicté (« Couchey », « Dabot ») part au serveur MCP de Néméton, qui sait
  le rapprocher et répond « projet ambigu » avec les candidats plutôt que de
  choisir à ta place ;
- « Montre-moi l'Atlas de Couchey » (ou le plan d'actions, ou les cartes) →
  VICTOR **fabrique la vue sur ce PC** avec `Rscript` et `nemetonmcp`, puis
  l'ouvre dans un onglet (`http://127.0.0.1:8788/vues/<projet>/<type>/`), en
  **lecture seule**, sans Claude Code ni publication. La première fois, il dit
  qu'il prépare la vue (de 20 secondes à plus de 3 minutes ; il redit vers
  60 s que ça continue). Elle est gardée dans
  `~/.cache/victor/vues` et rouverte aussitôt tant que ni le calcul, ni le
  plan, ni les unités de gestion (ni les rasters, pour les cartes) n'ont
  changé ; sinon elle est refaite. Les pages viennent du dépôt nemetonmcp
  (`VICTOR_VUES_NEMETON`) ; elles chargent Leaflet et les polices depuis
  Internet. Les fonctions qui demandent le connecteur Néméton ou Claude
  (modifier le plan, détail d'un indicateur, « Demander à Claude ») ne sont pas
  disponibles dans cette vue.
  Sur ces pages, et elles seules, on choisit le fond de carte (simple,
  OpenStreetMap, OpenTopoMap, photo aérienne ou Plan IGN) : VICTOR le permet
  par la balise `nemeton-fonds-externes`. Les tuiles sont alors demandées à ces
  services, avec la seule origine de la page en `Referer` ;
- « Donne-moi le lien de l'Atlas à partager » → la **vue publiée** sur
  claude.ai (registre `data/vues.json` de l'espace `nemeton`). Si elle n'existe
  pas, VICTOR affiche la commande à copier : la publication se fait dans une
  session Claude Code. La sélection de parcelles et le calcul restent des vues
  publiées (demandées à Claude Code si le registre ne les connaît pas). VICTOR
  ne propose jamais de publier lui-même, ni d'ouvrir l'application ;
- « Lance le calcul de Couchey » → le calcul part en tâche de fond (il peut
  durer plus d'une heure et survit à la tâche Claude Code) ;
- « Où en est le calcul ? » → progression. Sans rien demander, VICTOR
  annonce la fin (ou l'échec) du calcul : il surveille le fichier
  `data/compute_job.json` des projets (dossier `NEMETON_PROJETS`, par défaut
  `~/.local/share/nemeton/projects`). Si aucune page n'est ouverte, l'annonce
  attend la prochaine connexion. Le rapport PDF et le croisement ONF tournent
  aussi en tâche de fond (même fichier, champ `type`) : VICTOR annonce « le
  rapport est prêt » ou le bilan du croisement (unités, parcelles écartées,
  indicateurs à recalculer). Une vue publiée avant le calcul est signalée
  comme ancienne (la vue du PC, elle, est refaite à la demande). Exception : avec
  `VICTOR_NEMETON_DISTANT=1`, l'Atlas est annoncé à jour, car il se redessine
  à l'ouverture en interrogeant le connecteur distant claude.ai « nemeton »
  (`vue_atlas`). À n'activer qu'une fois ce connecteur servi durablement et
  les Atlas republiés avec `vue_atlas` dans leur manifeste ;
- « Applique les unités de gestion de Dabo », « croise Couchey avec
  l'ONF » → **écriture confirmée à la voix**. La première tâche ne fait
  qu'un aperçu (rien n'est écrit). VICTOR le lit en nommant le projet par son
  nom et son identifiant, puis demande « Je confirme ? ». Seul un « oui »
  explicite lance l'écriture : VICTOR démarre lui-même une seconde tâche
  (outil `confirmer_ecriture`). Le jeton à usage unique (10 minutes) du
  serveur ne sort jamais de VICTOR : il n'est ni lu, ni affiché, ni
  journalisé. Un silence, un « non » ou un jeton expiré jettent l'aperçu. Ne
  pose pas de `NEMETON_MCP_JETONS_DIR` propre à VICTOR : ses tâches doivent
  voir le même dossier de jetons que l'espace `nemeton` ;
- « Ouvre l'application Néméton sur Couchey » → l'application s'ouvre sur
  l'onglet voulu, seulement si tu dis « l'application », « l'appli »,
  « nemetonshiny » ou « l'onglet » : le serveur refuse de l'ouvrir sinon.

L'outil `open_nemeton` n'ouvre **que** `http://127.0.0.1:3838/…` (toute autre
adresse est refusée : elle viendrait d'une tâche qui a pu lire une page web).
Si l'application ne répond pas, il démarre le service `nemetonshiny` :

```ini
# ~/.config/systemd/user/nemetonshiny.service
[Service]
EnvironmentFile=-%h/dev/nemetonshiny/.Renviron
ExecStart=/usr/bin/Rscript -e 'nemetonshiny::run_app(tour = FALSE, options = list(port = 3838, launch.browser = FALSE))'
Restart=on-failure

[Install]
WantedBy=default.target
```

puis `systemctl --user enable --now nemetonshiny`.

#### Journal des dictées (optionnel)

Pour régler la reconnaissance des noms de projets mal dictés (fixture
`noms_dictes.csv` de nemetonshiny), VICTOR peut garder ce que la
transcription a réellement entendu, à côté des outils Néméton appelés
(`nemeton_fiche`, `nemeton_etat`, `open_nemeton`, `confirmer_ecriture`, les
délégations dans l'espace `nemeton`) et de leur résultat (`projet_ambigu`,
`projet_introuvable`, candidats). Il est **désactivé par défaut** : c'est de
la voix transcrite.

```bash
VICTOR_JOURNAL_DICTEES=~/.local/share/victor/journal-dictees.jsonl
VICTOR_JOURNAL_DICTEES_MAX_MO=5   # au-delà, le fichier devient .jsonl.1
```

Une ligne JSON par événement (`evt` = `dit`, `outil` ou `fin_tache`, heure de
Paris), fichier local en `0600`, jamais envoyé ailleurs, sans audio, sans
jeton ni clé. Une erreur d'écriture n'interrompt jamais la conversation :
elle est signalée une fois dans le journal du service.

### Production de la vidéo tutoriel Néméton

VICTOR peut dérouler le tournage de la vidéo « Nemeton : analyser un
territoire forestier en 8 minutes » (brief : `specs/BRIEF-pilotage-video-victor-aigora.md`).
Il faut l'espace `nemeton` et le kit de production. Le kit doit être à
l'emplacement donné par `VICTOR_KIT_VIDEO` (par défaut `~/dev/nemeton-video`),
avec Playwright installé dedans :

```
cd ~/dev/nemeton-video && npm install playwright && npx playwright install chromium
```

Dis « où en est la vidéo ? » ou « on tourne la vidéo » : VICTOR annonce
l'étape suivante (S0 à S7) et la lance avec ton accord.

| Étape | Ce que fait VICTOR |
|---|---|
| S0 | vérifie le projet de démo et l'application (sans les MCP : lecture des projets, démarrage du service) |
| S1, S6 | filme les scènes de `visuels-animes.html` (Playwright, durée tirée du storyboard), ou les ouvre pour OBS |
| S2 | rien à piloter ; il peut dicter les commandes d'installation |
| S3 | `Rscript` → `captures/04-radar-parcelle1.png` |
| S4 | délègue les six fonctions du workflow à Claude Code (espace nemeton) |
| S5 | Playwright filme l'app (`enregistrement_playwright.js` en mode piloté) pendant que Claude Code appelle `lancer_calcul`, `generer_rapport` puis `exporter_gpkg`. VICTOR suit le calcul toutes les 5 s (10 min au plus, `VICTOR_PROD_CALCUL_TIMEOUT`) et demande les captures `07-*.png` à chaque étape |
| S7 | écrit `captures/resume-rushes.txt`, vérifie le nombre d'indicateurs (voix off contre calcul réel), ce qui manque (`voix/S<n>.mp3`, `rushes/S<n>.*`), puis lance `assemblage-ffmpeg.sh` → `nemeton-tutoriel.mp4` |

Tout est consigné dans `captures/journal.txt`, en ajout. L'état de la
production est relu depuis ce journal : il survit aux redémarrages. À la
première erreur, VICTOR la consigne, l'annonce et s'arrête, sans aucun repli.
Pour repartir, dis « reprends la production ». Il ne lance jamais deux calculs
à la fois.

Dans le journal, `S0`…`S7` désignent les étapes du déroulé. Dans
`resume-rushes.txt`, `rushes/` et `voix/`, `S1`…`S8` désignent les séquences
du storyboard, celles que lit le script FFmpeg.

---

## 🔧 Personnalisation (fichier `.env`)

| Variable | Défaut | Rôle |
|---|---|---|
| `GRADIUM_API_KEY` | *(requis)* | Clé Gradium (oreille + voix) |
| `ANTHROPIC_API_KEY` | *(requis)* | Clé API Anthropic (cerveau) |
| `VICTOR_TITRE` | `monsieur` | Comment VICTOR t'appelle |
| `VICTOR_GENRE` | selon le titre | Accords au masculin (`m`) ou au féminin (`f`) |
| `VICTOR_VOICE_ID` | Gaspard | Voix Gradium (liste dans `.env.example`). Avec une voix féminine (Apolline, Noémie, Solène), l'assistante s'appelle **VICTORINE** |
| `VICTOR_LANGUAGE` | `fr` | Langue (fr, en, es, de, pt) |
| `VICTOR_MODEL` | `claude-haiku-4-5-20251001` | Modèle Claude du cerveau |
| `GRADIUM_HOST` | `eu.api.gradium.ai` | Serveurs Gradium (Europe par défaut) |
| `VICTOR_STT_DELAY` | `10` | Délai de transcription (7 = rapide, 55 = précis) |
| `VICTOR_TURN_HORIZON` | `1.0` | Fin de phrase : 0.5 (vif) … 3 (patient) |
| `VICTOR_TURN_THRESHOLD` | `0.5` | Certitude de silence requise (0 à 1) |
| `VICTOR_BARGE_IN` | `1` | Interrompre VICTOR en parlant |
| `VICTOR_MIC_THRESHOLD` | `0.02` | Niveau sonore qui réveille l'oreille (0 = toujours active) |
| `VICTOR_STT_IDLE_CLOSE` | `8` | Secondes de silence avant mise en veille de l'oreille |
| `VICTOR_WORKDIR` | dossier utilisateur | Où travaillent les sessions Claude Code |
| `VICTOR_ESPACES` | *(vide)* | Plusieurs espaces de travail : `nom:chemin;nom:chemin` |
| `VICTOR_ESPACES_DESC` | *(vide)* | Une phrase par espace pour aider VICTOR à choisir : `nom:description;…` |
| `VICTOR_TASK_TIMEOUT` | `600` | Durée max d'une tâche (secondes) |
| `MCP_TIMEOUT` | `90000` | Délai (ms) de démarrage des serveurs MCP des tâches Claude Code (le serveur Néméton en R dépasse parfois les 30 s par défaut) |
| `VICTOR_PERMISSION_MODE` | `bypassPermissions` | Autorisations des sessions Claude Code (voir Sécurité) |
| `NEMETON_PROJETS` | `~/.local/share/nemeton/projects` | Dossier des projets Néméton, surveillé pour annoncer la fin des calculs |
| `NEMETON_MCP_VUES_DIR` | `~/.cache/R/nemetonmcp/vues` | Dossier des fichiers écrits par nemetonmcp, où la voie rapide lit `projets/<id>/fiche.json` (même variable que nemetonmcp) |
| `VICTOR_VUES_NEMETON` | `~/dev/nemetonmcp/clients/claude/vues` | Pages des vues Néméton fabriquées sur le PC |
| `VICTOR_VUES_CACHE` | `~/.cache/victor/vues` | Dossier des vues fabriquées |
| `VICTOR_ENV_FILE` | `.env` du dépôt | Autre fichier de réglages ; vide : aucun (à poser dans le shell) |
| `VICTOR_NEMETON_DISTANT` | *(vide)* | `1` quand le connecteur distant claude.ai « nemeton » répond : l'Atlas est alors annoncé à jour après un calcul |
| `VICTOR_JOURNAL_DICTEES` | *(vide : désactivé)* | Fichier `.jsonl` du journal des dictées |
| `VICTOR_JOURNAL_DICTEES_MAX_MO` | `5` | Taille max du journal des dictées avant rotation |
| `VICTOR_KIT_VIDEO` | `~/dev/nemeton-video` | Kit de production de la vidéo tutoriel Néméton |
| `VICTOR_PROD_CALCUL_TIMEOUT` | `600` | Durée max (s) du suivi d'un calcul pendant la production vidéo |
| `VICTOR_PORT` | `8788` | Port du serveur local |

---

## ❓ Problèmes fréquents

**« GRADIUM_API_KEY / ANTHROPIC_API_KEY manquant »**
→ Le fichier `.env` n'existe pas ou une clé n'est pas dedans. Vérifie qu'il
s'appelle bien `.env` (pas `.env.txt` — active l'affichage des extensions de
fichiers dans l'Explorateur) et relance `uv run server.py`.

**« Claude : … credit balance is too low »**
→ Pas de crédit sur ton compte API Anthropic. Retourne à l'étape 2, point 2.

**« Gradium (transcription) : … » ou « Gradium (voix) : … »**
→ Clé Gradium invalide, quota gratuit épuisé, ou pas d'internet. Le message
affiché donne la vraie raison.

**VICTOR ne réagit pas quand je parle**
→ Regarde en bas de l'écran : si l'oreille reste *EN VEILLE* pendant que tu
parles, ton micro est trop faible : baisse `VICTOR_MIC_THRESHOLD` (ex. `0.01`)
ou mets `0`.

**VICTOR me coupe quand je fais une pause / répond trop lentement**
→ Monte `VICTOR_TURN_HORIZON` à `2` (plus patient) ou descends-le à `0.5`
(plus vif).

**« La commande 'claude' est introuvable » sur les tâches**
→ Claude Code n'est pas installé ou pas connecté. Refais l'étape 1 et vérifie
avec `claude -p "test"` dans un terminal.

**Le micro ne marche pas**
→ Vérifie que tu as bien cliqué "Autoriser" sur la demande du navigateur.
Sinon : icône 🔒/⚙ à gauche de l'adresse → Micro → Autoriser, puis recharge.
En attendant, tu peux écrire à VICTOR dans le champ de saisie.

**Les rapports/graphiques ne s'affichent pas**
→ Il faut une connexion internet (les composants graphiques se chargent en ligne).

**« uv n'est pas reconnu »**
→ Ferme et rouvre ton terminal après l'installation de uv. Si ça persiste,
refais l'étape 0.

**Je préfère pip**
→ C'est possible : avec Python 3.10+ installé, `pip install -r requirements.txt`
puis `python server.py`.

---

## 📎 Joindre une capture ou un fichier

Collez une image (Ctrl + V), glissez un fichier dans la page ou cliquez sur le
trombone. La pièce attend au-dessus de la saisie (✕ pour la retirer) et part avec
votre prochain message, tapé ou dicté ; elle peut aussi partir seule.

**Ce qui part chez Claude (API Anthropic)** : les images (PNG, JPEG, WebP, GIF) et
les PDF (100 pages au plus), avec leur nom. Ils repartent avec vos trois derniers
messages ; ensuite, seule la ligne « pièce jointe : nom » reste. Pour un autre
fichier, seuls son nom et son chemin partent ; si VICTOR le fait lire par Claude
Code, ce que Claude Code en lit part aussi chez Anthropic.

**Ce qui reste sur le PC** : une copie de chaque pièce, dans
`~/.local/share/victor/conversations/<conversation>/` (fichiers lisibles par vous
seul). Supprimer la conversation supprime ses pièces. Avec
`VICTOR_CONVERSATIONS=0`, elles vont dans un dossier temporaire effacé à l'arrêt et au redémarrage par
les réglages (un arrêt brutal, `kill -9` ou coupure, le laisse).
Une pièce ajoutée puis jamais envoyée (page fermée) reste dans ce dossier.

Limites : 5 pièces par message ; image 3,75 Mo (la page réduit les plus grandes),
PDF 10 Mo, autre fichier 20 Mo ; 50 pièces et 100 Mo par conversation.

⚠️ **Un fichier d'origine douteuse peut contenir des consignes cachées et faire
agir VICTOR : ne joignez que des fichiers de confiance.** VICTOR reçoit la
consigne de les traiter comme des données, mais ce n'est pas une barrière sûre.

## 🔒 Sécurité — à lire

- Tes clés **ne quittent jamais ton PC** : le navigateur parle uniquement au
  serveur local, qui relaie vers Gradium et Anthropic. Ne partage jamais ton
  fichier `.env`.
- Le serveur n'écoute que sur ta machine (127.0.0.1) **et refuse les connexions
  venant d'autres sites web** : une page ouverte dans ton navigateur ne peut pas
  piloter VICTOR à ta place. Ne le mets **jamais** sur internet.
- ⚠️ Les sessions Claude Code tournent **sans demande d'autorisation**
  (`VICTOR_PERMISSION_MODE=bypassPermissions`), car elles n'ont aucune interface
  pour te demander quoi que ce soit. En contrepartie, VICTOR peut écrire,
  supprimer et exécuter des commandes sans te consulter — y compris quand il lit
  des pages web, qui pourraient contenir des instructions piégées.
  **Configure donc `VICTOR_WORKDIR` sur un dossier dédié** (pas ton dossier
  utilisateur). Pour un garde-fou plus strict, mets
  `VICTOR_PERMISSION_MODE=acceptEdits` : les commandes shell seront alors
  refusées au lieu d'être exécutées.

## 🏷️ Versions

- Numéro `AAAA.M.N` (année, mois sans zéro, rang dans le mois ; N repart à 1 chaque
  mois). Une seule source de vérité : `version` dans `pyproject.toml`. Le tag est `vAAAA.M.N`.
- Entre deux versions : `AAAA.M.N.9000` (N = dernière version publiée, 0 avant la
  première), jamais `.9001`. **Une fusion ne publie rien** tant que la version porte 9000.
- Publier, c'est fusionner une PR qui pose la version stable dans `pyproject.toml`
  (puis `uv lock`) et l'entrée `## AAAA.M.N — date (heure de Paris)` en tête de
  [`CHANGELOG.md`](CHANGELOG.md). Après une CI verte sur `main`, le tag et la release
  (notes = cette entrée) partent seuls, une seule fois.
- Ensuite, une PR remet la version en `AAAA.M.N.9000`.
- La CI refuse une version stable qui n'est pas la suite, ou différente de l'entrée en
  tête du journal.
- Le numéro reste fixe entre deux versions : deux copies différentes peuvent porter le
  même. Pour savoir ce qui tourne, regarde le commit (`git log -1`). La mise à jour se
  fait par `git pull`, sans comparer les numéros.

---

## 📄 Licence

MIT — fais-en ce que tu veux.

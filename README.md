---
title: GAIA Research Agent
emoji: 🔎
colorFrom: blue
colorTo: indigo
sdk: static
pinned: false
---

# GAIA Research Agent

Interface statique Hugging Face pour le projet final Hugging Face Agents Course — Unit 4. Le navigateur sert uniquement les fichiers HTML, CSS et JavaScript. L'agent `smolagents` tourne dans une API Python séparée sur Cloud Run.

> **Aucun token HF ne doit être ajouté à ce Space, à `config.js` ou au frontend.** Les secrets doivent rester dans la configuration du backend Cloud Run. Les variables et secrets d'un Space Static sont accessibles côté navigateur.

## Architecture

```text
Navigateur
  └── Space Hugging Face Static (index.html, style.css, app.js, config.js)
        └── HTTPS + CORS + Turnstile
              └── API FastAPI Cloud Run
                    ├── smolagents + Hugging Face Inference Providers
                    └── API officielle GAIA du cours
```

Cloud Run construit le backend avec `Dockerfile` et `backend/requirements.txt`.

## Configuration du frontend

Après le déploiement du backend et la création du Space Static, modifie `config.js` :

```js
window.GAIA_CONFIG = Object.freeze({
  apiBaseUrl: "https://URL-PUBLIQUE-DU-BACKEND.run.app",
  turnstileSiteKey: "CLE-PUBLIQUE-TURNSTILE",
  username: "TON_NOM_HUGGING_FACE",
});
```

Ces valeurs sont publiques. **N'y mets jamais `HF_TOKEN` ni la clé secrète Turnstile.**
Dans Cloudflare, configure le hostname `yameundjeu-ai-agent-gaia.static.hf.space` pour le widget, puis renseigne sa Site Key publique dans `turnstileSiteKey`. Le navigateur ne crée pas de token factice : le lancement et la soumission restent désactivés jusqu'à la validation du widget.

## Backend Cloud Run

### Prérequis

- Un compte Google Cloud avec la facturation activée et les API Cloud Run / Cloud Build disponibles.
- `gcloud` configuré pour le projet.
- Un token HF dont la permission autorise les appels aux Inference Providers.
- Un widget Cloudflare Turnstile configuré pour `yameundjeu-ai-agent-gaia.static.hf.space` (hostname du Space Static ; `huggingface.co/spaces/...` est seulement l'URL de présentation).
- L'URL publique du Space à enregistrer comme `GAIA_AGENT_CODE_URL`.

### Secrets et variables

Ajoute dans Secret Manager, puis référence-les comme secrets Cloud Run :

- `HF_TOKEN` — token Hugging Face pour l'inférence.
- `TURNSTILE_SECRET_KEY` — clé secrète du widget Turnstile.

Configure les variables d'environnement Cloud Run :

- `GAIA_ALLOWED_USERNAME` — nom HF autorisé à lancer/soumettre pour ce déploiement.
- `GAIA_AGENT_CODE_URL` — URL du code public, par exemple `https://huggingface.co/spaces/OWNER/SPACE/tree/main`.
- `CORS_ORIGINS` — origines additionnelles autorisées, séparées par des virgules. Le backend autorise également le Space `https://yameundjeu-ai-agent-gaia.static.hf.space`.
- `MODEL_ID` — modèle choisi, compatible avec les providers activés sur le compte.
- `MAX_STEPS` — nombre d'étapes par question, de 1 à 8; valeur par défaut : 4.
- `MODEL_TIMEOUT_SECONDS` — délai maximal par requête modèle; valeur par défaut : 60.

### Déployer depuis la racine du dépôt

Le Space doit servir le frontend depuis la racine, et Cloud Run doit construire le backend depuis le même dépôt :

```bash
gcloud run deploy gaia-agent-api \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --cpu 1 \
  --memory 1Gi \
  --concurrency 1 \
  --max 1 \
  --timeout 3600 \
  --set-env-vars "GAIA_ALLOWED_USERNAME=TON_NOM_HF,GAIA_AGENT_CODE_URL=https://huggingface.co/spaces/OWNER/SPACE/tree/main,CORS_ORIGINS=https://yameundjeu-ai-agent-gaia.static.hf.space,MODEL_ID=Qwen/Qwen2.5-72B-Instruct,MAX_STEPS=4,MODEL_TIMEOUT_SECONDS=60" \
  --set-secrets "HF_TOKEN=hf-token:latest,TURNSTILE_SECRET_KEY=turnstile-secret:latest"
```

La commande rend l'API accessible publiquement pour que le navigateur puisse l'appeler. Les routes de génération et de soumission exigent Turnstile, n'autorisent que le nom HF configuré, appliquent une limite d'utilisation en mémoire et empêchent deux générations simultanées dans une instance. Le réglage `--max 1` limite aussi le nombre d'instances; ce n'est pas un substitut à la surveillance des coûts.

Une fois l'URL Cloud Run affichée, reporte-la dans `config.js`, puis pousse le dépôt mis à jour vers GitHub et vers le dépôt du Space Static. Le README racine contient les métadonnées `sdk: static`; aucune commande Python n'est lancée par Hugging Face.

## API navigateur

- `GET /api/health` — état du backend.
- `GET /api/questions` — questions GAIA officielles.
- `POST /api/run` — exécution séquentielle des questions, progression en Server-Sent Events.
- `POST /api/submit` — soumission des 20 réponses à l'API officielle, uniquement après confirmation dans l'interface.

Les soumissions incomplètes, les réponses vides, les identifiants dupliqués/inconnus et les noms d'utilisateur non autorisés sont rejetés. Les réponses peuvent être modifiées dans l'interface et téléchargées dans `answers.json` avant l'envoi.

## Coûts et limites

- Cloud Run dispose d'un quota gratuit mensuel, mais c'est une offre à l'usage, pas un forfait garantissant zéro coût. Un compte de facturation est nécessaire; build, réseau et dépassements peuvent être facturés. Configure des alertes de budget et vérifie la facturation du projet.
- Les requêtes HTTP Cloud Run sont limitées à 60 minutes. La génération complète garde une connexion ouverte et n'est pas persistée : une coupure de la page ou une interruption du service peut faire perdre les réponses non téléchargées.
- Les comptes Hugging Face Free n'ont pas de crédit mensuel inclus pour les Inference Providers selon leur tarification actuelle. L'inférence peut donc nécessiter des crédits achetés; héberger gratuitement le backend ne rend pas les appels modèle gratuits.
- L'API du cours renvoie actuellement 20 questions, mais les cinq fichiers qu'elle annonce répondent `404` à `/files/{task_id}`. L'interface signale les pièces jointes manquantes. Les images et médias audio/vidéo nécessitent en outre un outil multimodal que cette version ne fournit pas.
- Le score dépend du modèle, des outils, des pièces jointes accessibles et des limites du fournisseur. Le seuil de 30 % n'est pas garanti.

## Développement local

Pour tester le backend séparément :

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cp .env.example .env
# Éditez .env localement et renseignez les secrets/configurations nécessaires.
python -m backend
```

Le frontend peut être servi avec `python -m http.server 8000`. Configure `config.js` avec l'URL du backend local et la clé publique Turnstile. Les secrets ne doivent jamais être fournis au serveur statique.

## Tests

```bash
python -m unittest discover -s tests -v
python -m compileall -q backend agent tests
node --check app.js
python -m pip check
```

Les tests automatisés utilisent des doubles pour la génération et la soumission; ils n'appellent pas le modèle et ne modifient pas le classement. Un test d'intégration séparé peut interroger `GET /api/questions`. Aucun test local ne remplace la vérification des secrets, CORS et quotas après déploiement.

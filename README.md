---
title: AI Agent GAIA - Hugging Face Agents Course
emoji: 🤖
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 5.29.0
app_file: app.py
pinned: false
---

Consultez le README du projet pour les instructions d'installation et de configuration.

# AI-Agent-GAIA-HuggingFace

Projet de départ pour le projet final **Hugging Face Agents Course – Unit 4**.
L'agent répond au sous-ensemble de 20 questions GAIA Level 1, puis envoie les réponses à l'API officielle du cours.

> Important : ce dépôt GitHub sert à versionner le code. Pour la validation du cours, déploie aussi ce projet dans un **Hugging Face Space public**. L'API du cours demande le nom d'utilisateur Hugging Face, l'URL du code du Space (`.../tree/main`) et les réponses produites par l'agent.

## Fonctionnalités

- Agent `smolagents` utilisant un modèle via Hugging Face Inference API.
- Recherche Web DuckDuckGo, lecture de pages Web et calcul Python.
- Récupération des questions via l'API GAIA du cours.
- Téléchargement des fichiers associés lorsqu'ils sont disponibles.
- Génération, sauvegarde et soumission des réponses.
- Interface Gradio simple.

## 1. Prérequis

- Python 3.10 ou supérieur (Python 3.11 recommandé).
- Un compte Hugging Face.
- Un token Hugging Face avec accès à l'Inference Providers / au modèle choisi.
- Pour le déploiement : un Hugging Face Space public avec SDK Gradio.

## 2. Installation locale

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Copie `.env.example` vers `.env`, puis renseigne `HF_TOKEN`.
Ne publie jamais ton token dans GitHub.

```bash
python app.py
```

## 3. Configuration

Variables d'environnement :

| Variable | Rôle | Valeur par défaut |
|---|---|---|
| `HF_TOKEN` | Token Hugging Face pour appeler le modèle | obligatoire |
| `MODEL_ID` | Identifiant du modèle sur Hugging Face | `Qwen/Qwen2.5-72B-Instruct` |
| `GAIA_API_URL` | API d'évaluation du cours | `https://agents-course-unit4-scoring.hf.space` |
| `MAX_STEPS` | Nombre maximal d'étapes de raisonnement de l'agent | `8` |
| `AGENT_CODE_URL` | URL publique du code du Space | détectée sur HF Spaces si possible |

Le modèle par défaut est un exemple configurable. Si le fournisseur ne le propose pas dans ton compte ou si son accès est indisponible, choisis dans `MODEL_ID` un modèle compatible avec Hugging Face Inference Providers.

## 4. Déploiement du serveur Python sur Render

Si Gradio est indisponible dans les options gratuites de Hugging Face Spaces, tu peux héberger l'application sur un service Python comme Render :

1. Pousse le dépôt sur GitHub.
2. Dans Render, crée un **Web Service** et connecte le dépôt.
3. Configure **Build Command** : `pip install -r requirements.txt`.
4. Configure **Start Command** : `python app.py`.
5. Choisis le forfait gratuit s'il est proposé, puis ajoute `HF_TOKEN` dans les variables d'environnement du service.
6. Déploie et ouvre l'URL `onrender.com` fournie.

Le service utilise automatiquement le port fourni par l'hébergeur. Les services gratuits peuvent avoir des limites de disponibilité et de ressources.

### URL de code pour l'évaluation du cours

L'API du cours demande une URL publique Hugging Face Spaces pour le code. L'application accepte cette URL via `AGENT_CODE_URL`. Une Space **Static** ne lance pas le serveur Python : elle peut uniquement héberger des fichiers publics. Pour l'évaluation, vérifie les exigences du cours sur le type de Space accepté, puis ajoute l'URL du code comme variable d'environnement si elle est acceptée. Ne mets jamais `HF_TOKEN` dans un dépôt public.

## 5. Utilisation

Dans l'interface :

1. Vérifie le nom d'utilisateur Hugging Face.
2. Clique sur **Récupérer les 20 questions**.
3. Lance la génération des réponses.
4. Vérifie les réponses et le fichier `answers.json`.
5. Clique sur **Soumettre à l'évaluation GAIA**.

L'API du cours compare les réponses par **correspondance exacte**. Le résultat peut donc varier selon la formulation. L'agent demande une réponse courte, sans préambule ni texte « FINAL ANSWER ».

## 6. Structure

```text
AI-Agent-GAIA-HuggingFace/
├── app.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
└── agent/
    ├── __init__.py
    ├── gaia_api.py
    ├── gaia_agent.py
    └── file_utils.py
```

## 7. Limites et améliorations possibles

Ce dépôt est un socle de départ, pas une garantie de score. Le seuil officiel est de **30 % ou plus** sur les 20 questions. Il faudra lancer l'évaluation, analyser les erreurs, puis améliorer les outils et les instructions de l'agent.

- Les questions peuvent nécessiter des fichiers ou des outils spécialisés.
- Les limites d'utilisation des modèles et fournisseurs peuvent évoluer.
- N'ajoute jamais de token, mot de passe ou secret dans le code ou dans le dépôt public.
- Respecte les conditions d'utilisation du cours et du benchmark.
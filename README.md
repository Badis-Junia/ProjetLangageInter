# Projet Vélo

## Description

Vélo, un outil en ligne de commande écrit en Python qui exploite les données ouvertes du réseau de vélos en libre-service.

## Installation

### Prérequis

Installer `uv`:

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Avec pip
pip install uv
```

Vérifier l'installation :

```bash
uv --version
```

### Installer le projet

Récupérer les fichiers du .zip et installer les dépendances et créer automatiquement l'environnement virtuel :

```bash
uv sync
```

## Lancement des tests et vérification du formatage

Lancer l'application avec l'environnement `uv` (dans le dossier 'tp8_banque'):

```bash
uv run pytest
```

Pour vérifier le formatage (toujours depuis le dossier 'ProjetLangageInter'):

```bash
ruff format --check `src/ProjetLangageInter/`
```

## Pour lancer les commandes

Utiliser l'alias "velo" suivi des arguments (avec les valeurs souhaitées)

```bash
velo favorites add 10
velo collect
velo history
...
```

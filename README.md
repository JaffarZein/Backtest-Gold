# Auto-Presence LDV

Script d'émargement automatique pour le portail étudiant Devinci (my.devinci.fr).

Le script tourne en boucle, vérifie si un appel de présence est ouvert, et te marque présent automatiquement — même quand tu dors.

## Installation

```bash
# Cloner le repo
git clone <repo-url>
cd Backtest-Gold

# Installer les dépendances
pip install -r requirements.txt

# Configurer tes identifiants
cp .env.example .env
# Éditer .env avec tes identifiants Devinci
```

## Configuration

Édite le fichier `.env` :

```env
LDV_EMAIL=prenom.nom@edu.devinci.fr
LDV_PASSWORD=ton_mot_de_passe
CHECK_INTERVAL=30
```

## Utilisation

```bash
python3 auto_presence.py
```

Le script va :
1. Se connecter à ton compte Devinci
2. Vérifier toutes les 30 secondes si un appel est ouvert
3. Te marquer présent automatiquement dès que l'appel s'ouvre
4. Dormir la nuit (entre 21h et 7h)
5. Gérer les erreurs et se reconnecter si besoin

### Lancer en arrière-plan

```bash
# Avec nohup
nohup python3 auto_presence.py > presence.log 2>&1 &

# Avec screen
screen -S presence
python3 auto_presence.py
# Ctrl+A, D pour détacher

# Avec tmux
tmux new -s presence
python3 auto_presence.py
# Ctrl+B, D pour détacher
```

## Fonctionnement

- Connexion via SimpleSAML (même système que le portail web)
- Scraping de `/student/presences/` pour récupérer la liste des cours
- Détection automatique quand l'appel est ouvert (`type: ongoing`)
- POST sur `/student/presences/upload.php` pour valider la présence
- Backoff exponentiel en cas d'erreur réseau

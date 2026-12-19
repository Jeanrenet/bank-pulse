# BankPulse — Finances Personnelles (Caisse d'Épargne · Enable Banking DSP2)

Application web auto-hébergeable et **strictement en lecture seule** de suivi de finances personnelles, connectée à vos comptes **Caisse d'Épargne** via l'API **Enable Banking** (DSP2).

Vos soldes et opérations comptabilisées sont synchronisés dans une base **SQLite** locale, catégorisés automatiquement par un moteur de règles, et présentés dans un tableau de bord web moderne et réactif.

---

## Architecture & Sécurité

- **Backend (`backend/`)** : Python 3.11+, FastAPI, `httpx`, `PyJWT` (`cryptography`), SQLAlchemy 2.0 + SQLite, APScheduler (synchro automatique limitée à 2 fois/jour max pour respecter le rate-limiting DSP2).
- **Frontend (`frontend/`)** : React 18 (Vite), Tailwind CSS, Lucide Icons, Recharts.
- **Strictement en lecture seule** : aucun endpoint d'initiation de paiement n'est implémenté. Seuls les endpoints Enable Banking `/auth`, `/sessions`, `/accounts/{uid}/details`, `/accounts/{uid}/balances` et `/accounts/{uid}/transactions` sont appelés.
- **Déduplication stricte** : seules les opérations au statut `BOOK` (*Booked*) sont enregistrées (les `PDNG` sont ignorées), avec déduplication par `entry_reference` et fallback SHA-256 sur `(account_uid + booking_date + amount + remittance_information)`.

---

## 1. Prérequis

- **Python 3.11+**
- **Node.js 18+** (avec `npm`)
- Un compte développeur gratuit sur [Enable Banking](https://enablebanking.com/) avec :
  - votre **Application ID** (`ENABLE_BANKING_APP_ID`),
  - votre clé privée RSA **`private.pem`** (générée dans le portail Enable Banking),
  - l'URL de redirection **`https://localhost:8000/callback`** déclarée dans les paramètres de votre application Enable Banking (Enable Banking exige `https://`).

---

## 2. Configuration (`private.pem` & `.env`)

### Placer la clé privée RSA
Copiez votre fichier `private.pem` téléchargé depuis Enable Banking **à la racine du projet** (`bank-pulse/private.pem`) et restreignez ses permissions :

```bash
chmod 600 private.pem
```

> Ce fichier est listé dans `.gitignore` et ne sera jamais versionné par Git.

### Créer et renseigner `.env`
Copiez le modèle `.env.example` vers `.env` à la racine du projet :

```bash
cp .env.example .env
```

Éditez `.env` et renseignez votre identifiant Enable Banking :

```env
ENABLE_BANKING_APP_ID=votre-app-id-enable-banking
PRIVATE_KEY_PATH=./private.pem
REDIRECT_URL=https://localhost:8000/callback
DATABASE_URL=sqlite:///./finances.db
FRONTEND_URL=http://localhost:5173
SYNC_SCHEDULE_HOURS=08:00,20:00
TIMEZONE=Europe/Paris
```

### Générer le certificat HTTPS local (une seule fois)
Enable Banking exigeant `https://` pour l'URL de callback, générez un certificat local auto-signé à la racine du projet :

```bash
openssl req -x509 -newkey rsa:2048 -keyout localhost-key.pem -out localhost-cert.pem -days 365 -nodes -subj "/CN=localhost"
```

---

## 3. Lancer le Backend (FastAPI en HTTPS)

Dans un premier terminal, depuis la **racine du projet** :

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate   # Sur Windows PowerShell : backend\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
python3 -m uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000 --ssl-keyfile localhost-key.pem --ssl-certfile localhost-cert.pem
```

Au premier démarrage, le backend :
1. Crée automatiquement la base SQLite (`finances.db`) et toutes ses tables (`sessions`, `accounts`, `categories`, `categorization_rules`, `transactions`, `oauth_states`, `sync_logs`).
2. Insère automatiquement les **10 catégories par défaut** et un jeu complet de règles de catégorisation bancaire françaises.
3. Planifie la synchronisation automatique quotidienne (max 2 fois/jour selon `SYNC_SCHEDULE_HOURS`).

Documentation OpenAPI interactive disponible sur : `https://localhost:8000/docs`.

---

## 4. Lancer le Frontend (React + Vite)

Dans un second terminal, depuis la racine du projet :

```bash
cd frontend
npm install
npm run dev
```

Le proxy Vite (`frontend/vite.config.js`) pointe automatiquement vers `https://localhost:8000` (avec `secure: false` pour accepter votre certificat local auto-signé).

Ouvrez ensuite votre navigateur sur **`http://localhost:5173`**.

---

## 5. Première authentification Caisse d'Épargne

1. Sur le tableau de bord (`http://localhost:5173`), cliquez sur **« Connecter Caisse d'Épargne »**.
2. Le backend appelle `POST https://api.enablebanking.com/auth` signé en JWT **RS256** (`kid = ENABLE_BANKING_APP_ID`) avec `aspsp = {"name": "Caisse d'Epargne", "country": "FR"}`, `psu_type = "personal"`, un `state` UUID vérifié au retour et une validité de **89 jours**.
3. Vous êtes redirigé vers l'interface officielle de la Caisse d'Épargne pour valider le consentement DSP2 (Sécur'Pass) et sélectionner les comptes à partager (Compte courant, Livret A, etc.).
4. Au retour sur `https://localhost:8000/callback` *(acceptez l'avertissement de certificat local la première fois dans votre navigateur)*, le backend vérifie le `state`, échange le `code` via `POST /sessions`, enregistre votre session et vos comptes (avec IBAN masqué), puis lance une première synchronisation automatique avant de vous rediriger vers le tableau de bord.
5. **Renouvellement 90 jours** : une alerte orange avec bouton **« Renouveler »** s'affiche automatiquement dans l'en-tête lorsque le consentement DSP2 expire dans moins de 10 jours.

---

## 6. Prévisualisation locale & Tests

### Tester l'interface avec des données de démonstration (optionnel)
Si vous souhaitez découvrir le tableau de bord avant de connecter votre compte réel :

```bash
cd backend
source .venv/bin/activate
python seed_demo.py
```

*(Pour repartir d'une base vierge avant votre vraie connexion, supprimez simplement le fichier `finances.db`.)*

### Lancer les tests automatisés du backend

```bash
cd backend
source .venv/bin/activate
pytest -v
```

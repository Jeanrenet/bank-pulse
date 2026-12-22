# BankPulse — Finances Personnelles & Patrimoine (Enable Banking DSP2 · Woob)

Application web auto-hébergeable et **strictement en lecture seule** de suivi de finances personnelles, dépenses par catégorie, patrimoine global et enrichissement, compatible multi-banques via **Enable Banking (DSP2)** et **Woob** (comptes courants, livrets, **PEA**, CTO, Assurance-Vie).

Vos soldes, placements et opérations comptabilisées sont synchronisés dans une base **SQLite** locale, catégorisés automatiquement par un moteur de règles, et présentés dans un tableau de bord web moderne et réactif.

---

## Architecture & Sécurité

- **Backend (`backend/`)** : Python 3.11+, FastAPI, `httpx`, `PyJWT` (`cryptography`), SQLAlchemy 2.0 + SQLite, APScheduler (synchro automatique limitée à 2 fois/jour max pour respecter le rate-limiting DSP2), **Woob 3.7+** (optionnel, importé à la demande).
- **Frontend (`frontend/`)** : React 18 (Vite), Tailwind CSS, Lucide Icons, Recharts.
- **Strictement en lecture seule** : aucun endpoint d'initiation de paiement n'est implémenté.
- **Chiffrement local des identifiants Woob** : vos identifiants Woob ne quittent jamais votre ordinateur et sont chiffrés dans SQLite via Fernet (`cryptography`, clé auto-générée dans `.woob_secret.key` ignoré par Git).
- **Déduplication stricte** : seules les opérations comptabilisées (`BOOK`) sont enregistrées (les `PDNG` sont ignorées), avec déduplication par `entry_reference` et fallback SHA-256.

---

## 1. Prérequis

- **Python 3.11+**
- **Node.js 18+** (avec `npm`)
- **Au choix (ou les deux combinés) :**
  - **Woob (recommandé pour PEA / CTO / Assurance-Vie, ou 100 % Woob)** : rien à créer côté cloud, il suffit d'installer `woob` via `pip`.
  - **Enable Banking (DSP2)** : un compte développeur gratuit sur [Enable Banking](https://enablebanking.com/) avec votre `ENABLE_BANKING_APP_ID`, votre clé privée RSA `private.pem`, et l'URL de redirection `https://localhost:8000/callback`.

---

## 2. Configuration (`private.pem` & `.env`)

### Créer et renseigner `.env`
Copiez le modèle `.env.example` vers `.env` à la racine du projet :

```bash
cp .env.example .env
```

Si vous utilisez Enable Banking, placez votre clé `private.pem` à la racine du projet et complétez `.env` :

```env
ENABLE_BANKING_APP_ID=votre-app-id-enable-banking
PRIVATE_KEY_PATH=./private.pem
REDIRECT_URL=https://localhost:8000/callback
DATABASE_URL=sqlite:///./finances.db
FRONTEND_URL=http://localhost:5173
SYNC_SCHEDULE_HOURS=08:00,20:00
TIMEZONE=Europe/Paris
```

### Certificat HTTPS local (requis uniquement pour Enable Banking)
Enable Banking exigeant `https://` pour l'URL de callback, générez un certificat local auto-signé à la racine du projet :

```bash
openssl req -x509 -newkey rsa:2048 -keyout localhost-key.pem -out localhost-cert.pem -days 365 -nodes -subj "/CN=localhost"
```

---

## 3. Lancer le Backend (FastAPI)

Dans un premier terminal, depuis la **racine du projet** :

```bash
python3 -m pip install -r backend/requirements.txt
python3 -m uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000 --ssl-keyfile localhost-key.pem --ssl-certfile localhost-cert.pem
```

Au premier démarrage, le backend :
1. Crée (ou migre automatiquement) la base SQLite (`finances.db`) et toutes ses tables.
2. Insère les **10 catégories par défaut** et un jeu complet de règles de catégorisation bancaire françaises.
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

Ouvrez ensuite votre navigateur sur **`http://localhost:5173`**.

---

## 5. Connecter vos banques & votre PEA

### Option A — Synchronisation directe via Woob (PEA, CTO, Assurance-Vie & Banques)
1. Assurez-vous que `woob` est installé (`python3 -m pip install woob`, déjà inclus dans `backend/requirements.txt`).
2. Sur le tableau de bord, cliquez sur **« Synchroniser via Woob »** (dans la section *Placements & PEA*) ou **« Gérer Woob (Banques & PEA) »**.
3. Choisissez votre établissement (Fortuneo, Caisse d'Épargne, BoursoBank, Bourse Direct, Crédit Agricole, etc.).
4. Sélectionnez le périmètre :
   - **PEA & Placements uniquement** *(recommandé si vos comptes courants sont déjà synchronisés via Enable Banking, pour éviter tout doublon)* ;
   - **Tous les comptes + PEA** *(pour tout centraliser via Woob : comptes courants, opérations, livrets, PEA, CTO, Assurance-Vie)*.
5. Saisissez vos identifiants (chiffrés localement) et validez la double authentification (SMS ou application mobile) si la banque le demande.
6. Vos lignes PEA (ISIN, quantité, PRU, cours, liquidités) sont importées automatiquement et enrichies avec leur historique sur 6 mois pour la courbe d'enrichissement.

### Option B — Enable Banking (DSP2 multi-banques)
1. Cliquez sur **« Connecter une banque »** (ou renseignez `AUTO_CONNECT_BANKS` dans `.env`).
2. Sélectionnez votre banque dans la liste des établissements français et validez le consentement DSP2 (valable 89 jours).
3. Au retour sur `https://localhost:8000/callback`, votre session et vos comptes sont enregistrés et synchronisés automatiquement.

### Option C — Suivi PEA par import CSV & cours en direct
Si vous ne souhaitez pas utiliser Woob pour un courtier donné, vous pouvez aussi ajouter une enveloppe PEA manuellement et importer votre export CSV courtier : les cours de bourse (Euronext / Yahoo Finance) et l'historique 6 mois sont actualisés automatiquement.

---

## 6. Prévisualisation locale & Tests

### Lancer les tests automatisés du backend

```bash
cd backend
pytest -v
```

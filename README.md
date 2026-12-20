# ERP Universitaire — Backend (Noyau + Module Présence)

FastAPI · SQLAlchemy 2.0 async (asyncpg) · PostgreSQL · Argon2 · JWT · Pydantic v2

## Prérequis : PostgreSQL installé en local (sans Docker)
Installer PostgreSQL 14+ (https://www.postgresql.org/download/), puis créer l'utilisateur et la base :
```sql
-- dans psql, connecté en superutilisateur (postgres)
CREATE USER erp WITH PASSWORD 'choisissez-un-mot-de-passe';
CREATE DATABASE erp OWNER erp;
```
Renseigner ensuite `DATABASE_URL=postgresql+asyncpg://erp:<mot-de-passe>@localhost:5432/erp` dans `.env`.

## Démarrage
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # puis renseigner JWT_SECRET_KEY
alembic upgrade head            # migration initiale incluse (migrations/versions/0001)
python -m scripts.creer_admin admin@univ.cd 'MotDePasse123' Nom Prenom   # premier administrateur
python -m scripts.initialiser_annee 2026-2027 2026-10-01 2027-07-15 2027-02-12 2027-02-22   # sections AP/Réseau + année + semestres
# puis, dans l'application (console admin) : créer les comptes de section et les affecter à leur section
# (dev rapide : CREER_TABLES_AU_DEMARRAGE=true dans .env)
uvicorn app.main:app --reload
```
Docs : http://localhost:8000/api/docs — PWA statique dans `frontend/`.
Production : `gunicorn -k uvicorn.workers.UvicornWorker -w 4 app.main:app`

## Noyau : endpoints (préfixe `/api`)
| Route | Accès | Rôle |
|---|---|---|
| `POST /auth/login` (form OAuth2) · `/auth/refresh` · `/auth/logout` · `GET /auth/moi` | public / connecté | JWT 15 min + refresh 7 j révocable (rotation, détection de rejeu) |
| `POST /auth/inscription-etudiant` | public | identité + quota atomique (403 si complet), incohérence → compte créé + alerte |
| `POST /auth/invitations` | SECTION | crée le professeur (inactif) + jeton d'activation à usage unique (72 h) |
| `POST /auth/activation-professeur` | public (jeton) | choix du mot de passe → compte actif |
| `GET /classes` · `POST /classes` · `PATCH /classes/{id}/quota` | public / SECTION | quota, déblocage (`quota_debloque`) |
| `GET /alertes` · `POST /alertes/{id}/resoudre` | SECTION | alertes NOM_INCOHERENT / QUOTA_DEPASSE |
| `POST /comptes` | ADMIN | crée des comptes SECTION / ADMIN |

## Rôles séparés et cloisonnement
Aucun rôle n'en remplace un autre : **l'administrateur n'est pas une « super-section »**. Chacun a son espace
(`#/admin` ou `#/accueil`) et est redirigé s'il ouvre l'espace de l'autre.

| | ADMINISTRATEUR (le système) | SECTION (la pédagogie, **ses sections seulement**) |
|---|---|---|
| Comptes | crée/désactive/réinitialise tous les comptes (section, professeur, admin), sessions | invite les professeurs de sa section, renvoie un lien |
| Structure | sections, responsables, années, semestres, année courante | lecture seule |
| Pédagogie | lecture seule (classes, cours, étudiants, alertes) | classes et quotas, cours, import Excel, séances, base des étudiants, alertes d'inscription |
| Système | périmètre GPS, ouverture des séances, journal d'audit, aperçu (santé, tâches) | — |

- **Périmètres** : table `core_perimetres_utilisateur` (le noyau ignore ce qu'est un périmètre ; pour la Présence, c'est une
  section). `get_perimetre` (lecture : section = ses périmètres, admin = tout) et `get_perimetre_section` (écriture : section
  seulement, dans ses périmètres). Hors périmètre → **404** (on ne révèle pas l'existence des données d'une autre section).
- **Professeurs** : visibles d'une section s'ils sont affectés à l'une de ses sections ou invités par elle ; seul l'admin
  désactive un compte (un professeur peut appartenir à plusieurs sections).
- **Journal d'audit** (`/api/admin/journal`) : comptes, sections, responsables, années, classes, quotas, professeurs, cours,
  paramètres, sessions. **Paramètres** (`/api/admin/parametres`) : pris en compte partout en moins de 20 s.
- Désactiver un compte ou réinitialiser son mot de passe coupe l'accès immédiatement et révoque ses refresh tokens.
- La **base des étudiants** (`/presence/references`) alimente la vérification d'identité (toutes les bases comptent) ; une
  section n'écrit et ne lit que la sienne, l'admin gère aussi la base globale. En production, la base simulée est désactivée.
- Tests : `python -m tests.test_gestion` (séparation, cloisonnement croisé, console admin).

## Espace Professeur (phase 2)
Écrans : **Aujourd'hui** (séances du jour, code couleur par section, séance en cours en tête), **Planning** (semaine, une
couleur par section), **Séance** (`#/seance/<id>`), **Historique** (bilan 2 / 3, séances non lancées signalées).
- Séance : « Lancer avec le QR code » ou « Faire l'appel manuel » → QR (SVG généré côté serveur) + code de 6 caractères,
  compteur de présents en direct (relecture toutes les 5 s), appel manuel (présent / absent en un geste, autres statuts
  dans une feuille), validation de la liste en deux temps (les non pointés deviennent absents, séance clôturée).
- Le bouton central (QR) ouvre la séance en cours, sinon la prochaine séance du jour.
- Endpoints ajoutés : `GET /presence/professeur/seances/{id}`, `GET …/qr` (SVG), `GET /presence/professeur/historique`.
- Test de bout en bout (cours créé à l'heure actuelle, étudiant qui pointe, compteur qui monte) :
  `node tests/frontend_smoke_prof.mjs` après `python -m tests.test_presence` et un serveur lancé.

## Espace Étudiant (phase 3)
Écrans : **Accueil** (séance ouverte à pointer, ou prochain cours ; taux de présence ; cours du jour), **Pointer** (bouton central),
**Planning**, **Présences** (historique et taux), et les écrans publics **Inscription** (`#/inscription`, connexion automatique)
et **Activation** du compte professeur (`#/activation?jeton=…`, lien d'invitation).
- Pointer : scan du QR (BarcodeDetector, sinon décodeur **jsQR** embarqué dans `frontend/js/vendor/jsQR.js`, licence Apache-2.0,
  décodeur uniquement, supprimable) ou saisie du code à 6 caractères ; position GPS contrôlée par le serveur
  (périmètre réglé dans la console admin). La caméra et la géolocalisation exigent **HTTPS** en production.
- Hors ligne : le pointage est mis en file (IndexedDB) et envoyé au retour du réseau ; si la séance est alors fermée,
  il est refusé et l'étudiant en est informé.
- Tests : `node tests/frontend_smoke_etu.mjs` (après `python -m tests.test_presence` et un serveur lancé).

## Module Présence : endpoints (préfixe `/api/presence`)
| Route | Accès |
|---|---|
| `GET/POST /sections` · `GET/POST /annees` · `GET/POST /classes` | SECTION |
| `POST /import-planning` (xlsx, ré-import idempotent) · `GET /import-planning/modele` | SECTION |
| `POST /seances/generer` (plage de dates) | SECTION |
| `GET /statistiques` · `GET /alertes` · `POST /alertes/{id}/lue` | SECTION (lecture seule) |
| `GET /professeur/emploi-du-temps` (couleur par section) · `GET /professeur/seances?jour=` | PROFESSEUR |
| `POST /professeur/seances/{id}/lancer` (code + contenu QR) · `GET/PUT …/presences` · `POST …/valider` | PROFESSEUR (la Section peut lire la liste) |
| `GET /etudiant/emploi-du-temps` · `GET /etudiant/prochain-cours` · `GET /etudiant/historique` | ÉTUDIANT |
| `POST /etudiant/pointer` (QR `<seance_id>:<code>` ou code, + latitude/longitude) | ÉTUDIANT |

Règles : le professeur est présent dès qu'il lance la séance ; une séance non lancée à l'heure de fin passe en
`non_lancee` et le professeur est marqué absent (tâche de fond chaque minute, idempotente, sûre en multi-workers) ;
pointage refusé hors du rayon GPS (alerte Section) ; la validation de la liste marque absents les non-pointés.
Le contenu du QR est `<seance_id>:<code>` : l'encodage en image se fait côté frontend.

Tests d'intégration (PostgreSQL requis) : `python -m tests.test_flux_noyau` et `python -m tests.test_presence` (réinitialise la base indiquée dans `DATABASE_URL` !).

## Frontend (PWA, `frontend/`) — Phase 1 : Section
HTML + Tailwind v4 **compilé en local** (`frontend/css/tailwind.css`, aucun CDN) + JavaScript vanilla (modules ES), servi en statique par FastAPI à la racine `/`.
```
frontend/
  index.html  manifest.json  sw.js        # coque, PWA, Service Worker (coque hors ligne)
  css/app.css                             # zéro scrollbar, rail de quota, animations
  js/  app.js router.js api.js auth.js db.js ui.js widgets.js sheets.js config.js
  js/pages/  connexion accueil etudiants import compte autre-espace
```
- Écrans : connexion, tableau de bord (places occupées, alertes, quotas par classe), étudiants (recherche, filtres,
  confirmation d'identité), import Excel, compte ; bouton central (FAB) : inviter un professeur, créer une classe, importer.
- Hors ligne : les dernières données lues sont conservées dans IndexedDB ; l'en-tête affiche En ligne / Hors ligne.
- Modules : `js/config.js` → `MODULES = { presence: true, caisse: false }` masque/affiche les éléments `data-module`.
- Test de fumée (jsdom + backend lancé) : `npm i jsdom && node tests/frontend_smoke.mjs`.
- Pas encore côté serveur : `POST /api/presence/import-planning` (l'écran Import l'indique clairement) et toutes les
  routes Présence nécessaires aux phases 2 et 3 (séances, QR, pointage GPS, historique).

## CSS (Tailwind local)
Le fichier `frontend/css/tailwind.css` est **versionné** : le serveur n'a besoin ni de Node ni d'Internet pour le servir.
À régénérer après avoir ajouté de nouvelles classes Tailwind dans le code : `npm install && npm run build:css`
(source : `frontend/css/tailwind.src.css`, script : `tools/build_css.mjs`). Tailwind v4 demande un navigateur récent
(Chrome/WebView ≥ 111, Safari ≥ 16.4) : à vérifier sur les téléphones de test. Seule la police Figtree reste chargée
depuis Google Fonts (repli système si indisponible).

## Sécurité de connexion et séances oubliées
- **Limitation des tentatives** : 5 échecs sur un même email (30 depuis une même IP) en 15 min → blocage de 15 min (HTTP 429,
  même avec le bon mot de passe). Compteurs en base (`core_tentatives_connexion`, migration 0002), donc communs aux workers.
  Réglable dans `.env` (`LOGIN_*`). Derrière un proxy : lancer uvicorn/gunicorn avec `--forwarded-allow-ips` / `--proxy-headers`.
- **Clôture automatique** : une séance restée `ouverte` plus de `AUTO_CLOTURE_MINUTES` (30) après son heure de fin est clôturée
  par la tâche périodique ; les non-pointés deviennent absents, `liste_validee` reste faux.
- **PWA** : icônes PNG 192/512, maskable et apple-touch-icon dans `frontend/assets/`. Après mise à jour : `alembic upgrade head`.

## Déploiement manuel sur Render (sans Docker ni render.yaml)
Tout se règle dans le tableau de bord Render. Web Service (Python) + base PostgreSQL de la même région.
- **Build Command** : `pip install -r requirements.txt`
- **Start Command** : `alembic upgrade head && python -m scripts.bootstrap && gunicorn -k uvicorn.workers.UvicornWorker -w 2 -b 0.0.0.0:$PORT --forwarded-allow-ips='*' app.main:app`
- **Variables d'environnement** :
  `PYTHON_VERSION` (3.12.x) · `DATABASE_URL` (l'URL interne de la base Render, telle quelle) · `JWT_SECRET_KEY` (secret long aléatoire) ·
  `ENVIRONNEMENT=prod` · `FRONTEND_URL` (l'URL https du service) · `GPS_LATITUDE` / `GPS_LONGITUDE` / `GPS_RAYON_METRES` ·
  `DB_POOL_SIZE=5` · `DB_MAX_OVERFLOW=5` (la base Render limite les connexions) ·
  `ADMIN_EMAIL` / `ADMIN_PASSWORD` / `ADMIN_NOM` / `ADMIN_PRENOM` (premier admin, créé s'il n'existe pas) ·
  `ANNEE_LIBELLE` / `ANNEE_DEBUT` / `ANNEE_FIN` / `ANNEE_FIN_S1` / `ANNEE_DEBUT_S2` (sections AP/Réseau + année courante, au format AAAA-MM-JJ).
- `scripts.bootstrap` est idempotent : on peut le laisser dans la commande de démarrage. Après la création de l'admin, retirer `ADMIN_PASSWORD`.
- `ENVIRONNEMENT=prod` désactive la base d'identité simulée : importer d'abord la liste de référence des étudiants (sinon alerte « identité non reconnue »).
- Aucun Node requis sur le serveur : `frontend/css/tailwind.css` est déjà compilé.

## Section : suivi, rapports, planning avancé, annonces (migration 0003)
- **Suivi en direct** (`#/direct`, `GET /presence/direct`) : séances ouvertes avec présents/attendus (rafraîchi toutes les 5 s), séances non lancées malgré l'heure, séances à venir.
- **Rapports d'absences** (`#/rapports`, `GET /presence/rapports/absences[/export?format=xlsx|pdf]`) : étudiants ayant au moins N absences sur les séances clôturées d'une période (excusés non comptés). Export Excel (openpyxl) et PDF (reportlab).
- **Planning avancé** (`#/planning-seances`, `/presence/planning/*`) : séances réelles de la semaine ; annulation avec motif (jamais comptée comme absence) ; remplaçant (le titulaire est conservé, retour possible) ; rattrapage (séance sans créneau, dans le semestre, dans le futur) ; détection des conflits (même professeur ou même classe, horaires qui se chevauchent) : refus 409 sauf « Confirmer malgré le conflit ».
  Les étudiants et professeurs voient ces changements dans leur agenda (`/presence/etudiant/agenda`, `/presence/professeur/agenda`) et le « prochain cours » saute les séances annulées.
  Un ré-import du planning supprime les séances futures non lancées pour les régénérer à jour (annulées, remplacées et rattrapages conservés).
- **Annonces** (`#/annonces`) : la Section publie pour sa section ou une classe, aux étudiants et/ou professeurs ; chacun lit celles qui le concernent.
- **Notifications** (cloche de l'en-tête, `#/notifications`) : annulation, remplacement, rattrapage et annonces préviennent les personnes concernées. Notifications internes à l'application : pas de notification « push » sur le téléphone fermé.

## Présence : règles de fonctionnement
- **Pas de notion de retard** : le code peut être lancé à tout moment avant la fin du cours (même en fin de séance). Un pointage valide = **présent** ; le reste = absent ou excusé. Les anciens « retards » restent lisibles et comptent comme présents.
- **Lancement** : du début − `OUVERTURE_AVANT_MINUTES` (15) jusqu'à l'heure de fin prévue. Passé l'heure de fin sans lancement, la séance est « non lancée » et le professeur est marqué absent.
- **Clôture automatique** : une séance ouverte et non validée est clôturée **30 minutes après l'heure de fin prévue** (`AUTO_CLOTURE_MINUTES`) ; les non-pointés deviennent absents.
- **Corrections** : le professeur modifie les présences (appel manuel) **tant que la séance est ouverte** ; après la clôture, plus de modification.
- **Suivi par étudiant** (`#/suivi`, `/api/presence/suivi/...`) : cours → étudiants (présents, absents, excusés, taux, les plus absents d'abord) → fiche étudiant séance par séance. **Professeur** : ses cours + les séances qu'il a assurées en remplacement ; **section** : tous les cours de ses sections ; administrateur : lecture. Taux = présents / (présents + absents), excusés non comptés ; seules les séances clôturées comptent.

## Module Paiements (frais universitaires) et écran « Modules »
Adapté du module Django `paiements`, réécrit pour FastAPI (`app/modules/paiements`, migrations 0004 et 0005). Il ne dépend d'aucun autre module :
classe, niveau et section de l'étudiant viennent du contrat du noyau `app/core/academique.py` (fourni par Présence).
- **Catalogue des frais** (administrateur, `#/frais`) : chaque frais a un nom, des **modalités** (texte libre : conditions, échéances, pénalités…), des niveaux concernés (L1/L2/L3, vide = tous), une périodicité (une fois par année, ou **à chaque semestre** : S1 et S2) et jusqu'à 4 **tranches de montant fixé** avec date limite facultative. Un frais « montant libre » laisse le caissier saisir le montant (autres frais). Une fois des reçus émis, montants, tranches et périodicité sont figés (on désactive et on recrée) ; suppression possible seulement s'il n'a jamais servi.
- **Caissier** (compte créé par l'administrateur : Comptes → Nouveau compte → Caissier) : cherche un étudiant, voit ses frais et l'état de chaque tranche, enregistre la **prochaine tranche due** (le serveur impose l'ordre : tranche 2 seulement après la tranche 1, et le montant), voit la caisse du jour, l'historique, l'export Excel. **Seul le caissier annule un reçu** (motif obligatoire), sauf si une tranche suivante est déjà payée.
- **Étudiant** : « Paiements » (chaque frais avec modalités, tranches payées / à payer / en retard, reste à payer, reçus). **Section** : lecture des paiements de ses sections. **Administrateur** : lecture + catalogue des frais.
- Exemples : « Frais académiques L2 » 2 tranches (200 $ + 150 $), « Enrôlement examens » 1 tranche par semestre (S1 et S2 à régler séparément), « Autres frais » montant libre. **L'administrateur doit créer les frais avant que le caissier puisse encaisser.**
- **Reçus** : numéro `REC-AAAA-000123`, immuables (on annule, on ne supprime pas), imprimables, avec QR. Le QR ouvre `#/verification/<id>` : page publique qui confirme validité ou annulation, nom abrégé. **`FRONTEND_URL` doit être l'adresse https publique** (sinon le QR pointe vers le mauvais site).
- **Écran « Modules »** (`#/modules`, `GET /api/modules/cartes`) : première page de l'étudiant et du professeur. Chaque module déclare ses cartes et pour quels rôles ; le professeur n'a que la carte Présence. Un nouveau module apparaît sans toucher au reste (`cartes=` dans sa déclaration).
- Activation : `MODULES_ACTIFS=["presence","paiements"]`. Après mise à jour : `alembic upgrade head` (0004, 0005), `pip install -r requirements.txt`.

## Architecture
```
app/
  main.py                  # assemble noyau + modules + frontend statique
  core/                    # NOYAU : ne connaît AUCUN module
    config.py database.py security.py base.py dependencies.py router.py
    auth_routes.py gestion_routes.py auth_service.py identity.py
    modules.py             # contrat ModuleErp + chargement dynamique
    models/                # Utilisateur, Role, RefreshToken, Invitation
    schemas/
  modules/
    presence/              # MODULE 1 (tables préfixées `presence_`)
      __init__.py          # expose `module = ModuleErp(...)`
      enums.py router.py
      models/  schemas/
migrations/                # Alembic async (découvre les modèles des modules actifs)
frontend/                  # PWA vanilla (servie en statique)
```

## Ajouter le module « Caisse » sans toucher à « Présence »
1. Créer `app/modules/caisse/` avec `__init__.py` exposant `module = ModuleErp(nom="caisse", prefixe="/api/caisse", ...)`,
   un package `models/` (tables préfixées `caisse_`, FK vers `core_utilisateurs.id` uniquement) et un `router.py`.
2. Déclarer ses rôles dans `roles=(RoleDef("caissier", ...),)` : ils sont créés au démarrage.
3. Activer : `MODULES_ACTIFS=["presence","paiements"]`. Rien d'autre.

Règles d'or : un module n'importe que `app.core` ; jamais un autre module. Les relations entre modules passent par
la table `core_utilisateurs` (UUID).

## Notes de conception
- `lazy="raise"` sur les relations : aucun chargement implicite (interdit en async) → utiliser `selectinload`/`joinedload`.
- Argon2 exécuté dans un thread (`asyncio.to_thread`) pour ne pas bloquer la boucle d'événements.
- Unicité `(seance_id, etudiant_id)` : protège des doubles pointages en cas de pic de charge.
- Périmètre GPS unique : variables `GPS_*` (pas de table).

## Vérification d'identité
`app/core/identity.py` : `verify_student_identity(nom, prenom, postnom)` compare le triplet normalisé (casse, accents,
espaces ignorés) à une base de référence. Par défaut une base SIMULÉE ; brancher la vraie source avec
`enregistrer_fournisseur(..., remplacer=True)` (ex. depuis le module Présence avec `presence_etudiants_reference`).

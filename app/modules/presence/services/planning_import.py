"""Import Excel (.xlsx) d'un planning : cours + créneaux d'une classe pour un semestre.

Colonnes reconnues (ordre libre, accents/casse ignorés) :
    Code du cours | Intitulé | Professeur (e-mail) | Jour | Début | Fin
Une ligne = un créneau ; plusieurs lignes peuvent partager le même code de cours.
Le ré-import est IDEMPOTENT (mise à jour des cours et créneaux existants).
"""
import re
import uuid
from datetime import datetime, time
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity import normaliser
from app.core.models import Role, RoleCode, Utilisateur
from app.modules.presence.enums import StatutImport, StatutSeance
from app.modules.presence.models import Classe, Cours, CreneauHoraire, ImportPlanning, Seance, Semestre
from app.modules.presence.services.contexte import maintenant_local
from app.modules.presence.services.profils import affecter_professeur

MAX_LIGNES = 2000
COLONNES_REQUISES = {"code", "intitule", "jour", "debut", "fin"}
ALIAS = {
    "code": "code", "code du cours": "code", "code cours": "code",
    "intitule": "intitule", "intitule du cours": "intitule", "matiere": "intitule", "cours": "intitule",
    "professeur": "prof", "professeur e mail": "prof", "professeur email": "prof", "enseignant": "prof", "email": "prof",
    "jour": "jour", "debut": "debut", "heure debut": "debut", "heure de debut": "debut",
    "fin": "fin", "heure fin": "fin", "heure de fin": "fin",
}
JOURS = {"lundi": 1, "mardi": 2, "mercredi": 3, "jeudi": 4, "vendredi": 5, "samedi": 6, "dimanche": 7}


class ErreurFichier(ValueError):
    """Fichier inutilisable (format, colonnes manquantes…)."""


def parse_jour(v: Any) -> int | None:
    if isinstance(v, (int, float)) and 1 <= int(v) <= 7 and int(v) == v:
        return int(v)
    s = normaliser(str(v)) if v is not None else ""
    if s.isdigit() and 1 <= int(s) <= 7:
        return int(s)
    for nom, n in JOURS.items():
        if s == nom or (len(s) >= 3 and nom.startswith(s)):
            return n
    return None


def parse_heure(v: Any) -> time | None:
    if isinstance(v, datetime):
        return v.time().replace(second=0, microsecond=0)
    if isinstance(v, time):
        return v.replace(second=0, microsecond=0)
    if isinstance(v, (int, float)) and 0 <= v < 1:  # Excel stocke l'heure en fraction de jour
        minutes = round(v * 1440)
        return time(minutes // 60 % 24, minutes % 60)
    if isinstance(v, str):
        m = re.fullmatch(r"\s*(\d{1,2})\s*[:hH]\s*(\d{2})?\s*", v)
        if m and int(m.group(1)) < 24 and int(m.group(2) or 0) < 60:
            return time(int(m.group(1)), int(m.group(2) or 0))
    return None


def lire_classeur(contenu: bytes) -> list[dict[str, Any]]:
    """Lit le fichier et retourne une liste de lignes normalisées (CPU/IO synchrones : appeler via to_thread)."""
    try:
        wb = load_workbook(BytesIO(contenu), read_only=True, data_only=True)
    except Exception as e:  # fichier corrompu, .xls renommé…
        raise ErreurFichier("Fichier illisible : utilisez un classeur Excel .xlsx") from e
    lignes = wb.active.iter_rows(values_only=True)
    colonnes: dict[int, str] = {}
    for brut in lignes:
        if brut and any(c is not None and str(c).strip() for c in brut):
            colonnes = {i: ALIAS[normaliser(str(c))] for i, c in enumerate(brut) if c is not None and normaliser(str(c)) in ALIAS}
            break
    manquantes = COLONNES_REQUISES - set(colonnes.values())
    if manquantes:
        noms = {"code": "Code du cours", "intitule": "Intitulé", "jour": "Jour", "debut": "Début", "fin": "Fin"}
        raise ErreurFichier("Colonnes manquantes : " + ", ".join(noms[m] for m in sorted(manquantes)))
    resultat: list[dict[str, Any]] = []
    for numero, brut in enumerate(lignes, start=2):
        if not brut or not any(c is not None and str(c).strip() for c in brut):
            continue
        ligne = {colonnes[i]: brut[i] for i in colonnes if i < len(brut)}
        ligne["_ligne"] = numero
        resultat.append(ligne)
        if len(resultat) > MAX_LIGNES:
            raise ErreurFichier(f"Trop de lignes (maximum {MAX_LIGNES})")
    wb.close()
    return resultat


def modele_xlsx() -> bytes:
    """Fichier modèle téléchargeable par la section."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Planning"
    ws.append(["Code du cours", "Intitulé", "Professeur (e-mail)", "Jour", "Début", "Fin"])
    ws.append(["INF101", "Algorithmique", "prof@universite.cd", "Lundi", "08:00", "10:00"])
    ws.append(["INF101", "Algorithmique", "prof@universite.cd", "Mercredi", "10:00", "12:00"])
    for col, largeur in zip("ABCDEF", (16, 30, 28, 12, 10, 10)):
        ws.column_dimensions[col].width = largeur
    tampon = BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


async def importer_planning(db: AsyncSession, *, lignes: list[dict[str, Any]], classe: Classe, semestre: Semestre,
                            nom_fichier: str, par: Utilisateur) -> ImportPlanning:
    erreurs: list[dict[str, Any]] = []
    ok = 0
    cache_cours: dict[str, Cours] = {}
    cache_prof: dict[str, uuid.UUID | None] = {}

    async def professeur(email: str) -> uuid.UUID | None:
        if email not in cache_prof:
            uid = await db.scalar(select(Utilisateur.id).where(
                func.lower(Utilisateur.email) == email, Utilisateur.roles.any(Role.code == RoleCode.PROFESSEUR.value)))
            if uid:
                await affecter_professeur(db, uid, classe.section_id)
            cache_prof[email] = uid
        return cache_prof[email]

    for l in lignes:
        n = l["_ligne"]
        code = str(l.get("code") or "").strip().upper()
        intitule = str(l.get("intitule") or "").strip()
        jour, debut, fin = parse_jour(l.get("jour")), parse_heure(l.get("debut")), parse_heure(l.get("fin"))
        email = str(l.get("prof") or "").strip().lower()
        if not code or not intitule:
            erreurs.append({"ligne": n, "message": "Code ou intitulé manquant"}); continue
        if jour is None:
            erreurs.append({"ligne": n, "message": f"Jour invalide : {l.get('jour')!r}"}); continue
        if debut is None or fin is None:
            erreurs.append({"ligne": n, "message": "Heure de début ou de fin invalide"}); continue
        if fin <= debut:
            erreurs.append({"ligne": n, "message": "L'heure de fin doit suivre l'heure de début"}); continue
        prof_id = None
        if email:
            prof_id = await professeur(email)
            if prof_id is None:
                erreurs.append({"ligne": n, "message": f"Professeur introuvable : {email} (invitation requise)"}); continue

        cours = cache_cours.get(code)
        if cours is None:
            cours = (await db.execute(select(Cours).where(
                Cours.classe_id == classe.id, Cours.semestre_id == semestre.id, Cours.code == code))).scalar_one_or_none()
            if cours is None:
                cours = Cours(classe_id=classe.id, semestre_id=semestre.id, code=code, intitule=intitule, professeur_id=prof_id)
                db.add(cours)
                await db.flush()
            cache_cours[code] = cours
        cours.intitule = intitule
        if prof_id:
            cours.professeur_id = prof_id

        existant = (await db.execute(select(CreneauHoraire).where(
            CreneauHoraire.cours_id == cours.id, CreneauHoraire.jour_semaine == jour,
            CreneauHoraire.heure_debut == debut))).scalar_one_or_none()
        if existant:
            existant.heure_fin, existant.est_actif = fin, True
        else:
            db.add(CreneauHoraire(cours_id=cours.id, jour_semaine=jour, heure_debut=debut, heure_fin=fin))
            await db.flush()
        ok += 1

    if cache_cours:  # séances futures déjà générées : elles seront recréées à jour (nouveaux horaires / professeur)
        await db.execute(delete(Seance).where(
            Seance.cours_id.in_([c.id for c in cache_cours.values()]), Seance.statut == StatutSeance.PLANIFIEE,
            Seance.est_rattrapage.is_(False), Seance.professeur_titulaire_id.is_(None),
            Seance.date_seance > maintenant_local().date()))
    statut = StatutImport.TERMINE if lignes and not erreurs else (StatutImport.PARTIEL if ok else StatutImport.ECHEC)
    trace = ImportPlanning(
        section_id=classe.section_id, semestre_id=semestre.id, importe_par_id=par.id, nom_fichier=nom_fichier[:255],
        statut=statut, nb_lignes_total=len(lignes), nb_lignes_ok=ok, nb_lignes_erreur=len(erreurs),
        rapport={"erreurs": erreurs[:200]},
    )
    db.add(trace)
    await db.commit()
    return trace

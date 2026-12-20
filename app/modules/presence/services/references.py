"""Base de référence des étudiants : source de la vérification d'identité à l'inscription.

Le module enregistre un `FournisseurReferenceBDD` auprès du noyau (voir __init__.py) : `verify_student_identity`
consulte donc cette table. Import Excel : colonnes Nom | Post-nom | Prénom | Matricule (facultatif).
"""
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.core.identity import cle_identite, normaliser
from app.modules.presence.models import EtudiantReference
from app.modules.presence.services.planning_import import ErreurFichier, MAX_LIGNES

ALIAS = {"nom": "nom", "post nom": "postnom", "postnom": "postnom", "prenom": "prenom", "matricule": "matricule"}


class FournisseurReferenceBDD:
    async def existe(self, cle: str) -> bool:
        async with SessionLocal() as s:
            return await s.scalar(select(EtudiantReference.id).where(EtudiantReference.cle_identite == cle).limit(1)) is not None


def modele_xlsx() -> bytes:
    wb = Workbook(); ws = wb.active; ws.title = "Etudiants"
    ws.append(["Nom", "Post-nom", "Prénom", "Matricule"])
    ws.append(["Mukendi", "Kabongo", "Jean", "2026-0001"])
    for col, w in zip("ABCD", (20, 20, 20, 16)):
        ws.column_dimensions[col].width = w
    b = BytesIO(); wb.save(b)
    return b.getvalue()


def lire_classeur(contenu: bytes) -> list[dict[str, Any]]:
    try:
        wb = load_workbook(BytesIO(contenu), read_only=True, data_only=True)
    except Exception as e:
        raise ErreurFichier("Fichier illisible : utilisez un classeur Excel .xlsx") from e
    lignes = wb.active.iter_rows(values_only=True)
    colonnes: dict[int, str] = {}
    for brut in lignes:
        if brut and any(c is not None and str(c).strip() for c in brut):
            colonnes = {i: ALIAS[normaliser(str(c))] for i, c in enumerate(brut) if c is not None and normaliser(str(c)) in ALIAS}
            break
    if not {"nom", "prenom"} <= set(colonnes.values()):
        raise ErreurFichier("Colonnes manquantes : Nom et Prénom sont obligatoires")
    res = []
    for numero, brut in enumerate(lignes, start=2):
        if not brut or not any(c is not None and str(c).strip() for c in brut):
            continue
        res.append({**{colonnes[i]: brut[i] for i in colonnes if i < len(brut)}, "_ligne": numero})
        if len(res) > MAX_LIGNES * 5:
            raise ErreurFichier(f"Trop de lignes (maximum {MAX_LIGNES * 5})")
    wb.close()
    return res


def _texte(v: Any) -> str | None:
    s = str(v).strip() if v is not None else ""
    return s or None


async def ajouter(db: AsyncSession, lignes: list[dict[str, Any]], section_id=None) -> dict:
    """Ajoute les identités absentes de la base ; ignore les doublons (identité ou matricule)."""
    erreurs: list[dict] = []
    candidats: list[tuple[int, dict, str]] = []
    for l in lignes:
        nom, prenom = _texte(l.get("nom")), _texte(l.get("prenom"))
        if not nom or not prenom:
            erreurs.append({"ligne": l.get("_ligne"), "message": "Nom ou prénom manquant"}); continue
        postnom = _texte(l.get("postnom"))
        candidats.append((l.get("_ligne"), {"nom": nom, "postnom": postnom, "prenom": prenom, "matricule": _texte(l.get("matricule"))},
                          cle_identite(nom, postnom, prenom)))
    cles = [c for _, _, c in candidats]
    matricules = [d["matricule"] for _, d, _ in candidats if d["matricule"]]
    deja_cles = set((await db.execute(select(EtudiantReference.cle_identite).where(EtudiantReference.cle_identite.in_(cles)))).scalars()) if cles else set()
    deja_mat = set((await db.execute(select(EtudiantReference.matricule).where(EtudiantReference.matricule.in_(matricules)))).scalars()) if matricules else set()
    ajoutes = ignores = 0
    for ligne, d, cle in candidats:
        if cle in deja_cles or (d["matricule"] and d["matricule"] in deja_mat):
            ignores += 1; continue
        db.add(EtudiantReference(cle_identite=cle, section_id=section_id, **d))
        deja_cles.add(cle)
        if d["matricule"]:
            deja_mat.add(d["matricule"])
        ajoutes += 1
    await db.commit()
    return {"lignes": len(lignes), "ajoutes": ajoutes, "ignores": ignores, "erreurs": erreurs[:200]}

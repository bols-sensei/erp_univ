"""Initialise les sections (AP, Réseau) et l'année académique courante avec ses 2 semestres.

Usage : python -m scripts.initialiser_annee 2026-2027 2026-10-01 2027-07-15 2027-02-12 2027-02-22
        (libellé, début année, fin année, fin semestre 1, début semestre 2)
"""
import asyncio
import sys
from datetime import date

from sqlalchemy import select, update

from app.core.database import SessionLocal, engine
from app.modules.presence.models import AnneeAcademique, Section, Semestre


async def main(libelle: str, debut: date, fin: date, fin_s1: date, debut_s2: date) -> None:
    async with SessionLocal() as db:
        for code, nom in (("AP", "Analyse et programmation"), ("RESEAU", "Réseau")):
            if await db.scalar(select(Section.id).where(Section.code == code)) is None:
                db.add(Section(code=code, nom=nom))
        if await db.scalar(select(AnneeAcademique.id).where(AnneeAcademique.libelle == libelle)) is None:
            await db.execute(update(AnneeAcademique).values(est_courante=False))
            annee = AnneeAcademique(libelle=libelle, date_debut=debut, date_fin=fin, est_courante=True)
            annee.semestres = [Semestre(numero=1, date_debut=debut, date_fin=fin_s1), Semestre(numero=2, date_debut=debut_s2, date_fin=fin)]
            db.add(annee)
            print(f"Année {libelle} créée (courante)")
        else:
            print(f"Année {libelle} déjà présente")
        await db.commit()
    await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1], *(date.fromisoformat(a) for a in sys.argv[2:6])))

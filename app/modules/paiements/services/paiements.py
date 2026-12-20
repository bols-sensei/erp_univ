"""Règles métier des paiements : catalogue des frais (administration), tranches, reçus, annulation, situation d'un étudiant.

Règles :
  - l'administration crée les frais (nom, modalités, niveaux, périodicité, montant de chaque tranche) ;
  - un frais en tranches se règle dans l'ordre : la tranche 2 n'est possible qu'après la tranche 1 (le serveur choisit la tranche) ;
  - un frais « à chaque semestre » (ex. enrôlement pour les examens) se règle pour S1 et pour S2 ;
  - un reçu est immuable : on l'annule (caissier, avec motif), sauf si une tranche suivante est déjà payée.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

import segno
from fastapi import HTTPException, status
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.academique import ProfilEtudiant, fournisseur_academique
from app.core.audit import auditer
from app.core.base import maintenant
from app.core.config import settings
from app.core.models import Utilisateur
from app.core.notifications import notifier
from app.modules.paiements.enums import SESSIONS, Periodicite, StatutPaiement
from app.modules.paiements.models import Frais, Paiement, Tranche
from app.modules.paiements.schemas import (FraisCreate, FraisRead, LigneFrais, PaiementCreate, PaiementRead, SituationEtudiant, TrancheEtat,
                                           TrancheRead)

_Caissier = aliased(Utilisateur)


def _http(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def aujourdhui() -> date:
    return datetime.now(ZoneInfo(settings.TIMEZONE)).date()


def masquer_nom(nom_complet: str) -> str:
    """« Mukendi Kabongo Jean » → « MUKENDI K. J. » (page publique du QR : pas de nom complet)."""
    parts = nom_complet.split()
    return " ".join([parts[0].upper()] + [f"{p[0].upper()}." for p in parts[1:]]) if parts else ""


# ----------------------------------------------------------------------------- catalogue des frais
def _niveaux(f: Frais) -> list[str]:
    return [n for n in f.niveaux.split(",") if n]


def _concerne(f: Frais, niveau: str | None) -> bool:
    n = _niveaux(f)
    return not n or (niveau is not None and niveau in n)


def _lecture_frais(f: Frais, utilise: bool) -> FraisRead:
    return FraisRead(id=f.id, nom=f.nom, modalites=f.modalites, niveaux=_niveaux(f), periodicite=f.periodicite, montant_libre=f.montant_libre,
                     est_actif=f.est_actif, tranches=[TrancheRead(numero=t.numero, montant=t.montant, date_limite=t.date_limite) for t in f.tranches],
                     total=sum((t.montant for t in f.tranches), Decimal(0)), utilise=utilise)


async def _utilises(db: AsyncSession, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    return set((await db.execute(select(Paiement.frais_id).where(Paiement.frais_id.in_(ids)).distinct())).scalars().all())


async def lister_frais(db: AsyncSession, seulement_actifs: bool = True) -> list[FraisRead]:
    q = select(Frais).order_by(Frais.nom)
    if seulement_actifs:
        q = q.where(Frais.est_actif.is_(True))
    frais = (await db.execute(q)).scalars().all()
    utilises = await _utilises(db, [f.id for f in frais])
    return [_lecture_frais(f, f.id in utilises) for f in frais]


async def creer_frais(db: AsyncSession, admin: Utilisateur, data: FraisCreate) -> FraisRead:
    f = Frais(nom=data.nom.strip(), modalites=data.modalites.strip(), niveaux=",".join(data.niveaux), periodicite=data.periodicite,
              montant_libre=data.montant_libre, est_actif=data.est_actif,
              tranches=[Tranche(numero=i, montant=t.montant, date_limite=t.date_limite) for i, t in enumerate(data.tranches, start=1)])
    db.add(f)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _http(status.HTTP_409_CONFLICT, "Un frais porte déjà ce nom")
    resultat = _lecture_frais(f, False)
    auditer(db, admin, "paiements.frais_cree", cible_type="frais", cible_id=f.id, details={"nom": f.nom, "tranches": [str(t.montant) for t in f.tranches]})
    await db.commit()
    return resultat


async def _frais_ou_404(db: AsyncSession, frais_id: uuid.UUID) -> Frais:
    f = await db.get(Frais, frais_id)
    if f is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Frais introuvable")
    return f


async def modifier_frais(db: AsyncSession, admin: Utilisateur, frais_id: uuid.UUID, data: FraisCreate) -> FraisRead:
    f = await _frais_ou_404(db, frais_id)
    utilise = frais_id in await _utilises(db, [frais_id])
    if utilise:  # des reçus existent : les montants, le nombre de tranches et la périodicité ne bougent plus (on désactive et on recrée)
        meme_structure = (data.periodicite == f.periodicite and data.montant_libre == f.montant_libre
                          and [t.montant for t in data.tranches] == [t.montant for t in f.tranches])
        if not meme_structure:
            raise _http(status.HTTP_409_CONFLICT, "Des reçus existent pour ce frais : désactivez-le et créez-en un nouveau pour changer les montants, les tranches ou la périodicité")
        for t, nouvelle in zip(f.tranches, data.tranches):
            t.date_limite = nouvelle.date_limite
    else:
        f.periodicite, f.montant_libre = data.periodicite, data.montant_libre
        f.tranches.clear()
        await db.flush()  # supprime les anciennes tranches avant d'insérer les nouvelles (contrainte d'unicité du numéro)
        f.tranches.extend(Tranche(numero=i, montant=t.montant, date_limite=t.date_limite) for i, t in enumerate(data.tranches, start=1))
    f.nom, f.modalites, f.niveaux, f.est_actif = data.nom.strip(), data.modalites.strip(), ",".join(data.niveaux), data.est_actif
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _http(status.HTTP_409_CONFLICT, "Un frais porte déjà ce nom")
    resultat = _lecture_frais(f, utilise)
    auditer(db, admin, "paiements.frais_modifie", cible_type="frais", cible_id=f.id, details={"nom": f.nom, "actif": f.est_actif})
    await db.commit()
    return resultat


async def supprimer_frais(db: AsyncSession, admin: Utilisateur, frais_id: uuid.UUID) -> None:
    f = await _frais_ou_404(db, frais_id)
    if frais_id in await _utilises(db, [frais_id]):
        raise _http(status.HTTP_409_CONFLICT, "Des reçus existent pour ce frais : désactivez-le plutôt que de le supprimer")
    auditer(db, admin, "paiements.frais_supprime", cible_type="frais", cible_id=f.id, details={"nom": f.nom})
    await db.delete(f)
    await db.commit()


# ----------------------------------------------------------------------------- lecture des reçus
def fiche(p: Paiement, caissier_nom: str | None = None) -> PaiementRead:
    lu = PaiementRead.model_validate(p)
    lu.enregistre_par_nom = caissier_nom
    return lu


def _base():
    return select(Paiement, _Caissier.prenom, _Caissier.nom).outerjoin(_Caissier, _Caissier.id == Paiement.enregistre_par_id)


def _nom(prenom: str | None, nom: str | None) -> str | None:
    return " ".join(x for x in (prenom, nom) if x) or None


async def lire(db: AsyncSession, paiement_id: uuid.UUID) -> PaiementRead:
    ligne = (await db.execute(_base().where(Paiement.id == paiement_id))).first()
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Reçu introuvable")
    return fiche(ligne[0], _nom(ligne[1], ligne[2]))


def _filtres(scope_sections: frozenset[uuid.UUID] | None, q: str | None, du: date | None, au: date | None,
             frais_id: uuid.UUID | None, statut_: StatutPaiement | None) -> list:
    c = []
    if scope_sections is not None:
        c.append(Paiement.section_id.in_(list(scope_sections)) if scope_sections else Paiement.id.is_(None))
    if q and q.strip():
        m = f"%{q.strip()}%"
        c.append(or_(Paiement.numero_recu.ilike(m), Paiement.etudiant_nom.ilike(m), Paiement.reference_transaction.ilike(m)))
    if du:
        c.append(Paiement.date_paiement >= du)
    if au:
        c.append(Paiement.date_paiement <= au)
    if frais_id:
        c.append(Paiement.frais_id == frais_id)
    if statut_:
        c.append(Paiement.statut == statut_)
    return c


async def lister(db: AsyncSession, scope_sections: frozenset[uuid.UUID] | None, *, q=None, du=None, au=None, frais_id=None, statut_=None,
                 limite: int = 50, decalage: int = 0) -> tuple[int, Decimal, list[PaiementRead]]:
    c = _filtres(scope_sections, q, du, au, frais_id, statut_)
    total = await db.scalar(select(func.count()).select_from(Paiement).where(*c)) or 0
    somme = await db.scalar(select(func.coalesce(func.sum(Paiement.montant), 0)).where(*c, Paiement.statut == StatutPaiement.VALIDE)) or Decimal(0)
    lignes = (await db.execute(_base().where(*c).order_by(Paiement.date_paiement.desc(), Paiement.numero.desc())
                               .limit(limite).offset(decalage))).all()
    return total, Decimal(somme), [fiche(p, _nom(a, b)) for p, a, b in lignes]


# ----------------------------------------------------------------------------- situation d'un étudiant
async def situation(db: AsyncSession, etudiant_id: uuid.UUID, profil: ProfilEtudiant | None, nom_par_defaut: str) -> SituationEtudiant:
    """Frais qui concernent l'étudiant cette année : état de chaque tranche, reste à payer, reçus."""
    niveau = profil.niveau if profil else None
    annee = profil.annee_libelle if profil else None
    recus = (await db.execute(_base().where(Paiement.etudiant_id == etudiant_id)
                              .order_by(Paiement.date_paiement.desc(), Paiement.numero.desc()).limit(200))).all()
    items = [fiche(p, _nom(a, b)) for p, a, b in recus]
    valides = [p for p, _, _ in recus if p.statut == StatutPaiement.VALIDE and p.annee_academique == annee and p.frais_id is not None]
    jour = aujourdhui()
    lignes: list[LigneFrais] = []
    for f in await _frais_actifs(db):
        if not _concerne(f, niveau):
            continue
        for session in ([None] if f.periodicite == Periodicite.ANNEE else list(SESSIONS)):
            payes = {p.tranche_numero: p for p in valides if p.frais_id == f.id and p.session_code == (session or "") and p.tranche_numero is not None}
            libres = [p for p in valides if p.frais_id == f.id and p.session_code == (session or "") and p.tranche_numero is None]
            if f.montant_libre:
                paye = sum((p.montant for p in libres), Decimal(0))
                lignes.append(LigneFrais(frais_id=f.id, nom=f.nom, modalites=f.modalites, periodicite=f.periodicite, session=session, montant_libre=True,
                                         total=Decimal(0), paye=paye, reste=Decimal(0), solde=False, tranches=[]))
                continue
            etats, prochaine = [], None
            for t in f.tranches:
                if t.numero in payes:
                    etat = "paye"
                elif prochaine is None:
                    etat, prochaine = "a_payer", t.numero
                else:
                    etat = "bloque"
                etats.append(TrancheEtat(numero=t.numero, montant=t.montant, date_limite=t.date_limite, statut=etat, recu_id=payes[t.numero].id if t.numero in payes else None,
                                         en_retard=bool(etat != "paye" and t.date_limite and t.date_limite < jour)))
            total = sum((t.montant for t in f.tranches), Decimal(0))
            paye = sum((payes[t.numero].montant for t in f.tranches if t.numero in payes), Decimal(0))
            lignes.append(LigneFrais(frais_id=f.id, nom=f.nom, modalites=f.modalites, periodicite=f.periodicite, session=session, total=total, paye=paye,
                                     reste=total - paye, solde=prochaine is None, prochaine_tranche=prochaine, tranches=etats))
    return SituationEtudiant(etudiant_id=etudiant_id, nom_complet=profil.nom_complet if profil else nom_par_defaut, classe_nom=profil.classe_nom if profil else None,
                             niveau=niveau, annee_academique=annee, lignes=lignes, total_du=sum((l.total for l in lignes), Decimal(0)),
                             total_paye=sum((l.paye for l in lignes), Decimal(0)), reste=sum((l.reste for l in lignes), Decimal(0)), paiements=items)


async def _frais_actifs(db: AsyncSession) -> list[Frais]:
    return list((await db.execute(select(Frais).where(Frais.est_actif.is_(True)).order_by(Frais.nom))).scalars().all())


# ----------------------------------------------------------------------------- écriture
async def creer(db: AsyncSession, data: PaiementCreate, caissier: Utilisateur) -> PaiementRead:
    profil: ProfilEtudiant | None = await fournisseur_academique().profil(db, data.etudiant_id)
    if profil is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Étudiant introuvable")
    f = await db.get(Frais, data.frais_id)
    if f is None or not f.est_actif:
        raise _http(status.HTTP_404_NOT_FOUND, "Frais introuvable ou désactivé")
    if not _concerne(f, profil.niveau):
        raise _http(422, f"Ce frais ne concerne pas le niveau de cet étudiant ({profil.niveau or 'sans classe'})")
    annee = data.annee_academique or profil.annee_libelle
    if not annee:
        raise _http(422, "Précisez l'année universitaire")
    jour = data.date_paiement or aujourdhui()
    if jour > aujourdhui():
        raise _http(422, "La date du paiement ne peut pas être dans le futur")
    if f.periodicite == Periodicite.SEMESTRE and data.session is None:
        raise _http(422, "Précisez la session : S1 ou S2")
    session = data.session if f.periodicite == Periodicite.SEMESTRE else ""

    tranche = None
    if f.montant_libre:
        if data.montant is None:
            raise _http(422, "Le montant est obligatoire pour ce frais")
        montant, suffixe = data.montant, (f", {data.note.strip()}" if data.note and data.note.strip() else "")
    else:
        deja = set((await db.execute(select(Paiement.tranche_numero).where(
            Paiement.etudiant_id == data.etudiant_id, Paiement.frais_id == f.id, Paiement.annee_academique == annee,
            Paiement.session_code == session, Paiement.statut == StatutPaiement.VALIDE))).scalars().all())
        tranche = next((t for t in f.tranches if t.numero not in deja), None)  # tranche 2 seulement après la tranche 1
        if tranche is None:
            raise _http(status.HTTP_409_CONFLICT, f"{f.nom} déjà soldé pour {annee}" + (f", {session}" if session else ""))
        montant = tranche.montant
        suffixe = f", tranche {tranche.numero}/{len(f.tranches)}" if len(f.tranches) > 1 else ""
    description = (f"{f.nom}" + (f", {session}" if session else "") + suffixe)[:160]

    p = Paiement(numero_recu=f"TMP-{uuid.uuid4().hex}", etudiant_id=profil.utilisateur_id, etudiant_nom=profil.nom_complet,
                 classe_nom=profil.classe_nom, niveau=profil.niveau, section_id=profil.section_id, section_code=profil.section_code,
                 annee_academique=annee, frais_id=f.id, frais_nom=f.nom, session_code=session,
                 tranche_numero=tranche.numero if tranche else None, nb_tranches=len(f.tranches) if tranche else None,
                 description=description, montant=montant, devise="USD", date_paiement=jour,
                 reference_transaction=(data.reference_transaction or "").strip() or None, statut=StatutPaiement.VALIDE, enregistre_par_id=caissier.id)
    db.add(p)
    try:
        await db.flush()
    except IntegrityError:  # deux caissiers ont enregistré la même tranche au même instant
        await db.rollback()
        raise _http(status.HTTP_409_CONFLICT, "Cette tranche vient d'être enregistrée : actualisez la situation de l'étudiant")
    await db.refresh(p, ["numero"])
    p.numero_recu = f"REC-{p.date_paiement:%Y}-{p.numero:06d}"
    auditer(db, caissier, "paiement.enregistre", cible_type="paiement", cible_id=p.id,
            details={"recu": p.numero_recu, "montant": str(montant), "frais": f.nom, "tranche": p.tranche_numero})
    await notifier(db, [p.etudiant_id], "paiement", "Paiement enregistré", f"Reçu {p.numero_recu} : {montant:.2f} $ ({description}).", "#/paiements")
    await db.commit()
    return await lire(db, p.id)


async def annuler(db: AsyncSession, paiement_id: uuid.UUID, motif: str, par: Utilisateur) -> PaiementRead:
    p = (await db.execute(select(Paiement).where(Paiement.id == paiement_id).with_for_update())).scalar_one_or_none()
    if p is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Reçu introuvable")
    if p.statut == StatutPaiement.ANNULE:
        raise _http(status.HTTP_409_CONFLICT, "Ce reçu est déjà annulé")
    if p.tranche_numero is not None and await db.scalar(select(Paiement.id).where(
            Paiement.etudiant_id == p.etudiant_id, Paiement.frais_id == p.frais_id, Paiement.annee_academique == p.annee_academique,
            Paiement.session_code == p.session_code, Paiement.statut == StatutPaiement.VALIDE, Paiement.tranche_numero > p.tranche_numero).limit(1)):
        raise _http(status.HTTP_409_CONFLICT, "Une tranche suivante est déjà payée : annulez d'abord la dernière tranche")
    p.statut, p.motif_annulation, p.annule_le, p.annule_par_id = StatutPaiement.ANNULE, motif.strip(), maintenant(), par.id
    auditer(db, par, "paiement.annule", cible_type="paiement", cible_id=p.id, details={"recu": p.numero_recu, "motif": p.motif_annulation})
    await notifier(db, [p.etudiant_id], "paiement", "Reçu annulé", f"Le reçu {p.numero_recu} a été annulé. Motif : {p.motif_annulation}", "#/paiements")
    await db.commit()
    return await lire(db, p.id)


# ----------------------------------------------------------------------------- QR et export
def url_verification(paiement_id: uuid.UUID) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/#/verification/{paiement_id}"


def qr_svg(paiement_id: uuid.UUID) -> str:
    return segno.make(url_verification(paiement_id), error="m").svg_inline(scale=8, border=2, dark="#0f172a", light="#ffffff", omitsize=True)


def vers_xlsx(items: list[PaiementRead], titre: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Paiements"
    ws["A1"] = titre
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    entetes = ["Reçu", "Date", "Étudiant", "Classe", "Année", "Frais", "Session", "Tranche", "Montant ($)", "Référence", "Statut", "Enregistré par"]
    ws.append(entetes)
    for c in ws[3]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2563EB")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for p in items:
        ws.append([p.numero_recu, p.date_paiement, p.etudiant_nom, p.classe_nom or "", p.annee_academique, p.frais_nom or p.description, p.session_code,
                   f"{p.tranche_numero}/{p.nb_tranches}" if p.tranche_numero else "", float(p.montant), p.reference_transaction or "",
                   "Valide" if p.statut == StatutPaiement.VALIDE else "Annulé", p.enregistre_par_nom or ""])
    for ligne in ws.iter_rows(min_row=4, min_col=2, max_col=2):
        ligne[0].number_format = "DD/MM/YYYY"
    for ligne in ws.iter_rows(min_row=4, min_col=9, max_col=9):
        ligne[0].number_format = "#,##0.00"
    for i, largeur in enumerate([20, 12, 34, 16, 11, 28, 9, 9, 13, 20, 10, 22], start=1):
        ws.column_dimensions[get_column_letter(i)].width = largeur
    if items:
        ws.auto_filter.ref = f"A3:{get_column_letter(len(entetes))}{3 + len(items)}"
    ws.freeze_panes = "A4"
    sortie = BytesIO()
    wb.save(sortie)
    return sortie.getvalue()

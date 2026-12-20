"""Test d'intégration du module Présence (PostgreSQL requis). Lancer : python -m tests.test_presence
ATTENTION : réinitialise la base indiquée dans DATABASE_URL. Évite de tourner autour de minuit (horaires du jour)."""
import asyncio
from datetime import timedelta
from io import BytesIO

import httpx
from openpyxl import Workbook

from app.core import auth_service
from app.core.base import Base
from app.core.database import SessionLocal, engine
from app.core.models import RoleCode
from app.core.modules import synchroniser_roles
from app.main import MODULES, app
from app.modules.presence.services import seances
from app.modules.presence.services.contexte import maintenant_local

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
IN = {"latitude": -4.3250, "longitude": 15.3222}
OUT = {"latitude": -4.2250, "longitude": 15.3222}  # ~11 km


def classeur(lignes) -> bytes:
    wb = Workbook(); ws = wb.active
    ws.append(["Code du cours", "Intitulé", "Professeur (e-mail)", "Jour", "Début", "Fin"])
    for l in lignes:
        ws.append(l)
    b = BytesIO(); wb.save(b); return b.getvalue()


async def main() -> None:
    async with engine.begin() as conn:
        await conn.exec_driver_sql("DROP SCHEMA public CASCADE")  # repart d'un schéma vierge
        await conn.exec_driver_sql("CREATE SCHEMA public")
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        await synchroniser_roles(s, MODULES)
        await auth_service.creer_compte_prive(s, email="admin@u.cd", mot_de_passe="Admin1234", nom="Admin", prenom="Root", postnom=None, role=RoleCode.ADMIN)

    def ok(c, m):
        print(("OK   " if c else "FAIL ") + m); assert c, m

    maint = maintenant_local(); today = maint.date(); hier = today - timedelta(days=1)
    debut = (maint - timedelta(minutes=5)).strftime("%H:%M"); fin = (maint + timedelta(minutes=55)).strftime("%H:%M")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        async def login(email, mdp):
            r = await c.post("/api/auth/login", data={"username": email, "password": mdp})
            return {"Authorization": f"Bearer {r.json()['access_token']}"}
        adm = await login("admin@u.cd", "Admin1234")
        await c.post("/api/comptes", headers=adm, json={"email": "sec@u.cd", "nom": "Sec", "prenom": "Tion", "mot_de_passe": "Section123", "role": "section"})
        sec = await login("sec@u.cd", "Section123")

        # --- configuration
        P = "/api/presence"
        s = (await c.post(f"{P}/sections", headers=adm, json={"code": "ap", "nom": "Analyse et programmation"})).json()
        ok(s["code"] == "AP", "section créée")
        sec_id = (await c.get("/api/auth/moi", headers=sec)).json()["id"]
        ok((await c.put(f"{P}/sections/{s['id']}/responsables/{sec_id}", headers=adm)).status_code == 204, "responsable affecté à la section")
        r = await c.post(f"{P}/annees", headers=adm, json={"libelle": "2026-2027", "date_debut": str(today - timedelta(days=90)), "date_fin": str(today + timedelta(days=200)),
                         "est_courante": True, "semestres": [{"numero": 1, "date_debut": str(today - timedelta(days=90)), "date_fin": str(today + timedelta(days=60))},
                                                             {"numero": 2, "date_debut": str(today + timedelta(days=61)), "date_fin": str(today + timedelta(days=200))}]})
        ok(r.status_code == 201 and len(r.json()["semestres"]) == 2, "année + 2 semestres")
        r = await c.post(f"{P}/classes", headers=sec, json={"section_id": s["id"], "nom": "L2 AP A", "quota_max": 10, "niveau": "L2"})
        ok(r.status_code == 201 and r.json()["nom"] == "L2 AP A" and r.json()["quota_max"] == 10, "classe créée avec son quota par la section")
        salle = {"id": r.json()["classe_salle_id"]}

        # --- professeur invité + étudiants
        inv = (await c.post(f"{P}/professeurs", headers=sec, json={"email": "prof@u.cd", "nom": "Kasa", "prenom": "Paul", "section_id": s["id"]})).json()
        await c.post("/api/auth/activation-professeur", json={"jeton": inv["jeton"], "mot_de_passe": "Prof12345"})
        prof = await login("prof@u.cd", "Prof12345")
        base = {"mot_de_passe": "Etudiant123", "classe_salle_id": salle["id"]}
        etu = {}
        for cle, (nom, post, pre) in {"a": ("Mukendi", "Kabongo", "Jean"), "b": ("Ilunga", "Tshibanda", "Marie"), "c": ("Mbuyi", "Kalala", "Patrick")}.items():
            r = await c.post("/api/auth/inscription-etudiant", json={**base, "email": f"{cle}@u.cd", "nom": nom, "postnom": post, "prenom": pre})
            ok(r.status_code == 201, f"étudiant {cle} inscrit")
            etu[cle] = await login(f"{cle}@u.cd", "Etudiant123")

        # --- import Excel
        r = await c.get(f"{P}/import-planning/modele", headers=sec)
        ok(r.status_code == 200 and r.content[:2] == b"PK", "modèle Excel téléchargeable")
        fichier = classeur([
            ["inf101", "Algorithmique", "prof@u.cd", JOURS[today.weekday()].capitalize(), debut, fin],
            ["INF102", "Bases de données", "PROF@u.cd", JOURS[hier.weekday()], "08:00", "09:00"],
            ["INF103", "Réseaux", "prof@u.cd", "Funday", "08:00", "09:00"],
            ["INF104", "Systèmes", "inconnu@u.cd", "lundi", "08h00", "10h00"],
        ])
        def envoi(contenu, nom="planning.xlsx"):
            return c.post(f"{P}/import-planning", headers=sec, data={"classe_salle_id": salle["id"], "semestre": "1"}, files={"fichier": (nom, contenu)})
        r = await envoi(fichier)
        imp = r.json()
        ok(r.status_code == 200 and imp["nb_lignes_ok"] == 2 and imp["nb_lignes_erreur"] == 2 and imp["statut"] == "partiel", f"import partiel : {imp['nb_lignes_ok']} ok / {imp['nb_lignes_erreur']} erreurs")
        ok({e["ligne"] for e in imp["rapport"]["erreurs"]} == {4, 5}, "erreurs rapportées par numéro de ligne")
        r = await envoi(fichier)
        ok(r.json()["nb_lignes_ok"] == 2, "ré-import idempotent")
        r = await envoi(b"pas un classeur")
        ok(r.status_code == 422, "fichier invalide → 422")
        r = await envoi(classeur([]).replace(b"", b""))  # classeur avec en-têtes seulement
        ok(r.status_code == 200 and r.json()["statut"] == "echec", "classeur vide → échec")

        # --- emploi du temps / séances du jour
        r = await c.get(f"{P}/professeur/emploi-du-temps", headers=prof)
        ok(len(r.json()) == 2 and r.json()[0]["couleur"].startswith("#"), "emploi du temps du professeur avec couleur de section")
        r = await c.get(f"{P}/professeur/seances", headers=prof)
        js = r.json(); ok(len(js) == 1 and js[0]["statut"] == "planifiee" and js[0]["code_cours"] == "INF101", "séance du jour générée")
        sid = js[0]["id"]
        r = await c.get(f"{P}/etudiant/emploi-du-temps", headers=etu["a"])
        ok(len(r.json()) == 2 and r.json()[0]["professeur_nom"] == "Paul Kasa", "emploi du temps étudiant")
        r = await c.get(f"{P}/etudiant/prochain-cours", headers=etu["a"])
        ok(r.json()["code_cours"] == "INF101" and r.json()["en_cours"] is True and r.json()["seance_ouverte"] is False, "prochain cours = cours en cours")

        r = await c.post(f"{P}/etudiant/pointer", headers=etu["a"], json={"code": "ABC234", **IN})
        ok(r.status_code == 404, "pointage avant lancement → 404")

        # --- lancement
        r = await c.post(f"{P}/professeur/seances/{sid}/lancer", headers=prof, json={"mode_appel": "qr_code"})
        lance = r.json(); ok(r.status_code == 200 and len(lance["code_pointage"]) == 6 and lance["qr_payload"].startswith(sid), "séance lancée (code + QR)")
        r = await c.post(f"{P}/professeur/seances/{sid}/lancer", headers=prof, json={"mode_appel": "qr_code"})
        ok(r.json()["code_pointage"] == lance["code_pointage"], "relancer est idempotent")
        r = await c.get(f"{P}/etudiant/prochain-cours", headers=etu["a"])
        ok(r.json()["seance_ouverte"] is True and r.json()["seance_id"] == sid, "prochain cours : la séance ouverte passe avant tout")
        r = await c.get(f"{P}/professeur/seances/{sid}", headers=prof)
        ok(r.status_code == 200 and r.json()["statut"] == "ouverte" and r.json()["code_pointage"] == lance["code_pointage"], "détail de la séance ouverte")
        r = await c.get(f"{P}/professeur/seances/{sid}/qr", headers=prof)
        ok(r.status_code == 200 and r.headers["content-type"].startswith("image/svg") and "<svg" in r.text, "QR de la séance (SVG)")
        ok((await c.get(f"{P}/professeur/seances/{sid}/qr", headers=etu["a"])).status_code == 403, "un étudiant ne peut pas obtenir le QR")
        r = await c.post(f"{P}/professeur/seances/{sid}/lancer", headers=etu["a"], json={})
        ok(r.status_code == 403, "un étudiant ne peut pas lancer une séance")

        # --- le périmètre GPS réglé par l'admin s'applique immédiatement
        ok((await c.put("/api/admin/parametres", headers=adm, json={"gps_latitude": -4.225})).status_code == 200, "admin déplace le centre du périmètre")
        r = await c.post(f"{P}/etudiant/pointer", headers=etu["a"], json={"code": lance["qr_payload"], **IN})
        ok(r.status_code == 403, "pointage refusé : l'ancien emplacement est maintenant hors périmètre")
        ok((await c.put("/api/admin/parametres", headers=adm, json={"gps_latitude": -4.325})).status_code == 200, "admin remet le centre")

        # --- étudiant sans profil de présence (inscrit après le lancement) : hors périmètre → 403, pas d'erreur serveur
        from sqlalchemy import text as sql
        async with SessionLocal() as sess:
            await sess.execute(sql("DELETE FROM presence_etudiants WHERE utilisateur_id = (SELECT id FROM core_utilisateurs WHERE email = 'c@u.cd')")); await sess.commit()
        r = await c.post(f"{P}/etudiant/pointer", headers=etu["c"], json={"code": lance["qr_payload"], **OUT})
        ok(r.status_code == 403, "étudiant sans profil + hors périmètre → 403 (sans erreur serveur)")

        # --- pointages
        r = await c.post(f"{P}/etudiant/pointer", headers=etu["a"], json={"code": lance["qr_payload"], **IN})
        ok(r.status_code == 201 and r.json()["statut"] == "present" and r.json()["mode_pointage"] == "qr_code", "pointage QR + GPS valide")
        r = await c.post(f"{P}/etudiant/pointer", headers=etu["a"], json={"code": lance["qr_payload"], **IN})
        ok(r.status_code == 409, "double pointage → 409")
        r = await c.post(f"{P}/etudiant/pointer", headers=etu["b"], json={"code": lance["code_pointage"].lower(), **IN})
        ok(r.status_code == 201 and r.json()["mode_pointage"] == "code", "pointage par code saisi")
        r = await c.post(f"{P}/etudiant/pointer", headers=etu["c"], json={"code": lance["code_pointage"], **OUT})
        ok(r.status_code == 403 and "périmètre" in r.json()["detail"], "pointage hors périmètre GPS refusé")
        r = await c.post(f"{P}/etudiant/pointer", headers=etu["c"], json={"code": "ZZZZZZ", **IN})
        ok(r.status_code == 404, "mauvais code → 404")

        # --- liste et validation
        r = await c.get(f"{P}/professeur/seances/{sid}/presences", headers=prof)
        ro = r.json(); ok(ro["total"] == 3 and ro["presents"] == 2, f"liste de classe : {ro['presents']}/{ro['total']} présents")
        r = await c.get(f"{P}/professeur/seances/{sid}/presences", headers=sec)
        ok(r.status_code == 200, "la Section peut consulter la liste")
        r = await c.put(f"{P}/professeur/seances/{sid}/presences", headers=sec, json={"presences": []})
        ok(r.status_code == 403, "la Section ne modifie pas les présences")
        r = await c.get(f"{P}/professeur/seances", headers=prof)
        ok(r.json()[0]["nb_presents"] == 2, "compteur de présents sur la séance")
        r = await c.post(f"{P}/professeur/seances/{sid}/valider", headers=prof, json={"presences": []})
        ok(r.status_code == 200 and r.json() == {"seance_id": sid, "presents": 2, "absents": 1, "total": 3}, "validation : le non-pointé devient absent")
        r = await c.post(f"{P}/etudiant/pointer", headers=etu["c"], json={"code": lance["code_pointage"], **IN})
        ok(r.status_code == 404, "pointage impossible après clôture")
        r = await c.post(f"{P}/professeur/seances/{sid}/valider", headers=prof, json={"presences": []})
        ok(r.status_code == 409, "double validation refusée")

        # --- historique
        h = (await c.get(f"{P}/etudiant/historique", headers=etu["a"])).json()
        ok(h["presents"] == 1 and h["taux_presence"] == 100.0 and h["items"][0]["code_cours"] == "INF101", "historique étudiant présent")
        h = (await c.get(f"{P}/etudiant/historique", headers=etu["c"])).json()
        ok(h["absents"] == 1 and h["taux_presence"] == 0.0, "historique étudiant absent")

        # --- absence automatique du professeur (séance d'hier jamais lancée)
        r = await c.post(f"{P}/seances/generer", headers=sec, json={"date_debut": str(hier), "date_fin": str(hier)})
        ok(r.json()["seances_creees"] == 1, "séance d'hier générée")
        async with SessionLocal() as sess:
            n = await seances.marquer_professeurs_absents(sess)
        ok(n == 1, "professeur marqué absent automatiquement")
        async with SessionLocal() as sess:
            ok(await seances.marquer_professeurs_absents(sess) == 0, "tâche idempotente")

        # --- historique du professeur
        h = (await c.get(f"{P}/professeur/historique", headers=prof)).json()
        ok(h["total"] == 2 and h["non_lancees"] == 1, f"historique : {h['total']} séances dont {h['non_lancees']} non lancée")
        it = next(x for x in h["items"] if x["statut"] == "cloturee")
        ok((it["presents"], it["absents"], it["total"]) == (2, 1, 3) and it["code_cours"] == "INF101", "bilan de la séance clôturée (2 présents, 1 absent)")
        ok((await c.get(f"{P}/professeur/seances/{sid}/qr", headers=prof)).status_code == 409, "plus de QR une fois la séance clôturée")

        # --- clôture automatique d'une séance restée ouverte (séance d'hier rouverte artificiellement)
        from sqlalchemy import select, update
        from app.modules.presence.enums import StatutSeance
        from app.modules.presence.models import Seance
        async with SessionLocal() as sess:
            sid_hier = (await sess.execute(select(Seance.id).where(Seance.date_seance == hier))).scalar_one()
            await sess.execute(update(Seance).where(Seance.id == sid_hier).values(statut=StatutSeance.OUVERTE))
            await sess.commit()
        async with SessionLocal() as sess:
            ok(await seances.cloturer_seances_oubliees(sess) == 1, "séance ouverte oubliée clôturée automatiquement")
        async with SessionLocal() as sess:
            sh = await sess.get(Seance, sid_hier)
            ok(sh.statut == StatutSeance.CLOTUREE and sh.liste_validee is False and sh.cloturee_le is not None, "clôture auto : non validée par le professeur")
            ok(await seances.cloturer_seances_oubliees(sess) == 0, "clôture auto idempotente")

        # --- statistiques & alertes
        st = (await c.get(f"{P}/statistiques", headers=sec)).json()
        cl = st["classes"][0]
        ok(cl["presents"] == 2 and cl["absents"] == 1 and cl["taux_presence"] == 66.7, f"stats classe : {cl['taux_presence']} %")
        ok(st["professeurs_absents"][0]["nom"] == "Paul Kasa" and st["professeurs_absents"][0]["absences"] == 1, "stats professeurs absents")
        types = sorted(a["type"] for a in (await c.get(f"{P}/alertes", headers=sec)).json())
        ok(types == ["pointage_hors_perimetre"] * 3 + ["professeur_absent"], f"alertes section {types}")
        ok((await c.get(f"{P}/statistiques", headers=prof)).status_code == 403, "RBAC : le professeur n'accède pas aux statistiques")
        ok((await c.get(f"{P}/professeur/seances", headers=etu["a"])).status_code == 403, "RBAC : l'étudiant n'accède pas à l'espace professeur")
    await engine.dispose()
    print("\nTOUS LES TESTS PRÉSENCE PASSENT")


if __name__ == "__main__":
    asyncio.run(main())

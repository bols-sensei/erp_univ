"""Test d'intégration : suivi des présences par cours et par étudiant, sans notion de retard (PostgreSQL requis).
Lancer : python -m tests.test_suivi      ATTENTION : réinitialise la base indiquée dans DATABASE_URL."""
import asyncio
import uuid
from datetime import timedelta

import httpx

from app.core import auth_service
from app.core.base import Base, maintenant
from app.core.database import SessionLocal, engine
from app.core.models import RoleCode
from app.core.modules import synchroniser_roles
from app.main import MODULES, app
from app.modules.presence.enums import ModePointage, StatutPresence, StatutSeance
from app.modules.presence.models import PresenceEtudiant, Seance
from app.modules.presence.services.contexte import maintenant_local

P = "/api/presence"


async def main() -> None:
    async with engine.begin() as conn:
        await conn.exec_driver_sql("DROP SCHEMA public CASCADE")
        await conn.exec_driver_sql("CREATE SCHEMA public")
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        await synchroniser_roles(s, MODULES)
        await auth_service.creer_compte_prive(s, email="admin@u.cd", mot_de_passe="Admin1234", nom="Admin", prenom="Root", postnom=None, role=RoleCode.ADMIN)

    def ok(c, m):
        print(("OK   " if c else "FAIL ") + m); assert c, m

    today = maintenant_local().date()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        async def login(email, mdp):
            r = await c.post("/api/auth/login", data={"username": email, "password": mdp})
            return {"Authorization": f"Bearer {r.json()['access_token']}"}

        adm = await login("admin@u.cd", "Admin1234")
        for email, nom in (("sec@u.cd", "Sec"), ("sec2@u.cd", "Autre")):
            await c.post("/api/comptes", headers=adm, json={"email": email, "nom": nom, "prenom": "X", "mot_de_passe": "Section123", "role": "section"})
        sec, sec2 = await login("sec@u.cd", "Section123"), await login("sec2@u.cd", "Section123")
        sections = {}
        for code, h in (("AP", sec), ("RS", sec2)):
            sections[code] = (await c.post(f"{P}/sections", headers=adm, json={"code": code, "nom": f"Section {code}"})).json()
            uid = (await c.get("/api/auth/moi", headers=h)).json()["id"]
            await c.put(f"{P}/sections/{sections[code]['id']}/responsables/{uid}", headers=adm)
        annee = (await c.post(f"{P}/annees", headers=adm, json={"libelle": "2026-2027", "date_debut": str(today - timedelta(days=90)), "date_fin": str(today + timedelta(days=200)),
                 "est_courante": True, "semestres": [{"numero": 1, "date_debut": str(today - timedelta(days=90)), "date_fin": str(today + timedelta(days=60))},
                                                     {"numero": 2, "date_debut": str(today + timedelta(days=61)), "date_fin": str(today + timedelta(days=200))}]})).json()
        sem1 = annee["semestres"][0]["id"]
        classe = (await c.post(f"{P}/classes", headers=sec, json={"section_id": sections["AP"]["id"], "nom": "L2 AP A", "quota_max": 10, "niveau": "L2"})).json()
        profs = {}
        for cle in ("p1", "p2"):
            inv = (await c.post(f"{P}/professeurs", headers=sec, json={"email": f"{cle}@u.cd", "nom": f"Prof{cle}", "prenom": "Paul", "section_id": sections["AP"]["id"]})).json()
            await c.post("/api/auth/activation-professeur", json={"jeton": inv["jeton"], "mot_de_passe": "Prof12345"})
            h = await login(f"{cle}@u.cd", "Prof12345")
            profs[cle] = {"h": h, "id": (await c.get("/api/auth/moi", headers=h)).json()["id"]}
        etu = {}
        for cle, (nom, post, pre) in {"a": ("Mukendi", "Kabongo", "Jean"), "b": ("Ilunga", "Tshibanda", "Marie"), "c": ("Kasa", "Lukusa", "Paul")}.items():
            r = await c.post("/api/auth/inscription-etudiant", json={"mot_de_passe": "Etudiant123", "classe_salle_id": classe["classe_salle_id"], "email": f"{cle}@u.cd", "nom": nom, "postnom": post, "prenom": pre})
            assert r.status_code == 201, r.text
            h = await login(f"{cle}@u.cd", "Etudiant123")
            etu[cle] = {"h": h, "id": (await c.get("/api/auth/moi", headers=h)).json()["id"]}
        async def cours(code, prof):
            r = await c.post(f"{P}/cours", headers=sec, json={"classe_id": classe["id"], "semestre_id": sem1, "code": code, "intitule": f"Cours {code}", "professeur_id": prof["id"],
                              "creneaux": [{"jour_semaine": 1, "heure_debut": "08:00", "heure_fin": "10:00"}]})
            assert r.status_code == 201, r.text
            return r.json()
        c1, c2 = await cours("INF1", profs["p1"]), await cours("INF2", profs["p2"])

        # --- séances clôturées avec présences (le « retard » d'avant compte comme présent)
        P_, A_, E_, R_ = StatutPresence.PRESENT, StatutPresence.ABSENT, StatutPresence.EXCUSE, StatutPresence.RETARD
        async def seance(cours_id, prof_id, jours, statuts):
            async with SessionLocal() as db:
                s = Seance(id=uuid.uuid4(), creneau_id=None, cours_id=uuid.UUID(cours_id), professeur_id=uuid.UUID(prof_id), date_seance=today - timedelta(days=jours),
                           heure_debut_prevue=maintenant_local().time().replace(microsecond=0), heure_fin_prevue=maintenant_local().time().replace(microsecond=0),
                           statut=StatutSeance.CLOTUREE, est_rattrapage=True, liste_validee=True)
                db.add(s); await db.flush()
                for cle, st in statuts.items():
                    db.add(PresenceEtudiant(seance_id=s.id, etudiant_id=uuid.UUID(etu[cle]["id"]), statut=st, mode_pointage=ModePointage.MANUEL, pointe_le=maintenant()))
                await db.commit()
        await seance(c1["id"], profs["p1"]["id"], 1, {"a": A_, "b": P_, "c": A_})
        await seance(c1["id"], profs["p1"]["id"], 2, {"a": A_, "b": R_, "c": E_})
        await seance(c1["id"], profs["p1"]["id"], 3, {"a": P_, "b": P_, "c": P_})
        await seance(c2["id"], profs["p2"]["id"], 4, {"a": A_, "b": P_, "c": P_})

        # --- mes cours : chacun voit son champ d'action
        l1 = (await c.get(f"{P}/suivi/cours", headers=profs["p1"]["h"])).json()
        ok([x["code_cours"] for x in l1] == ["INF1"] and l1[0]["seances"] == 3 and l1[0]["taux_presence"] == 62.5, "professeur 1 : son cours seulement, 3 séances, taux 62,5 % (excusé non compté, ancien retard = présent)")
        l2 = (await c.get(f"{P}/suivi/cours", headers=profs["p2"]["h"])).json()
        ok([x["code_cours"] for x in l2] == ["INF2"], "professeur 2 : son cours seulement")
        ok(sorted(x["code_cours"] for x in (await c.get(f"{P}/suivi/cours", headers=sec)).json()) == ["INF1", "INF2"], "section : tous les cours de ses sections")
        ok((await c.get(f"{P}/suivi/cours", headers=sec2)).json() == [], "une autre section ne voit rien")
        ok((await c.get(f"{P}/suivi/cours", headers=etu["a"]["h"])).status_code == 403, "un étudiant n'a pas accès au suivi")

        # --- étudiants d'un cours, les plus absents d'abord
        r = (await c.get(f"{P}/suivi/cours/{c1['id']}", headers=profs["p1"]["h"])).json()
        noms = [e["nom_complet"].split()[0] for e in r["etudiants"]]
        ok(noms == ["Mukendi", "Kasa", "Ilunga"], "classés par nombre d'absences décroissant")
        a, b, cc = r["etudiants"]
        ok((a["absents"], a["presents"], a["taux_presence"]) == (2, 1, 33.3) and (b["absents"], b["presents"], b["taux_presence"]) == (0, 3, 100.0), "chiffres de l'étudiant le plus absent et du plus assidu")
        ok(cc["excuses"] == 1 and cc["absents"] == 1 and cc["taux_presence"] == 50.0, "un excusé n'est compté ni présent ni absent")
        ok((await c.get(f"{P}/suivi/cours/{c2['id']}", headers=profs["p1"]["h"])).status_code == 404, "un professeur ne voit pas le cours d'un collègue (404)")
        ok((await c.get(f"{P}/suivi/cours/{c1['id']}", headers=sec2)).status_code == 404, "une autre section : 404")
        ok(len((await c.get(f"{P}/suivi/cours/{c1['id']}", headers=sec)).json()["etudiants"]) == 3, "la section voit les étudiants du cours")
        ok((await c.get(f"{P}/suivi/cours/{c1['id']}", headers=profs["p1"]["h"], params={"du": str(today + timedelta(days=1))})).json()["cours"]["seances"] == 0, "période sans séance : 0")
        ok((await c.get(f"{P}/suivi/cours/{c1['id']}", headers=profs["p1"]["h"], params={"du": str(today), "au": str(today - timedelta(days=5))})).status_code == 422, "période inversée refusée")

        # --- fiche d'un étudiant, limitée au champ d'action
        f = (await c.get(f"{P}/suivi/etudiants/{etu['a']['id']}", headers=profs["p1"]["h"])).json()
        ok(f["seances"] == 3 and f["absents"] == 2 and len(f["cours"]) == 1 and len(f["cours"][0]["details"]) == 3, "fiche vue par le professeur 1 : son cours uniquement")
        ok(all(d["statut"] in ("present", "absent", "excuse") for x in f["cours"] for d in x["details"]), "statuts : présent, absent, excusé (jamais retard)")
        fb = (await c.get(f"{P}/suivi/etudiants/{etu['b']['id']}", headers=profs["p1"]["h"])).json()
        ok(fb["cours"][0]["presents"] == 3 and all(d["statut"] == "present" for d in fb["cours"][0]["details"]), "l'ancien retard s'affiche comme présence")
        fs = (await c.get(f"{P}/suivi/etudiants/{etu['a']['id']}", headers=sec)).json()
        ok(fs["seances"] == 4 and fs["absents"] == 3 and len(fs["cours"]) == 2, "fiche vue par la section : tous les cours")
        f2 = (await c.get(f"{P}/suivi/etudiants/{etu['a']['id']}", headers=profs["p2"]["h"])).json()
        ok(f2["seances"] == 1 and f2["absents"] == 1 and f2["cours"][0]["code_cours"] == "INF2", "fiche vue par le professeur 2 : son cours uniquement")
        ok((await c.get(f"{P}/suivi/etudiants/{etu['a']['id']}", headers=sec2)).status_code == 404, "fiche : autre section = 404")
        ok((await c.get(f"{P}/suivi/etudiants/{etu['a']['id']}", headers=etu["b"]["h"])).status_code == 403, "fiche : interdite aux étudiants")
        ok((await c.get(f"{P}/suivi/etudiants/{uuid.uuid4()}", headers=sec)).status_code == 404, "étudiant inconnu : 404")

        # --- remplacement : le remplaçant voit les séances qu'il a assurées, pas le reste du cours
        await seance(c1["id"], profs["p2"]["id"], 5, {"a": P_, "b": A_, "c": P_})
        l2 = (await c.get(f"{P}/suivi/cours", headers=profs["p2"]["h"])).json()
        c1_p2 = next(x for x in l2 if x["code_cours"] == "INF1")
        ok(c1_p2["seances"] == 1 and c1_p2["taux_presence"] == 66.7, "remplaçant : seulement la séance qu'il a assurée")
        ok(next(x for x in (await c.get(f"{P}/suivi/cours", headers=profs["p1"]["h"])).json() if x["code_cours"] == "INF1")["seances"] == 4, "le responsable du cours voit toutes les séances")

        # --- statistiques de la section : plus de retard
        st = (await c.get(f"{P}/statistiques", headers=sec)).json()
        ok(all("retards" not in k for k in st["classes"][0]) and st["classes"][0]["presents"] >= 1, "statistiques : plus de rubrique retard")
        rp = (await c.get(f"{P}/rapports/absences", headers=sec, params={"seuil": 1})).json()
        ok(all("retards" not in l for l in rp["lignes"]), "rapport d'absences : plus de rubrique retard")
    print("\nTous les tests du suivi des présences passent.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

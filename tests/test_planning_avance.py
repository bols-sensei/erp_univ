"""Test d'intégration : planning avancé, annonces, notifications, rapports, suivi en direct (PostgreSQL requis).
Lancer : python -m tests.test_planning_avance      ATTENTION : réinitialise la base indiquée dans DATABASE_URL."""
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

    today = maintenant_local().date(); demain = today + timedelta(days=1)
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
        for cle, email in (("p1", "p1@u.cd"), ("p2", "p2@u.cd")):
            inv = (await c.post(f"{P}/professeurs", headers=sec, json={"email": email, "nom": f"Prof{cle}", "prenom": "Paul", "section_id": sections["AP"]["id"]})).json()
            await c.post("/api/auth/activation-professeur", json={"jeton": inv["jeton"], "mot_de_passe": "Prof12345"})
            h = await login(email, "Prof12345")
            profs[cle] = {"h": h, "id": (await c.get("/api/auth/moi", headers=h)).json()["id"]}
        etu = {}
        for cle, (nom, post, pre) in {"a": ("Mukendi", "Kabongo", "Jean"), "b": ("Ilunga", "Tshibanda", "Marie")}.items():
            r = await c.post("/api/auth/inscription-etudiant", json={"mot_de_passe": "Etudiant123", "classe_salle_id": classe["classe_salle_id"], "email": f"{cle}@u.cd", "nom": nom, "postnom": post, "prenom": pre})
            assert r.status_code == 201
            h = await login(f"{cle}@u.cd", "Etudiant123")
            etu[cle] = {"h": h, "id": (await c.get("/api/auth/moi", headers=h)).json()["id"]}

        # --- deux cours demain, même classe, horaires qui se chevauchent (11h-13h chevauche 10h-12h)
        jour = demain.isoweekday()
        async def cours(code, prof, debut, fin):
            r = await c.post(f"{P}/cours", headers=sec, json={"classe_id": classe["id"], "semestre_id": sem1, "code": code, "intitule": f"Cours {code}", "professeur_id": prof["id"],
                              "creneaux": [{"jour_semaine": jour, "heure_debut": debut, "heure_fin": fin}]})
            assert r.status_code == 201, r.text
            return r.json()
        c1, c2 = await cours("INF1", profs["p1"], "10:00", "12:00"), await cours("INF2", profs["p2"], "11:00", "13:00")
        q = {"du": str(demain), "au": str(demain)}
        liste = (await c.get(f"{P}/planning/seances", headers=sec, params=q)).json()
        ok(len(liste) == 2 and all(s["en_conflit"] for s in liste), "deux séances générées, signalées en conflit (même classe)")
        s1 = next(s for s in liste if s["code_cours"] == "INF1"); s2 = next(s for s in liste if s["code_cours"] == "INF2")
        cf = (await c.get(f"{P}/planning/conflits", headers=sec, params=q)).json()
        ok(len(cf) == 1 and cf[0]["raison"] == "classe", "liste des conflits : une paire (classe)")

        # --- cloisonnement
        ok((await c.get(f"{P}/planning/seances", headers=sec2, params=q)).json() == [], "une autre section ne voit pas ces séances")
        ok((await c.post(f"{P}/planning/seances/{s1['id']}/annuler", headers=sec2, json={"motif": "test"})).status_code == 404, "une autre section ne peut pas annuler (404)")
        ok((await c.post(f"{P}/planning/seances/{s1['id']}/annuler", headers=profs["p1"]["h"], json={"motif": "test"})).status_code == 403, "un professeur ne peut pas annuler (403)")

        # --- annulation
        r = await c.post(f"{P}/planning/seances/{s2['id']}/annuler", headers=sec, json={"motif": "Professeur absent"})
        ok(r.status_code == 200 and r.json()["statut"] == "annulee" and r.json()["motif_annulation"] == "Professeur absent", "séance annulée avec motif")
        ok((await c.post(f"{P}/planning/seances/{s2['id']}/annuler", headers=sec, json={"motif": "encore"})).status_code == 409, "double annulation refusée")
        ok((await c.get(f"{P}/planning/conflits", headers=sec, params=q)).json() == [], "une séance annulée ne crée plus de conflit")
        notifs = (await c.get("/api/notifications", headers=etu["a"]["h"])).json()
        ok(notifs["non_lues"] >= 1 and any(n["type"] == "seance_annulee" for n in notifs["items"]), "l'étudiant est notifié de l'annulation")
        ok(any(n["type"] == "seance_annulee" for n in (await c.get("/api/notifications", headers=profs["p2"]["h"])).json()["items"]), "le professeur est notifié")
        ag = (await c.get(f"{P}/etudiant/agenda", headers=etu["a"]["h"])).json()
        ok(any(x["statut"] == "annulee" and x["code_cours"] == "INF2" for x in ag), "l'agenda de l'étudiant montre la séance annulée")
        ok(all(x["statut"] != "annulee" for x in (await c.get(f"{P}/professeur/seances", headers=profs["p1"]["h"], params={"jour": str(demain)})).json()), "séances du professeur 1 non touchées")

        # --- remplacement
        r = await c.post(f"{P}/planning/seances/{s1['id']}/remplacer", headers=sec, json={"professeur_id": profs["p1"]["id"]})
        ok(r.status_code == 409, "remplacer par le professeur déjà en place refusé")
        r = await c.post(f"{P}/planning/seances/{s1['id']}/remplacer", headers=sec, json={"professeur_id": (await c.get("/api/auth/moi", headers=adm)).json()["id"]})
        ok(r.status_code == 422, "remplaçant hors section refusé")
        r = await c.post(f"{P}/planning/seances/{s1['id']}/remplacer", headers=sec, json={"professeur_id": profs["p2"]["id"]})
        ok(r.status_code == 200 and r.json()["professeur_id"] == profs["p2"]["id"] and r.json()["titulaire_nom"], "remplaçant désigné (titulaire conservé)")
        ok(any(x["id"] == s1["id"] for x in (await c.get(f"{P}/professeur/seances", headers=profs["p2"]["h"], params={"jour": str(demain)})).json()), "la séance apparaît chez le remplaçant")
        ok(not any(x["id"] == s1["id"] for x in (await c.get(f"{P}/professeur/seances", headers=profs["p1"]["h"], params={"jour": str(demain)})).json()), "et disparaît chez le titulaire")
        r = await c.post(f"{P}/planning/seances/{s1['id']}/remplacer", headers=sec, json={"professeur_id": profs["p1"]["id"]})
        ok(r.status_code == 200 and r.json()["titulaire_nom"] is None, "retour du titulaire : plus de remplacement")

        # --- rattrapage
        base = {"cours_id": c2["id"], "date_seance": str(demain), "heure_debut": "10:30", "heure_fin": "11:30", "seance_origine_id": s2["id"]}
        r = await c.post(f"{P}/planning/rattrapages", headers=sec, json=base)
        ok(r.status_code == 409 and r.json()["detail"].startswith("Conflit"), "rattrapage en conflit refusé")
        r = await c.post(f"{P}/planning/rattrapages", headers=sec, json={**base, "forcer": True})
        ok(r.status_code == 201 and r.json()["est_rattrapage"] and r.json()["statut"] == "planifiee", "rattrapage forcé créé")
        ok((await c.post(f"{P}/planning/rattrapages", headers=sec, json={**base, "date_seance": str(today - timedelta(days=1))})).status_code == 422, "rattrapage dans le passé refusé")
        ok((await c.post(f"{P}/planning/rattrapages", headers=sec, json={**base, "date_seance": str(today + timedelta(days=100))})).status_code == 422, "rattrapage hors semestre refusé")
        ok((await c.post(f"{P}/planning/rattrapages", headers=sec, json={**base, "seance_origine_id": s1["id"], "date_seance": str(today + timedelta(days=5)), "heure_debut": "14:00", "heure_fin": "15:00"})).status_code == 422, "séance d'origine non annulée refusée")
        ok((await c.post(f"{P}/planning/rattrapages", headers=sec2, json=base)).status_code == 404, "rattrapage hors périmètre (404)")
        nx = (await c.get(f"{P}/etudiant/prochain-cours", headers=etu["a"]["h"])).json()
        ok(nx is not None, "l'étudiant a un prochain cours")

        # --- annonces
        r = await c.post(f"{P}/annonces", headers=sec, json={"section_id": sections["AP"]["id"], "classe_id": classe["id"], "cible": "etudiants", "titre": "Examen reporté", "message": "L'examen est reporté à lundi."})
        ok(r.status_code == 201 and r.json()["nb_destinataires"] == 2, "annonce publiée : 2 étudiants prévenus")
        ok(len((await c.get(f"{P}/annonces", headers=etu["a"]["h"])).json()) == 1, "l'étudiant lit l'annonce")
        ok((await c.get(f"{P}/annonces", headers=profs["p1"]["h"])).json() == [], "le professeur ne voit pas une annonce réservée aux étudiants")
        ok(len((await c.get(f"{P}/annonces", headers=sec)).json()) == 1 and (await c.get(f"{P}/annonces", headers=sec2)).json() == [], "la section voit les siennes seulement")
        ok((await c.post(f"{P}/annonces", headers=sec2, json={"section_id": sections["AP"]["id"], "titre": "Intrus", "message": "pirate"})).status_code == 404, "publier dans une autre section refusé")
        ok((await c.post(f"{P}/annonces", headers=etu["a"]["h"], json={"section_id": sections["AP"]["id"], "titre": "Intrus", "message": "pirate"})).status_code == 403, "un étudiant ne publie pas")

        # --- notifications
        n = (await c.get("/api/notifications", headers=etu["a"]["h"])).json()
        ok(n["non_lues"] >= 2, "l'étudiant a des notifications non lues")
        ok((await c.post(f"/api/notifications/{n['items'][0]['id']}/lue", headers=etu["a"]["h"])).status_code == 200, "une notification marquée lue")
        ok((await c.post(f"/api/notifications/{n['items'][0]['id']}/lue", headers=etu["b"]["h"])).status_code == 404, "pas la notification d'un autre")
        ok((await c.post("/api/notifications/lues", headers=etu["a"]["h"])).status_code == 204 and (await c.get("/api/notifications/compte", headers=etu["a"]["h"])).json()["non_lues"] == 0, "tout marquer comme lu")

        # --- rapports : 3 séances clôturées, a absent 3 fois, b absent 1 fois
        async with SessionLocal() as db:
            for i in range(3):
                sid = uuid.uuid4()
                db.add(Seance(id=sid, creneau_id=None, cours_id=uuid.UUID(c1["id"]), professeur_id=uuid.UUID(profs["p1"]["id"]), date_seance=today - timedelta(days=i + 1),
                              heure_debut_prevue=maintenant_local().time().replace(microsecond=0), heure_fin_prevue=maintenant_local().time().replace(microsecond=0),
                              statut=StatutSeance.CLOTUREE, est_rattrapage=True, liste_validee=True))
                await db.flush()
                for cle, absent in (("a", True), ("b", i == 0)):
                    db.add(PresenceEtudiant(seance_id=sid, etudiant_id=uuid.UUID(etu[cle]["id"]), statut=StatutPresence.ABSENT if absent else StatutPresence.PRESENT,
                                            mode_pointage=ModePointage.MANUEL, pointe_le=maintenant()))
            await db.commit()
        rp = (await c.get(f"{P}/rapports/absences", headers=sec, params={"seuil": 3})).json()
        ok(rp["total_etudiants"] == 2 and len(rp["lignes"]) == 1 and rp["lignes"][0]["absents"] == 3, "rapport : seul l'étudiant a dépasse le seuil de 3")
        ok(len((await c.get(f"{P}/rapports/absences", headers=sec, params={"seuil": 1})).json()["lignes"]) == 2, "seuil 1 : les deux étudiants")
        ok((await c.get(f"{P}/rapports/absences", headers=sec, params={"seuil": 1, "du": str(today + timedelta(days=5)), "au": str(today + timedelta(days=9))})).json()["lignes"] == [], "période sans séance clôturée : vide")
        ok((await c.get(f"{P}/rapports/absences", headers=sec2, params={"seuil": 1})).json()["lignes"] == [], "rapport cloisonné par section")
        x = await c.get(f"{P}/rapports/absences/export", headers=sec, params={"seuil": 1, "format": "xlsx"})
        ok(x.status_code == 200 and x.content[:2] == b"PK" and "spreadsheetml" in x.headers["content-type"] and ".xlsx" in x.headers["content-disposition"], "export Excel")
        x = await c.get(f"{P}/rapports/absences/export", headers=sec, params={"seuil": 1, "format": "pdf"})
        ok(x.status_code == 200 and x.content[:4] == b"%PDF", "export PDF")
        ok((await c.get(f"{P}/rapports/absences", headers=etu["a"]["h"])).status_code == 403, "rapports interdits aux étudiants")

        # --- suivi en direct : une séance ouverte apparaît avec ses compteurs
        async with SessionLocal() as db:
            ouverte = Seance(creneau_id=None, cours_id=uuid.UUID(c1["id"]), professeur_id=uuid.UUID(profs["p1"]["id"]), date_seance=today, heure_debut_prevue=maintenant_local().time().replace(microsecond=0),
                             heure_fin_prevue=maintenant_local().time().replace(microsecond=0), statut=StatutSeance.OUVERTE, est_rattrapage=True, ouverte_le=maintenant())
            db.add(ouverte); await db.flush()
            db.add(PresenceEtudiant(seance_id=ouverte.id, etudiant_id=uuid.UUID(etu["a"]["id"]), statut=StatutPresence.PRESENT, mode_pointage=ModePointage.CODE, pointe_le=maintenant()))
            await db.commit()
        d = (await c.get(f"{P}/direct", headers=sec)).json()
        ok(len(d["en_cours"]) == 1 and d["en_cours"][0]["presents"] == 1 and d["en_cours"][0]["attendus"] == 2, "suivi en direct : 1 présent sur 2 attendus")
        ok((await c.get(f"{P}/direct", headers=sec2)).json()["en_cours"] == [], "suivi en direct cloisonné")
    print("\nTous les tests du planning avancé passent.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

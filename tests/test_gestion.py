"""Séparation Admin/Section et cloisonnement par section (PostgreSQL requis). Réinitialise la base !
Lancer : python -m tests.test_gestion"""
import asyncio
from datetime import date, timedelta
from io import BytesIO

import httpx
from openpyxl import Workbook

from app.core import auth_service
from app.core.base import Base
from app.core.database import SessionLocal, engine
from app.core.models import RoleCode
from app.core.modules import synchroniser_roles
from app.main import MODULES, app


def xlsx(entetes, lignes) -> bytes:
    wb = Workbook(); ws = wb.active; ws.append(entetes)
    for l in lignes:
        ws.append(l)
    b = BytesIO(); wb.save(b); return b.getvalue()


async def main() -> None:
    async with engine.begin() as conn:
        await conn.exec_driver_sql("DROP SCHEMA public CASCADE"); await conn.exec_driver_sql("CREATE SCHEMA public")
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        await synchroniser_roles(s, MODULES)
        await auth_service.creer_compte_prive(s, email="admin@u.cd", mot_de_passe="Admin1234", nom="Admin", prenom="Root", postnom=None, role=RoleCode.ADMIN)

    def ok(c, m):
        print(("OK   " if c else "FAIL ") + m); assert c, m

    today = date.today()
    d = lambda n: str(today + timedelta(days=n))
    P = "/api/presence"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        async def login(email, mdp):
            r = await c.post("/api/auth/login", data={"username": email, "password": mdp})
            return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json().get("refresh_token")
        adm, _ = await login("admin@u.cd", "Admin1234")

        # ============ mise en place : 2 sections, 2 responsables, 1 année
        ids = {}
        for k, nom in (("a", "Alpha"), ("b", "Beta")):
            r = await c.post("/api/comptes", headers=adm, json={"email": f"sec{k}@u.cd", "nom": nom, "prenom": "Resp", "mot_de_passe": "Section123", "role": "section"})
            ids[k] = r.json()["id"]
        secA, refreshA = await login("seca@u.cd", "Section123"); secB, _ = await login("secb@u.cd", "Section123")
        ap = (await c.post(f"{P}/sections", headers=adm, json={"code": "AP", "nom": "Analyse"})).json()
        rs = (await c.post(f"{P}/sections", headers=adm, json={"code": "RESEAU", "nom": "Réseau"})).json()
        await c.put(f"{P}/sections/{ap['id']}/responsables/{ids['a']}", headers=adm)
        await c.put(f"{P}/sections/{rs['id']}/responsables/{ids['b']}", headers=adm)
        a2 = (await c.post(f"{P}/annees", headers=adm, json={"libelle": "2026-2027", "date_debut": d(-60), "date_fin": d(300), "est_courante": True,
              "semestres": [{"numero": 1, "date_debut": d(-60), "date_fin": d(100)}, {"numero": 2, "date_debut": d(101), "date_fin": d(300)}]})).json()
        sem1 = next(s for s in a2["semestres"] if s["numero"] == 1)["id"]

        # ============ rôles STRICTS : aucun passe-partout
        ok((await c.post(f"{P}/sections", headers=secA, json={"code": "X", "nom": "x"})).status_code == 403, "la section ne crée pas de section")
        ok((await c.post(f"{P}/annees", headers=secA, json={"libelle": "2027-2028", "date_debut": d(0), "date_fin": d(9)})).status_code == 403, "la section ne crée pas d'année")
        ok((await c.get("/api/comptes", headers=secA)).status_code == 403, "la section n'accède pas à la gestion des comptes")
        ok((await c.get("/api/admin/parametres", headers=secA)).status_code == 403, "la section n'accède pas à la console admin")
        ok((await c.get("/api/admin/journal", headers=secA)).status_code == 403, "ni au journal d'audit")
        ok((await c.post(f"{P}/classes", headers=adm, json={"section_id": ap["id"], "nom": "L2 AP A", "quota_max": 5, "niveau": "L2"})).status_code == 403, "l'admin ne crée pas de classe (pédagogie)")
        ok((await c.post("/api/comptes", headers=secA, json={"email": "x@u.cd", "nom": "a", "prenom": "b", "mot_de_passe": "Abcdefg123", "role": "section"})).status_code == 403, "la section ne crée pas de compte")

        # ============ sections visibles
        la = (await c.get(f"{P}/sections", headers=secA)).json(); lb = (await c.get(f"{P}/sections", headers=secB)).json(); ladm = (await c.get(f"{P}/sections", headers=adm)).json()
        ok([s["code"] for s in la] == ["AP"] and [s["code"] for s in lb] == ["RESEAU"] and len(ladm) == 2, "chaque section ne voit que la sienne ; l'admin voit tout")

        # ============ classes
        cA = (await c.post(f"{P}/classes", headers=secA, json={"section_id": ap["id"], "nom": "L2 AP A", "quota_max": 2, "niveau": "L2"})).json()
        cB = (await c.post(f"{P}/classes", headers=secB, json={"section_id": rs["id"], "nom": "L1 RES A", "quota_max": 5, "niveau": "L1"})).json()
        ok((await c.post(f"{P}/classes", headers=secA, json={"section_id": rs["id"], "nom": "Intrus", "quota_max": 5, "niveau": "L1"})).status_code == 404, "pas de classe dans la section d'un autre")
        ok([x["nom"] for x in (await c.get(f"{P}/classes", headers=secA)).json()] == ["L2 AP A"], "section A ne voit que ses classes")
        ok(len((await c.get(f"{P}/classes", headers=adm)).json()) == 2, "l'admin voit toutes les classes")
        ok((await c.patch(f"/api/classes/{cA['classe_salle_id']}/quota", headers=secA, json={"quota_max": 3})).json()["quota_max"] == 3, "section A modifie le quota de sa classe")
        ok((await c.patch(f"/api/classes/{cB['classe_salle_id']}/quota", headers=secA, json={"quota_max": 99})).status_code == 404, "section A ne modifie pas le quota de la classe de B")
        ok((await c.patch(f"/api/classes/{cA['classe_salle_id']}/quota", headers=adm, json={"quota_max": 99})).status_code == 403, "l'admin ne modifie pas les quotas")

        # ============ étudiants et alertes cloisonnés
        async def inscrire(email, nom, post, pre, classe):
            return await c.post("/api/auth/inscription-etudiant", json={"email": email, "nom": nom, "postnom": post, "prenom": pre, "mot_de_passe": "Etudiant123", "classe_salle_id": classe["classe_salle_id"]})
        await inscrire("e1@u.cd", "Mukendi", "Kabongo", "Jean", cA); await inscrire("e2@u.cd", "Ilunga", "Tshibanda", "Marie", cA)
        r = await inscrire("e3@u.cd", "Inconnu", "Zz", "Yy", cB)
        e3 = r.json()["utilisateur"]["id"]
        ok((await c.get("/api/etudiants", headers=secA)).json()["total"] == 2, "section A : 2 étudiants")
        ok((await c.get("/api/etudiants", headers=secB)).json()["total"] == 1, "section B : 1 étudiant")
        ok((await c.get("/api/etudiants", headers=adm)).json()["total"] == 3, "admin : 3 étudiants (lecture)")
        ok((await c.post(f"/api/etudiants/{e3}/verifier", headers=secA)).status_code == 404, "A ne confirme pas l'identité d'un étudiant de B")
        ok((await c.post(f"/api/etudiants/{e3}/verifier", headers=adm)).status_code == 403, "l'admin ne confirme pas d'identité")
        al_a = (await c.get("/api/alertes", headers=secA)).json(); al_b = (await c.get("/api/alertes", headers=secB)).json()
        ok(al_a == [] and [a["type"] for a in al_b] == ["NOM_INCOHERENT"], "l'alerte d'inscription n'est visible que de la section B")
        ok(len((await c.get("/api/alertes", headers=adm)).json()) == 1, "l'admin voit l'alerte (lecture)")
        ok((await c.post(f"/api/alertes/{al_b[0]['id']}/resoudre", headers=secA)).status_code == 404, "A ne résout pas l'alerte de B")
        ok((await c.post(f"/api/etudiants/{e3}/verifier", headers=secB)).status_code == 200, "B confirme son étudiant")

        # ============ professeurs
        inv = await c.post(f"{P}/professeurs", headers=secA, json={"email": "prof@u.cd", "nom": "Kasa", "prenom": "Paul", "section_id": ap["id"]})
        ok(inv.status_code == 201, "A invite un professeur dans sa section")
        ok((await c.post(f"{P}/professeurs", headers=secA, json={"email": "p2@u.cd", "nom": "K", "prenom": "P", "section_id": rs["id"]})).status_code == 404, "A n'invite pas dans la section de B")
        ok((await c.post(f"{P}/professeurs", headers=adm, json={"email": "p3@u.cd", "nom": "K", "prenom": "P", "section_id": ap["id"]})).status_code == 403, "l'admin invite via le noyau, pas via la section")
        pa = (await c.get(f"{P}/professeurs", headers=secA)).json(); pb = (await c.get(f"{P}/professeurs", headers=secB)).json()
        prof_id = pa["items"][0]["id"]
        ok(pa["total"] == 1 and pa["items"][0]["statut"] == "en_attente" and pb["total"] == 0, "le professeur n'est visible que de la section A")
        ok((await c.post(f"{P}/professeurs/{prof_id}/renvoyer-invitation", headers=secB)).status_code == 404, "B ne renvoie pas l'invitation du professeur de A")
        r = await c.post(f"{P}/professeurs/{prof_id}/renvoyer-invitation", headers=secA)
        ok(r.status_code == 201, "A renvoie l'invitation")
        ok((await c.post("/api/auth/activation-professeur", json={"jeton": inv.json()["jeton"], "mot_de_passe": "Prof12345"})).status_code == 410, "ancien lien invalide")
        ok((await c.post("/api/auth/activation-professeur", json={"jeton": r.json()["jeton"], "mot_de_passe": "Prof12345"})).status_code == 200, "professeur activé")
        prof, prof_refresh = await login("prof@u.cd", "Prof12345")
        ok((await c.put(f"{P}/professeurs/{prof_id}/sections/{rs['id']}", headers=secB, json={})).status_code == 404, "B ne peut pas s'accaparer le professeur de A")
        ok((await c.put(f"{P}/professeurs/{prof_id}/sections/{rs['id']}", headers=secA, json={})).status_code == 404, "A ne l'affecte pas à la section de B")
        r = await c.put(f"{P}/professeurs/{prof_id}/sections/{rs['id']}", headers=adm, json={"couleur": "#9333ea"})
        ok(r.status_code == 200 and r.json()["couleur"] == "#9333EA", "l'admin affecte le professeur à une 2e section")
        ok((await c.get(f"{P}/professeurs", headers=secB)).json()["total"] == 1, "B voit désormais ce professeur")
        ok(len((await c.get(f"{P}/professeurs/affectations", headers=secA)).json()) == 1, "A ne voit que l'affectation de sa section")
        ok((await c.patch(f"/api/comptes/{prof_id}/actif", headers=secA, json={"est_actif": False})).status_code == 403, "la section ne désactive pas un compte (admin)")
        ok((await c.patch(f"/api/comptes/{prof_id}/actif", headers=adm, json={"est_actif": False})).json()["statut"] == "desactive", "l'admin désactive le compte")
        ok((await c.get("/api/auth/moi", headers=prof)).status_code == 401, "accès coupé immédiatement")
        ok((await c.post("/api/auth/refresh", json={"refresh_token": prof_refresh})).status_code == 401, "refresh tokens révoqués")
        ok((await c.patch(f"/api/comptes/{prof_id}/actif", headers=adm, json={"est_actif": True})).json()["statut"] == "actif", "compte réactivé")

        # ============ cours
        corps = {"classe_id": cA["id"], "semestre_id": sem1, "professeur_id": prof_id, "code": "inf201", "intitule": "Bases de données",
                 "creneaux": [{"jour_semaine": 2, "heure_debut": "08:00", "heure_fin": "10:00"}, {"jour_semaine": 4, "heure_debut": "10:00", "heure_fin": "12:00"}]}
        ok((await c.post(f"{P}/cours", headers=secB, json=corps)).status_code == 404, "B ne crée pas de cours dans la classe de A")
        ok((await c.post(f"{P}/cours", headers=adm, json=corps)).status_code == 403, "l'admin ne crée pas de cours")
        r = await c.post(f"{P}/cours", headers=secA, json=corps)
        cours = r.json(); ok(r.status_code == 201 and cours["code"] == "INF201" and len(cours["creneaux"]) == 2, "A crée un cours")
        ok((await c.post(f"{P}/cours", headers=secA, json=corps)).status_code == 409, "code de cours unique")
        r = await c.post(f"{P}/cours", headers=secA, json={**corps, "code": "Z", "creneaux": [corps["creneaux"][0], corps["creneaux"][0]]})
        ok(r.status_code == 422 and "même heure" in r.text, "créneaux en double refusés")
        ok((await c.get(f"{P}/cours", headers=secB)).json() == [] and len((await c.get(f"{P}/cours", headers=secA)).json()) == 1, "les cours sont cloisonnés")
        ok((await c.delete(f"{P}/cours/{cours['id']}", headers=secB)).status_code == 404, "B ne supprime pas le cours de A")
        ok((await c.delete(f"{P}/cours/{cours['id']}", headers=secA)).status_code == 204, "A supprime son cours")
        fichier = xlsx(["Code du cours", "Intitulé", "Professeur (e-mail)", "Jour", "Début", "Fin"], [["INF1", "X", "prof@u.cd", "lundi", "08:00", "09:00"]])
        ok((await c.post(f"{P}/import-planning", headers=secB, data={"classe_salle_id": cA["classe_salle_id"], "semestre": "1"}, files={"fichier": ("p.xlsx", fichier)})).status_code == 404, "B n'importe pas de planning dans la classe de A")
        ok((await c.post(f"{P}/import-planning", headers=secA, data={"classe_salle_id": cA["classe_salle_id"], "semestre": "1"}, files={"fichier": ("p.xlsx", fichier)})).json()["nb_lignes_ok"] == 1, "A importe dans sa classe")

        # ============ base des étudiants
        ok((await c.post(f"{P}/references", headers=secA, json={"nom": "Tshimanga", "postnom": "Mwamba", "prenom": "Aline", "section_id": ap["id"]})).status_code == 201, "A ajoute à sa base")
        ok((await c.post(f"{P}/references", headers=secA, json={"nom": "X", "prenom": "Y"})).status_code == 422, "une section doit indiquer sa section")
        ok((await c.post(f"{P}/references", headers=secA, json={"nom": "X", "prenom": "Y", "section_id": rs["id"]})).status_code == 422, "A n'écrit pas dans la base de B")
        r = await c.post(f"{P}/references/import", headers=secB, data={"section_id": rs["id"]}, files={"fichier": ("e.xlsx", xlsx(["Nom", "Post-nom", "Prénom", "Matricule"], [["Kabeya", "Ngoy", "Sarah", "M-2"]]))})
        ok(r.json()["ajoutes"] == 1, "B importe dans sa base")
        ok((await c.post(f"{P}/references", headers=adm, json={"nom": "Global", "prenom": "Etu"})).status_code == 201, "l'admin alimente la base globale")
        la, lb, ladm = [(await c.get(f"{P}/references", headers=h)).json() for h in (secA, secB, adm)]
        ok(la["total"] == 1 and lb["total"] == 1 and ladm["total"] == 3, "les références sont cloisonnées (admin : tout)")
        ok((await c.delete(f"{P}/references/{la['items'][0]['id']}", headers=secB)).status_code == 404, "B ne supprime pas la référence de A")
        ok((await inscrire("e4@u.cd", "Kabeya", "Ngoy", "Sarah", cA)).json()["identite_verifiee"] is True, "vérification d'identité : toutes les bases comptent")

        # ============ console administrateur
        prm = (await c.get("/api/admin/parametres", headers=adm)).json()
        ok(prm["gps_rayon_metres"] == 150 and "retard_minutes" not in prm, "paramètres par défaut (plus de retard)")
        r = await c.put("/api/admin/parametres", headers=adm, json={"gps_latitude": -4.2, "gps_longitude": 15.3, "gps_rayon_metres": 300})
        ok(r.status_code == 200 and r.json()["gps_rayon_metres"] == 300 and r.json()["gps_latitude"] == -4.2, "périmètre GPS modifié")
        ok((await c.put("/api/admin/parametres", headers=adm, json={"gps_rayon_metres": 1})).status_code == 422, "rayon invalide refusé")
        ok((await c.put("/api/admin/parametres", headers=adm, json={})).status_code == 422, "aucune modification refusée")
        ok((await c.get("/api/admin/parametres", headers=adm)).json()["gps_longitude"] == 15.3, "paramètres persistés")
        j = (await c.get("/api/admin/journal", headers=adm, params={"limit": 200})).json()
        actions = {x["action"] for x in j["items"]}
        ok({"compte.cree", "section.creee", "responsable.ajoute", "annee.creee", "classe.creee", "professeur.invite", "professeur.affecte", "compte.desactive", "parametres.modifies", "cours.cree"} <= actions, f"journal d'audit complet ({len(actions)} types d'actions)")
        ok(all(x["acteur_nom"] for x in j["items"]), "chaque entrée nomme son acteur")
        ok((await c.get("/api/admin/journal", headers=adm, params={"action": "compte."})).json()["total"] >= 3, "filtre par préfixe d'action")
        ss = (await c.get("/api/admin/sessions", headers=adm)).json()
        ok(any(x["email"] == "seca@u.cd" for x in ss), f"sessions actives listées ({len(ss)})")
        sess_a = next(x for x in ss if x["email"] == "seca@u.cd")
        ok((await c.delete(f"/api/admin/sessions/{sess_a['id']}", headers=adm)).status_code == 204, "l'admin révoque une session")
        ok((await c.post("/api/auth/refresh", json={"refresh_token": refreshA})).status_code == 401, "le refresh token de la session révoquée ne marche plus")
        ap_ = (await c.get("/api/admin/apercu", headers=adm)).json()
        ok(ap_["comptes"]["section"] == 2 and ap_["comptes"]["etudiant"] >= 4 and ap_["base_ms"] >= 0, f"aperçu système : {ap_['comptes']}")
        ok((await c.post(f"/api/comptes/{ids['a']}/mot-de-passe", headers=secA, json={"mot_de_passe": "Nouveau1234"})).status_code == 403, "réinitialisation de mot de passe réservée à l'admin")
        ok((await c.post(f"/api/comptes/{ids['a']}/mot-de-passe", headers=adm, json={"mot_de_passe": "Nouveau1234"})).status_code == 204, "mot de passe réinitialisé par l'admin")
        ok((await c.patch(f"/api/comptes/{(await c.get('/api/auth/moi', headers=adm)).json()['id']}/actif", headers=adm, json={"est_actif": False})).status_code == 400, "l'admin ne se désactive pas lui-même")
    await engine.dispose()
    print("\nTOUS LES TESTS SÉPARATION ET CLOISONNEMENT PASSENT")


if __name__ == "__main__":
    asyncio.run(main())

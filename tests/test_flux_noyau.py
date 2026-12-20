"""Test d'intégration du noyau (nécessite un PostgreSQL accessible via DATABASE_URL).

Lancer :  python -m tests.test_flux_noyau
"""
import asyncio
import uuid

import httpx
from sqlalchemy import insert, select, text, update

from app.core.base import Base
from app.core.database import SessionLocal, engine
from app.main import MODULES, app
from app.core.models import AlerteInscription, ClasseSalle, RefreshToken, perimetres_utilisateur
from app.core.modules import synchroniser_roles


async def main() -> None:
    async with engine.begin() as conn:
        await conn.exec_driver_sql("DROP SCHEMA public CASCADE")  # repart d'un schéma vierge
        await conn.exec_driver_sql("CREATE SCHEMA public")
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        await synchroniser_roles(s, MODULES)

    from app.core import auth_service
    from app.core.models import RoleCode
    async with SessionLocal() as s:
        await auth_service.creer_compte_prive(s, email="admin@u.cd", mot_de_passe="Admin1234", nom="Admin",
                                              prenom="Root", postnom=None, role=RoleCode.ADMIN)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        def ok(cond, msg):
            print(("OK   " if cond else "FAIL ") + msg)
            assert cond, msg

        # --- login admin + compte section
        r = await c.post("/api/auth/login", data={"username": "admin@u.cd", "password": "Admin1234"})
        ok(r.status_code == 200 and r.json()["expires_in"] == 900, "login admin")
        adm = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = await c.post("/api/auth/login", data={"username": "admin@u.cd", "password": "mauvais123"})
        ok(r.status_code == 401, "mauvais mot de passe → 401")
        r = await c.post("/api/comptes", headers=adm, json={"email": "sec@u.cd", "nom": "Sec", "prenom": "Tion",
                          "mot_de_passe": "Section123", "role": "section"})
        ok(r.status_code == 201, "admin crée un compte section")
        r = await c.post("/api/auth/login", data={"username": "sec@u.cd", "password": "Section123"})
        sec = {"Authorization": f"Bearer {r.json()['access_token']}"}

        # --- limitation des tentatives : 5 échecs sur un email → blocage, même avec le bon mot de passe
        for _ in range(5):
            r = await c.post("/api/auth/login", data={"username": "sec@u.cd", "password": "faux-mot-de-passe"})
            assert r.status_code == 401
        r = await c.post("/api/auth/login", data={"username": "sec@u.cd", "password": "Section123"})
        ok(r.status_code == 429 and "Retry-After" in r.headers, "5 échecs → compte bloqué (429), même avec le bon mot de passe")
        r = await c.post("/api/auth/login", data={"username": "admin@u.cd", "password": "Admin1234"})
        ok(r.status_code == 200, "le blocage d'un email n'affecte pas les autres comptes")
        from app.core.models import TentativeConnexion
        async with SessionLocal() as s2:  # fin du blocage simulée
            await s2.execute(update(TentativeConnexion).where(TentativeConnexion.cle == "email:sec@u.cd")
                             .values(bloque_jusqua=None)); await s2.commit()
        r = await c.post("/api/auth/login", data={"username": "sec@u.cd", "password": "Section123"})
        ok(r.status_code == 200, "connexion à nouveau possible après le blocage")

        # --- classe avec quota 2
        ok((await c.post("/api/classes", headers=sec, json={"nom": "X", "quota_max": 1})).status_code == 403, "la section ne crée pas de classe « nue » (admin seulement)")
        PERIM = uuid.uuid4()
        sec_id = (await c.get("/api/auth/moi", headers=sec)).json()["id"]
        async with SessionLocal() as s2:  # le noyau ignore ce qu'est un périmètre : on en rattache un directement
            await s2.execute(insert(perimetres_utilisateur).values(utilisateur_id=uuid.UUID(sec_id), perimetre_id=PERIM)); await s2.commit()

        async def rattacher(cid: str) -> None:
            async with SessionLocal() as s2:
                await s2.execute(update(ClasseSalle).where(ClasseSalle.id == uuid.UUID(cid)).values(perimetre_id=PERIM)); await s2.commit()

        r = await c.post("/api/classes", headers=adm, json={"nom": "L1 AP A", "quota_max": 2})
        ok(r.status_code == 201, "admin crée une classe")
        classe_id = r.json()["id"]
        await rattacher(classe_id)
        r = await c.post("/api/classes", json={"nom": "X", "quota_max": 1})
        ok(r.status_code == 401, "création de classe sans token → 401")

        # --- classe non rattachée à une section : invisible et inscription refusée, sans consommer de place
        r = await c.post("/api/classes", headers=adm, json={"nom": "Orpheline", "quota_max": 3})
        orph_id = r.json()["id"]
        ok(orph_id not in [x["id"] for x in (await c.get("/api/classes")).json()], "classe sans section absente de la liste publique")
        r = await c.post("/api/auth/inscription-etudiant", json={"mot_de_passe": "Etudiant123", "classe_salle_id": orph_id,
                          "email": "orph@u.cd", "nom": "Orph", "postnom": "Elin", "prenom": "Eve"})
        ok(r.status_code == 409, "inscription refusée dans une classe sans section")
        async with SessionLocal() as s2:
            ok((await s2.get(ClasseSalle, uuid.UUID(orph_id))).quota_actuel == 0, "aucune place consommée par le refus")
        ok(classe_id in [x["id"] for x in (await c.get("/api/classes")).json()], "classe rattachée présente dans la liste publique")

        base = {"mot_de_passe": "Etudiant123", "classe_salle_id": classe_id}
        r = await c.post("/api/auth/inscription-etudiant", json={**base, "email": "jean@u.cd", "nom": "MUKENDI",
                          "postnom": "kabongo", "prenom": "Jean"})
        ok(r.status_code == 201 and r.json()["identite_verifiee"] is True, "étudiant reconnu (insensible casse)")
        r = await c.post("/api/auth/inscription-etudiant", json={**base, "email": "inconnu@u.cd", "nom": "Zzz",
                          "postnom": "Yyy", "prenom": "Xxx"})
        ok(r.status_code == 201 and r.json()["identite_verifiee"] is False, "nom incohérent → compte créé quand même")
        r = await c.post("/api/auth/inscription-etudiant", json={**base, "email": "trop@u.cd", "nom": "Ilunga",
                          "postnom": "Tshibanda", "prenom": "Marie"})
        ok(r.status_code == 403, "quota atteint → 403")
        r = await c.get("/api/alertes", headers=sec)
        types = sorted(a["type"] for a in r.json())
        ok(types == ["NOM_INCOHERENT", "QUOTA_DEPASSE"], f"alertes générées {types}")
        r = await c.post("/api/auth/inscription-etudiant", json={**base, "email": "trop@u.cd", "nom": "Ilunga",
                          "postnom": "Tshibanda", "prenom": "Marie"})
        r = await c.get("/api/alertes", headers=sec)
        ok(len(r.json()) == 2, "pas de doublon d'alerte quota")
        r = await c.post("/api/auth/inscription-etudiant", json={**base, "email": "jean@u.cd", "nom": "A",
                          "prenom": "B"})
        ok(r.status_code == 409, "email déjà pris → 409")

        # --- déblocage par la section
        r = await c.patch(f"/api/classes/{classe_id}/quota", headers=sec, json={"quota_debloque": True})
        ok(r.status_code == 200 and r.json()["quota_debloque"], "section débloque le quota")
        r = await c.post("/api/auth/inscription-etudiant", json={**base, "email": "trop@u.cd", "nom": "Ilunga",
                          "postnom": "Tshibanda", "prenom": "Marie"})
        ok(r.status_code == 201, "inscription possible après déblocage")

        # --- concurrence : 30 inscriptions simultanées, quota 5 → exactement 5 passent
        r = await c.post("/api/classes", headers=adm, json={"nom": "L1 AP B", "quota_max": 5})
        cb = r.json()["id"]
        await rattacher(cb)
        async def inscrire(i: int) -> int:
            rr = await c.post("/api/auth/inscription-etudiant", json={"mot_de_passe": "Etudiant123",
                              "classe_salle_id": cb, "email": f"c{i}@u.cd", "nom": "N", "prenom": "P"})
            return rr.status_code
        codes = await asyncio.gather(*(inscrire(i) for i in range(30)))
        ok(codes.count(201) == 5 and codes.count(403) == 25, f"concurrence : {codes.count(201)} créés / {codes.count(403)} refusés")
        async with SessionLocal() as s:
            q = (await s.execute(select(ClasseSalle.quota_actuel).where(ClasseSalle.id == uuid.UUID(cb)))).scalar_one()
        ok(q == 5, "quota_actuel == 5 (aucun dépassement)")

        # --- vue Section : étudiants
        r = await c.get("/api/etudiants", headers=sec, params={"classe_id": classe_id})
        ok(r.status_code == 200 and r.json()["total"] == 3, f"liste étudiants de la classe ({r.json()['total']})")
        r = await c.get("/api/etudiants", headers=sec, params={"statut": "a_verifier", "classe_id": classe_id})
        inconnu = r.json()["items"][0]
        ok(r.json()["total"] == 1 and inconnu["email"] == "inconnu@u.cd" and inconnu["classe_nom"] == "L1 AP A", "filtre à vérifier")
        r = await c.get("/api/etudiants", headers=sec, params={"q": "mukendi"})
        ok(r.json()["total"] == 1, "recherche par nom")
        r = await c.post(f"/api/etudiants/{inconnu['id']}/verifier", headers=sec)
        ok(r.status_code == 200 and r.json()["est_verifie"], "identité confirmée")
        r = await c.get("/api/alertes", headers=sec)
        ok(all(a["utilisateur_id"] != inconnu["id"] for a in r.json()), "alerte NOM_INCOHERENT résolue avec la confirmation")

        # --- résolution d'alerte
        r = await c.get("/api/alertes", headers=sec)
        aid = r.json()[0]["id"]
        r = await c.post(f"/api/alertes/{aid}/resoudre", headers=sec)
        ok(r.json()["statut"] == "resolu", "alerte résolue")

        # --- professeur sur invitation
        r = await c.post("/api/auth/invitations", headers=adm, json={"email": "prof@u.cd", "nom": "Kasa", "prenom": "Paul"})
        ok(r.status_code == 201 and "activation?jeton=" in r.json()["lien_activation"], "invitation créée")
        jeton = r.json()["jeton"]
        r = await c.post("/api/auth/login", data={"username": "prof@u.cd", "password": "Prof12345"})
        ok(r.status_code == 401, "prof inactif ne peut pas se connecter")
        r = await c.post("/api/auth/activation-professeur", json={"jeton": jeton, "mot_de_passe": "Prof12345"})
        ok(r.status_code == 200 and r.json()["est_actif"] and r.json()["est_verifie"], "activation du professeur")
        r = await c.post("/api/auth/activation-professeur", json={"jeton": jeton, "mot_de_passe": "Prof12345"})
        ok(r.status_code == 409, "jeton d'invitation à usage unique")
        r = await c.post("/api/auth/login", data={"username": "prof@u.cd", "password": "Prof12345"})
        ok(r.status_code == 200, "prof connecté")
        prof = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = await c.post("/api/classes", headers=prof, json={"nom": "Interdit", "quota_max": 1})
        ok(r.status_code == 403, "professeur ne peut pas créer de classe → 403 (RBAC)")
        r = await c.post("/api/auth/invitations", headers=prof, json={"email": "x@u.cd", "nom": "a", "prenom": "b"})
        ok(r.status_code == 403, "professeur ne peut pas inviter → 403")

        # --- refresh / rotation / rejeu / logout
        r = await c.post("/api/auth/login", data={"username": "sec@u.cd", "password": "Section123"})
        rt1 = r.json()["refresh_token"]
        r = await c.post("/api/auth/refresh", json={"refresh_token": rt1})
        ok(r.status_code == 200, "refresh OK")
        rt2 = r.json()["refresh_token"]
        r = await c.post("/api/auth/refresh", json={"refresh_token": rt1})
        ok(r.status_code == 401, "rejeu de l'ancien refresh → 401")
        r = await c.post("/api/auth/refresh", json={"refresh_token": rt2})
        ok(r.status_code == 401, "rejeu détecté → toute la famille révoquée")
        r = await c.post("/api/auth/login", data={"username": "sec@u.cd", "password": "Section123"})
        rt3 = r.json()["refresh_token"]
        r = await c.post("/api/auth/logout", json={"refresh_token": rt3})
        ok(r.status_code == 204, "logout 204")
        r = await c.post("/api/auth/refresh", json={"refresh_token": rt3})
        ok(r.status_code == 401, "refresh après logout → 401")
        r = await c.get("/api/auth/moi", headers=sec)
        ok(r.status_code == 200 and r.json()["roles"][0]["code"] == "section", "/moi")
    await engine.dispose()
    print("\nTOUS LES TESTS PASSENT")


if __name__ == "__main__":
    asyncio.run(main())

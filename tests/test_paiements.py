"""Test d'intégration du module Paiements (PostgreSQL requis) : catalogue des frais, tranches, sessions, reçus, rôles.
Lancer : python -m tests.test_paiements      ATTENTION : réinitialise la base indiquée dans DATABASE_URL."""
import asyncio
from datetime import timedelta

import httpx

from app.core import auth_service
from app.core.base import Base
from app.core.database import SessionLocal, engine
from app.core.models import RoleCode
from app.core.modules import synchroniser_roles
from app.main import MODULES, app
from app.modules.presence.services.contexte import maintenant_local

P, Q = "/api/presence", "/api/paiements"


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
        r = await c.post("/api/comptes", headers=adm, json={"email": "caisse@u.cd", "nom": "Kasa", "prenom": "Marie", "mot_de_passe": "Caisse1234", "role": "caissier"})
        ok(r.status_code == 201, "compte caissier créé par l'administrateur")
        ok((await c.post("/api/comptes", headers=adm, json={"email": "x@u.cd", "nom": "X", "prenom": "Y", "mot_de_passe": "Caisse1234", "role": "etudiant"})).status_code == 422, "rôle étudiant non créable (422)")
        for email, nom in (("sec@u.cd", "Sec"), ("sec2@u.cd", "Autre")):
            await c.post("/api/comptes", headers=adm, json={"email": email, "nom": nom, "prenom": "X", "mot_de_passe": "Section123", "role": "section"})
        caisse, sec, sec2 = await login("caisse@u.cd", "Caisse1234"), await login("sec@u.cd", "Section123"), await login("sec2@u.cd", "Section123")

        sections = {}
        for code, h in (("AP", sec), ("RS", sec2)):
            sections[code] = (await c.post(f"{P}/sections", headers=adm, json={"code": code, "nom": f"Section {code}"})).json()
            uid = (await c.get("/api/auth/moi", headers=h)).json()["id"]
            await c.put(f"{P}/sections/{sections[code]['id']}/responsables/{uid}", headers=adm)
        await c.post(f"{P}/annees", headers=adm, json={"libelle": "2026-2027", "date_debut": str(today - timedelta(days=90)), "date_fin": str(today + timedelta(days=200)),
                     "est_courante": True, "semestres": [{"numero": 1, "date_debut": str(today - timedelta(days=90)), "date_fin": str(today + timedelta(days=60))},
                                                         {"numero": 2, "date_debut": str(today + timedelta(days=61)), "date_fin": str(today + timedelta(days=200))}]})
        classes = {n: (await c.post(f"{P}/classes", headers=sec, json={"section_id": sections["AP"]["id"], "nom": f"{n} AP A", "quota_max": 10, "niveau": n})).json() for n in ("L1", "L2")}
        etu = {}
        for cle, niveau, (nom, post, pre) in (("a", "L2", ("Mukendi", "Kabongo", "Jean")), ("b", "L1", ("Ilunga", "Tshibanda", "Marie"))):
            r = await c.post("/api/auth/inscription-etudiant", json={"mot_de_passe": "Etudiant123", "classe_salle_id": classes[niveau]["classe_salle_id"], "email": f"{cle}@u.cd", "nom": nom, "postnom": post, "prenom": pre})
            assert r.status_code == 201, r.text
            h = await login(f"{cle}@u.cd", "Etudiant123")
            etu[cle] = {"h": h, "id": (await c.get("/api/auth/moi", headers=h)).json()["id"]}

        # --- catalogue des frais : créé par l'administration, avec modalités
        def frais(nom, **kw):
            return {"nom": nom, "modalites": "", "niveaux": [], "periodicite": "annee", "montant_libre": False, "tranches": [{"montant": "100"}], **kw}
        hier = str(today - timedelta(days=1))
        f1 = {"nom": "Frais académiques L2", "modalites": "Deux tranches : la 2e avant les examens.", "niveaux": ["L2"], "tranches": [{"montant": "200", "date_limite": hier}, {"montant": "150"}]}
        r = await c.post(f"{Q}/frais", headers=adm, json=frais(**{k: v for k, v in f1.items() if k != "nom"}, nom=f1["nom"]))
        F1 = r.json()
        ok(r.status_code == 201 and float(F1["total"]) == 350 and [t["numero"] for t in F1["tranches"]] == [1, 2] and F1["niveaux"] == ["L2"], "frais créé : 2 tranches (200 + 150), niveau L2, modalités")
        F2 = (await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Frais académiques L1", niveaux=["L1"], tranches=[{"montant": "220"}, {"montant": "140"}]))).json()
        F3 = (await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Enrôlement examens", periodicite="semestre", modalites="À payer avant chaque session d'examens.", tranches=[{"montant": "50"}]))).json()
        F4 = (await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Autres frais", montant_libre=True, tranches=[]))).json()
        ok(F3["periodicite"] == "semestre" and F4["montant_libre"] is True and F4["tranches"] == [], "frais par semestre et frais à montant libre")
        ok((await c.post(f"{Q}/frais", headers=caisse, json=frais(nom="Pirate"))).status_code == 403, "le caissier ne crée pas de frais")
        ok((await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Niveau faux", niveaux=["L9"]))).status_code == 422, "niveau inconnu refusé")
        ok((await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Libre et tranches", montant_libre=True))).status_code == 422, "montant libre + tranches refusé")
        ok((await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Sans tranche", tranches=[]))).status_code == 422, "frais sans tranche refusé")
        ok((await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Trop de tranches", tranches=[{"montant": "1"}] * 5))).status_code == 422, "plus de 4 tranches refusé")
        ok((await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Frais académiques L2"))).status_code == 409, "nom déjà pris (409)")
        ok(len((await c.get(f"{Q}/frais", headers=caisse)).json()) == 4 and (await c.get(f"{Q}/frais", headers=caisse, params={"tous": "true"})).status_code == 403, "le caissier lit les frais actifs, pas les désactivés")
        ok((await c.get(f"{Q}/frais", headers=etu["a"]["h"])).status_code == 403, "liste des frais interdite aux étudiants")

        # --- situation : frais qui concernent un étudiant L2, ordre des tranches, retard
        sit = (await c.get(f"{Q}/etudiants/{etu['a']['id']}/situation", headers=caisse)).json()
        noms = sorted((l["nom"], l["session"]) for l in sit["lignes"])
        ok(noms == [("Autres frais", None), ("Enrôlement examens", "S1"), ("Enrôlement examens", "S2"), ("Frais académiques L2", None)], "L2 : académiques L2, enrôlement S1 et S2, autres frais (pas le frais L1)")
        l1 = next(l for l in sit["lignes"] if l["nom"] == "Frais académiques L2")
        ok([t["statut"] for t in l1["tranches"]] == ["a_payer", "bloque"] and l1["tranches"][0]["en_retard"] is True and float(l1["reste"]) == 350, "tranche 1 à payer (en retard), tranche 2 bloquée")
        ok((await c.get(f"{Q}/etudiants/{etu['a']['id']}/situation", headers=sec)).status_code == 403, "situation de caisse réservée au caissier")
        r = (await c.get(f"{Q}/etudiants", headers=caisse, params={"q": "Mukendi"})).json()
        ok(len(r) == 1 and r[0]["niveau"] == "L2", "recherche d'un étudiant par la caisse")

        # --- paiement en deux tranches
        base = {"etudiant_id": etu["a"]["id"], "frais_id": F1["id"]}
        r = await c.post(Q, headers=caisse, json=base)
        t1 = r.json()
        ok(r.status_code == 201 and float(t1["montant"]) == 200 and t1["tranche_numero"] == 1 and t1["nb_tranches"] == 2 and "tranche 1/2" in t1["description"], "1er paiement = tranche 1 (200 $), imposée par le serveur")
        ok(t1["numero_recu"] == f"REC-{today.year}-000001" and t1["classe_nom"] == "L2 AP A" and t1["enregistre_par_nom"], "reçu numéroté, situation copiée")
        r = await c.post(Q, headers=caisse, json={**base, "montant": "1"})
        t2 = r.json()
        ok(r.status_code == 201 and float(t2["montant"]) == 150 and t2["tranche_numero"] == 2, "2e paiement = tranche 2 (150 $), le montant envoyé est ignoré")
        ok((await c.post(Q, headers=caisse, json=base)).status_code == 409, "frais soldé : 3e paiement refusé (409)")
        r = await c.post(f"{Q}/{t1['id']}/annuler", headers=caisse, json={"motif": "Erreur de saisie"})
        ok(r.status_code == 409, "on n'annule pas la tranche 1 tant que la tranche 2 est payée")
        r = await c.post(f"{Q}/{t2['id']}/annuler", headers=caisse, json={"motif": "Erreur de saisie"})
        ok(r.status_code == 200 and r.json()["statut"] == "annule" and r.json()["motif_annulation"] == "Erreur de saisie", "annulation de la dernière tranche avec motif")
        r = await c.post(Q, headers=caisse, json=base)
        ok(r.status_code == 201 and r.json()["tranche_numero"] == 2 and r.json()["numero_recu"] != t2["numero_recu"], "après annulation, la tranche 2 se paie à nouveau (nouveau reçu)")
        t2 = r.json()

        # --- niveau, sessions, montant libre
        ok((await c.post(Q, headers=caisse, json={**base, "frais_id": F2["id"]})).status_code == 422, "frais d'un autre niveau refusé")
        e3 = {"etudiant_id": etu["a"]["id"], "frais_id": F3["id"]}
        ok((await c.post(Q, headers=caisse, json=e3)).status_code == 422, "frais par semestre : session obligatoire")
        r = await c.post(Q, headers=caisse, json={**e3, "session": "S1"})
        ok(r.status_code == 201 and r.json()["session_code"] == "S1" and float(r.json()["montant"]) == 50, "enrôlement session S1 (50 $)")
        ok((await c.post(Q, headers=caisse, json={**e3, "session": "S1"})).status_code == 409, "enrôlement S1 déjà payé (409)")
        ok((await c.post(Q, headers=caisse, json={**e3, "session": "S2"})).status_code == 201, "enrôlement S2 payable séparément")
        e4 = {"etudiant_id": etu["a"]["id"], "frais_id": F4["id"]}
        ok((await c.post(Q, headers=caisse, json=e4)).status_code == 422, "montant libre : montant obligatoire")
        r = await c.post(Q, headers=caisse, json={**e4, "montant": "12.50", "note": "Badge"})
        ok(r.status_code == 201 and float(r.json()["montant"]) == 12.5 and r.json()["tranche_numero"] is None and "Badge" in r.json()["description"], "frais à montant libre avec précision")
        ok((await c.post(Q, headers=caisse, json={**e4, "montant": "5"})).status_code == 201, "montant libre : paiements répétables")
        ok((await c.post(Q, headers=caisse, json={**base, "etudiant_id": etu["b"]["id"], "date_paiement": str(today + timedelta(days=2)), "frais_id": F2["id"]})).status_code == 422, "date dans le futur refusée")
        for h, nom in ((sec, "section"), (adm, "administrateur"), (etu["a"]["h"], "étudiant")):
            ok((await c.post(Q, headers=h, json={**base, "etudiant_id": etu["b"]["id"], "frais_id": F2["id"]})).status_code == 403, f"{nom} ne peut pas enregistrer un paiement")

        # --- annulation : le caissier seul
        for h, nom in ((adm, "administrateur"), (sec, "section"), (etu["a"]["h"], "étudiant")):
            ok((await c.post(f"{Q}/{t2['id']}/annuler", headers=h, json={"motif": "essai"})).status_code == 403, f"{nom} ne peut pas annuler un reçu")

        # --- espace étudiant
        m = (await c.get(f"{Q}/moi", headers=etu["a"]["h"])).json()
        ligne = next(l for l in m["lignes"] if l["nom"] == "Frais académiques L2")
        ok(ligne["solde"] is True and float(ligne["paye"]) == 350 and ligne["modalites"].startswith("Deux tranches"), "mes paiements : frais soldé, modalités visibles")
        mb = (await c.get(f"{Q}/moi", headers=etu["b"]["h"])).json()
        ok({l["nom"] for l in mb["lignes"]} >= {"Frais académiques L1", "Enrôlement examens", "Autres frais"} and float(mb["reste"]) == 360 + 100, "étudiant L1 : frais L1 (360) et enrôlement S1 + S2 (100) à payer")
        ok(any(n["type"] == "paiement" for n in (await c.get("/api/notifications", headers=etu["a"]["h"])).json()["items"]), "l'étudiant est notifié du paiement")
        ok((await c.get(f"{Q}/moi", headers=caisse)).status_code == 403, "/moi réservé aux étudiants")

        # --- accès à un reçu
        url = f"{Q}/{t1['id']}"
        ok((await c.get(url, headers=etu["a"]["h"])).status_code == 200 and (await c.get(url, headers=etu["b"]["h"])).status_code == 404, "l'étudiant voit son reçu, pas celui d'un autre (404)")
        ok((await c.get(url, headers=sec)).status_code == 200 and (await c.get(url, headers=sec2)).status_code == 404, "la section concernée le voit, pas une autre")
        ok((await c.get(url, headers=caisse)).status_code == 200 and (await c.get(url, headers=adm)).status_code == 200, "caissier et administrateur le voient")

        # --- liste, filtre par frais, export
        liste = (await c.get(Q, headers=caisse)).json()
        ok(liste["total"] >= 6 and float(liste["total_valide"]) == 200 + 150 + 50 + 50 + 12.5 + 5, "caisse : total des reçus valides (annulé exclu)")
        ok((await c.get(Q, headers=caisse, params={"frais_id": F3["id"]})).json()["total"] == 2, "filtre par frais")
        ok((await c.get(Q, headers=sec)).json()["total"] == liste["total"] and (await c.get(Q, headers=sec2)).json()["total"] == 0, "la section ne voit que ses paiements")
        ok((await c.get(Q, headers=etu["a"]["h"])).status_code == 403, "liste interdite aux étudiants")
        x = await c.get(f"{Q}/export", headers=caisse)
        ok(x.status_code == 200 and x.content[:2] == b"PK" and ".xlsx" in x.headers["content-disposition"], "export Excel")

        # --- vérification publique
        v = await c.get(f"{Q}/verification/{t1['id']}")
        ok(v.status_code == 200 and v.json()["valide"] is True and v.json()["etudiant"] == "MUKENDI K. J." and "Kabongo" not in v.text, "vérification publique : valide, nom abrégé")
        svg = await c.get(f"{Q}/verification/{t1['id']}/qr.svg")
        ok(svg.status_code == 200 and "<svg" in svg.text, "QR du reçu en SVG")
        ok((await c.get(f"{Q}/verification/{t2['id']}")).json()["valide"] is True and (await c.get(f"{Q}/verification/00000000-0000-0000-0000-000000000000")).status_code == 404, "reçu inconnu : 404")

        # --- modification du catalogue
        r = await c.put(f"{Q}/frais/{F1['id']}", headers=adm, json={**frais(nom=F1["nom"], niveaux=["L2"], tranches=[{"montant": "300"}, {"montant": "150"}])})
        ok(r.status_code == 409, "frais déjà utilisé : montants verrouillés (409)")
        r = await c.put(f"{Q}/frais/{F1['id']}", headers=adm, json={**frais(nom="Frais académiques L2 (2026)", niveaux=["L2"], modalites="Nouvelles modalités.", tranches=[{"montant": "200", "date_limite": str(today + timedelta(days=30))}, {"montant": "150"}])})
        ok(r.status_code == 200 and r.json()["modalites"] == "Nouvelles modalités." and r.json()["utilise"] is True and r.json()["tranches"][0]["date_limite"] == str(today + timedelta(days=30)), "frais utilisé : modalités, nom et date limite modifiables")
        ok((await c.delete(f"{Q}/frais/{F1['id']}", headers=adm)).status_code == 409, "frais utilisé : suppression refusée")
        tmp = (await c.post(f"{Q}/frais", headers=adm, json=frais(nom="Temporaire", tranches=[{"montant": "10"}, {"montant": "20"}]))).json()
        r = await c.put(f"{Q}/frais/{tmp['id']}", headers=adm, json=frais(nom="Temporaire", tranches=[{"montant": "10"}, {"montant": "20"}, {"montant": "30"}]))
        ok(r.status_code == 200 and [float(t["montant"]) for t in r.json()["tranches"]] == [10, 20, 30], "frais jamais utilisé : tranches remplaçables")
        ok((await c.delete(f"{Q}/frais/{tmp['id']}", headers=adm)).status_code == 204, "frais jamais utilisé : supprimable")
        r = await c.put(f"{Q}/frais/{F4['id']}", headers=adm, json=frais(nom="Autres frais", montant_libre=True, tranches=[], est_actif=False))
        ok(r.status_code == 200 and (await c.post(Q, headers=caisse, json={**e4, "montant": "5"})).status_code == 404, "frais désactivé : plus de paiement (404)")
        ok(len((await c.get(f"{Q}/frais", headers=adm, params={"tous": "true"})).json()) == 4 and len((await c.get(f"{Q}/frais", headers=caisse)).json()) == 3, "liste : le caissier ne voit que les frais actifs")

        # --- écran « Modules »
        async def cartes(h):
            return sorted(x["titre"] for x in (await c.get("/api/modules/cartes", headers=h)).json())
        inv = (await c.post(f"{P}/professeurs", headers=sec, json={"email": "p@u.cd", "nom": "Prof", "prenom": "Paul", "section_id": sections["AP"]["id"]})).json()
        await c.post("/api/auth/activation-professeur", json={"jeton": inv["jeton"], "mot_de_passe": "Prof12345"})
        prof = await login("p@u.cd", "Prof12345")
        ok(await cartes(etu["a"]["h"]) == ["Paiements", "Présence"], "étudiant : cartes Présence et Paiements")
        ok(await cartes(prof) == ["Présence"], "professeur : une seule carte (Présence)")
        ok(await cartes(caisse) == ["Paiements"], "caissier : carte Paiements seulement")
        ok(await cartes(sec) == ["Paiements", "Présence"] and await cartes(adm) == ["Paiements", "Présence"], "section et administrateur : les deux cartes")
        ok((await c.get("/api/modules/cartes")).status_code == 401, "cartes : connexion obligatoire")
    print("\nTous les tests du module Paiements passent.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

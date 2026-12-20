"""Point d'entrée : assemble le noyau, branche les modules actifs, sert la PWA en statique."""
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.base import Base
from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.core.base import maintenant
from app.core.modules import ETAT_TACHES, charger_modules, synchroniser_roles
from app.core.router import router as core_router
import app.core.models  # noqa: F401  (enregistre les modèles du noyau)

log = logging.getLogger("erp")


async def _boucle(tache) -> None:
    """Exécute une tâche périodique d'un module ; une erreur est journalisée sans arrêter la boucle."""
    while True:
        try:
            async with SessionLocal() as session:
                await tache.fonction(session)
            ETAT_TACHES[tache.nom] = {"derniere_execution": maintenant().isoformat(), "erreur": None}
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("Tâche périodique en échec : %s", tache.nom)
            ETAT_TACHES[tache.nom] = {"derniere_execution": maintenant().isoformat(), "erreur": str(e)[:200]}
        await asyncio.sleep(tache.intervalle_s)


# Importe les modules actifs ET leurs modèles (une seule fois, avant la création de l'app)
MODULES = charger_modules()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.CREER_TABLES_AU_DEMARRAGE:  # dev uniquement
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as session:
        await synchroniser_roles(session, MODULES)
    taches = []
    if settings.TACHES_PERIODIQUES:
        taches = [asyncio.create_task(_boucle(t)) for m in MODULES for t in m.taches]
    yield
    for t in taches:
        t.cancel()
    await asyncio.gather(*taches, return_exceptions=True)
    await engine.dispose()


def creer_application() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NOM,
        debug=settings.DEBUG,
        lifespan=lifespan,
        docs_url="/api/docs" if settings.ENVIRONNEMENT != "prod" else None,
        openapi_url="/api/openapi.json" if settings.ENVIRONNEMENT != "prod" else None,
    )
    if settings.CORS_ORIGINS:
        app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS,
                           allow_methods=["*"], allow_headers=["*"], allow_credentials=True)

    # 1) Noyau
    app.include_router(core_router)
    # 2) Modules : chacun est monté sous son propre préfixe
    for mod in MODULES:
        app.include_router(mod.router, prefix=mod.prefixe, tags=[mod.nom])

    # 3) Frontend PWA statique, monté EN DERNIER à la racine ("/") pour que le Service Worker
    #    ait la portée complète du site. Les routes /api/* restent prioritaires.
    dossier = Path(settings.FRONTEND_DIR)
    if dossier.is_dir():
        app.mount("/", StaticFiles(directory=dossier, html=True), name="frontend")
    return app


app = creer_application()

"""Configuration centralisée (variables d'environnement / fichier .env)."""
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Application ---
    APP_NOM: str = "ERP Universitaire"
    ENVIRONNEMENT: Literal["dev", "test", "prod"] = "dev"
    DEBUG: bool = False
    CORS_ORIGINS: list[str] = []
    FRONTEND_DIR: str = "frontend"  # dossier de la PWA servie en statique

    # --- Base de données (pilote asyncpg obligatoire) ---
    DATABASE_URL: str = "postgresql+asyncpg://erp:erp@localhost:5432/erp"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 40
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    CREER_TABLES_AU_DEMARRAGE: bool = False  # dev uniquement, sinon Alembic

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _normaliser_url_base(cls, v):
        """Accepte l'URL telle que la fournissent Render/Heroku (`postgres://…`, `postgresql://…?sslmode=require`)
        et la convertit pour asyncpg (`postgresql+asyncpg://…?ssl=require`)."""
        if isinstance(v, str):
            for ancien in ("postgres://", "postgresql://"):
                if v.startswith(ancien):
                    v = "postgresql+asyncpg://" + v[len(ancien):]
            v = v.replace("sslmode=", "ssl=")
        return v

    # --- Sécurité / JWT ---
    JWT_SECRET_KEY: SecretStr  # obligatoire, aucune valeur par défaut
    JWT_ALGORITHME: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_JOURS: int = 7

    # --- Limitation des tentatives de connexion ---
    LOGIN_MAX_ECHECS_EMAIL: int = 5        # échecs sur un même email avant blocage
    LOGIN_MAX_ECHECS_IP: int = 30          # échecs depuis une même IP avant blocage (campus = IP partagée : valeur large)
    LOGIN_FENETRE_MINUTES: int = 15        # fenêtre de comptage des échecs
    LOGIN_BLOCAGE_MINUTES: int = 15        # durée du blocage

    # --- Invitations (professeurs) ---
    INVITATION_EXPIRE_HEURES: int = 72
    FRONTEND_URL: str = "http://localhost:8000"  # sert à construire le lien d'activation

    # --- Modules branchés sur le noyau ---
    MODULES_ACTIFS: list[str] = ["presence", "paiements"]

    # --- Règles de présence ---
    TIMEZONE: str = "Africa/Kinshasa"      # fuseau des horaires de cours
    OUVERTURE_AVANT_MINUTES: int = 15      # le professeur peut lancer la séance N min avant l'heure
    AUTO_CLOTURE_MINUTES: int = 30         # séance ouverte non validée : clôture automatique N min après l'heure de fin
    TACHES_PERIODIQUES: bool = True        # génération des séances + marquage des professeurs absents

    # --- Périmètre GPS unique (configuré hors application) ---
    GPS_LATITUDE: float = -4.3250
    GPS_LONGITUDE: float = 15.3222
    GPS_RAYON_METRES: int = 150


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

# import os
# from pydantic import BaseModel
# from dotenv import load_dotenv
# load_dotenv()

# class Settings(BaseModel):
#     MONGO_URI: str = os.getenv("MONGO_URI", "")
#     DB_NAME: str = os.getenv("DB_NAME", "multisender")
#     JWT_SECRET: str = os.getenv("JWT_SECRET", "")
#     JWT_REFRESH_SECRET: str = os.getenv("JWT_REFRESH_SECRET", "")
#     ACCESS_TOKEN_EXPIRE_MIN: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MIN", "30"))
#     REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "30"))
#     CORS_ORIGINS: list[str] = os.getenv("CORS_ORIGINS","*").split(",")

# settings = Settings()

# # class Settings:
# #     JWT_SECRET = os.getenv("JWT_SECRET", "")
# # settings = Settings()
# app/core/config.py
# from pydantic import BaseSettings
# from functools import lru_cache
# import os

# class Settings(BaseSettings):
#     MONGO_URI: str
#     DB_NAME: str = "multisender"

#     JWT_SECRET: str
#     JWT_REFRESH_SECRET: str
#     ACCESS_TOKEN_EXPIRE_MIN: int = 30
#     REFRESH_TOKEN_EXPIRE_DAYS: int = 30
#     CORS_ORIGINS: list[str] = []

#     # SMTP
#     SMTP_HOST: str = os.getenv("SMTP_HOST", "")
#     SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
#     SMTP_USER: str = os.getenv("SMTP_USER", "")
#     SMTP_PASS: str = os.getenv("SMTP_PASS", "")
#     SMTP_FROM: str = os.getenv("SMTP_FROM", "")
#     SMTP_SECURE: str = os.getenv("SMTP_SECURE", "starttls")  # starttls | ssl

#     class Config:
#         env_file = ".env"

# @lru_cache
# def get_settings():
#     return Settings()

# settings = get_settings()
# app/core/config.py (Pydantic v2)

# from functools import lru_cache
# import os
# from typing import List

# from pydantic_settings import BaseSettings, SettingsConfigDict
# from pydantic import field_validator


# class Settings(BaseSettings):
#     # Mongo / DB
#     MONGO_URI: str
#     DB_NAME: str = "multisender"

#     # Auth
#     JWT_SECRET: str
#     JWT_REFRESH_SECRET: str
#     ACCESS_TOKEN_EXPIRE_MIN: int = 30
#     REFRESH_TOKEN_EXPIRE_DAYS: int = 30

#     # CORS
#     CORS_ORIGINS: List[str] = []

#     # SMTP (Hostinger)
#     SMTP_HOST: str = os.getenv("SMTP_HOST", "")
#     SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
#     SMTP_USER: str = os.getenv("SMTP_USER", "")
#     SMTP_PASS: str = os.getenv("SMTP_PASS", "")
#     SMTP_FROM: str = os.getenv("SMTP_FROM", "")
#     SMTP_SECURE: str = os.getenv("SMTP_SECURE", "starttls")  # starttls | ssl

#     # Google Maps key
#     GOOGLE_PLACES_KEY: str | None = os.getenv("GOOGLE_PLACES_KEY")

#     # Pydantic v2 settings config
#     model_config = SettingsConfigDict(
#         env_file=".env",
#         env_file_encoding="utf-8",
#         extra="ignore",
#     )

#     @field_validator("CORS_ORIGINS", mode="before")
#     @classmethod
#     def _parse_cors(cls, v):
#         if not v:
#             return []
#         if isinstance(v, list):
#             return v
#         # accept "http://a.com,http://b.com"
#         return [x.strip() for x in str(v).split(",") if x.strip()]


# @lru_cache
# def get_settings():
#     return Settings()


# settings = get_settings()

# app/core/config.py
from pydantic_settings import BaseSettings
class Settings(BaseSettings):
    MONGO_URI: str
    DB_NAME: str
    JWT_SECRET: str
    JWT_REFRESH_SECRET: str | None = None
    ACCESS_TOKEN_EXPIRE_MIN: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    CORS_ORIGINS: str | list[str] = "*"

    GOOGLE_PLACES_KEY: str = ""  # <--- IMPORTANT

    class Config:
        env_file = ".env"



    # SMTP / Email
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_SECURE: str = "starttls"  # "starttls" or "ssl"
    SMTP_USER: str | None = None
    SMTP_PASS: str | None = None
    SMTP_FROM: str | None = None

    class Config:
        env_file = ".env"

settings = Settings()
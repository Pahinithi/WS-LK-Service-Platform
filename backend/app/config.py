import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # PostgreSQL Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:password@localhost:5432/iws_db"
    )

    # JWT
    SECRET_KEY: str = os.getenv("SECRET_KEY", "change_this_secret_key")
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")

    # Mail / Magic Link
    MAIL_USERNAME: str = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD: str = os.getenv("MAIL_PASSWORD")
    MAIL_FROM: str = os.getenv("MAIL_FROM")
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://localhost:5173")

    # OpenAI
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY")


settings = Settings()

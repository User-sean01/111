from pydantic import Field, EmailStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Default: point to the MySQL service inside the Docker network
    # (using the docker-compose service name for hostname resolution)
    database_url: str = Field(
        default="mysql+pymysql://ai_tutor:ai_tutor@mysql:3306/AI_Math_Tutor?charset=utf8mb4",
        alias="DATABASE_URL",
    )
    create_tables: bool = Field(default=False, alias="CREATE_TABLES")

    # SMTP configuration for sending registration verification codes
    smtp_host: str | None = Field(default=None, alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str | None = Field(default=None, alias="SMTP_USER")
    smtp_password: str | None = Field(default=None, alias="SMTP_PASS")
    smtp_use_tls: bool = Field(default=True, alias="SMTP_USE_TLS")
    smtp_from: EmailStr | None = Field(default=None, alias="SMTP_FROM")

    class Config:
        # Load environment variables from this file if present
        env_file = ".env"
        # Environment variable names are treated as case-insensitive
        case_sensitive = False


settings = Settings()  # type: ignore
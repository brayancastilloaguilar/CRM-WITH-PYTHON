from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # Usar SQLite para desarrollo local
    database_url: str = "sqlite:///./orm_database.db"
    secret_key: str = "tu_clave_secreta_muy_segura"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    app_url: str = ""

    # Lectura de correos (Spin by OXXO) por IMAP
    spin_mail_imap_host: str = ""
    spin_mail_imap_port: int = 993
    spin_mail_username: str = ""
    spin_mail_password: str = ""
    spin_mail_folder: str = "INBOX"
    spin_mail_poller_token: str = ""

    # Datos de cobro a mostrar al cliente
    transfer_account_number: str = ""
    transfer_bank_name: str = ""
    transfer_account_holder: str = ""
    transfer_concept_prefix: str = "HKRELHR"

    # Seguridad webhook de Telegram (opcional)
    telegram_webhook_secret: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
    )

settings = Settings()

from sqlalchemy import text
from .database import engine


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    dialect = connection.dialect.name
    if dialect == "sqlite":
        result = connection.execute(text(f"PRAGMA table_info({table_name})"))
        return any(row[1] == column_name for row in result.fetchall())
    elif dialect == "postgresql":
        result = connection.execute(text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :table AND column_name = :column"
        ), {"table": table_name, "column": column_name})
        return result.first() is not None
    return False


def _normalize_store_slug(value: str | None) -> str | None:
    raw = (value or "").strip().lower()
    if not raw:
        return None
    normalized = "".join(ch if ch.isalnum() or ch == '-' else '-' for ch in raw)
    while '--' in normalized:
        normalized = normalized.replace('--', '-')
    normalized = normalized.strip('-')
    return normalized or None


def _store_slug_exists(connection, slug: str, exclude_user_id: int | None = None) -> bool:
    query = "SELECT 1 FROM main WHERE store_slug = :slug"
    params = {"slug": slug}
    if exclude_user_id is not None:
        query += " AND id != :exclude_user_id"
        params["exclude_user_id"] = exclude_user_id
    result = connection.execute(text(query), params)
    return result.first() is not None


def _generate_unique_store_slug(connection, base_slug: str, exclude_user_id: int | None = None) -> str:
    candidate = base_slug
    suffix = 2

    while _store_slug_exists(connection, candidate, exclude_user_id=exclude_user_id):
        candidate = f"{base_slug}-{suffix}"
        suffix += 1

    return candidate


def _backfill_suprema_stores(connection) -> None:
    rows = connection.execute(text(
        "SELECT id, username, store_enabled, store_slug, store_title FROM main WHERE membership_level = 'suprema'"
    )).fetchall()

    for row in rows:
        row_id = row[0]
        username = row[1]
        store_enabled = bool(row[2])
        current_slug = row[3]
        current_title = row[4]

        base_slug = _normalize_store_slug(current_slug or username) or "tienda"
        final_slug = current_slug

        if not final_slug or _store_slug_exists(connection, final_slug, exclude_user_id=row_id):
            final_slug = _generate_unique_store_slug(connection, base_slug, exclude_user_id=row_id)

        if not store_enabled or final_slug != current_slug or not current_title:
            connection.execute(text(
                "UPDATE main SET store_enabled = :store_enabled, store_slug = :store_slug, store_title = COALESCE(store_title, :store_title) WHERE id = :user_id"
            ), {
                "store_enabled": True,
                "store_slug": final_slug,
                "store_title": username,
                "user_id": row_id,
            })


def run_migrations() -> None:
    with engine.begin() as connection:
        if not _column_exists(connection, "main", "is_super_admin"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN is_super_admin BOOLEAN NOT NULL DEFAULT 0"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS is_super_admin BOOLEAN NOT NULL DEFAULT false"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN is_super_admin BOOLEAN NOT NULL DEFAULT 0"))

        if not _column_exists(connection, "main", "telegram_chat_id"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN telegram_chat_id VARCHAR"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS telegram_chat_id VARCHAR"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN telegram_chat_id VARCHAR(255)"))

        if not _column_exists(connection, "sales", "producto_id"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE sales ADD COLUMN producto_id INTEGER"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE sales ADD COLUMN IF NOT EXISTS producto_id INTEGER"))
            else:
                connection.execute(text("ALTER TABLE sales ADD COLUMN producto_id INTEGER"))

        # Agregar columnas a products
        if not _column_exists(connection, "products", "precio_publico"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE products ADD COLUMN precio_publico REAL"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE products ADD COLUMN IF NOT EXISTS precio_publico REAL"))
            else:
                connection.execute(text("ALTER TABLE products ADD COLUMN precio_publico REAL"))

        if not _column_exists(connection, "products", "inversion"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE products ADD COLUMN inversion REAL"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE products ADD COLUMN IF NOT EXISTS inversion REAL"))
            else:
                connection.execute(text("ALTER TABLE products ADD COLUMN inversion REAL"))

        if not _column_exists(connection, "main", "membership_expires_at"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN membership_expires_at DATETIME"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS membership_expires_at TIMESTAMP WITH TIME ZONE"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN membership_expires_at DATETIME"))

        if not _column_exists(connection, "main", "store_enabled"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN store_enabled BOOLEAN NOT NULL DEFAULT 0"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS store_enabled BOOLEAN NOT NULL DEFAULT false"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN store_enabled BOOLEAN NOT NULL DEFAULT 0"))

        if not _column_exists(connection, "main", "store_slug"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN store_slug VARCHAR"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS store_slug VARCHAR"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN store_slug VARCHAR(255)"))

        if not _column_exists(connection, "main", "store_title"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN store_title VARCHAR"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS store_title VARCHAR"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN store_title VARCHAR(255)"))

        if not _column_exists(connection, "main", "store_description"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN store_description TEXT"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS store_description TEXT"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN store_description TEXT"))

        if not _column_exists(connection, "main", "store_contact_email"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN store_contact_email VARCHAR"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS store_contact_email VARCHAR"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN store_contact_email VARCHAR(255)"))

        if not _column_exists(connection, "main", "store_app_password"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN store_app_password VARCHAR"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS store_app_password VARCHAR"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN store_app_password VARCHAR(255)"))

        if not _column_exists(connection, "main", "store_suspended_reason"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE main ADD COLUMN store_suspended_reason TEXT"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE main ADD COLUMN IF NOT EXISTS store_suspended_reason TEXT"))
            else:
                connection.execute(text("ALTER TABLE main ADD COLUMN store_suspended_reason TEXT"))

        dialect = connection.dialect.name
        if dialect == "sqlite":
            connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_main_store_slug ON main(store_slug)"))
        elif dialect == "postgresql":
            connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_main_store_slug ON main(store_slug)"))
        else:
            connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_main_store_slug ON main(store_slug)"))

        # Crear tabla security_logs si no existe
        dialect = connection.dialect.name
        if dialect == "sqlite":
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS security_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    event_type VARCHAR NOT NULL,
                    description TEXT NOT NULL,
                    ip_address VARCHAR,
                    user_agent TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES main (id)
                )
            """))
        elif dialect == "postgresql":
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS security_logs (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES main(id),
                    event_type VARCHAR NOT NULL,
                    description TEXT NOT NULL,
                    ip_address VARCHAR,
                    user_agent TEXT,
                    timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """))
        else:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS security_logs (
                    id INTEGER PRIMARY KEY AUTO_INCREMENT,
                    user_id INTEGER NOT NULL,
                    event_type VARCHAR(255) NOT NULL,
                    description TEXT NOT NULL,
                    ip_address VARCHAR(255),
                    user_agent TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES main(id)
                )
            """))

        # Crear tabla payment_intents si no existe
        dialect = connection.dialect.name
        if dialect == "sqlite":
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS payment_intents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    plan_code VARCHAR NOT NULL,
                    plan_label VARCHAR NOT NULL,
                    base_amount REAL NOT NULL,
                    exact_amount REAL NOT NULL,
                    full_name VARCHAR NOT NULL,
                    contact VARCHAR NOT NULL,
                    business_note TEXT,
                    ally_id VARCHAR,
                    referral_user_id INTEGER,
                    referral_commission_amount REAL NOT NULL DEFAULT 0,
                    payment_token VARCHAR NOT NULL UNIQUE,
                    status VARCHAR NOT NULL DEFAULT 'pending',
                    paid_at DATETIME,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    expires_at DATETIME NOT NULL,
                    consumed_at DATETIME,
                    FOREIGN KEY (user_id) REFERENCES main (id),
                    FOREIGN KEY (referral_user_id) REFERENCES main (id)
                )
            """))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_payment_intents_payment_token ON payment_intents(payment_token)"))
        elif dialect == "postgresql":
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS payment_intents (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES main(id),
                    plan_code VARCHAR NOT NULL,
                    plan_label VARCHAR NOT NULL,
                    base_amount DOUBLE PRECISION NOT NULL,
                    exact_amount DOUBLE PRECISION NOT NULL,
                    full_name VARCHAR NOT NULL,
                    contact VARCHAR NOT NULL,
                    business_note TEXT,
                    ally_id VARCHAR,
                    referral_user_id INTEGER REFERENCES main(id),
                    referral_commission_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
                    payment_token VARCHAR NOT NULL UNIQUE,
                    status VARCHAR NOT NULL DEFAULT 'pending',
                    paid_at TIMESTAMP WITH TIME ZONE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    consumed_at TIMESTAMP WITH TIME ZONE
                )
            """))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_payment_intents_payment_token ON payment_intents(payment_token)"))
        else:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS payment_intents (
                    id INTEGER PRIMARY KEY AUTO_INCREMENT,
                    user_id INTEGER,
                    plan_code VARCHAR(64) NOT NULL,
                    plan_label VARCHAR(128) NOT NULL,
                    base_amount DOUBLE NOT NULL,
                    exact_amount DOUBLE NOT NULL,
                    full_name VARCHAR(255) NOT NULL,
                    contact VARCHAR(255) NOT NULL,
                    business_note TEXT,
                    ally_id VARCHAR(255),
                    referral_user_id INTEGER,
                    referral_commission_amount DOUBLE NOT NULL DEFAULT 0,
                    payment_token VARCHAR(255) NOT NULL UNIQUE,
                    status VARCHAR(32) NOT NULL DEFAULT 'pending',
                    paid_at DATETIME,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    expires_at DATETIME NOT NULL,
                    consumed_at DATETIME,
                    FOREIGN KEY (user_id) REFERENCES main(id),
                    FOREIGN KEY (referral_user_id) REFERENCES main(id)
                )
            """))

        if not _column_exists(connection, "payment_intents", "referral_commission_paid"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN referral_commission_paid BOOLEAN NOT NULL DEFAULT 0"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN IF NOT EXISTS referral_commission_paid BOOLEAN NOT NULL DEFAULT false"))
            else:
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN referral_commission_paid BOOLEAN NOT NULL DEFAULT 0"))

        if not _column_exists(connection, "payment_intents", "referral_commission_paid_at"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN referral_commission_paid_at DATETIME"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN IF NOT EXISTS referral_commission_paid_at TIMESTAMP WITH TIME ZONE"))
            else:
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN referral_commission_paid_at DATETIME"))

        if not _column_exists(connection, "payment_intents", "owner_user_id"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN owner_user_id INTEGER"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN IF NOT EXISTS owner_user_id INTEGER"))
            else:
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN owner_user_id INTEGER"))

        if not _column_exists(connection, "payment_intents", "store_order_id"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN store_order_id INTEGER"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN IF NOT EXISTS store_order_id INTEGER"))
            else:
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN store_order_id INTEGER"))

        if not _column_exists(connection, "payment_intents", "purpose"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN purpose VARCHAR NOT NULL DEFAULT 'membership'"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN IF NOT EXISTS purpose VARCHAR NOT NULL DEFAULT 'membership'"))
            else:
                connection.execute(text("ALTER TABLE payment_intents ADD COLUMN purpose VARCHAR(64) NOT NULL DEFAULT 'membership'"))

        # Crear tabla de pedidos de tienda pública
        dialect = connection.dialect.name
        if dialect == "sqlite":
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS store_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_user_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    quantity INTEGER NOT NULL DEFAULT 1,
                    unit_price REAL NOT NULL,
                    total_amount REAL NOT NULL,
                    customer_name VARCHAR NOT NULL,
                    customer_contact VARCHAR NOT NULL,
                    customer_chat_id VARCHAR,
                    notes TEXT,
                    status VARCHAR NOT NULL DEFAULT 'pending',
                    payout_status VARCHAR NOT NULL DEFAULT 'pending',
                    payment_intent_id INTEGER,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    paid_at DATETIME,
                    payout_paid_at DATETIME,
                    fulfilled_at DATETIME,
                    FOREIGN KEY (owner_user_id) REFERENCES main (id),
                    FOREIGN KEY (product_id) REFERENCES products (id),
                    FOREIGN KEY (payment_intent_id) REFERENCES payment_intents (id)
                )
            """))
        elif dialect == "postgresql":
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS store_orders (
                    id SERIAL PRIMARY KEY,
                    owner_user_id INTEGER NOT NULL REFERENCES main(id),
                    product_id INTEGER NOT NULL REFERENCES products(id),
                    quantity INTEGER NOT NULL DEFAULT 1,
                    unit_price DOUBLE PRECISION NOT NULL,
                    total_amount DOUBLE PRECISION NOT NULL,
                    customer_name VARCHAR NOT NULL,
                    customer_contact VARCHAR NOT NULL,
                    customer_chat_id VARCHAR,
                    notes TEXT,
                    status VARCHAR NOT NULL DEFAULT 'pending',
                    payout_status VARCHAR NOT NULL DEFAULT 'pending',
                    payment_intent_id INTEGER REFERENCES payment_intents(id),
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    paid_at TIMESTAMP WITH TIME ZONE,
                    payout_paid_at TIMESTAMP WITH TIME ZONE,
                    fulfilled_at TIMESTAMP WITH TIME ZONE
                )
            """))
        else:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS store_orders (
                    id INTEGER PRIMARY KEY AUTO_INCREMENT,
                    owner_user_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    quantity INTEGER NOT NULL DEFAULT 1,
                    unit_price DOUBLE NOT NULL,
                    total_amount DOUBLE NOT NULL,
                    customer_name VARCHAR(255) NOT NULL,
                    customer_contact VARCHAR(255) NOT NULL,
                    customer_chat_id VARCHAR(255),
                    notes TEXT,
                    status VARCHAR(64) NOT NULL DEFAULT 'pending',
                    payout_status VARCHAR(64) NOT NULL DEFAULT 'pending',
                    payment_intent_id INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    paid_at DATETIME,
                    payout_paid_at DATETIME,
                    fulfilled_at DATETIME,
                    FOREIGN KEY (owner_user_id) REFERENCES main(id),
                    FOREIGN KEY (product_id) REFERENCES products(id),
                    FOREIGN KEY (payment_intent_id) REFERENCES payment_intents(id)
                )
            """))

        if not _column_exists(connection, "store_orders", "payout_status"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE store_orders ADD COLUMN payout_status VARCHAR NOT NULL DEFAULT 'pending'"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE store_orders ADD COLUMN IF NOT EXISTS payout_status VARCHAR NOT NULL DEFAULT 'pending'"))
            else:
                connection.execute(text("ALTER TABLE store_orders ADD COLUMN payout_status VARCHAR(64) NOT NULL DEFAULT 'pending'"))

        if not _column_exists(connection, "store_orders", "payout_paid_at"):
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(text("ALTER TABLE store_orders ADD COLUMN payout_paid_at DATETIME"))
            elif dialect == "postgresql":
                connection.execute(text("ALTER TABLE store_orders ADD COLUMN IF NOT EXISTS payout_paid_at TIMESTAMP WITH TIME ZONE"))
            else:
                connection.execute(text("ALTER TABLE store_orders ADD COLUMN payout_paid_at DATETIME"))

        connection.execute(text("UPDATE store_orders SET payout_status = 'pending' WHERE payout_status IS NULL OR payout_status = ''"))

        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_store_orders_owner_user_id ON store_orders(owner_user_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_store_orders_status ON store_orders(status)"))

        _backfill_suprema_stores(connection)

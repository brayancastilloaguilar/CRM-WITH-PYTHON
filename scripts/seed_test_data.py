#!/usr/bin/env python3
"""Genera datos de prueba para estresar dashboard y listados."""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from backend.core.database import SessionLocal
from backend.models import Client, Main, Product, Sale, SecurityLog
from backend.models import Session as UserSession


def _random_ip() -> str:
    return f"192.168.{random.randint(0, 255)}.{random.randint(2, 254)}"


def _random_user_agent() -> str:
    agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15",
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/123.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/537.36 Chrome/124.0",
    ]
    return random.choice(agents)


def seed_data(
    target_username: str = "admin",
    sessions_to_create: int = 100,
    clients_to_create: int = 50,
    sales_to_create: int = 200,
    products_to_create: int = 30,
) -> None:
    db = SessionLocal()
    try:
        user = db.query(Main).filter(Main.username == target_username).first()
        if not user:
            user = db.query(Main).filter(Main.is_super_admin == True).order_by(Main.id.asc()).first()

        if not user:
            raise RuntimeError("No existe usuario objetivo para sembrar datos")

        now = datetime.utcnow()

        created_products: list[Product] = []
        for idx in range(products_to_create):
            base_cost = round(random.uniform(30, 500), 2)
            margin = round(random.uniform(1.15, 1.9), 2)
            public_price = round(base_cost * margin, 2)
            product = Product(
                user_id=user.id,
                nombre=f"Producto Test {idx + 1}",
                descripcion="Generado automaticamente para pruebas de carga",
                precio=base_cost,
                precio_publico=public_price,
                inversion=base_cost,
                tipo="producto" if idx % 4 != 0 else "servicio",
                activo=True,
            )
            db.add(product)
            created_products.append(product)

        db.flush()

        created_clients: list[Client] = []
        base_suffix = int(now.timestamp())
        for idx in range(clients_to_create):
            client = Client(
                user_id=user.id,
                nombre=f"Cliente{idx + 1}",
                apellido="Test",
                email=f"cliente{base_suffix}_{idx + 1}@example.com",
                telefono=f"+52 55 {random.randint(1000, 9999)} {random.randint(1000, 9999)}",
            )
            db.add(client)
            created_clients.append(client)

        db.flush()

        for _ in range(sales_to_create):
            product = random.choice(created_products)
            client = random.choice(created_clients)
            quantity = random.randint(1, 8)
            unit_price = float(product.precio_publico if product.precio_publico is not None else product.precio)
            total = round(quantity * unit_price, 2)
            created_at = now - timedelta(days=random.randint(0, 120), hours=random.randint(0, 23), minutes=random.randint(0, 59))

            sale = Sale(
                user_id=user.id,
                cliente_id=client.id,
                producto_id=product.id,
                producto=product.nombre,
                cantidad=quantity,
                precio_unitario=unit_price,
                total=total,
                notas="Venta de prueba",
                created_at=created_at,
            )
            db.add(sale)

        for idx in range(sessions_to_create):
            ip = _random_ip()
            user_agent = _random_user_agent()
            session = UserSession.create_session(
                user_id=user.id,
                tlg_id=user.tlg_id,
                ip=ip,
                user_agent=user_agent,
            )
            session.created_at = now - timedelta(days=random.randint(0, 30), hours=random.randint(0, 23), minutes=random.randint(0, 59))
            db.add(session)

            log = SecurityLog(
                user_id=user.id,
                event_type="login",
                description=f"Inicio de sesion de prueba #{idx + 1}",
                ip_address=ip,
                user_agent=user_agent,
                timestamp=session.created_at,
            )
            db.add(log)

        db.commit()

        print("SEED_OK")
        print(f"target_user={user.username}")
        print(f"inserted_products={products_to_create}")
        print(f"inserted_clients={clients_to_create}")
        print(f"inserted_sales={sales_to_create}")
        print(f"inserted_sessions={sessions_to_create}")
        print(f"inserted_security_logs={sessions_to_create}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    random.seed(20260405)
    seed_data()
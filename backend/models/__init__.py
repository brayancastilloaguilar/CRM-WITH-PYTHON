from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Float, Text, BigInteger
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from ..core.database import Base
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Optional

class Main(Base):
    __tablename__ = "main"

    id = Column(Integer, primary_key=True, index=True)
    tlg_id = Column(BigInteger, unique=True, index=True, nullable=True)  # Telegram ID
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    membership_level = Column(String, default="basic")
    ally_id = Column(String, nullable=True)
    active = Column(Boolean, default=True)
    last_activity = Column(DateTime(timezone=True), nullable=True)
    banned = Column(Boolean, default=False)
    is_super_admin = Column(Boolean, default=False)  # Super admin del sistema
    telegram_chat_id = Column(String, nullable=True)  # Chat ID para notificaciones
    membership_expires_at = Column(DateTime(timezone=True), nullable=True)  # Vencimiento de membresía
    store_enabled = Column(Boolean, default=False)
    store_slug = Column(String, unique=True, index=True, nullable=True)
    store_title = Column(String, nullable=True)
    store_description = Column(Text, nullable=True)
    store_contact_email = Column(String, nullable=True)
    store_app_password = Column(String, nullable=True)
    store_suspended_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relaciones
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    clients = relationship("Client", back_populates="user", cascade="all, delete-orphan")
    security_logs = relationship("SecurityLog", back_populates="user", cascade="all, delete-orphan")
    payment_intents = relationship("PaymentIntent", foreign_keys="PaymentIntent.user_id", back_populates="user", cascade="all, delete-orphan")

class Session(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("main.id"), nullable=False)
    tlg_id = Column(BigInteger, nullable=True)
    session_id = Column(String, unique=True, index=True, nullable=False)
    refresh_token = Column(String, unique=True, index=True, nullable=False)
    fingerprint = Column(String, nullable=False)
    ip = Column(String, nullable=False)
    user_agent = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    is_active = Column(Boolean, default=True)

    # Relaciones
    user = relationship("Main", back_populates="sessions")

    @staticmethod
    def generate_session_id() -> str:
        """Genera un session_id único"""
        return secrets.token_urlsafe(32)

    @staticmethod
    def generate_refresh_token() -> str:
        """Genera un refresh_token único"""
        return secrets.token_urlsafe(64)

    @staticmethod
    def generate_fingerprint(user_agent: str, ip: str) -> str:
        """Genera un fingerprint deterministico basado en user_agent e IP"""
        fingerprint_data = f"{user_agent}:{ip}"
        return hashlib.sha256(fingerprint_data.encode()).hexdigest()

    @classmethod
    def create_session(cls, user_id: int, tlg_id: Optional[int], ip: str, user_agent: str) -> "Session":
        """Crea una nueva sesión con duración de 1 día"""
        session_id = cls.generate_session_id()
        refresh_token = cls.generate_refresh_token()
        fingerprint = cls.generate_fingerprint(user_agent, ip)
        expires_at = datetime.utcnow() + timedelta(days=1)

        return cls(
            user_id=user_id,
            tlg_id=tlg_id,
            session_id=session_id,
            refresh_token=refresh_token,
            fingerprint=fingerprint,
            ip=ip,
            user_agent=user_agent,
            expires_at=expires_at,
            is_active=True
        )

    def is_expired(self) -> bool:
        """Verifica si la sesión ha expirado"""
        return datetime.utcnow() > self.expires_at

    def deactivate(self):
        """Desactiva la sesión"""
        self.is_active = False

class SecurityLog(Base):
    __tablename__ = "security_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("main.id"), nullable=False)
    event_type = Column(String, nullable=False)  # login, logout, failed_login, etc.
    description = Column(Text, nullable=False)
    ip_address = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

    # Relaciones
    user = relationship("Main", back_populates="security_logs")

    @staticmethod
    def generate_refresh_token() -> str:
        """Genera un refresh_token único"""
        return secrets.token_urlsafe(64)

    @staticmethod
    def generate_fingerprint(user_agent: str, ip: str) -> str:
        """Genera un fingerprint basado en user_agent e IP"""
        fingerprint_data = f"{user_agent}:{ip}:{secrets.token_hex(16)}"
        return hashlib.sha256(fingerprint_data.encode()).hexdigest()

    @classmethod
    def create_session(cls, user_id: int, tlg_id: Optional[int], ip: str, user_agent: str) -> "Session":
        """Crea una nueva sesión con duración de 1 día"""
        session_id = cls.generate_session_id()
        refresh_token = cls.generate_refresh_token()
        fingerprint = cls.generate_fingerprint(user_agent, ip)
        expires_at = datetime.utcnow() + timedelta(days=1)

        return cls(
            user_id=user_id,
            tlg_id=tlg_id,
            session_id=session_id,
            refresh_token=refresh_token,
            fingerprint=fingerprint,
            ip=ip,
            user_agent=user_agent,
            expires_at=expires_at,
            is_active=True
        )

class Client(Base):
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("main.id"), nullable=False)
    nombre = Column(String, nullable=False)
    apellido = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    telefono = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relaciones
    user = relationship("Main", back_populates="clients")

class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("main.id"), nullable=False)
    nombre = Column(String, nullable=False)
    descripcion = Column(Text, nullable=True)
    precio = Column(Float, nullable=False)  # Costo interno
    precio_publico = Column(Float, nullable=True)  # Precio de venta al público
    inversion = Column(Float, nullable=True)  # Inversión inicial o costo total
    tipo = Column(String, nullable=False, default="producto")  # "producto" o "servicio"
    activo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relaciones
    user = relationship("Main", back_populates="products")

class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("main.id"), nullable=False)
    cliente_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    producto_id = Column(Integer, ForeignKey("products.id"), nullable=True)  # Opcional para compatibilidad
    producto = Column(String, nullable=False)  # Mantener para compatibilidad
    cantidad = Column(Integer, nullable=False)
    precio_unitario = Column(Float, nullable=False)
    total = Column(Float, nullable=False)
    notas = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relaciones
    user = relationship("Main", back_populates="sales")
    cliente = relationship("Client", back_populates="sales")

# Agregar relación de ventas al modelo Main
Main.sales = relationship("Sale", back_populates="user", cascade="all, delete-orphan")

# Agregar relación de ventas al modelo Client
Client.sales = relationship("Sale", back_populates="cliente", cascade="all, delete-orphan")

class Finance(Base):
    __tablename__ = "finance"

    id = Column(Integer, primary_key=True, index=True)
    total_ingresos = Column(Float, default=0.0)
    total_ganancia = Column(Float, default=0.0)
    total_egresos = Column(Float, default=0.0)
    ingresos_hoy = Column(Float, default=0.0)
    ganancia_hoy = Column(Float, default=0.0)
    egresos_hoy = Column(Float, default=0.0)
    ticket_promedio = Column(Float, default=0.0)
    ganancia_promedio = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PaymentIntent(Base):
    __tablename__ = "payment_intents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("main.id"), nullable=True)
    plan_code = Column(String, nullable=False)
    plan_label = Column(String, nullable=False)
    base_amount = Column(Float, nullable=False)
    exact_amount = Column(Float, nullable=False)
    full_name = Column(String, nullable=False)
    contact = Column(String, nullable=False)
    business_note = Column(Text, nullable=True)
    ally_id = Column(String, nullable=True)
    referral_user_id = Column(Integer, ForeignKey("main.id"), nullable=True)
    owner_user_id = Column(Integer, ForeignKey("main.id"), nullable=True)
    store_order_id = Column(Integer, ForeignKey("store_orders.id"), nullable=True)
    purpose = Column(String, nullable=False, default="membership")  # membership|store_order
    referral_commission_amount = Column(Float, nullable=False, default=0.0)
    referral_commission_paid = Column(Boolean, nullable=False, default=False)
    referral_commission_paid_at = Column(DateTime(timezone=True), nullable=True)
    payment_token = Column(String, unique=True, index=True, nullable=False)
    status = Column(String, nullable=False, default="pending")  # pending|paid|consumed|expired
    paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("Main", foreign_keys=[user_id], back_populates="payment_intents")


class StoreOrder(Base):
    __tablename__ = "store_orders"

    id = Column(Integer, primary_key=True, index=True)
    owner_user_id = Column(Integer, ForeignKey("main.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Float, nullable=False)
    total_amount = Column(Float, nullable=False)
    customer_name = Column(String, nullable=False)
    customer_contact = Column(String, nullable=False)
    customer_chat_id = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="pending")  # pending|paid|fulfilled|cancelled
    payout_status = Column(String, nullable=False, default="pending")  # pending|paid
    payment_intent_id = Column(Integer, ForeignKey("payment_intents.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    paid_at = Column(DateTime(timezone=True), nullable=True)
    payout_paid_at = Column(DateTime(timezone=True), nullable=True)
    fulfilled_at = Column(DateTime(timezone=True), nullable=True)


# Relación de pedidos de tienda del usuario dueño
Main.store_orders = relationship("StoreOrder", foreign_keys="StoreOrder.owner_user_id", cascade="all, delete-orphan")

# Agregar relación de productos al modelo Main
Main.products = relationship("Product", back_populates="user", cascade="all, delete-orphan")


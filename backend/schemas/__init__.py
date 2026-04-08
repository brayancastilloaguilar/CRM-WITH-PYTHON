# Esquemas Pydantic para validación
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

# Usuario (Main)
class UserBase(BaseModel):
    tlg_id: Optional[int] = None
    username: str
    membership_level: Optional[str] = "basic"
    ally_id: Optional[str] = None
    active: Optional[bool] = True
    banned: Optional[bool] = False
    is_super_admin: Optional[bool] = False
    telegram_chat_id: Optional[str] = None
    store_enabled: Optional[bool] = False
    store_slug: Optional[str] = None
    store_title: Optional[str] = None
    store_description: Optional[str] = None
    store_contact_email: Optional[str] = None
    store_suspended_reason: Optional[str] = None

class UserCreate(UserBase):
    password: str
    tlg_id: int  # Telegram ID OBLIGATORIO para avisos

class UserUpdate(BaseModel):
    """Schema para actualizar usuario (super admin)"""
    tlg_id: Optional[int] = None
    username: Optional[str] = None
    membership_level: Optional[str] = None
    ally_id: Optional[str] = None
    active: Optional[bool] = None
    banned: Optional[bool] = None
    is_super_admin: Optional[bool] = None
    telegram_chat_id: Optional[str] = None
    password: Optional[str] = None
    membership_expires_at: Optional[datetime] = None
    store_enabled: Optional[bool] = None
    store_slug: Optional[str] = None
    store_title: Optional[str] = None
    store_description: Optional[str] = None
    store_contact_email: Optional[str] = None
    store_app_password: Optional[str] = None
    store_suspended_reason: Optional[str] = None

class User(UserBase):
    id: int
    last_activity: Optional[datetime] = None
    created_at: datetime
    last_login_at: Optional[datetime] = None
    last_login_ip: Optional[str] = None
    membership_expires_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class UserLogin(BaseModel):
    username: str
    password: str

# Sesión
class SessionBase(BaseModel):
    user_id: int
    tlg_id: Optional[int] = None
    ip: str
    user_agent: str

class SessionCreate(SessionBase):
    pass

class SessionResponse(SessionBase):
    id: int
    session_id: str
    refresh_token: str
    fingerprint: str
    created_at: datetime
    expires_at: datetime
    is_active: bool

    class Config:
        from_attributes = True

class ClientBase(BaseModel):
    nombre: str
    apellido: str
    email: str
    telefono: Optional[str] = None

class ClientCreate(ClientBase):
    pass

class Client(ClientBase):
    id: int
    user_id: int
    created_at: datetime

    class Config:
        from_attributes = True

class ProductBase(BaseModel):
    nombre: str
    descripcion: Optional[str] = None
    precio: float  # Costo interno
    precio_publico: Optional[float] = None  # Precio de venta al público
    inversion: Optional[float] = None  # Inversión inicial o costo total
    tipo: str = "producto"  # "producto" o "servicio"
    activo: Optional[bool] = True

class ProductCreate(ProductBase):
    pass

class Product(ProductBase):
    id: int
    user_id: int
    created_at: datetime

    class Config:
        from_attributes = True

class SaleBase(BaseModel):
    cliente_id: int
    producto_id: Optional[int] = None
    producto: str
    cantidad: int
    precio_unitario: float
    total: float
    notas: Optional[str] = None

class SaleCreate(SaleBase):
    pass

class Sale(SaleBase):
    id: int
    user_id: int
    created_at: datetime

    class Config:
        from_attributes = True

class SaleResponse(Sale):
    """Respuesta de venta incluida con link de WhatsApp"""
    whatsapp_link: Optional[str] = None

class Finance(BaseModel):
    id: int
    total_ingresos: float
    total_ganancia: float
    total_egresos: float
    ingresos_hoy: float
    ganancia_hoy: float
    egresos_hoy: float
    ticket_promedio: float
    ganancia_promedio: float
    created_at: datetime

    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: User

class RefreshTokenRequest(BaseModel):
    refresh_token: str


class PaymentIntentCreate(BaseModel):
    plan_code: str
    full_name: str
    contact: str
    chat_id: str
    business_note: Optional[str] = None
    ally_id: Optional[str] = None


class PaymentIntentResponse(BaseModel):
    payment_token: str
    plan_code: str
    plan_label: str
    exact_amount: float
    base_amount: float
    transfer_account_number: str
    transfer_bank_name: Optional[str] = None
    transfer_account_holder: Optional[str] = None
    transfer_concept: str
    transfer_message: str
    status: str
    expires_at: datetime
    ally_id: Optional[str] = None


class PaymentStatusResponse(BaseModel):
    has_intent: bool
    status: Optional[str] = None
    plan_code: Optional[str] = None
    plan_label: Optional[str] = None
    exact_amount: Optional[float] = None
    transfer_account_number: Optional[str] = None
    transfer_bank_name: Optional[str] = None
    transfer_account_holder: Optional[str] = None
    transfer_concept: Optional[str] = None
    expires_at: Optional[datetime] = None
    paid_at: Optional[datetime] = None


class SpinWebhookPayload(BaseModel):
    sender_email: str
    email_html: str


class ReferralStatsResponse(BaseModel):
    referral_code: Optional[str]
    total_referidos_pagados: int
    total_ganado: float
    total_ganado_hoy: float
    total_pagado: float
    pagos_pendientes: int

# Security Log
class SecurityLogBase(BaseModel):
    user_id: int
    event_type: str
    description: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None

class SecurityLogCreate(SecurityLogBase):
    pass

class SecurityLog(SecurityLogBase):
    id: int
    timestamp: datetime

    class Config:
        from_attributes = True
"""
Configuración centralizada de planes de membresía y precios
Asegura consistencia entre pagos, usuarios y administración
"""

# Configuración de planes con precios, duración y descripciones
MEMBERSHIP_PLANS = {
    "semanal": {
        "label": "Semanal",
        "price": 35.0,  # MXN
        "days": 7,
        "description": "Plan semanal - $35 MXN"
    },
    "quincenal": {
        "label": "Quincenal",
        "price": 60.0,  # MXN
        "days": 15,
        "description": "Plan quincenal - $60 MXN"
    },
    "mensual": {
        "label": "Mensual",
        "price": 99.0,  # MXN
        "days": 30,
        "description": "Plan mensual - $99 MXN"
    },
    "suprema": {
        "label": "Suprema",
        "price": 250.0,  # MXN
        "days": 30,
        "description": "Plan suprema con tienda virtual - $250 MXN"
    },
}

# Configuración para operaciones de referencia
REFERRAL_COMMISSION_RATE = 0.20  # 20% de comisión para referidos

def get_plan_price(plan_code: str) -> float:
    """Obtiene el precio de un plan"""
    plan = MEMBERSHIP_PLANS.get((plan_code or "").lower())
    return plan["price"] if plan else None

def get_plan_days(plan_code: str) -> int:
    """Obtiene días de vigencia de un plan"""
    plan = MEMBERSHIP_PLANS.get((plan_code or "").lower())
    return plan["days"] if plan else None

def get_plan_label(plan_code: str) -> str:
    """Obtiene etiqueta legible de un plan"""
    plan = MEMBERSHIP_PLANS.get((plan_code or "").lower())
    return plan["label"] if plan else "Desconocido"

def calculate_referral_commission(base_amount: float, has_referral: bool = False) -> float:
    """Calcula comisión de referencia (20% si aplica)"""
    if not has_referral:
        return 0.0
    return round(base_amount * REFERRAL_COMMISSION_RATE, 2)

import os

os.environ['DATABASE_URL'] = 'sqlite:///./orm_database.db'
os.environ['SECRET_KEY'] = 'test-secret'
os.environ['ALGORITHM'] = 'HS256'

from sqlalchemy import func
from backend.core.database import SessionLocal
from backend.models import PaymentIntent

db = SessionLocal()

total = db.query(PaymentIntent).count()
by_status = {
    "pending": db.query(PaymentIntent).filter(PaymentIntent.status == "pending").count(),
    "paid": db.query(PaymentIntent).filter(PaymentIntent.status == "paid").count(),
    "consumed": db.query(PaymentIntent).filter(PaymentIntent.status == "consumed").count(),
    "expired": db.query(PaymentIntent).filter(PaymentIntent.status == "expired").count(),
}

paid_statuses = ["paid", "consumed"]
ingresos = db.query(func.sum(PaymentIntent.exact_amount)).filter(PaymentIntent.status.in_(paid_statuses)).scalar() or 0
egresos = db.query(func.sum(PaymentIntent.referral_commission_amount)).filter(PaymentIntent.status.in_(paid_statuses)).scalar() or 0
base = db.query(func.sum(PaymentIntent.base_amount)).filter(PaymentIntent.status.in_(paid_statuses)).scalar() or 0

print("total:", total)
print("status:", by_status)
print("sum_base_paid_consumed:", float(base))
print("sum_exact_paid_consumed:", float(ingresos))
print("sum_referral_paid_consumed:", float(egresos))
print("balance_exact_minus_referral:", float(ingresos) - float(egresos))

sample = db.query(PaymentIntent).order_by(PaymentIntent.created_at.desc()).limit(5).all()
print("last5:")
for p in sample:
    print(p.id, p.status, p.base_amount, p.exact_amount, p.referral_commission_amount, p.user_id)

db.close()

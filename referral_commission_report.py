#!/usr/bin/env python
"""
Reporte de comisiones por referidor
Ver cuánto ha ganado cada usuario a través de referidos
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.core.database import SessionLocal
from backend.models import Main, PaymentIntent
from sqlalchemy import func

def main():
    db = SessionLocal()
    
    try:
        print("\n📋 REPORTE DE COMISIONES POR REFERIDOR")
        print("=" * 70)
        
        # Obtener todos los usuarios que fueron referidores
        referrers = db.query(
            Main.id,
            Main.username,
            Main.tlg_id,
            func.sum(PaymentIntent.referral_commission_amount).label('total_commission'),
            func.count(func.distinct(PaymentIntent.id)).label('total_referrals')
        ).outerjoin(
            PaymentIntent,
            PaymentIntent.referral_user_id == Main.id
        ).filter(
            PaymentIntent.status.in_(['paid', 'consumed'])
        ).group_by(
            Main.id,
            Main.username,
            Main.tlg_id
        ).all()
        
        if not referrers:
            print("\n❌ No hay referidores con comisiones registradas\n")
            return
        
        print("\n👥 Referidores Activos:\n")
        
        total_all_commissions = 0.0
        
        for referrer in referrers:
            commission = referrer.total_commission or 0.0
            referrals_count = referrer.total_referrals or 0
            
            if commission > 0:
                total_all_commissions += commission
                print(f"  👤 @{referrer.username}")
                print(f"     Telegram ID: {referrer.tlg_id}")
                print(f"     Referidos exitosos: {referrals_count}")
                print(f"     Comisión ganada: ${commission:.2f}")
                avg_per_referral = commission / referrals_count if referrals_count > 0 else 0
                print(f"     Promedio por referido: ${avg_per_referral:.2f}")
                print()
        
        print("=" * 70)
        print(f"\n💵 TOTAL COMISIONES PAGADAS: ${total_all_commissions:.2f}\n")
        
        # Detalle de pagos con referidos
        print("📝 DETALLE DE PAGOS CON REFERIDO:\n")
        
        payments_with_referral = db.query(PaymentIntent).filter(
            PaymentIntent.referral_user_id.isnot(None),
            PaymentIntent.status.in_(['paid', 'consumed'])
        ).all()
        
        for payment in payments_with_referral:
            referrer = db.query(Main).filter(Main.id == payment.referral_user_id).first()
            print(f"  💳 Plan: {payment.plan_label}")
            print(f"     Base: ${payment.base_amount:.2f}")
            print(f"     Comisión (20%): ${payment.referral_commission_amount:.2f}")
            print(f"     → Para: @{referrer.username}")
            print(f"     Estado: {payment.status}")
            print()
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        db.close()

if __name__ == "__main__":
    main()

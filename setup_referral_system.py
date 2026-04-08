#!/usr/bin/env python
"""
Script para crear usuarios de referencia y simular pagos con comisiones
Esto demuestra cómo funcionan los egresos (gastos) = comisiones pagadas a referidores
"""
import os
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.core.database import SessionLocal, engine
from backend.core.auth import get_password_hash
from backend.models import Main, PaymentIntent

def main():
    db = SessionLocal()
    
    try:
        print("🔧 Configurando sistema de referidos\n")
        
        # 1. Verificar/crear usuario referidor (debe tener tlg_id para ser referidor)
        print("👤 Verificando usuarios disponibles para referidos...")
        existing_users = db.query(Main).filter(Main.tlg_id.isnot(None)).all()
        
        # Crear un usuario referidor si no existe
        referrer_user = db.query(Main).filter(Main.username == "referrer_user").first()
        if not referrer_user:
            print("   Creando usuario referidor...")
            referrer_user = Main(
                username="referrer_user",
                password_hash=get_password_hash("password123"),
                membership_level="mensual",
                tlg_id=999999999,  # ID único para usar como referencia
                telegram_chat_id="999999999",
                active=True,
                banned=False,
                is_super_admin=False,
                membership_expires_at=datetime.now(timezone.utc) + timedelta(days=30)
            )
            db.add(referrer_user)
            db.commit()
            db.refresh(referrer_user)
            print(f"   ✓ Usuario referidor creado: {referrer_user.username} (ID: {referrer_user.id}, tlg_id: {referrer_user.tlg_id})")
        else:
            print(f"   ✓ Usuario referidor existente: {referrer_user.username} (ID: {referrer_user.id})")
        
        print()
        
        # 2. Eliminar pagos anteriores
        print("🗑️  Limpiando pagos anteriores...")
        deleted = db.query(PaymentIntent).delete()
        db.commit()
        print(f"   ✓ Eliminados {deleted} pagos\n")
        
        # 3. Crear pagos con diferentes escenarios
        print("📝 Creando pagos de prueba CON y SIN referidos...\n")
        
        now = datetime.now(timezone.utc)
        payments = []
        
        # Pago 1: Semanal SIN referido (0% comisión)
        payment1 = PaymentIntent(
            plan_code="semanal",
            plan_label="Semanal",
            base_amount=35.0,
            exact_amount=35.25,
            full_name="User Without Referral",
            contact="-111111111",
            business_note="Test payment without referral - chat_id:-111111111",
            ally_id=None,
            referral_user_id=None,
            referral_commission_amount=0.0,  # Sin referido = sin comisión
            payment_token="test_token_semanal_no_ref",
            status="consumed",
            paid_at=now - timedelta(days=2),
            created_at=now - timedelta(days=2),
            expires_at=now + timedelta(hours=1),
            consumed_at=now,
        )
        payments.append(payment1)
        print("   ✓ Pago 1 - Semanal $35 SIN referido")
        print("      Comisión: $0.00")
        
        # Pago 2: Quincenal CON referido (20% comisión = $12.00)
        commission2 = round(60.0 * 0.20, 2)
        payment2 = PaymentIntent(
            plan_code="quincenal",
            plan_label="Quincenal",
            base_amount=60.0,
            exact_amount=60.45,
            full_name="User With Referral",
            contact="-222222222",
            business_note=f"Test payment with referral - chat_id:-222222222\nReferrer: {referrer_user.tlg_id}",
            ally_id=str(referrer_user.tlg_id),  # Usar tlg_id del referidor
            referral_user_id=referrer_user.id,  # ID del usuario que hizo el referido
            referral_commission_amount=commission2,  # 20% de $60 = $12.00
            payment_token="test_token_quincenal_ref",
            status="paid",
            paid_at=now - timedelta(hours=2),
            created_at=now - timedelta(hours=3),
            expires_at=now + timedelta(hours=1),
        )
        payments.append(payment2)
        print("   ✓ Pago 2 - Quincenal $60 CON referido")
        print(f"      Comisión: ${commission2} (20% para @{referrer_user.username})")
        
        # Pago 3: Mensual CON referido (20% comisión = $19.80)
        commission3 = round(99.0 * 0.20, 2)
        payment3 = PaymentIntent(
            plan_code="mensual",
            plan_label="Mensual",
            base_amount=99.0,
            exact_amount=99.87,
            full_name="Premium User With Referral",
            contact="-333333333",
            business_note=f"Test payment monthly with referral - chat_id:-333333333\nReferrer: {referrer_user.tlg_id}",
            ally_id=str(referrer_user.tlg_id),
            referral_user_id=referrer_user.id,
            referral_commission_amount=commission3,  # 20% de $99 = $19.80
            payment_token="test_token_mensual_ref",
            status="consumed",
            paid_at=now - timedelta(days=5),
            created_at=now - timedelta(days=5),
            expires_at=now + timedelta(hours=1),
            consumed_at=now - timedelta(days=4),
        )
        payments.append(payment3)
        print("   ✓ Pago 3 - Mensual $99 CON referido")
        print(f"      Comisión: ${commission3} (20% para @{referrer_user.username})")
        
        # Agregar todos
        db.add_all(payments)
        db.commit()
        
        print(f"\n✅ Se agregaron {len(payments)} pagos de prueba\n")
        
        # 4. Calculamos totales
        print("📊 Resumen de Ingresos y Egresos:")
        print("=" * 50)
        
        total_base = db.query(PaymentIntent).all()
        consumed_paid = [p for p in total_base if p.status in ["paid", "consumed"]]
        
        sum_base = sum(p.base_amount for p in consumed_paid)
        sum_commission = sum(p.referral_commission_amount for p in consumed_paid)
        balance = sum_base - sum_commission
        
        print(f"\n💰 INGRESOS (base_amount):")
        print(f"   - Semanal:   $35.00  (sin referido)")
        print(f"   - Quincenal: $60.00  (con referido)")
        print(f"   - Mensual:   $99.00  (con referido)")
        print(f"   TOTAL:       ${sum_base:.2f}")
        
        print(f"\n📤 EGRESOS (referral_commission_amount - 20%):")
        print(f"   - De Quincenal ($60):  ${commission2:.2f}")
        print(f"   - De Mensual ($99):    ${commission3:.2f}")
        print(f"   TOTAL PAGADO A REFERIDOR: ${sum_commission:.2f}")
        
        print(f"\n💵 BALANCE NETO (Ingresos - Egresos):")
        print(f"   ${sum_base:.2f} - ${sum_commission:.2f} = ${balance:.2f}")
        
        print(f"\n🎯 Usuario {referrer_user.username} debería recibir: ${sum_commission:.2f}")
        print("=" * 50)
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
        sys.exit(1)
    finally:
        db.close()

if __name__ == "__main__":
    main()

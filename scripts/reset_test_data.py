from backend.core.database import SessionLocal
from backend.models import Main, Sale, Client, Product, Finance, Session, SecurityLog


def reset_for_testing() -> None:
    db = SessionLocal()
    try:
        # Keep users, clean operational/testing data.
        db.query(Sale).delete(synchronize_session=False)
        db.query(Client).delete(synchronize_session=False)
        db.query(Product).delete(synchronize_session=False)
        db.query(Finance).delete(synchronize_session=False)
        db.query(Session).delete(synchronize_session=False)
        db.query(SecurityLog).delete(synchronize_session=False)

        superadmin = db.query(Main).filter(Main.username == "superadmin").first()
        if superadmin:
            superadmin.tlg_id = 5806262259

        db.commit()

        users_count = db.query(Main).count()
        sales_count = db.query(Sale).count()
        clients_count = db.query(Client).count()
        products_count = db.query(Product).count()
        finance_count = db.query(Finance).count()
        sessions_count = db.query(Session).count()
        logs_count = db.query(SecurityLog).count()

        print("RESET_OK")
        print(f"users={users_count}")
        print(f"sales={sales_count}")
        print(f"clients={clients_count}")
        print(f"products={products_count}")
        print(f"finance={finance_count}")
        print(f"sessions={sessions_count}")
        print(f"security_logs={logs_count}")
        print("superadmin_tlg_id=5806262259")
    except Exception as exc:
        db.rollback()
        raise exc
    finally:
        db.close()


if __name__ == "__main__":
    reset_for_testing()

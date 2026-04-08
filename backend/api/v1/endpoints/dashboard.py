from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.auth import get_current_user
from backend.models import Sale, Client, Product
from backend.models import Main

router = APIRouter()


def _empty_period_data():
    return {
        "ingresos": 0.0,
        "egresos": 0.0,
        "balance": 0.0,
    }


def _add_values(target: dict, ingresos: float, egresos: float):
    target["ingresos"] += ingresos
    target["egresos"] += egresos
    target["balance"] = target["ingresos"] - target["egresos"]


def _best_period(payload: dict):
    if not payload:
        return {
            "periodo": None,
            **_empty_period_data(),
        }

    best_key, best_values = max(payload.items(), key=lambda item: item[1]["balance"])
    return {
        "periodo": best_key,
        "ingresos": round(float(best_values["ingresos"]), 2),
        "egresos": round(float(best_values["egresos"]), 2),
        "balance": round(float(best_values["balance"]), 2),
    }


def _compute_financial_periods(db: Session, user_id: int):
    today = datetime.utcnow().date()
    current_year, current_week, _ = today.isocalendar()

    raw_rows = db.query(
        Sale.total,
        Sale.cantidad,
        Sale.created_at,
        Product.inversion,
        Product.precio,
    ).outerjoin(
        Product,
        Product.id == Sale.producto_id,
    ).filter(
        Sale.user_id == user_id,
    ).all()

    periodos = {
        "dia_actual": _empty_period_data(),
        "semana_1": _empty_period_data(),
        "semana_2": _empty_period_data(),
        "semana_3": _empty_period_data(),
        "mes_actual": _empty_period_data(),
        "anio_actual": _empty_period_data(),
    }

    by_day = {}
    by_week = {}
    by_month = {}
    by_year = {}

    for row in raw_rows:
        if not row.created_at:
            continue

        sale_date = row.created_at.date()
        ingresos = float(row.total or 0.0)

        # Egreso basado en inversion/costo del producto asociado a la venta.
        unit_cost = row.inversion if row.inversion is not None else row.precio
        if unit_cost is None:
            egresos = 0.0
        else:
            egresos = float(unit_cost) * int(row.cantidad or 0)

        if sale_date == today:
            _add_values(periodos["dia_actual"], ingresos, egresos)

        if sale_date.year == today.year and sale_date.month == today.month:
            week_of_month = ((sale_date.day - 1) // 7) + 1
            if week_of_month == 1:
                _add_values(periodos["semana_1"], ingresos, egresos)
            elif week_of_month == 2:
                _add_values(periodos["semana_2"], ingresos, egresos)
            elif week_of_month == 3:
                _add_values(periodos["semana_3"], ingresos, egresos)

            _add_values(periodos["mes_actual"], ingresos, egresos)

        if sale_date.year == today.year:
            _add_values(periodos["anio_actual"], ingresos, egresos)

        day_key = sale_date.isoformat()
        by_day.setdefault(day_key, _empty_period_data())
        _add_values(by_day[day_key], ingresos, egresos)

        iso_year, iso_week, _ = sale_date.isocalendar()
        week_key = f"{iso_year}-W{iso_week:02d}"
        by_week.setdefault(week_key, _empty_period_data())
        _add_values(by_week[week_key], ingresos, egresos)

        month_key = f"{sale_date.year}-{sale_date.month:02d}"
        by_month.setdefault(month_key, _empty_period_data())
        _add_values(by_month[month_key], ingresos, egresos)

        year_key = str(sale_date.year)
        by_year.setdefault(year_key, _empty_period_data())
        _add_values(by_year[year_key], ingresos, egresos)

    # Valores redondeados para la respuesta API.
    for key in periodos:
        periodos[key]["ingresos"] = round(float(periodos[key]["ingresos"]), 2)
        periodos[key]["egresos"] = round(float(periodos[key]["egresos"]), 2)
        periodos[key]["balance"] = round(float(periodos[key]["balance"]), 2)

    mejores = {
        "mejor_dia": _best_period(by_day),
        "mejor_semana": _best_period(by_week),
        "mejor_mes": _best_period(by_month),
        "mejor_anio": _best_period(by_year),
    }

    current_week_key = f"{current_year}-W{current_week:02d}"
    semana_actual = by_week.get(current_week_key, _empty_period_data())
    periodos["semana_actual"] = {
        "ingresos": round(float(semana_actual["ingresos"]), 2),
        "egresos": round(float(semana_actual["egresos"]), 2),
        "balance": round(float(semana_actual["balance"]), 2),
    }

    return periodos, mejores

@router.get("/")
def read_dashboard(current_user: Main = Depends(get_current_user), db: Session = Depends(get_db)):
    """Obtiene el resumen financiero para el dashboard"""
    try:
        # Calcular totales de ventas para este usuario
        sales_data = db.query(
            func.sum(Sale.total).label('total_ingresos'),
            func.count(Sale.id).label('total_ventas'),
            func.sum(
                func.coalesce(Product.inversion, Product.precio, 0.0) * func.coalesce(Sale.cantidad, 0)
            ).label('total_egresos')
        ).outerjoin(
            Product,
            Product.id == Sale.producto_id,
        ).filter(
            Sale.user_id == current_user.id,
        ).first()

        total_ingresos = float(sales_data.total_ingresos or 0.0)
        total_ventas = sales_data.total_ventas or 0

        # Calcular ticket promedio
        ticket_promedio = total_ingresos / total_ventas if total_ventas > 0 else 0.0

        total_egresos = float(sales_data.total_egresos or 0.0)
        total_ganancia = total_ingresos - total_egresos

        periodos, mejores = _compute_financial_periods(db, current_user.id)

        # Crear respuesta con datos calculados
        dashboard_data = {
            'id': 1,
            'total_ingresos': total_ingresos,
            'total_ganancia': total_ganancia,
            'total_egresos': total_egresos,
            'ingresos_hoy': periodos['dia_actual']['ingresos'],
            'ganancia_hoy': periodos['dia_actual']['balance'],
            'egresos_hoy': periodos['dia_actual']['egresos'],
            'ticket_promedio': ticket_promedio,
            'ganancia_promedio': (total_ganancia / total_ventas) if total_ventas > 0 else 0.0,
            'created_at': None,
            'periodos': periodos,
            'mejores': mejores,
        }

        return dashboard_data

    except Exception as e:
        print(f"Error in dashboard: {e}")
        # Devolver datos por defecto en caso de error
        return {
            'id': 1,
            'total_ingresos': 0.0,
            'total_ganancia': 0.0,
            'total_egresos': 0.0,
            'ingresos_hoy': 0.0,
            'ganancia_hoy': 0.0,
            'egresos_hoy': 0.0,
            'ticket_promedio': 0.0,
            'ganancia_promedio': 0.0,
            'created_at': None,
            'periodos': {
                'dia_actual': _empty_period_data(),
                'semana_1': _empty_period_data(),
                'semana_2': _empty_period_data(),
                'semana_3': _empty_period_data(),
                'semana_actual': _empty_period_data(),
                'mes_actual': _empty_period_data(),
                'anio_actual': _empty_period_data(),
            },
            'mejores': {
                'mejor_dia': {'periodo': None, **_empty_period_data()},
                'mejor_semana': {'periodo': None, **_empty_period_data()},
                'mejor_mes': {'periodo': None, **_empty_period_data()},
                'mejor_anio': {'periodo': None, **_empty_period_data()},
            },
        }

@router.get("/top-sales")
def get_top_sales(
    limit: int = 10,
    period: str = "all",  # "all", "month", "week", "day"
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Obtiene las mejores ventas por diferentes criterios"""
    try:
        from datetime import datetime, timedelta

        # Base query
        query = db.query(Sale).filter(Sale.user_id == current_user.id)

        # Aplicar filtro de período
        if period == "day":
            today = datetime.utcnow().date()
            query = query.filter(func.date(Sale.created_at) == today)
        elif period == "week":
            week_ago = datetime.utcnow() - timedelta(days=7)
            query = query.filter(Sale.created_at >= week_ago)
        elif period == "month":
            month_ago = datetime.utcnow() - timedelta(days=30)
            query = query.filter(Sale.created_at >= month_ago)

        # Top ventas por monto total
        top_by_amount = query.order_by(Sale.total.desc()).limit(limit).all()

        # Top productos más vendidos (por cantidad total)
        from sqlalchemy import and_
        product_sales = db.query(
            Sale.producto,
            func.sum(Sale.cantidad).label('total_cantidad'),
            func.sum(Sale.total).label('total_ingresos'),
            func.count(Sale.id).label('num_ventas')
        ).filter(Sale.user_id == current_user.id)

        if period == "day":
            product_sales = product_sales.filter(func.date(Sale.created_at) == today)
        elif period == "week":
            product_sales = product_sales.filter(Sale.created_at >= week_ago)
        elif period == "month":
            product_sales = product_sales.filter(Sale.created_at >= month_ago)

        top_products = product_sales.group_by(Sale.producto).order_by(func.sum(Sale.total).desc()).limit(limit).all()

        # Top clientes por gasto total
        client_sales = db.query(
            Client.nombre,
            Client.apellido,
            func.sum(Sale.total).label('total_gastado'),
            func.count(Sale.id).label('num_compras')
        ).join(Sale, and_(Sale.cliente_id == Client.id, Sale.user_id == current_user.id))

        if period == "day":
            client_sales = client_sales.filter(func.date(Sale.created_at) == today)
        elif period == "week":
            client_sales = client_sales.filter(Sale.created_at >= week_ago)
        elif period == "month":
            client_sales = client_sales.filter(Sale.created_at >= month_ago)

        top_clients = client_sales.group_by(Client.id, Client.nombre, Client.apellido).order_by(func.sum(Sale.total).desc()).limit(limit).all()

        return {
            "top_ventas_monto": [
                {
                    "id": sale.id,
                    "producto": sale.producto,
                    "cliente": f"{sale.cliente.nombre} {sale.cliente.apellido}" if sale.cliente else "Cliente no encontrado",
                    "total": float(sale.total),
                    "cantidad": sale.cantidad,
                    "fecha": sale.created_at.isoformat() if sale.created_at else None
                } for sale in top_by_amount
            ],
            "top_productos": [
                {
                    "producto": producto,
                    "total_cantidad": int(total_cantidad),
                    "total_ingresos": float(total_ingresos),
                    "num_ventas": int(num_ventas)
                } for producto, total_cantidad, total_ingresos, num_ventas in top_products
            ],
            "top_clientes": [
                {
                    "cliente": f"{nombre} {apellido}",
                    "total_gastado": float(total_gastado),
                    "num_compras": int(num_compras)
                } for nombre, apellido, total_gastado, num_compras in top_clients
            ],
            "periodo": period,
            "limit": limit
        }

    except Exception as e:
        print(f"Error in top sales: {e}")
        raise HTTPException(status_code=500, detail="Error al obtener top ventas")
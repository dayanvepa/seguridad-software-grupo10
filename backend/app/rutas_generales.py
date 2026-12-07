"""Rutas de soporte y generales: salud, configuración, directorio, perfil y referidos."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, current_app, jsonify, request, session

from .db import confirmar, consultar, ejecutar
from .rutas_auth import CAMPOS_CUENTA_PUBLICOS, _serializar_cuenta
from .seguridad import login_requerido, rol_requerido

bp = Blueprint("general", __name__, url_prefix="/api")

PUNTOS_POR_MES_PREMIUM = 100


@bp.get("/salud")
def salud():
    consultar("SELECT 1 AS ok", uno=True)
    return jsonify(estado="ok")


@bp.get("/config")
def config_publica():
    caso = current_app.config["CASO"]
    return jsonify(
        caso=caso["clave"],
        nombre=caso["nombre"],
        roles=caso["roles"],
        api_externa=current_app.config["EXTERNAL_API_BASE_URL"],
    )


# ----------------------------------------------------------------- Directorio
@bp.get("/directorio")
def directorio():
    """Busca cuentas activas por nombre (con filtro opcional por rol)."""
    termino = request.args.get("q", "").strip()
    rol = request.args.get("rol", "").strip()
    patron = f"%{termino}%"
    if rol:
        if rol not in ("paciente", "profesional"):
            return jsonify(resultados=[])
        resultados = consultar(
            "SELECT id, nombre, rol, especialidad, tarifa_consulta "
            "FROM cuentas WHERE estado = 'activo' AND rol = %s AND nombre LIKE %s ORDER BY nombre",
            (rol, patron),
        )
    else:
        resultados = consultar(
            "SELECT id, nombre, rol, especialidad, tarifa_consulta "
            "FROM cuentas WHERE estado = 'activo' AND rol IN ('paciente', 'profesional') AND nombre LIKE %s ORDER BY nombre",
            (patron,),
        )
    for item in resultados:
        if isinstance(item.get("tarifa_consulta"), Decimal):
            item["tarifa_consulta"] = float(item["tarifa_consulta"])
    return jsonify(resultados=resultados)


# --------------------------------------------------------------------- Perfil
@bp.get("/cuentas/<int:id_cuenta>")
@login_requerido
def ver_cuenta(id_cuenta):
    if id_cuenta != session["id_cuenta"] and session.get("rol") != "admin":
        abort(403, description="No tiene permiso para consultar esta cuenta.")
    cuenta = consultar(f"SELECT {CAMPOS_CUENTA_PUBLICOS} FROM cuentas WHERE id = %s", (id_cuenta,), uno=True)
    if not cuenta:
        abort(404)
    return jsonify(cuenta=_serializar_cuenta(cuenta))


@bp.put("/cuentas/<int:id_cuenta>")
@login_requerido
def actualizar_cuenta(id_cuenta):
    if id_cuenta != session["id_cuenta"] and session.get("rol") != "admin":
        abort(403, description="No tiene permiso para modificar esta cuenta.")

    datos = request.get_json(silent=True) or {}
    if not datos:
        abort(400, description="No hay datos para actualizar.")

    actualizaciones: dict = {}
    if "nombre" in datos:
        nombre = str(datos["nombre"]).strip()
        if not nombre or len(nombre) > 120:
            abort(400, description="El nombre es obligatorio y debe tener máximo 120 caracteres.")
        actualizaciones["nombre"] = nombre

    if "fecha_nacimiento" in datos and datos["fecha_nacimiento"]:
        try:
            fecha = datetime.strptime(str(datos["fecha_nacimiento"]).strip(), "%Y-%m-%d").date()
            if fecha >= date.today() or fecha.year < 1900:
                raise ValueError()
        except ValueError:
            abort(400, description="Fecha de nacimiento inválida.")
        actualizaciones["fecha_nacimiento"] = fecha

    if session.get("rol") == "profesional":
        if "especialidad" in datos:
            actualizaciones["especialidad"] = str(datos["especialidad"]).strip()[:120]
        if "tarifa_consulta" in datos:
            try:
                tarifa = Decimal(str(datos["tarifa_consulta"])).quantize(Decimal("0.01"))
                if tarifa < Decimal("1.00") or tarifa > Decimal("10000.00"):
                    raise InvalidOperation()
                actualizaciones["tarifa_consulta"] = tarifa
            except (InvalidOperation, ValueError):
                abort(400, description="La tarifa debe estar entre 1 y 10000 créditos.")

    if not actualizaciones:
        abort(400, description="No hay campos permitidos para actualizar.")

    asignaciones = ", ".join(f"{campo} = %s" for campo in actualizaciones)
    ejecutar(f"UPDATE cuentas SET {asignaciones} WHERE id = %s", (*actualizaciones.values(), id_cuenta))
    confirmar()

    if id_cuenta == session.get("id_cuenta") and "nombre" in actualizaciones:
        session["nombre"] = actualizaciones["nombre"]

    cuenta = consultar(f"SELECT {CAMPOS_CUENTA_PUBLICOS} FROM cuentas WHERE id = %s", (id_cuenta,), uno=True)
    return jsonify(cuenta=_serializar_cuenta(cuenta))


# ------------------------------------------------------------------ Referidos
@bp.get("/referidos")
@rol_requerido("paciente", "profesional")
def mis_referidos():
    id_cuenta = session["id_cuenta"]
    cuenta = consultar(
        "SELECT codigo_referido, puntos_referido, premium_hasta FROM cuentas WHERE id = %s",
        (id_cuenta,),
        uno=True,
    )
    lista = consultar(
        """
        SELECT r.id, c.nombre, c.rol, r.puntos_otorgados, r.creado_en
        FROM referidos r
        JOIN cuentas c ON c.id = r.referido_id
        WHERE r.referidor_id = %s
        ORDER BY r.creado_en DESC
        """,
        (id_cuenta,),
    )
    for item in lista:
        if item.get("creado_en"):
            item["creado_en"] = item["creado_en"].isoformat()

    return jsonify(
        codigo_referido=cuenta["codigo_referido"],
        puntos_referido=cuenta["puntos_referido"],
        puntos_por_mes=PUNTOS_POR_MES_PREMIUM,
        premium_hasta=cuenta["premium_hasta"].isoformat() if cuenta["premium_hasta"] else None,
        referidos=lista,
    )


@bp.post("/referidos/canjear")
@rol_requerido("paciente", "profesional")
def canjear_puntos():
    datos = request.get_json(silent=True) or {}
    try:
        meses = int(datos.get("meses", 1))
    except (TypeError, ValueError):
        abort(400, description="La cantidad de meses debe ser un número entero.")
    if meses < 1 or meses > 24:
        abort(400, description="Puede canjear entre 1 y 24 meses a la vez.")

    id_cuenta = session["id_cuenta"]
    costo_puntos = meses * PUNTOS_POR_MES_PREMIUM

    cuenta = consultar(
        "SELECT puntos_referido, premium_hasta FROM cuentas WHERE id = %s FOR UPDATE",
        (id_cuenta,),
        uno=True,
    )
    if cuenta["puntos_referido"] < costo_puntos:
        abort(400, description=f"Puntos insuficientes. Requiere {costo_puntos} puntos y tiene {cuenta['puntos_referido']}.")

    hoy = date.today()
    base = cuenta["premium_hasta"] if (cuenta["premium_hasta"] and cuenta["premium_hasta"] > hoy) else hoy
    nueva_fecha = base + timedelta(days=30 * meses)

    ejecutar(
        "UPDATE cuentas SET puntos_referido = puntos_referido - %s, premium_hasta = %s WHERE id = %s",
        (costo_puntos, nueva_fecha, id_cuenta),
    )
    confirmar()

    return jsonify(
        mensaje=f"Canje exitoso: {meses} mes(es) de suscripción premium activados hasta {nueva_fecha.isoformat()}.",
        puntos_restantes=cuenta["puntos_referido"] - costo_puntos,
        premium_hasta=nueva_fecha.isoformat(),
    )

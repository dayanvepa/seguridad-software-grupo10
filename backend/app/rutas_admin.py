"""Panel de administración: gestión y verificación de profesionales de salud."""
from decimal import Decimal
from pathlib import Path

from flask import Blueprint, abort, current_app, jsonify, send_from_directory

from . import correo
from .db import confirmar, consultar, ejecutar
from .seguridad import rol_requerido

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/profesionales")
@rol_requerido("admin")
def listar_profesionales():
    filas = consultar(
        """
        SELECT id, nombre, email, estado, fecha_nacimiento,
               especialidad, tarifa_consulta,
               CASE WHEN tarjeta_profesional_archivo IS NOT NULL AND tarjeta_profesional_archivo != '' THEN 1 ELSE 0 END AS tiene_tarjeta,
               creado_en
        FROM cuentas
        WHERE rol = 'profesional'
        ORDER BY FIELD(estado, 'pendiente', 'activo', 'rechazado', 'suspendido'), creado_en DESC
        """
    )
    for fila in filas:
        if isinstance(fila.get("tarifa_consulta"), Decimal):
            fila["tarifa_consulta"] = float(fila["tarifa_consulta"])
        if fila.get("fecha_nacimiento"):
            fila["fecha_nacimiento"] = fila["fecha_nacimiento"].isoformat()
        if fila.get("creado_en"):
            fila["creado_en"] = fila["creado_en"].isoformat()
        fila["tiene_tarjeta"] = bool(fila["tiene_tarjeta"])
    return jsonify(profesionales=filas)


@bp.get("/profesionales/<int:id_cuenta>/tarjeta")
@rol_requerido("admin")
def ver_tarjeta_profesional(id_cuenta):
    cuenta = consultar(
        "SELECT tarjeta_profesional_archivo FROM cuentas WHERE id = %s AND rol = 'profesional'",
        (id_cuenta,),
        uno=True,
    )
    if not cuenta or not cuenta["tarjeta_profesional_archivo"]:
        abort(404, description="El profesional no tiene tarjeta profesional adjunta.")

    nombre_archivo = Path(cuenta["tarjeta_profesional_archivo"]).name
    directorio = Path(current_app.config["UPLOAD_DIR"])
    if not (directorio / nombre_archivo).is_file():
        abort(404, description="El archivo de la tarjeta profesional no existe en el servidor.")
    return send_from_directory(directorio, nombre_archivo)


@bp.post("/profesionales/<int:id_cuenta>/aprobar")
@rol_requerido("admin")
def aprobar_profesional(id_cuenta):
    cuenta = consultar(
        "SELECT id, nombre, email, estado FROM cuentas WHERE id = %s AND rol = 'profesional'",
        (id_cuenta,),
        uno=True,
    )
    if not cuenta:
        abort(404, description="Profesional no encontrado.")
    if cuenta["estado"] == "activo":
        return jsonify(mensaje="La cuenta del profesional ya estaba activa.")

    ejecutar("UPDATE cuentas SET estado = 'activo' WHERE id = %s", (id_cuenta,))
    confirmar()

    correo.enviar(
        cuenta["email"],
        "Cuenta profesional aprobada en HealthSync",
        f"Hola {cuenta['nombre']}, un administrador ha validado sus credenciales. "
        "Su cuenta ya está activa y visible en el directorio de HealthSync.",
    )
    return jsonify(mensaje=f"Profesional '{cuenta['nombre']}' aprobado y notificado por correo.")


@bp.post("/profesionales/<int:id_cuenta>/rechazar")
@rol_requerido("admin")
def rechazar_profesional(id_cuenta):
    cuenta = consultar(
        "SELECT id, nombre, email, estado FROM cuentas WHERE id = %s AND rol = 'profesional'",
        (id_cuenta,),
        uno=True,
    )
    if not cuenta:
        abort(404, description="Profesional no encontrado.")

    ejecutar("UPDATE cuentas SET estado = 'rechazado' WHERE id = %s", (id_cuenta,))
    confirmar()

    correo.enviar(
        cuenta["email"],
        "Solicitud de registro rechazada en HealthSync",
        f"Hola {cuenta['nombre']}, lamentamos informarle que su solicitud de registro como profesional "
        "no pudo ser aprobada. Por favor verifique su documentación e intente nuevamente.",
    )
    return jsonify(mensaje=f"Profesional '{cuenta['nombre']}' rechazado y notificado por correo.")

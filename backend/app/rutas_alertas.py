"""Alertas de salud programadas: configuración de umbrales e historial de notificaciones."""
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, jsonify, request, session

from .db import confirmar, consultar, ejecutar
from .rutas_wearables import ESQUEMAS_SOPORTADOS
from .seguridad import rol_requerido

bp = Blueprint("alertas", __name__, url_prefix="/api/alertas")

OPERADORES_VALIDOS = {">", "<", ">=", "<="}


def _serializar_alerta(a: dict) -> dict:
    item = dict(a)
    if isinstance(item.get("umbral"), Decimal):
        item["umbral"] = float(item["umbral"])
    item["notificar_profesional"] = bool(item.get("notificar_profesional"))
    item["activa"] = bool(item.get("activa"))
    if item.get("ultima_activacion"):
        item["ultima_activacion"] = item["ultima_activacion"].isoformat()
    if item.get("creado_en"):
        item["creado_en"] = item["creado_en"].isoformat()
    return item


@bp.get("")
@rol_requerido("paciente")
def listar_alertas():
    filas = consultar(
        """
        SELECT a.*, p.nombre AS profesional_nombre
        FROM alertas_configuradas a
        LEFT JOIN cuentas p ON p.id = a.profesional_id
        WHERE a.paciente_id = %s
        ORDER BY a.creado_en DESC
        """,
        (session["id_cuenta"],),
    )
    return jsonify(alertas=[_serializar_alerta(f) for f in filas])


@bp.post("")
@rol_requerido("paciente")
def crear_alerta():
    datos = request.get_json(silent=True) or {}
    tipo_metrica = str(datos.get("tipo_metrica", "")).strip()
    operador = str(datos.get("operador", "")).strip()
    notificar_profesional = bool(datos.get("notificar_profesional", False))
    profesional_id = datos.get("profesional_id")

    if tipo_metrica not in ESQUEMAS_SOPORTADOS:
        abort(400, description="Tipo de métrica inválido.")
    if operador not in OPERADORES_VALIDOS:
        abort(400, description="Operador inválido. Use >, <, >= o <=.")
    try:
        umbral = Decimal(str(datos.get("umbral"))).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        abort(400, description="El umbral debe ser un valor numérico válido.")

    prof_id_limpio = None
    if notificar_profesional:
        try:
            prof_id_limpio = int(profesional_id)
        except (TypeError, ValueError):
            abort(400, description="Debe seleccionar un profesional vinculado para notificarle.")
        prof = consultar(
            "SELECT id FROM cuentas WHERE id = %s AND rol = 'profesional' AND estado = 'activo'",
            (prof_id_limpio,),
            uno=True,
        )
        if not prof:
            abort(404, description="El profesional seleccionado no está disponible.")

    nuevo_id = ejecutar(
        """
        INSERT INTO alertas_configuradas
            (paciente_id, tipo_metrica, operador, umbral, notificar_profesional, profesional_id, activa)
        VALUES (%s, %s, %s, %s, %s, %s, TRUE)
        """,
        (session["id_cuenta"], tipo_metrica, operador, umbral, notificar_profesional, prof_id_limpio),
    )
    confirmar()
    return jsonify(id=nuevo_id, mensaje="Alerta configurada correctamente."), 201


@bp.put("/<int:id_alerta>")
@rol_requerido("paciente")
def actualizar_alerta(id_alerta):
    alerta = consultar(
        "SELECT * FROM alertas_configuradas WHERE id = %s AND paciente_id = %s",
        (id_alerta, session["id_cuenta"]),
        uno=True,
    )
    if not alerta:
        abort(404, description="Alerta no encontrada.")

    datos = request.get_json(silent=True) or {}
    activa = bool(datos.get("activa", alerta["activa"]))
    ejecutar(
        "UPDATE alertas_configuradas SET activa = %s WHERE id = %s AND paciente_id = %s",
        (activa, id_alerta, session["id_cuenta"]),
    )
    confirmar()
    return jsonify(mensaje="Estado de la alerta actualizado.", activa=activa)


@bp.delete("/<int:id_alerta>")
@rol_requerido("paciente")
def eliminar_alerta(id_alerta):
    alerta = consultar(
        "SELECT id FROM alertas_configuradas WHERE id = %s AND paciente_id = %s",
        (id_alerta, session["id_cuenta"]),
        uno=True,
    )
    if not alerta:
        abort(404, description="Alerta no encontrada.")
    ejecutar("DELETE FROM alertas_configuradas WHERE id = %s AND paciente_id = %s", (id_alerta, session["id_cuenta"]))
    confirmar()
    return jsonify(mensaje="Alerta eliminada.")


@bp.get("/historial")
@rol_requerido("paciente", "profesional")
def historial_alertas():
    usuario_id = session["id_cuenta"]
    rol = session["rol"]
    if rol == "paciente":
        filas = consultar(
            """
            SELECT d.*, u.nombre AS paciente_nombre, p.nombre AS profesional_nombre
            FROM alertas_disparadas d
            JOIN cuentas u ON u.id = d.paciente_id
            LEFT JOIN cuentas p ON p.id = d.profesional_id
            WHERE d.paciente_id = %s
            ORDER BY d.disparada_en DESC, d.id DESC
            LIMIT 50
            """,
            (usuario_id,),
        )
    else:
        filas = consultar(
            """
            SELECT d.*, u.nombre AS paciente_nombre, p.nombre AS profesional_nombre
            FROM alertas_disparadas d
            JOIN cuentas u ON u.id = d.paciente_id
            LEFT JOIN cuentas p ON p.id = d.profesional_id
            WHERE d.profesional_id = %s AND d.notificado_profesional = TRUE
            ORDER BY d.disparada_en DESC, d.id DESC
            LIMIT 50
            """,
            (usuario_id,),
        )

    for f in filas:
        if isinstance(f.get("valor_registrado"), Decimal):
            f["valor_registrado"] = float(f["valor_registrado"])
        if isinstance(f.get("umbral"), Decimal):
            f["umbral"] = float(f["umbral"])
        f["notificado_paciente"] = bool(f.get("notificado_paciente"))
        f["notificado_profesional"] = bool(f.get("notificado_profesional"))
        if f.get("disparada_en"):
            f["disparada_en"] = f["disparada_en"].isoformat()

    return jsonify(historial=filas)

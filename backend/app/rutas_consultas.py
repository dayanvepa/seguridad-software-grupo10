"""Consultas médicas virtuales: directorio, agenda, cobro, consentimiento, notas clínicas e historial."""
from datetime import datetime, timezone
from decimal import Decimal

from flask import Blueprint, abort, jsonify, request, session

from . import correo
from .db import confirmar, consultar, ejecutar
from .seguridad import login_requerido, rol_requerido

bp = Blueprint("consultas", __name__, url_prefix="/api/consultas")


def _serializar_consulta(c: dict) -> dict:
    item = dict(c)
    if isinstance(item.get("costo_creditos"), Decimal):
        item["costo_creditos"] = float(item["costo_creditos"])
    if item.get("fecha_hora"):
        item["fecha_hora"] = item["fecha_hora"].isoformat()
    if item.get("creado_en"):
        item["creado_en"] = item["creado_en"].isoformat()
    if item.get("actualizado_en"):
        item["actualizado_en"] = item["actualizado_en"].isoformat()
    item["consentimiento_wearable"] = bool(item.get("consentimiento_wearable"))
    return item


@bp.get("/profesionales")
@login_requerido
def listar_profesionales_disponibles():
    filas = consultar(
        """
        SELECT id, nombre, especialidad, tarifa_consulta
        FROM cuentas
        WHERE rol = 'profesional' AND estado = 'activo'
        ORDER BY nombre
        """
    )
    for f in filas:
        if isinstance(f.get("tarifa_consulta"), Decimal):
            f["tarifa_consulta"] = float(f["tarifa_consulta"])
    return jsonify(profesionales=filas)


@bp.get("")
@rol_requerido("paciente", "profesional")
def listar_consultas():
    usuario_id = session["id_cuenta"]
    rol = session["rol"]
    if rol == "paciente":
        filas = consultar(
            """
            SELECT c.*, p.nombre AS profesional_nombre, p.especialidad AS profesional_especialidad,
                   u.nombre AS paciente_nombre
            FROM consultas c
            JOIN cuentas p ON p.id = c.profesional_id
            JOIN cuentas u ON u.id = c.paciente_id
            WHERE c.paciente_id = %s
            ORDER BY c.fecha_hora DESC, c.id DESC
            """,
            (usuario_id,),
        )
    else:
        filas = consultar(
            """
            SELECT c.*, p.nombre AS profesional_nombre, p.especialidad AS profesional_especialidad,
                   u.nombre AS paciente_nombre
            FROM consultas c
            JOIN cuentas p ON p.id = c.profesional_id
            JOIN cuentas u ON u.id = c.paciente_id
            WHERE c.profesional_id = %s
            ORDER BY c.fecha_hora DESC, c.id DESC
            """,
            (usuario_id,),
        )
    return jsonify(consultas=[_serializar_consulta(f) for f in filas])


@bp.post("")
@rol_requerido("paciente")
def agendar_consulta():
    datos = request.get_json(silent=True) or {}
    paciente_id = session["id_cuenta"]

    try:
        profesional_id = int(datos.get("profesional_id"))
    except (TypeError, ValueError):
        abort(400, description="Debe seleccionar un profesional de salud válido.")

    fecha_str = str(datos.get("fecha_hora", "")).strip()
    motivo = str(datos.get("motivo", "")).strip()
    consentimiento = bool(datos.get("consentimiento_wearable", False))

    if not fecha_str:
        abort(400, description="La fecha y hora de la consulta son obligatorias.")
    try:
        dt = datetime.fromisoformat(fecha_str.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            fecha_hora = dt.astimezone(timezone.utc).replace(tzinfo=None)
        else:
            fecha_hora = dt
    except ValueError:
        abort(400, description="Formato de fecha y hora inválido.")

    ahora_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if fecha_hora <= ahora_utc:
        abort(400, description="La fecha y hora de la consulta debe ser posterior al momento actual.")

    if not motivo or len(motivo) > 500:
        abort(400, description="El motivo de la consulta es obligatorio (máximo 500 caracteres).")

    # Bloqueo en orden determinístico para evitar interbloqueos y condiciones de carrera
    ids_ordenados = sorted([paciente_id, profesional_id])
    cuentas = consultar(
        "SELECT id, nombre, email, rol, estado, saldo_creditos, tarifa_consulta "
        "FROM cuentas WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
        (ids_ordenados[0], ids_ordenados[1]),
    )
    mapa = {c["id"]: c for c in cuentas}
    paciente = mapa.get(paciente_id)
    profesional = mapa.get(profesional_id)

    if not profesional or profesional["rol"] != "profesional" or profesional["estado"] != "activo":
        abort(404, description="El profesional seleccionado no está disponible.")

    costo = Decimal(str(profesional["tarifa_consulta"]))
    saldo_actual = Decimal(str(paciente["saldo_creditos"]))
    if saldo_actual < costo:
        abort(
            400,
            description=f"Saldo insuficiente. La consulta cuesta {float(costo):.2f} créditos y su saldo es {float(saldo_actual):.2f}.",
        )

    ejecutar("UPDATE cuentas SET saldo_creditos = saldo_creditos - %s WHERE id = %s", (costo, paciente_id))
    ejecutar("UPDATE cuentas SET saldo_creditos = saldo_creditos + %s WHERE id = %s", (costo, profesional_id))
    consulta_id = ejecutar(
        """
        INSERT INTO consultas
            (paciente_id, profesional_id, fecha_hora, motivo, estado, costo_creditos, consentimiento_wearable)
        VALUES (%s, %s, %s, %s, 'agendada', %s, %s)
        """,
        (paciente_id, profesional_id, fecha_hora, motivo, costo, consentimiento),
    )
    confirmar()

    correo.enviar(
        paciente["email"],
        "Consulta médica confirmada en HealthSync",
        f"Hola {paciente['nombre']}, su consulta con {profesional['nombre']} fue confirmada para {fecha_hora.strftime('%Y-%m-%d %H:%M')}. "
        f"Se descontaron {float(costo):.2f} créditos de su saldo.",
    )
    correo.enviar(
        profesional["email"],
        "Nueva consulta agendada en HealthSync",
        f"Hola {profesional['nombre']}, el paciente {paciente['nombre']} agendó una consulta para {fecha_hora.strftime('%Y-%m-%d %H:%M')}. "
        f"Motivo: {motivo}.",
    )

    return jsonify(
        id=consulta_id,
        mensaje="Consulta agendada y pagada exitosamente.",
        costo_creditos=float(costo),
        nuevo_saldo=float(saldo_actual - costo),
    ), 201


@bp.put("/<int:id_consulta>/consentimiento")
@rol_requerido("paciente")
def actualizar_consentimiento(id_consulta):
    datos = request.get_json(silent=True) or {}
    consentimiento = bool(datos.get("consentimiento_wearable", False))

    consulta = consultar(
        "SELECT id FROM consultas WHERE id = %s AND paciente_id = %s",
        (id_consulta, session["id_cuenta"]),
        uno=True,
    )
    if not consulta:
        abort(404, description="Consulta no encontrada.")

    ejecutar(
        "UPDATE consultas SET consentimiento_wearable = %s WHERE id = %s",
        (consentimiento, id_consulta),
    )
    confirmar()
    return jsonify(
        mensaje="Consentimiento actualizado.",
        consentimiento_wearable=consentimiento,
    )


@bp.get("/<int:id_consulta>/metricas-paciente")
@rol_requerido("profesional")
def ver_metricas_paciente(id_consulta):
    consulta = consultar(
        """
        SELECT id, paciente_id, consentimiento_wearable
        FROM consultas
        WHERE id = %s AND profesional_id = %s
        """,
        (id_consulta, session["id_cuenta"]),
        uno=True,
    )
    if not consulta:
        abort(404, description="Consulta no encontrada o no asignada a usted.")
    if not consulta["consentimiento_wearable"]:
        abort(403, description="El paciente no ha otorgado consentimiento explícito para compartir sus métricas de wearable en esta consulta.")

    metricas = consultar(
        """
        SELECT id, tipo_metrica, valor, unidad, registrado_en
        FROM metricas_wearable
        WHERE paciente_id = %s
        ORDER BY registrado_en DESC, id DESC
        LIMIT 50
        """,
        (consulta["paciente_id"],),
    )
    for m in metricas:
        if isinstance(m.get("valor"), Decimal):
            m["valor"] = float(m["valor"])
        if m.get("registrado_en"):
            m["registrado_en"] = m["registrado_en"].isoformat()

    return jsonify(metricas=metricas)


@bp.put("/<int:id_consulta>/notas")
@rol_requerido("profesional")
def guardar_notas_clinicas(id_consulta):
    datos = request.get_json(silent=True) or {}
    consulta = consultar(
        "SELECT id, estado FROM consultas WHERE id = %s AND profesional_id = %s",
        (id_consulta, session["id_cuenta"]),
        uno=True,
    )
    if not consulta:
        abort(404, description="Consulta no encontrada o no asignada a usted.")

    diagnostico = str(datos.get("diagnostico_resumido", "")).strip()[:500]
    notas = str(datos.get("notas_clinicas", "")).strip()[:5000]
    estado = str(datos.get("estado", "completada")).strip()
    if estado not in ("agendada", "en_curso", "completada"):
        abort(400, description="Estado de consulta inválido.")

    ejecutar(
        """
        UPDATE consultas
        SET diagnostico_resumido = %s, notas_clinicas = %s, estado = %s
        WHERE id = %s
        """,
        (diagnostico or None, notas or None, estado, id_consulta),
    )
    confirmar()
    return jsonify(mensaje="Notas clínicas y diagnóstico guardados correctamente.")

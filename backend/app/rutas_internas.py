"""Endpoints internos para los robots C++ (servicios "worker" y "worker-alertas").

Cada petición debe traer el encabezado X-Internal-Token con el valor de WORKER_TOKEN.
"""
import hmac
from decimal import Decimal
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, request

from . import correo
from .db import confirmar, consultar, ejecutar

bp = Blueprint("interno", __name__, url_prefix="/api/internal")


def _cumple_umbral(valor: Decimal, operador: str, umbral: Decimal) -> bool:
    if operador == ">":
        return valor > umbral
    if operador == "<":
        return valor < umbral
    if operador == ">=":
        return valor >= umbral
    if operador == "<=":
        return valor <= umbral
    return False


@bp.before_request
def verificar_token():
    recibido = request.headers.get("X-Internal-Token", "")
    esperado = current_app.config["WORKER_TOKEN"]
    if not hmac.compare_digest(recibido, esperado):
        abort(401)


@bp.get("/pendientes")
def pendientes():
    """Profesionales pendientes con documentación completa, una por línea: id|nombre|email."""
    cuentas = consultar(
        """
        SELECT id, nombre, email, tarjeta_profesional_archivo
        FROM cuentas
        WHERE rol = 'profesional'
          AND estado = 'pendiente'
          AND fecha_nacimiento IS NOT NULL
          AND tarjeta_profesional_archivo IS NOT NULL
          AND tarjeta_profesional_archivo != ''
        ORDER BY id
        """
    )
    directorio = Path(current_app.config["UPLOAD_DIR"])
    lineas = []
    for c in cuentas:
        archivo = directorio / Path(c["tarjeta_profesional_archivo"]).name
        if archivo.is_file():
            # Sanitizar saltos de línea o separadores por seguridad
            nombre_limpio = str(c["nombre"]).replace("|", " ").replace("\n", " ").replace("\r", " ")
            email_limpio = str(c["email"]).replace("|", " ").replace("\n", " ").replace("\r", " ")
            lineas.append(f"{c['id']}|{nombre_limpio}|{email_limpio}")
    return Response("\n".join(lineas) + ("\n" if lineas else ""), mimetype="text/plain")


@bp.post("/profesionales/<int:id_cuenta>/validar")
def validar_profesional(id_cuenta):
    """Activa una solicitud de profesional si su documentación está completa y envía correo."""
    cuenta = consultar(
        """
        SELECT id, nombre, email, estado, fecha_nacimiento, tarjeta_profesional_archivo
        FROM cuentas
        WHERE id = %s AND rol = 'profesional'
        """,
        (id_cuenta,),
        uno=True,
    )
    if not cuenta:
        abort(404)
    if cuenta["estado"] != "pendiente":
        return Response("YA_PROCESADA\n", mimetype="text/plain")

    if not cuenta["fecha_nacimiento"] or not cuenta["tarjeta_profesional_archivo"]:
        return Response("INCOMPLETA\n", status=422, mimetype="text/plain")

    archivo = Path(current_app.config["UPLOAD_DIR"]) / Path(cuenta["tarjeta_profesional_archivo"]).name
    if not archivo.is_file():
        return Response("SIN_ARCHIVO\n", status=422, mimetype="text/plain")

    ejecutar("UPDATE cuentas SET estado = 'activo' WHERE id = %s", (id_cuenta,))
    confirmar()

    correo.enviar(
        cuenta["email"],
        "Cuenta profesional activada en HealthSync",
        f"Hola {cuenta['nombre']}, su documentación profesional fue validada automáticamente. "
        "Su cuenta ya está activa y visible en el directorio de HealthSync.",
    )
    return Response("ACTIVADA\n", mimetype="text/plain")


@bp.post("/evaluar-alertas")
def evaluar_alertas():
    """Evalúa las métricas más recientes de pacientes activos contra sus umbrales configurados."""
    alertas = consultar(
        """
        SELECT a.id, a.paciente_id, a.tipo_metrica, a.operador, a.umbral,
               a.notificar_profesional, a.profesional_id, a.ultimo_metrica_evaluada_id,
               p.nombre AS paciente_nombre, p.email AS paciente_email,
               pr.nombre AS profesional_nombre, pr.email AS profesional_email, pr.estado AS profesional_estado
        FROM alertas_configuradas a
        JOIN cuentas p ON p.id = a.paciente_id
        LEFT JOIN cuentas pr ON pr.id = a.profesional_id
        WHERE a.activa = TRUE AND p.estado = 'activo'
        ORDER BY a.id
        """
    )

    evaluadas = 0
    disparadas = 0

    for alerta in alertas:
        ultima_metrica = consultar(
            """
            SELECT id, valor, unidad, registrado_en
            FROM metricas_wearable
            WHERE paciente_id = %s AND tipo_metrica = %s
            ORDER BY registrado_en DESC, id DESC
            LIMIT 1
            """,
            (alerta["paciente_id"], alerta["tipo_metrica"]),
            uno=True,
        )
        if not ultima_metrica:
            continue

        evaluadas += 1
        if alerta["ultimo_metrica_evaluada_id"] == ultima_metrica["id"]:
            continue

        valor = Decimal(str(ultima_metrica["valor"]))
        umbral = Decimal(str(alerta["umbral"]))

        ejecutar(
            "UPDATE alertas_configuradas SET ultimo_metrica_evaluada_id = %s WHERE id = %s",
            (ultima_metrica["id"], alerta["id"]),
        )

        if _cumple_umbral(valor, alerta["operador"], umbral):
            disparadas += 1
            mensaje = (
                f"Alerta de {alerta['tipo_metrica']}: valor {float(valor):.2f} {ultima_metrica['unidad']} "
                f"cumplió la condición {alerta['operador']} {float(umbral):.2f} {ultima_metrica['unidad']}."
            )

            notificado_pac = correo.enviar(
                alerta["paciente_email"],
                f"Alerta de salud HealthSync: {alerta['tipo_metrica']}",
                f"Hola {alerta['paciente_nombre']},\n\n{mensaje}\n"
                f"Fecha de lectura: {ultima_metrica['registrado_en']}.\n"
                "Revise su panel de HealthSync o consulte con su profesional de salud.",
            )

            notificado_prof = False
            if (
                alerta["notificar_profesional"]
                and alerta["profesional_id"]
                and alerta["profesional_email"]
                and alerta["profesional_estado"] == "activo"
            ):
                notificado_prof = correo.enviar(
                    alerta["profesional_email"],
                    f"Alerta de paciente {alerta['paciente_nombre']} ({alerta['tipo_metrica']})",
                    f"Hola {alerta['profesional_nombre']},\n\n"
                    f"El paciente {alerta['paciente_nombre']} activó una alerta de salud autorizada:\n"
                    f"{mensaje}\nFecha de lectura: {ultima_metrica['registrado_en']}.",
                )

            ejecutar(
                """
                INSERT INTO alertas_disparadas (
                    alerta_id, paciente_id, profesional_id, metrica_id,
                    tipo_metrica, valor_registrado, unidad, umbral, operador,
                    mensaje, notificado_paciente, notificado_profesional
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    alerta["id"],
                    alerta["paciente_id"],
                    alerta["profesional_id"] if alerta["notificar_profesional"] else None,
                    ultima_metrica["id"],
                    alerta["tipo_metrica"],
                    valor,
                    ultima_metrica["unidad"],
                    umbral,
                    alerta["operador"],
                    mensaje,
                    notificado_pac,
                    notificado_prof,
                ),
            )
            ejecutar(
                "UPDATE alertas_configuradas SET ultima_activacion = NOW() WHERE id = %s",
                (alerta["id"],),
            )

    confirmar()
    return Response(f"{evaluadas}|{disparadas}\n", mimetype="text/plain")

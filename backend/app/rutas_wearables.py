"""Sincronización de dispositivos wearables e importación desde Open mHealth."""
from datetime import datetime
from decimal import Decimal

from flask import Blueprint, abort, current_app, jsonify, request, session

from . import api_externa
from .db import confirmar, consultar, ejecutar
from .seguridad import rol_requerido

bp = Blueprint("wearables", __name__, url_prefix="/api/wearables")

ESQUEMAS_SOPORTADOS = {
    "heart-rate": ("heart_rate", "beats/min", "Frecuencia cardíaca"),
    "step-count": ("step_count", "steps", "Pasos diarios"),
    "oxygen-saturation": ("oxygen_saturation", "%", "Saturación de oxígeno"),
    "sleep-duration": ("sleep_duration", "h", "Horas de sueño"),
}


def _parsear_fecha_iso(valor: str) -> datetime:
    texto = str(valor).replace("Z", "+00:00")
    dt = datetime.fromisoformat(texto)
    return dt.replace(tzinfo=None)


@bp.get("/dispositivos")
@rol_requerido("paciente")
def listar_dispositivos():
    filas = consultar(
        """
        SELECT id, nombre_dispositivo, fabricante, identificador_externo,
               activo, ultima_sincronizacion, creado_en
        FROM dispositivos_wearable
        WHERE paciente_id = %s
        ORDER BY creado_en DESC
        """,
        (session["id_cuenta"],),
    )
    for f in filas:
        f["activo"] = bool(f["activo"])
        if f.get("ultima_sincronizacion"):
            f["ultima_sincronizacion"] = f["ultima_sincronizacion"].isoformat()
        if f.get("creado_en"):
            f["creado_en"] = f["creado_en"].isoformat()
    return jsonify(dispositivos=filas)


@bp.post("/dispositivos")
@rol_requerido("paciente")
def vincular_dispositivo():
    datos = request.get_json(silent=True) or {}
    nombre = str(datos.get("nombre_dispositivo", "")).strip()
    fabricante = str(datos.get("fabricante", "")).strip()
    identificador = str(datos.get("identificador_externo", "")).strip() or str(session["id_cuenta"])

    if not nombre or len(nombre) > 120:
        abort(400, description="El nombre del dispositivo es obligatorio (máximo 120 caracteres).")
    if not fabricante or len(fabricante) > 80:
        abort(400, description="El fabricante es obligatorio (máximo 80 caracteres).")
    if len(identificador) > 64:
        abort(400, description="El identificador externo no puede superar 64 caracteres.")

    nuevo_id = ejecutar(
        """
        INSERT INTO dispositivos_wearable (paciente_id, nombre_dispositivo, fabricante, identificador_externo)
        VALUES (%s, %s, %s, %s)
        """,
        (session["id_cuenta"], nombre, fabricante, identificador),
    )
    confirmar()
    return jsonify(id=nuevo_id, mensaje="Dispositivo wearable vinculado correctamente."), 201


@bp.delete("/dispositivos/<int:id_dispositivo>")
@rol_requerido("paciente")
def desvincular_dispositivo(id_dispositivo):
    disp = consultar(
        "SELECT id FROM dispositivos_wearable WHERE id = %s AND paciente_id = %s",
        (id_dispositivo, session["id_cuenta"]),
        uno=True,
    )
    if not disp:
        abort(404, description="Dispositivo no encontrado.")
    ejecutar("DELETE FROM dispositivos_wearable WHERE id = %s AND paciente_id = %s", (id_dispositivo, session["id_cuenta"]))
    confirmar()
    return jsonify(mensaje="Dispositivo desvinculado.")


@bp.post("/sincronizar")
@rol_requerido("paciente")
def sincronizar_metricas():
    datos = request.get_json(silent=True) or {}
    paciente_id = session["id_cuenta"]

    dispositivo_id = datos.get("dispositivo_id")
    if dispositivo_id is not None:
        dispositivo = consultar(
            "SELECT id, identificador_externo FROM dispositivos_wearable WHERE id = %s AND paciente_id = %s",
            (dispositivo_id, paciente_id),
            uno=True,
        )
    else:
        dispositivo = consultar(
            "SELECT id, identificador_externo FROM dispositivos_wearable WHERE paciente_id = %s AND activo = TRUE ORDER BY id LIMIT 1",
            (paciente_id,),
            uno=True,
        )

    if not dispositivo:
        abort(400, description="Debe vincular al menos un dispositivo wearable antes de sincronizar.")

    try:
        dias = int(datos.get("dias", 3))
    except (TypeError, ValueError):
        abort(400, description="'dias' debe ser un número entero entre 1 y 30.")
    dias = min(max(dias, 1), 30)

    esquemas_solicitados = datos.get("esquemas")
    if esquemas_solicitados:
        if not isinstance(esquemas_solicitados, list):
            abort(400, description="'esquemas' debe ser una lista.")
        esquemas = [e for e in esquemas_solicitados if e in ESQUEMAS_SOPORTADOS]
        if not esquemas:
            abort(400, description="Ninguno de los esquemas solicitados es válido.")
    else:
        esquemas = list(ESQUEMAS_SOPORTADOS.keys())

    importadas = 0
    total_recibidas = 0
    identificador = dispositivo["identificador_externo"]

    try:
        for esquema in esquemas:
            campo_cuerpo, unidad_defecto, _ = ESQUEMAS_SOPORTADOS[esquema]
            respuesta = api_externa.get(
                api_externa.url("dataPoints"),
                params={"schema": esquema, "usuario": identificador, "dias": dias},
            )
            if respuesta.status_code != 200:
                return jsonify(error=f"La API Open mHealth devolvió estado {respuesta.status_code}."), 502

            puntos = respuesta.json()
            if not isinstance(puntos, list):
                continue

            for punto in puntos:
                header = punto.get("header") or {}
                body = punto.get("body") or {}
                medicion = body.get(campo_cuerpo) or {}
                tiempo = (body.get("effective_time_frame") or {}).get("date_time") or header.get("creation_date_time")
                externo_id = str(header.get("id", "")).strip()[:64]
                valor = medicion.get("value")
                unidad = str(medicion.get("unit", unidad_defecto))[:32]
                if not externo_id or valor is None or not tiempo:
                    continue

                total_recibidas += 1
                registrado_en = _parsear_fecha_iso(tiempo)
                existe = consultar(
                    "SELECT id FROM metricas_wearable WHERE paciente_id = %s AND externo_id = %s",
                    (paciente_id, externo_id),
                    uno=True,
                )
                if not existe:
                    ejecutar(
                        """
                        INSERT INTO metricas_wearable
                            (paciente_id, dispositivo_id, externo_id, tipo_metrica, valor, unidad, registrado_en)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (paciente_id, dispositivo["id"], externo_id, esquema, Decimal(str(valor)), unidad, registrado_en),
                    )
                    importadas += 1
    except api_externa.ErrorApiExterna:
        current_app.logger.exception("Error al consultar la API Open mHealth")
        return jsonify(error="No se pudo conectar con la API Open mHealth en este momento."), 502

    ejecutar(
        "UPDATE dispositivos_wearable SET ultima_sincronizacion = NOW() WHERE id = %s",
        (dispositivo["id"],),
    )
    confirmar()

    return jsonify(
        mensaje=f"Sincronización completada: {importadas} métricas nuevas importadas (de {total_recibidas} lecturas consultadas).",
        importadas=importadas,
        total_recibidas=total_recibidas,
    )


@bp.get("/metricas")
@rol_requerido("paciente")
def obtener_metricas():
    paciente_id = session["id_cuenta"]
    tipo = request.args.get("tipo", "").strip()
    try:
        limite = min(max(int(request.args.get("limite", "50")), 1), 200)
    except ValueError:
        limite = 50

    if tipo and tipo not in ESQUEMAS_SOPORTADOS:
        abort(400, description="Tipo de métrica no soportado.")

    if tipo:
        filas = consultar(
            """
            SELECT id, tipo_metrica, valor, unidad, registrado_en, importado_en
            FROM metricas_wearable
            WHERE paciente_id = %s AND tipo_metrica = %s
            ORDER BY registrado_en DESC, id DESC
            LIMIT %s
            """,
            (paciente_id, tipo, limite),
        )
    else:
        filas = consultar(
            """
            SELECT id, tipo_metrica, valor, unidad, registrado_en, importado_en
            FROM metricas_wearable
            WHERE paciente_id = %s
            ORDER BY registrado_en DESC, id DESC
            LIMIT %s
            """,
            (paciente_id, limite),
        )

    for f in filas:
        if isinstance(f.get("valor"), Decimal):
            f["valor"] = float(f["valor"])
        if f.get("registrado_en"):
            f["registrado_en"] = f["registrado_en"].isoformat()
        if f.get("importado_en"):
            f["importado_en"] = f["importado_en"].isoformat()

    resumen = {}
    for esquema, (_, unidad, etiqueta) in ESQUEMAS_SOPORTADOS.items():
        ultima = consultar(
            """
            SELECT valor, unidad, registrado_en
            FROM metricas_wearable
            WHERE paciente_id = %s AND tipo_metrica = %s
            ORDER BY registrado_en DESC, id DESC
            LIMIT 1
            """,
            (paciente_id, esquema),
            uno=True,
        )
        resumen[esquema] = {
            "etiqueta": etiqueta,
            "unidad": ultima["unidad"] if ultima else unidad,
            "valor": float(ultima["valor"]) if ultima else None,
            "registrado_en": ultima["registrado_en"].isoformat() if ultima and ultima.get("registrado_en") else None,
        }

    return jsonify(resumen=resumen, metricas=filas)

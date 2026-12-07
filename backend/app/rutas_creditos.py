"""Transferencias de crédito entre usuarios registrados."""
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, jsonify, request, session

from . import correo
from .db import confirmar, consultar, ejecutar
from .seguridad import rol_requerido

bp = Blueprint("creditos", __name__, url_prefix="/api/creditos")


@bp.get("/saldo")
@rol_requerido("paciente", "profesional")
def ver_saldo_y_movimientos():
    usuario_id = session["id_cuenta"]
    cuenta = consultar("SELECT saldo_creditos FROM cuentas WHERE id = %s", (usuario_id,), uno=True)
    transferencias = consultar(
        """
        SELECT t.id, t.remitente_id, t.destinatario_id, t.monto, t.concepto, t.creado_en,
               r.nombre AS remitente_nombre, r.email AS remitente_email,
               d.nombre AS destinatario_nombre, d.email AS destinatario_email
        FROM transferencias t
        JOIN cuentas r ON r.id = t.remitente_id
        JOIN cuentas d ON d.id = t.destinatario_id
        WHERE t.remitente_id = %s OR t.destinatario_id = %s
        ORDER BY t.creado_en DESC, t.id DESC
        LIMIT 50
        """,
        (usuario_id, usuario_id),
    )
    for t in transferencias:
        if isinstance(t.get("monto"), Decimal):
            t["monto"] = float(t["monto"])
        if t.get("creado_en"):
            t["creado_en"] = t["creado_en"].isoformat()
        t["tipo"] = "enviada" if t["remitente_id"] == usuario_id else "recibida"

    return jsonify(
        saldo_creditos=float(cuenta["saldo_creditos"]),
        transferencias=transferencias,
    )


@bp.post("/transferir")
@rol_requerido("paciente", "profesional")
def transferir_creditos():
    datos = request.get_json(silent=True) or {}
    remitente_id = session["id_cuenta"]
    email_destino = str(datos.get("destinatario_email", "")).strip().lower()
    concepto = str(datos.get("concepto", "Transferencia de créditos")).strip()[:255] or "Transferencia de créditos"

    if not email_destino or "@" not in email_destino:
        abort(400, description="Debe indicar un correo de destinatario válido.")

    try:
        monto = Decimal(str(datos.get("monto"))).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        abort(400, description="El monto debe ser un número válido.")

    if monto <= Decimal("0.00") or monto > Decimal("100000.00"):
        abort(400, description="El monto debe ser mayor que 0 y máximo 100000 créditos.")

    destinatario_previo = consultar(
        "SELECT id, estado, rol FROM cuentas WHERE email = %s",
        (email_destino,),
        uno=True,
    )
    if (
        not destinatario_previo
        or destinatario_previo["estado"] != "activo"
        or destinatario_previo["rol"] not in ("paciente", "profesional")
    ):
        abort(404, description="El usuario destinatario no existe o no está activo.")

    destinatario_id = destinatario_previo["id"]
    if destinatario_id == remitente_id:
        abort(400, description="No puede transferir créditos a su propia cuenta.")

    # Bloqueo en orden determinístico por ID para evitar deadlocks y race conditions
    ids_ordenados = sorted([remitente_id, destinatario_id])
    bloqueadas = consultar(
        "SELECT id, nombre, email, saldo_creditos FROM cuentas WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
        (ids_ordenados[0], ids_ordenados[1]),
    )
    mapa = {c["id"]: c for c in bloqueadas}
    remitente = mapa[remitente_id]
    destinatario = mapa[destinatario_id]

    saldo_remitente = Decimal(str(remitente["saldo_creditos"]))
    if saldo_remitente < monto:
        abort(
            400,
            description=f"Saldo insuficiente. Su saldo actual es {float(saldo_remitente):.2f} créditos.",
        )

    ejecutar("UPDATE cuentas SET saldo_creditos = saldo_creditos - %s WHERE id = %s", (monto, remitente_id))
    ejecutar("UPDATE cuentas SET saldo_creditos = saldo_creditos + %s WHERE id = %s", (monto, destinatario_id))
    transferencia_id = ejecutar(
        "INSERT INTO transferencias (remitente_id, destinatario_id, monto, concepto) VALUES (%s, %s, %s, %s)",
        (remitente_id, destinatario_id, monto, concepto),
    )
    confirmar()

    correo.enviar(
        destinatario["email"],
        "Recibiste una transferencia de créditos en HealthSync",
        f"Hola {destinatario['nombre']}, {remitente['nombre']} le transfirió {float(monto):.2f} créditos. "
        f"Concepto: {concepto}.",
    )

    return jsonify(
        id=transferencia_id,
        mensaje=f"Transferencia de {float(monto):.2f} créditos enviada a {destinatario['nombre']}.",
        nuevo_saldo=float(saldo_remitente - monto),
    ), 201

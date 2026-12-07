"""Registro, inicio y cierre de sesión."""
import secrets
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Blueprint, abort, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from . import correo
from .db import confirmar, consultar, ejecutar
from .seguridad import login_requerido

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EXTENSIONES_IMAGEN = {".png", ".jpg", ".jpeg", ".webp"}
TAMANO_MAX_TARJETA = 2 * 1024 * 1024  # 2 MB
PUNTOS_POR_REFERIDO = 100

CAMPOS_CUENTA_PUBLICOS = """
    id, nombre, email, rol, estado, fecha_nacimiento,
    especialidad, tarifa_consulta, saldo_creditos,
    codigo_referido, puntos_referido, premium_hasta,
    CASE WHEN tarjeta_profesional_archivo IS NOT NULL AND tarjeta_profesional_archivo != '' THEN 1 ELSE 0 END AS tiene_tarjeta,
    creado_en
"""


def _serializar_cuenta(cuenta: dict) -> dict:
    if not cuenta:
        return {}
    datos = dict(cuenta)
    for campo in ("tarifa_consulta", "saldo_creditos"):
        if campo in datos and isinstance(datos[campo], Decimal):
            datos[campo] = float(datos[campo])
    for campo in ("fecha_nacimiento", "premium_hasta"):
        if campo in datos and datos[campo] is not None:
            datos[campo] = datos[campo].isoformat()
    if "creado_en" in datos and datos["creado_en"] is not None:
        datos["creado_en"] = datos["creado_en"].isoformat()
    if "tiene_tarjeta" in datos:
        datos["tiene_tarjeta"] = bool(datos["tiene_tarjeta"])
    datos.pop("password_hash", None)
    return datos


def _datos() -> dict:
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form.to_dict()


def _validar_imagen_magic(contenido: bytes) -> str | None:
    if contenido.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if contenido.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(contenido) >= 12 and contenido[:4] == b"RIFF" and contenido[8:12] == b"WEBP":
        return ".webp"
    return None


def _guardar_tarjeta_profesional() -> str | None:
    archivo = request.files.get("tarjeta_profesional")
    if archivo is None or not archivo.filename:
        return None
    ext_original = Path(archivo.filename).suffix.lower()
    if ext_original not in EXTENSIONES_IMAGEN:
        abort(400, description="La tarjeta profesional debe ser una imagen PNG, JPG o WEBP.")
    contenido = archivo.read(TAMANO_MAX_TARJETA + 1)
    if len(contenido) == 0:
        abort(400, description="El archivo de la tarjeta profesional está vacío.")
    if len(contenido) > TAMANO_MAX_TARJETA:
        abort(400, description="La tarjeta profesional supera el tamaño máximo de 2 MB.")
    ext_real = _validar_imagen_magic(contenido)
    if not ext_real:
        abort(400, description="El contenido del archivo no corresponde a una imagen válida (PNG, JPG o WEBP).")

    nombre_seguro = f"{uuid.uuid4().hex}{ext_real}"
    destino = Path(current_app.config["UPLOAD_DIR"]) / nombre_seguro
    destino.write_bytes(contenido)
    return nombre_seguro


def _validar_fecha_nacimiento(valor: str) -> date:
    if not valor:
        abort(400, description="La fecha de nacimiento es obligatoria.")
    try:
        fecha = datetime.strptime(valor.strip(), "%Y-%m-%d").date()
    except ValueError:
        abort(400, description="Formato de fecha de nacimiento inválido (use AAAA-MM-DD).")
    hoy = date.today()
    if fecha >= hoy or fecha.year < 1900:
        abort(400, description="La fecha de nacimiento no es válida.")
    return fecha


def _generar_codigo_referido() -> str:
    for _ in range(10):
        codigo = f"HS-{secrets.token_hex(4).upper()}"
        if not consultar("SELECT id FROM cuentas WHERE codigo_referido = %s", (codigo,), uno=True):
            return codigo
    return f"HS-{uuid.uuid4().hex[:8].upper()}"


@bp.post("/registro")
def registro():
    datos = _datos()
    nombre = str(datos.get("nombre", "")).strip()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))
    confirmar_password = str(datos.get("confirmar_password", ""))
    rol = str(datos.get("rol", "")).strip()
    fecha_nacimiento_str = str(datos.get("fecha_nacimiento", "")).strip()
    codigo_ref_usado = str(datos.get("codigo_referido", "")).strip().upper()

    if not nombre or len(nombre) > 120 or not email or "@" not in email or len(email) > 254:
        abort(400, description="Nombre y correo válidos son obligatorios.")
    if len(password) < 6:
        abort(400, description="La contraseña debe tener al menos 6 caracteres.")
    if password != confirmar_password:
        abort(400, description="Las contraseñas no coinciden.")

    roles = current_app.config["CASO"]["roles"]
    if rol not in roles or not roles[rol].get("registro_publico"):
        abort(400, description="Tipo de cuenta no permitido para registro público.")

    fecha_nacimiento = _validar_fecha_nacimiento(fecha_nacimiento_str)

    if consultar("SELECT id FROM cuentas WHERE email = %s", (email,), uno=True):
        return jsonify(error="El correo ya está registrado."), 409

    tarjeta_archivo = None
    especialidad = None
    tarifa_consulta = Decimal("50.00")

    if rol == "profesional":
        tarjeta_archivo = _guardar_tarjeta_profesional()
        if not tarjeta_archivo:
            abort(400, description="Los profesionales de salud deben adjuntar la foto de su tarjeta profesional.")
        especialidad = str(datos.get("especialidad", "Medicina General")).strip()[:120] or "Medicina General"
        tarifa_raw = datos.get("tarifa_consulta", "50")
        try:
            tarifa_consulta = Decimal(str(tarifa_raw)).quantize(Decimal("0.01"))
            if tarifa_consulta < Decimal("1.00") or tarifa_consulta > Decimal("10000.00"):
                raise InvalidOperation()
        except (InvalidOperation, ValueError):
            abort(400, description="La tarifa de consulta debe ser un valor entre 1 y 10000 créditos.")

    referidor = None
    if codigo_ref_usado:
        referidor = consultar(
            "SELECT id, nombre, email FROM cuentas "
            "WHERE codigo_referido = %s AND estado = 'activo' AND rol IN ('paciente', 'profesional')",
            (codigo_ref_usado,),
            uno=True,
        )
        if not referidor:
            abort(400, description="El código de referido ingresado no es válido o no corresponde a un usuario activo.")

    estado = "pendiente" if roles[rol].get("requiere_aprobacion") else "activo"
    codigo_propio = _generar_codigo_referido()
    saldo_inicial = Decimal("100.00") if rol == "paciente" else Decimal("0.00")

    nuevo_id = ejecutar(
        """
        INSERT INTO cuentas (
            nombre, email, password_hash, rol, estado,
            fecha_nacimiento, tarjeta_profesional_archivo,
            especialidad, tarifa_consulta, saldo_creditos,
            codigo_referido, referido_por
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            nombre,
            email,
            generate_password_hash(password),
            rol,
            estado,
            fecha_nacimiento,
            tarjeta_archivo,
            especialidad,
            tarifa_consulta,
            saldo_inicial,
            codigo_propio,
            referidor["id"] if referidor else None,
        ),
    )

    if referidor:
        ejecutar(
            "INSERT INTO referidos (referidor_id, referido_id, puntos_otorgados) VALUES (%s, %s, %s)",
            (referidor["id"], nuevo_id, PUNTOS_POR_REFERIDO),
        )
        ejecutar(
            "UPDATE cuentas SET puntos_referido = puntos_referido + %s WHERE id = %s",
            (PUNTOS_POR_REFERIDO, referidor["id"]),
        )

    confirmar()

    texto = (
        "Su cuenta de profesional fue creada y quedó pendiente de validación de credenciales."
        if estado == "pendiente"
        else "Su cuenta fue creada y ya puede iniciar sesión."
    )
    correo.enviar(email, "Registro recibido en HealthSync", f"Hola {nombre}. {texto}")
    if referidor:
        correo.enviar(
            referidor["email"],
            "¡Ganaste puntos por referido en HealthSync!",
            f"Hola {referidor['nombre']}, {nombre} se registró usando tu código de referido. "
            f"Acumulaste {PUNTOS_POR_REFERIDO} puntos canjeables por suscripción premium.",
        )

    return jsonify(mensaje=texto, codigo_referido=codigo_propio), 201


@bp.post("/ingresar")
def ingresar():
    datos = _datos()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))

    cuenta = consultar("SELECT * FROM cuentas WHERE email = %s", (email,), uno=True)
    if not cuenta or not check_password_hash(cuenta["password_hash"], password):
        return jsonify(error="Correo o contraseña incorrectos."), 401
    if cuenta["estado"] != "activo":
        return jsonify(error=f"La cuenta está en estado '{cuenta['estado']}'."), 403

    session.clear()
    session.permanent = True
    session["id_cuenta"] = cuenta["id"]
    session["nombre"] = cuenta["nombre"]
    session["email"] = cuenta["email"]
    session["rol"] = cuenta["rol"]

    segura = consultar(f"SELECT {CAMPOS_CUENTA_PUBLICOS} FROM cuentas WHERE id = %s", (cuenta["id"],), uno=True)
    return jsonify(usuario=_serializar_cuenta(segura))


@bp.route("/salir", methods=["POST"])
def salir():
    session.clear()
    return jsonify(mensaje="Sesión cerrada.")


@bp.get("/yo")
@login_requerido
def yo():
    cuenta = consultar(
        f"SELECT {CAMPOS_CUENTA_PUBLICOS} FROM cuentas WHERE id = %s",
        (session["id_cuenta"],),
        uno=True,
    )
    if not cuenta:
        session.clear()
        abort(401)
    return jsonify(usuario=_serializar_cuenta(cuenta))

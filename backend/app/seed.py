"""Datos semilla. Se ejecuta una vez en cada arranque (servicio "seed").

Crea la cuenta de administrador (ADMIN_EMAIL / ADMIN_PASSWORD), las cuentas
de prueba de casos/<caso>/caso.json (con SEED_PASSWORD) y los datos iniciales
de HealthSync (saldos, códigos de referido, dispositivos, métricas, consultas,
alertas y transferencias de ejemplo). Si ya existen, no los duplica.
"""
import os
import secrets
import sys
import time
from datetime import datetime, timedelta, timezone

import mysql.connector
from werkzeug.security import generate_password_hash

from .config import cargar_caso, parametros_db


def conectar(intentos: int = 30):
    for intento in range(1, intentos + 1):
        try:
            return mysql.connector.connect(**parametros_db(), autocommit=False)
        except mysql.connector.Error as error:
            print(f"[seed] Base de datos no disponible (intento {intento}): {error}", flush=True)
            time.sleep(2)
    raise SystemExit("[seed] No fue posible conectarse a la base de datos.")


def generar_codigo_referido(prefijo: str = "HS") -> str:
    return f"{prefijo}-{secrets.token_hex(4).upper()}"


def crear_cuenta(
    cursor,
    nombre: str,
    email: str,
    password: str,
    rol: str,
    *,
    estado: str = "activo",
    fecha_nacimiento: str | None = "1990-05-15",
    especialidad: str | None = None,
    tarifa_consulta: float = 50.0,
    saldo_creditos: float = 0.0,
    codigo_referido: str | None = None,
    puntos_referido: int = 0,
) -> tuple[int, bool]:
    cursor.execute("SELECT id FROM cuentas WHERE email = %s", (email.lower(),))
    existente = cursor.fetchone()
    if existente:
        return existente[0], False

    codigo = None if rol == "admin" else (codigo_referido or generar_codigo_referido())
    cursor.execute(
        """
        INSERT INTO cuentas (
            nombre, email, password_hash, rol, estado,
            fecha_nacimiento, especialidad, tarifa_consulta,
            saldo_creditos, codigo_referido, puntos_referido
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            nombre,
            email.lower(),
            generate_password_hash(password),
            rol,
            estado,
            fecha_nacimiento,
            especialidad,
            tarifa_consulta,
            saldo_creditos,
            codigo,
            puntos_referido,
        ),
    )
    return cursor.lastrowid, True


def sembrar_healthsync(cursor, ids: dict[str, int]):
    """Crea datos de demostración para todos los módulos de HealthSync."""
    pac1 = ids.get("paciente1@healthsync.test")
    pac2 = ids.get("paciente2@healthsync.test")
    prof1 = ids.get("profesional1@healthsync.test")
    prof2 = ids.get("profesional2@healthsync.test")
    if not all([pac1, pac2, prof1, prof2]):
        return

    # 1. Dispositivos wearables de ejemplo
    cursor.execute("SELECT id FROM dispositivos_wearable WHERE paciente_id = %s", (pac1,))
    disp1_row = cursor.fetchone()
    if disp1_row:
        disp1 = disp1_row[0]
    else:
        cursor.execute(
            """
            INSERT INTO dispositivos_wearable (paciente_id, nombre_dispositivo, fabricante, identificador_externo, ultima_sincronizacion)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (pac1, "FitBand Pro", "Fitbit", str(pac1)),
        )
        disp1 = cursor.lastrowid

    cursor.execute("SELECT id FROM dispositivos_wearable WHERE paciente_id = %s", (pac2,))
    if not cursor.fetchone():
        cursor.execute(
            """
            INSERT INTO dispositivos_wearable (paciente_id, nombre_dispositivo, fabricante, identificador_externo, ultima_sincronizacion)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (pac2, "Watch Health S2", "Garmin", str(pac2)),
        )

    # 2. Métricas de ejemplo para paciente 1 (incluyendo valores recientes para probar alertas)
    cursor.execute("SELECT COUNT(*) FROM metricas_wearable WHERE paciente_id = %s", (pac1,))
    if cursor.fetchone()[0] == 0:
        ahora = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0, tzinfo=None)
        muestras = [
            (pac1, disp1, "seed-hr-1", "heart-rate", 74.0, "beats/min", ahora - timedelta(hours=2)),
            (pac1, disp1, "seed-hr-2", "heart-rate", 82.0, "beats/min", ahora - timedelta(hours=1)),
            (pac1, disp1, "seed-spo2-1", "oxygen-saturation", 98.0, "%", ahora - timedelta(hours=1)),
            (pac1, disp1, "seed-steps-1", "step-count", 6450.0, "steps", ahora - timedelta(days=1)),
            (pac1, disp1, "seed-sleep-1", "sleep-duration", 7.5, "h", ahora - timedelta(days=1)),
        ]
        cursor.executemany(
            """
            INSERT IGNORE INTO metricas_wearable
                (paciente_id, dispositivo_id, externo_id, tipo_metrica, valor, unidad, registrado_en)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            muestras,
        )

    # 3. Consultas de ejemplo (una completada con notas clínicas y una agendada con consentimiento)
    cursor.execute("SELECT COUNT(*) FROM consultas WHERE paciente_id = %s", (pac1,))
    if cursor.fetchone()[0] == 0:
        ahora = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0, tzinfo=None)
        cursor.execute(
            """
            INSERT INTO consultas
                (paciente_id, profesional_id, fecha_hora, motivo, estado, costo_creditos,
                 consentimiento_wearable, diagnostico_resumido, notas_clinicas)
            VALUES (%s, %s, %s, %s, 'completada', 50.00, TRUE, %s, %s)
            """,
            (
                pac1,
                prof1,
                ahora - timedelta(days=5),
                "Control preventivo de frecuencia cardíaca",
                "Ritmo sinusal normal, buena adherencia a actividad física.",
                "Paciente presenta frecuencia cardíaca en reposo entre 70-82 bpm y saturación de oxígeno estable en 98%. Se recomienda mantener rutina aeróbica y control en 3 meses.",
            ),
        )
        cursor.execute(
            """
            INSERT INTO consultas
                (paciente_id, profesional_id, fecha_hora, motivo, estado, costo_creditos, consentimiento_wearable)
            VALUES (%s, %s, %s, %s, 'agendada', 40.00, TRUE)
            """,
            (
                pac1,
                prof2,
                ahora + timedelta(days=2),
                "Seguimiento de calidad del sueño",
            ),
        )

    # 4. Alertas configuradas de ejemplo
    cursor.execute("SELECT COUNT(*) FROM alertas_configuradas WHERE paciente_id = %s", (pac1,))
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            """
            INSERT INTO alertas_configuradas
                (paciente_id, tipo_metrica, operador, umbral, notificar_profesional, profesional_id, activa)
            VALUES
                (%s, 'heart-rate', '>', 120.00, TRUE, %s, TRUE),
                (%s, 'oxygen-saturation', '<', 92.00, TRUE, %s, TRUE)
            """,
            (pac1, prof1, pac1, prof1),
        )

    # 5. Transferencia de ejemplo
    cursor.execute("SELECT COUNT(*) FROM transferencias")
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            """
            INSERT INTO transferencias (remitente_id, destinatario_id, monto, concepto)
            VALUES (%s, %s, 25.00, 'Apoyo familiar para consulta médica')
            """,
            (pac1, pac2),
        )


def main() -> int:
    caso = cargar_caso()
    seed_password = os.environ.get("SEED_PASSWORD", "prueba123")

    perfiles_healthsync = {
        "paciente1@healthsync.test": {
            "fecha_nacimiento": "1992-04-12",
            "saldo_creditos": 300.00,
            "codigo_referido": "HS-PAC100",
            "puntos_referido": 150,
        },
        "paciente2@healthsync.test": {
            "fecha_nacimiento": "1988-09-23",
            "saldo_creditos": 150.00,
            "codigo_referido": "HS-PAC200",
            "puntos_referido": 50,
        },
        "profesional1@healthsync.test": {
            "fecha_nacimiento": "1980-02-10",
            "especialidad": "Cardiología",
            "tarifa_consulta": 50.00,
            "saldo_creditos": 100.00,
            "codigo_referido": "HS-PROF10",
        },
        "profesional2@healthsync.test": {
            "fecha_nacimiento": "1985-11-05",
            "especialidad": "Medicina Interna",
            "tarifa_consulta": 40.00,
            "saldo_creditos": 80.00,
            "codigo_referido": "HS-PROF20",
        },
    }

    conn = conectar()
    cursor = conn.cursor()
    try:
        creadas = 0
        ids: dict[str, int] = {}

        admin_email = os.environ.get("ADMIN_EMAIL", "admin@plantilla.test").lower()
        admin_id, nueva = crear_cuenta(
            cursor,
            "Administrador",
            admin_email,
            os.environ.get("ADMIN_PASSWORD", "admin123"),
            "admin",
            fecha_nacimiento="1980-01-01",
            saldo_creditos=0.00,
            codigo_referido=None,
        )
        ids[admin_email] = admin_id
        creadas += int(nueva)

        for cuenta in caso.get("cuentas_prueba", []):
            email = cuenta["email"].lower()
            extra = perfiles_healthsync.get(email, {}) if caso["clave"] == "healthsync" else {}
            cuenta_id, nueva = crear_cuenta(
                cursor,
                cuenta["nombre"],
                email,
                seed_password,
                cuenta["rol"],
                **extra,
            )
            ids[email] = cuenta_id
            creadas += int(nueva)

        if caso["clave"] == "healthsync":
            sembrar_healthsync(cursor, ids)

        conn.commit()
        print(f"[seed] Caso '{caso['clave']}': {creadas} cuenta(s) nueva(s).", flush=True)
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())

"""Pruebas unitarias para endpoints, flujos de negocio y controles de seguridad de HealthSync.

Ejecución dentro del contenedor backend:
    docker compose exec backend python -m unittest discover -s tests -v
"""
import io
import secrets
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

from werkzeug.security import generate_password_hash

from app import create_app
from app.api_externa import ErrorApiExterna
from app.config import cargar_caso

PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


class BaseHealthSyncTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.app.config["UPLOAD_DIR"] = Path(self.temp_dir.name)
        self.pwd = secrets.token_urlsafe(12)
        self.pwd_distinta = secrets.token_urlsafe(12)
        self.worker_token = secrets.token_urlsafe(16)
        self.app.config["WORKER_TOKEN"] = self.worker_token
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _iniciar_sesion(self, id_cuenta=2, nombre="Paciente Uno", email="paciente1@healthsync.test", rol="paciente"):
        with self.client.session_transaction() as sess:
            sess["id_cuenta"] = id_cuenta
            sess["nombre"] = nombre
            sess["email"] = email
            sess["rol"] = rol


class TestConfiguracion(unittest.TestCase):
    def test_cargar_caso_rechaza_path_traversal(self):
        with patch.dict("os.environ", {"CASO": "../../etc"}):
            with self.assertRaises(ValueError):
                cargar_caso()

    def test_cargar_caso_valido(self):
        with patch.dict("os.environ", {"CASO": "healthsync"}):
            datos = cargar_caso()
            self.assertEqual(datos["clave"], "healthsync")
            self.assertEqual(datos["nombre"], "HealthSync")


class TestAuthYRegistro(BaseHealthSyncTest):
    def test_registro_falla_si_contrasenas_no_coinciden(self):
        res = self.client.post(
            "/api/auth/registro",
            json={
                "nombre": "Carlos Prueba",
                "email": "carlos@healthsync.test",
                "password": self.pwd,
                "confirmar_password": self.pwd_distinta,
                "fecha_nacimiento": "1992-05-10",
                "rol": "paciente",
            },
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("no coinciden", res.get_json()["error"].lower())

    def test_registro_rechaza_rol_admin(self):
        res = self.client.post(
            "/api/auth/registro",
            json={
                "nombre": "Intruso",
                "email": "intruso@healthsync.test",
                "password": self.pwd,
                "confirmar_password": self.pwd,
                "fecha_nacimiento": "1990-01-01",
                "rol": "admin",
            },
        )
        self.assertEqual(res.status_code, 400)

    @patch("app.rutas_auth.correo.enviar", return_value=True)
    @patch("app.rutas_auth.confirmar")
    @patch("app.rutas_auth.ejecutar", return_value=10)
    @patch("app.rutas_auth.consultar")
    def test_registro_paciente_exitoso_con_referido(self, mock_consultar, mock_ejecutar, _mock_conf, mock_correo):
        # 1) email no existe, 2) referidor activo encontrado, 3) codigo generado único
        mock_consultar.side_effect = [
            None,
            {"id": 2, "nombre": "Paciente Uno", "email": "paciente1@healthsync.test"},
            None,
        ]
        res = self.client.post(
            "/api/auth/registro",
            json={
                "nombre": "Laura Gómez",
                "email": "laura@healthsync.test",
                "password": self.pwd,
                "confirmar_password": self.pwd,
                "fecha_nacimiento": "1995-03-20",
                "rol": "paciente",
                "codigo_referido": "HS-PAC100",
            },
        )
        self.assertEqual(res.status_code, 201)
        datos = res.get_json()
        self.assertIn("codigo_referido", datos)
        # INSERT cuentas + INSERT referidos + UPDATE puntos_referido
        self.assertEqual(mock_ejecutar.call_count, 3)
        # Correo al nuevo usuario y al referidor
        self.assertEqual(mock_correo.call_count, 2)

    @patch("app.rutas_auth.consultar", return_value=None)
    def test_registro_profesional_rechaza_archivo_no_imagen(self, _mock_consultar):
        res = self.client.post(
            "/api/auth/registro",
            data={
                "nombre": "Dr. Falso",
                "email": "falso@healthsync.test",
                "password": self.pwd,
                "confirmar_password": self.pwd,
                "fecha_nacimiento": "1985-06-15",
                "rol": "profesional",
                "tarjeta_profesional": (io.BytesIO(b"no es una imagen"), "tarjeta.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("imagen válida", res.get_json()["error"].lower())

    @patch("app.rutas_auth.correo.enviar", return_value=True)
    @patch("app.rutas_auth.confirmar")
    @patch("app.rutas_auth.ejecutar", return_value=11)
    @patch("app.rutas_auth.consultar", side_effect=[None, None])
    def test_registro_profesional_exitoso_con_png_valido(self, _mock_cons, _mock_ej, _mock_conf, _mock_correo):
        res = self.client.post(
            "/api/auth/registro",
            data={
                "nombre": "Dra. Sofía",
                "email": "sofia@healthsync.test",
                "password": self.pwd,
                "confirmar_password": self.pwd,
                "fecha_nacimiento": "1982-09-12",
                "rol": "profesional",
                "especialidad": "Pediatría",
                "tarifa_consulta": "60",
                "tarjeta_profesional": (io.BytesIO(PNG_1X1), "tarjeta.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 201)
        archivos = list(Path(self.temp_dir.name).glob("*.png"))
        self.assertEqual(len(archivos), 1)

    @patch("app.rutas_auth.consultar")
    def test_ingresar_exitoso_no_expone_password_hash(self, mock_consultar):
        pw_hash = generate_password_hash(self.pwd)
        mock_consultar.side_effect = [
            {
                "id": 2,
                "nombre": "Paciente Uno",
                "email": "paciente1@healthsync.test",
                "password_hash": pw_hash,
                "rol": "paciente",
                "estado": "activo",
            },
            {
                "id": 2,
                "nombre": "Paciente Uno",
                "email": "paciente1@healthsync.test",
                "rol": "paciente",
                "estado": "activo",
                "saldo_creditos": Decimal("300.00"),
                "codigo_referido": "HS-PAC100",
                "puntos_referido": 150,
            },
        ]
        res = self.client.post(
            "/api/auth/ingresar",
            json={"email": "paciente1@healthsync.test", "password": self.pwd},
        )
        self.assertEqual(res.status_code, 200)
        usuario = res.get_json()["usuario"]
        self.assertNotIn("password_hash", usuario)
        self.assertEqual(usuario["rol"], "paciente")


class TestSeguridadYGenerales(BaseHealthSyncTest):
    def test_idor_bloqueado_en_ver_cuenta(self):
        self._iniciar_sesion(id_cuenta=3, rol="paciente")
        res = self.client.get("/api/cuentas/2")
        self.assertEqual(res.status_code, 403)

    def test_mass_assignment_bloqueado_en_actualizar_cuenta(self):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        res = self.client.put("/api/cuentas/2", json={"rol": "admin", "saldo_creditos": 99999})
        self.assertEqual(res.status_code, 400)

    def test_admin_restringido_en_referidos_y_creditos(self):
        self._iniciar_sesion(id_cuenta=1, nombre="Admin", email="admin@plantilla.test", rol="admin")
        self.assertEqual(self.client.get("/api/referidos").status_code, 403)
        self.assertEqual(self.client.post("/api/referidos/canjear", json={"meses": 1}).status_code, 403)
        self.assertEqual(self.client.get("/api/creditos/saldo").status_code, 403)
        self.assertEqual(
            self.client.post("/api/creditos/transferir", json={"destinatario_email": "a@b.com", "monto": 10}).status_code,
            403,
        )

    @patch("app.rutas_generales.confirmar")
    @patch("app.rutas_generales.ejecutar")
    @patch("app.rutas_generales.consultar", return_value={"puntos_referido": 150, "premium_hasta": None})
    def test_canjear_puntos_referido_exitoso(self, _mock_cons, mock_ej, _mock_conf):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        res = self.client.post("/api/referidos/canjear", json={"meses": 1})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["puntos_restantes"], 50)
        mock_ej.assert_called_once()


class TestAdmin(BaseHealthSyncTest):
    def test_no_admin_no_accede_a_panel_admin(self):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        self.assertEqual(self.client.get("/api/admin/profesionales").status_code, 403)

    @patch("app.rutas_admin.correo.enviar", return_value=True)
    @patch("app.rutas_admin.confirmar")
    @patch("app.rutas_admin.ejecutar")
    @patch(
        "app.rutas_admin.consultar",
        return_value={"id": 8, "nombre": "Dra. Ana", "email": "ana@healthsync.test", "estado": "pendiente"},
    )
    def test_admin_aprueba_profesional(self, _mock_cons, mock_ej, _mock_conf, mock_correo):
        self._iniciar_sesion(id_cuenta=1, rol="admin")
        res = self.client.post("/api/admin/profesionales/8/aprobar")
        self.assertEqual(res.status_code, 200)
        mock_ej.assert_called_once()
        mock_correo.assert_called_once()


class TestWearables(BaseHealthSyncTest):
    @patch("app.rutas_wearables.confirmar")
    @patch("app.rutas_wearables.ejecutar")
    @patch("app.rutas_wearables.api_externa.get")
    @patch("app.rutas_wearables.consultar")
    def test_sincronizar_metricas_open_mhealth(self, mock_consultar, mock_get, mock_ej, _mock_conf):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        mock_consultar.side_effect = [
            {"id": 1, "identificador_externo": "2"},  # dispositivo
            None,  # no existe la métrica todavía
        ]
        resp_mock = MagicMock()
        resp_mock.status_code = 200
        resp_mock.json.return_value = [
            {
                "header": {"id": "omh-1", "creation_date_time": "2026-12-03T10:00:00+00:00"},
                "body": {
                    "heart_rate": {"value": 85, "unit": "beats/min"},
                    "effective_time_frame": {"date_time": "2026-12-03T10:00:00+00:00"},
                },
            }
        ]
        mock_get.return_value = resp_mock

        res = self.client.post("/api/wearables/sincronizar", json={"dias": 1, "esquemas": ["heart-rate"]})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["importadas"], 1)
        # INSERT métrica + UPDATE ultima_sincronizacion
        self.assertEqual(mock_ej.call_count, 2)

    @patch("app.rutas_wearables.api_externa.get", side_effect=ErrorApiExterna("mock-api:9000 refused"))
    @patch("app.rutas_wearables.consultar", return_value={"id": 1, "identificador_externo": "2"})
    def test_sincronizar_error_no_expone_detalles_internos(self, _mock_cons, _mock_get):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        res = self.client.post("/api/wearables/sincronizar", json={"dias": 1, "esquemas": ["heart-rate"]})
        self.assertEqual(res.status_code, 502)
        self.assertNotIn("mock-api", res.get_json()["error"])


class TestConsultas(BaseHealthSyncTest):
    def test_agendar_consulta_rechaza_fecha_pasada(self):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        ayer = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        res = self.client.post(
            "/api/consultas",
            json={
                "profesional_id": 4,
                "fecha_hora": ayer,
                "motivo": "Chequeo general",
                "consentimiento_wearable": True,
            },
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("posterior", res.get_json()["error"].lower())

    @patch("app.rutas_consultas.correo.enviar", return_value=True)
    @patch("app.rutas_consultas.confirmar")
    @patch("app.rutas_consultas.ejecutar", return_value=42)
    @patch("app.rutas_consultas.consultar")
    def test_agendar_consulta_futura_descuenta_creditos(self, mock_consultar, mock_ej, _mock_conf, mock_correo):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        mock_consultar.return_value = [
            {
                "id": 2,
                "nombre": "Paciente Uno",
                "email": "paciente1@healthsync.test",
                "rol": "paciente",
                "estado": "activo",
                "saldo_creditos": Decimal("200.00"),
                "tarifa_consulta": Decimal("50.00"),
            },
            {
                "id": 4,
                "nombre": "Profesional Uno",
                "email": "profesional1@healthsync.test",
                "rol": "profesional",
                "estado": "activo",
                "saldo_creditos": Decimal("100.00"),
                "tarifa_consulta": Decimal("50.00"),
            },
        ]
        manana = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        res = self.client.post(
            "/api/consultas",
            json={
                "profesional_id": 4,
                "fecha_hora": manana,
                "motivo": "Control cardiológico",
                "consentimiento_wearable": True,
            },
        )
        self.assertEqual(res.status_code, 201)
        datos = res.get_json()
        self.assertEqual(datos["costo_creditos"], 50.0)
        self.assertEqual(datos["nuevo_saldo"], 150.0)
        self.assertEqual(mock_ej.call_count, 3)
        self.assertEqual(mock_correo.call_count, 2)

    @patch(
        "app.rutas_consultas.consultar",
        return_value={"id": 42, "paciente_id": 2, "consentimiento_wearable": 0},
    )
    def test_profesional_sin_consentimiento_recibe_403(self, _mock_cons):
        self._iniciar_sesion(id_cuenta=4, rol="profesional")
        res = self.client.get("/api/consultas/42/metricas-paciente")
        self.assertEqual(res.status_code, 403)

    @patch("app.rutas_consultas.confirmar")
    @patch("app.rutas_consultas.ejecutar")
    @patch("app.rutas_consultas.consultar", return_value={"id": 42, "estado": "agendada"})
    def test_profesional_guarda_notas_clinicas(self, _mock_cons, mock_ej, _mock_conf):
        self._iniciar_sesion(id_cuenta=4, rol="profesional")
        res = self.client.put(
            "/api/consultas/42/notas",
            json={
                "diagnostico_resumido": "Ritmo sinusal normal",
                "notas_clinicas": "Continuar actividad física moderada.",
                "estado": "completada",
            },
        )
        self.assertEqual(res.status_code, 200)
        mock_ej.assert_called_once()


class TestAlertasYCreditos(BaseHealthSyncTest):
    @patch("app.rutas_alertas.confirmar")
    @patch("app.rutas_alertas.ejecutar", return_value=7)
    @patch("app.rutas_alertas.consultar", return_value={"id": 4})
    def test_crear_alerta_con_profesional(self, _mock_cons, _mock_ej, _mock_conf):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        res = self.client.post(
            "/api/alertas",
            json={
                "tipo_metrica": "heart-rate",
                "operador": ">",
                "umbral": 120,
                "notificar_profesional": True,
                "profesional_id": 4,
            },
        )
        self.assertEqual(res.status_code, 201)

    def test_transferencia_rechaza_monto_negativo(self):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        res = self.client.post(
            "/api/creditos/transferir",
            json={"destinatario_email": "paciente2@healthsync.test", "monto": -10},
        )
        self.assertEqual(res.status_code, 400)

    @patch("app.rutas_creditos.consultar", return_value={"id": 1, "estado": "activo", "rol": "admin"})
    def test_transferencia_a_admin_rechazada(self, _mock_cons):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        res = self.client.post(
            "/api/creditos/transferir",
            json={"destinatario_email": "admin@plantilla.test", "monto": 20},
        )
        self.assertEqual(res.status_code, 404)

    @patch("app.rutas_creditos.correo.enviar", return_value=True)
    @patch("app.rutas_creditos.confirmar")
    @patch("app.rutas_creditos.ejecutar", return_value=99)
    @patch("app.rutas_creditos.consultar")
    def test_transferencia_exitosa_entre_pacientes(self, mock_consultar, mock_ej, _mock_conf, mock_correo):
        self._iniciar_sesion(id_cuenta=2, rol="paciente")
        mock_consultar.side_effect = [
            {"id": 3, "estado": "activo", "rol": "paciente"},
            [
                {"id": 2, "nombre": "Paciente Uno", "email": "p1@healthsync.test", "saldo_creditos": Decimal("100.00")},
                {"id": 3, "nombre": "Paciente Dos", "email": "p2@healthsync.test", "saldo_creditos": Decimal("50.00")},
            ],
        ]
        res = self.client.post(
            "/api/creditos/transferir",
            json={"destinatario_email": "p2@healthsync.test", "monto": 30, "concepto": "Apoyo familiar"},
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["nuevo_saldo"], 70.0)
        self.assertEqual(mock_ej.call_count, 3)
        mock_correo.assert_called_once()


class TestEndpointsInternosRobots(BaseHealthSyncTest):
    def test_token_invalido_devuelve_401(self):
        res = self.client.get("/api/internal/pendientes", headers={"X-Internal-Token": "incorrecto"})
        self.assertEqual(res.status_code, 401)

    @patch("app.rutas_internas.correo.enviar", return_value=True)
    @patch("app.rutas_internas.confirmar")
    @patch("app.rutas_internas.ejecutar")
    @patch("app.rutas_internas.consultar")
    def test_validar_profesional_con_documentacion_completa(self, mock_consultar, mock_ej, _mock_conf, mock_correo):
        archivo = Path(self.temp_dir.name) / "tarjeta_ok.png"
        archivo.write_bytes(PNG_1X1)
        mock_consultar.return_value = {
            "id": 9,
            "nombre": "Dr. Completo",
            "email": "completo@healthsync.test",
            "estado": "pendiente",
            "fecha_nacimiento": date(1984, 5, 1),
            "tarjeta_profesional_archivo": "tarjeta_ok.png",
        }
        res = self.client.post(
            "/api/internal/profesionales/9/validar",
            headers={"X-Internal-Token": self.worker_token},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_data(as_text=True).strip(), "ACTIVADA")
        mock_ej.assert_called_once()
        mock_correo.assert_called_once()

    @patch("app.rutas_internas.correo.enviar", return_value=True)
    @patch("app.rutas_internas.confirmar")
    @patch("app.rutas_internas.ejecutar")
    @patch("app.rutas_internas.consultar")
    def test_evaluar_alertas_dispara_notificacion_paciente_y_profesional(
        self, mock_consultar, mock_ej, _mock_conf, mock_correo
    ):
        mock_consultar.side_effect = [
            [
                {
                    "id": 1,
                    "paciente_id": 2,
                    "tipo_metrica": "heart-rate",
                    "operador": ">",
                    "umbral": Decimal("120.00"),
                    "notificar_profesional": 1,
                    "profesional_id": 4,
                    "ultimo_metrica_evaluada_id": None,
                    "paciente_nombre": "Paciente Uno",
                    "paciente_email": "p1@healthsync.test",
                    "profesional_nombre": "Profesional Uno",
                    "profesional_email": "pr1@healthsync.test",
                    "profesional_estado": "activo",
                }
            ],
            {
                "id": 55,
                "valor": Decimal("138.00"),
                "unidad": "beats/min",
                "registrado_en": datetime(2026, 12, 3, 22, 0, 0),
            },
        ]
        res = self.client.post(
            "/api/internal/evaluar-alertas",
            headers={"X-Internal-Token": self.worker_token},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_data(as_text=True).strip(), "1|1")
        # Correo a paciente + correo a profesional
        self.assertEqual(mock_correo.call_count, 2)
        # UPDATE ultimo_metrica_evaluada_id + INSERT alertas_disparadas + UPDATE ultima_activacion
        self.assertEqual(mock_ej.call_count, 3)


if __name__ == "__main__":
    unittest.main()

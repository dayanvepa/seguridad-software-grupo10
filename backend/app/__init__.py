"""Fábrica de la aplicación Flask."""
import logging

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from . import (
    db,
    rutas_admin,
    rutas_alertas,
    rutas_auth,
    rutas_consultas,
    rutas_creditos,
    rutas_generales,
    rutas_internas,
    rutas_wearables,
)
from .config import cargar_configuracion

ORIGENES_PERMITIDOS = {
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)
    app.config.update(cargar_configuracion())

    app.register_blueprint(rutas_generales.bp)
    app.register_blueprint(rutas_auth.bp)
    app.register_blueprint(rutas_internas.bp)
    app.register_blueprint(rutas_admin.bp)
    app.register_blueprint(rutas_wearables.bp)
    app.register_blueprint(rutas_consultas.bp)
    app.register_blueprint(rutas_alertas.bp)
    app.register_blueprint(rutas_creditos.bp)
    app.teardown_appcontext(db.cerrar)

    @app.after_request
    def cabeceras_seguridad(respuesta):
        origen = request.headers.get("Origin")
        if origen in ORIGENES_PERMITIDOS:
            respuesta.headers["Access-Control-Allow-Origin"] = origen
            respuesta.headers["Access-Control-Allow-Credentials"] = "true"
            respuesta.headers["Access-Control-Allow-Headers"] = "Content-Type"
            respuesta.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
            respuesta.headers["Vary"] = "Origin"
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("X-Frame-Options", "DENY")
        return respuesta

    @app.errorhandler(HTTPException)
    def error_http(error):
        return jsonify(error=error.description or error.name), error.code

    @app.errorhandler(Exception)
    def error_inesperado(_error):
        app.logger.exception("Error no controlado")
        return jsonify(error="Error interno del servidor."), 500

    return app

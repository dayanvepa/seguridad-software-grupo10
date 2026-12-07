// Robot periódico en C++17 (servicios "worker" y "worker-alertas").
//
// Soporta dos modos mediante la variable de entorno WORKER_MODE:
// - "validador" (por defecto, cada 60 s): consulta /api/internal/pendientes y
//   valida automáticamente las solicitudes de profesionales cuya documentación
//   esté completa vía POST /api/internal/profesionales/<id>/validar.
// - "alertas" (cada 1 s): invoca POST /api/internal/evaluar-alertas para
//   evaluar las métricas más recientes contra los umbrales configurados.

#include <curl/curl.h>

#include <csignal>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <unistd.h>

static volatile sig_atomic_t detener = 0;

static void manejar_senal(int) { detener = 1; }

static size_t acumular(char* datos, size_t tam, size_t n, void* destino) {
    static_cast<std::string*>(destino)->append(datos, tam * n);
    return tam * n;
}

static std::string peticion_http(
    const std::string& metodo,
    const std::string& url,
    const std::string& token,
    long* codigo
) {
    std::string cuerpo;
    CURL* curl = curl_easy_init();
    if (!curl) {
        *codigo = 0;
        return cuerpo;
    }

    std::string encabezado = "X-Internal-Token: " + token;
    curl_slist* encabezados = curl_slist_append(nullptr, encabezado.c_str());
    curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, encabezados);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 15L);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, acumular);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &cuerpo);

    if (metodo == "POST") {
        curl_easy_setopt(curl, CURLOPT_POST, 1L);
        curl_easy_setopt(curl, CURLOPT_POSTFIELDS, "");
        curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, 0L);
    }

    if (curl_easy_perform(curl) == CURLE_OK) {
        curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, codigo);
    } else {
        *codigo = 0;
    }

    curl_slist_free_all(encabezados);
    curl_easy_cleanup(curl);
    return cuerpo;
}

static void escribir_log(const std::string& linea) {
    std::cout << linea << std::endl;
    std::ofstream archivo("/tmp/robot.log", std::ios::app);
    if (archivo.is_open()) {
        archivo << linea << "\n";
    }
}

static bool es_id_numerico(const std::string& texto) {
    if (texto.empty()) return false;
    for (char c : texto) {
        if (c < '0' || c > '9') return false;
    }
    return true;
}

static void ejecutar_validador(const std::string& backend, const std::string& token) {
    long codigo = 0;
    std::string respuesta = peticion_http("GET", backend + "/api/internal/pendientes", token, &codigo);
    if (codigo != 200) {
        escribir_log("[robot-validador] El backend respondió " + std::to_string(codigo));
        return;
    }

    std::istringstream lineas(respuesta);
    std::string linea;
    int total = 0;
    int activadas = 0;

    while (std::getline(lineas, linea)) {
        size_t a = linea.find('|');
        size_t b = linea.rfind('|');
        if (a == std::string::npos || a == b) continue;

        std::string id = linea.substr(0, a);
        std::string nombre = linea.substr(a + 1, b - a - 1);
        std::string email = linea.substr(b + 1);
        if (!es_id_numerico(id)) continue;

        total++;
        long codigo_val = 0;
        std::string res_val = peticion_http(
            "POST",
            backend + "/api/internal/profesionales/" + id + "/validar",
            token,
            &codigo_val
        );

        if (codigo_val == 200 && res_val.find("ACTIVADA") != std::string::npos) {
            activadas++;
            escribir_log("[robot-validador] Profesional #" + id + " validado y activado: " + nombre + " <" + email + ">");
        } else {
            escribir_log("[robot-validador] Profesional #" + id + " no activado (HTTP " + std::to_string(codigo_val) + ")");
        }
    }

    escribir_log(
        "[robot-validador] Ciclo terminado. Pendientes con documentación completa: "
        + std::to_string(total) + ", activados: " + std::to_string(activadas)
    );
}

static void ejecutar_alertas(const std::string& backend, const std::string& token) {
    long codigo = 0;
    std::string respuesta = peticion_http("POST", backend + "/api/internal/evaluar-alertas", token, &codigo);
    if (codigo != 200) {
        escribir_log("[robot-alertas] El backend respondió " + std::to_string(codigo));
        return;
    }

    size_t sep = respuesta.find('|');
    if (sep != std::string::npos) {
        std::string evaluadas = respuesta.substr(0, sep);
        std::string disparadas = respuesta.substr(sep + 1);
        while (!disparadas.empty() && (disparadas.back() == '\n' || disparadas.back() == '\r')) {
            disparadas.pop_back();
        }
        if (disparadas != "0") {
            escribir_log("[robot-alertas] Alertas evaluadas: " + evaluadas + ", disparadas: " + disparadas);
        }
    }
}

int main() {
    std::signal(SIGTERM, manejar_senal);
    std::signal(SIGINT, manejar_senal);

    const char* backend = std::getenv("BACKEND_URL");
    const char* token = std::getenv("WORKER_TOKEN");
    const char* intervalo_txt = std::getenv("WORKER_INTERVAL_SECONDS");
    const char* modo_txt = std::getenv("WORKER_MODE");

    std::string url_backend = backend ? backend : "http://backend:8000";
    std::string token_worker = token ? token : "worker-token";
    std::string modo = modo_txt ? modo_txt : "validador";

    int intervalo = intervalo_txt ? std::atoi(intervalo_txt) : 60;
    if (intervalo < 1) intervalo = 60;

    curl_global_init(CURL_GLOBAL_DEFAULT);
    escribir_log("[robot:" + modo + "] Iniciado. Intervalo: " + std::to_string(intervalo) + " s");

    while (!detener) {
        if (modo == "alertas") {
            ejecutar_alertas(url_backend, token_worker);
        } else {
            ejecutar_validador(url_backend, token_worker);
        }

        for (int i = 0; i < intervalo * 5 && !detener; i++) {
            usleep(200000);
        }
    }

    curl_global_cleanup();
    escribir_log("[robot:" + modo + "] Detenido.");
    return 0;
}

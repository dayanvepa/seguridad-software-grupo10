-- Módulos de negocio del caso HealthSync.
-- Se ejecuta automáticamente después de 01-esquema-base.sql al crear el volumen de MySQL.

-- 1. Extensiones a la tabla cuentas (registro, perfil profesional, referidos y saldo)
ALTER TABLE cuentas
    ADD COLUMN fecha_nacimiento            DATE           NULL AFTER rol,
    ADD COLUMN tarjeta_profesional_archivo VARCHAR(255)   NULL AFTER fecha_nacimiento,
    ADD COLUMN especialidad                VARCHAR(120)   NULL AFTER tarjeta_profesional_archivo,
    ADD COLUMN tarifa_consulta             DECIMAL(10, 2) NOT NULL DEFAULT 50.00 AFTER especialidad,
    ADD COLUMN saldo_creditos              DECIMAL(10, 2) NOT NULL DEFAULT 0.00 AFTER tarifa_consulta,
    ADD COLUMN codigo_referido             VARCHAR(32)    NULL AFTER saldo_creditos,
    ADD COLUMN referido_por                BIGINT UNSIGNED NULL AFTER codigo_referido,
    ADD COLUMN puntos_referido             INT            NOT NULL DEFAULT 0 AFTER referido_por,
    ADD COLUMN premium_hasta               DATE           NULL AFTER puntos_referido,
    ADD CONSTRAINT uq_cuentas_codigo_referido UNIQUE (codigo_referido),
    ADD CONSTRAINT fk_cuentas_referido_por FOREIGN KEY (referido_por) REFERENCES cuentas(id) ON DELETE SET NULL;

-- 2. Programa de referidos (historial de puntos y canjes)
CREATE TABLE IF NOT EXISTS referidos (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    referidor_id    BIGINT UNSIGNED NOT NULL,
    referido_id     BIGINT UNSIGNED NOT NULL,
    puntos_otorgados INT            NOT NULL DEFAULT 100,
    creado_en       TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_referidos_referido UNIQUE (referido_id),
    CONSTRAINT fk_referidos_referidor FOREIGN KEY (referidor_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_referidos_referido  FOREIGN KEY (referido_id)  REFERENCES cuentas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 3. Dispositivos wearables vinculados
CREATE TABLE IF NOT EXISTS dispositivos_wearable (
    id                    BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    paciente_id           BIGINT UNSIGNED NOT NULL,
    nombre_dispositivo    VARCHAR(120)    NOT NULL,
    fabricante            VARCHAR(80)     NOT NULL,
    identificador_externo VARCHAR(64)     NOT NULL,
    activo                BOOLEAN         NOT NULL DEFAULT TRUE,
    ultima_sincronizacion TIMESTAMP       NULL,
    creado_en             TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_dispositivos_paciente FOREIGN KEY (paciente_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    INDEX ix_dispositivos_paciente (paciente_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 4. Métricas importadas desde Open mHealth
CREATE TABLE IF NOT EXISTS metricas_wearable (
    id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    paciente_id    BIGINT UNSIGNED NOT NULL,
    dispositivo_id BIGINT UNSIGNED NULL,
    externo_id     VARCHAR(64)     NOT NULL,
    tipo_metrica   ENUM('heart-rate', 'step-count', 'oxygen-saturation', 'sleep-duration') NOT NULL,
    valor          DECIMAL(10, 2)  NOT NULL,
    unidad         VARCHAR(32)     NOT NULL,
    registrado_en  DATETIME        NOT NULL,
    importado_en   TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_metricas_paciente_externo UNIQUE (paciente_id, externo_id),
    CONSTRAINT fk_metricas_paciente FOREIGN KEY (paciente_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_metricas_dispositivo FOREIGN KEY (dispositivo_id) REFERENCES dispositivos_wearable(id) ON DELETE SET NULL,
    INDEX ix_metricas_paciente_tipo_fecha (paciente_id, tipo_metrica, registrado_en DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 5. Consultas médicas virtuales
CREATE TABLE IF NOT EXISTS consultas (
    id                      BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    paciente_id             BIGINT UNSIGNED NOT NULL,
    profesional_id          BIGINT UNSIGNED NOT NULL,
    fecha_hora              DATETIME        NOT NULL,
    motivo                  VARCHAR(500)    NOT NULL,
    estado                  ENUM('agendada', 'en_curso', 'completada', 'cancelada') NOT NULL DEFAULT 'agendada',
    costo_creditos          DECIMAL(10, 2)  NOT NULL,
    consentimiento_wearable BOOLEAN         NOT NULL DEFAULT FALSE,
    diagnostico_resumido    VARCHAR(500)    NULL,
    notas_clinicas          TEXT            NULL,
    creado_en               TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en          TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_consultas_paciente    FOREIGN KEY (paciente_id)    REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_consultas_profesional FOREIGN KEY (profesional_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    INDEX ix_consultas_paciente (paciente_id, fecha_hora DESC),
    INDEX ix_consultas_profesional (profesional_id, fecha_hora DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 6. Alertas de salud configuradas por pacientes
CREATE TABLE IF NOT EXISTS alertas_configuradas (
    id                        BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    paciente_id               BIGINT UNSIGNED NOT NULL,
    tipo_metrica              ENUM('heart-rate', 'step-count', 'oxygen-saturation', 'sleep-duration') NOT NULL,
    operador                  ENUM('>', '<', '>=', '<=') NOT NULL,
    umbral                    DECIMAL(10, 2)  NOT NULL,
    notificar_profesional     BOOLEAN         NOT NULL DEFAULT FALSE,
    profesional_id            BIGINT UNSIGNED NULL,
    activa                    BOOLEAN         NOT NULL DEFAULT TRUE,
    ultimo_metrica_evaluada_id BIGINT UNSIGNED NULL,
    ultima_activacion         TIMESTAMP       NULL,
    creado_en                 TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_alertas_paciente    FOREIGN KEY (paciente_id)    REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_alertas_profesional FOREIGN KEY (profesional_id) REFERENCES cuentas(id) ON DELETE SET NULL,
    INDEX ix_alertas_activas (activa, paciente_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 7. Historial de alertas disparadas por el robot de monitoreo
CREATE TABLE IF NOT EXISTS alertas_disparadas (
    id                    BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    alerta_id             BIGINT UNSIGNED NOT NULL,
    paciente_id           BIGINT UNSIGNED NOT NULL,
    profesional_id        BIGINT UNSIGNED NULL,
    metrica_id            BIGINT UNSIGNED NOT NULL,
    tipo_metrica          VARCHAR(32)     NOT NULL,
    valor_registrado      DECIMAL(10, 2)  NOT NULL,
    unidad                VARCHAR(32)     NOT NULL,
    umbral                DECIMAL(10, 2)  NOT NULL,
    operador              VARCHAR(4)      NOT NULL,
    mensaje               VARCHAR(500)    NOT NULL,
    notificado_paciente   BOOLEAN         NOT NULL DEFAULT FALSE,
    notificado_profesional BOOLEAN        NOT NULL DEFAULT FALSE,
    disparada_en          TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_disparadas_alerta      FOREIGN KEY (alerta_id)      REFERENCES alertas_configuradas(id) ON DELETE CASCADE,
    CONSTRAINT fk_disparadas_paciente    FOREIGN KEY (paciente_id)    REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_disparadas_profesional FOREIGN KEY (profesional_id) REFERENCES cuentas(id) ON DELETE SET NULL,
    CONSTRAINT fk_disparadas_metrica     FOREIGN KEY (metrica_id)     REFERENCES metricas_wearable(id) ON DELETE CASCADE,
    INDEX ix_disparadas_paciente (paciente_id, disparada_en DESC),
    INDEX ix_disparadas_profesional (profesional_id, disparada_en DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 8. Transferencias de créditos entre usuarios
CREATE TABLE IF NOT EXISTS transferencias (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    remitente_id    BIGINT UNSIGNED NOT NULL,
    destinatario_id BIGINT UNSIGNED NOT NULL,
    monto           DECIMAL(10, 2)  NOT NULL,
    concepto        VARCHAR(255)    NOT NULL DEFAULT 'Transferencia de créditos',
    creado_en       TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_transferencias_remitente    FOREIGN KEY (remitente_id)    REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_transferencias_destinatario FOREIGN KEY (destinatario_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    INDEX ix_transferencias_remitente (remitente_id, creado_en DESC),
    INDEX ix_transferencias_destinatario (destinatario_id, creado_en DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

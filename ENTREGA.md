# Ficha de entrega

> Diligencie esta ficha antes de generar el ZIP con `scripts/empaquetar.py`.
> El grupo auditor la usará para levantar y probar su aplicación.

## Datos del grupo

- **Grupo:** 010
- **Integrantes:** Luis Fernando Beltran - Roberto Jose Breuer
- **Caso:** healthsync
- **Versión entregada:** v1.0 (commit `5bc69d1`)
- **Fecha:** 03/12/2026

## Cómo levantar la aplicación

Ninguno adicional. Basta con seguir `GUIA_AUDITOR.md`, verificando que `CASO=healthsync` esté configurado en `.env` y ejecutando `docker compose down -v && docker compose up --build`.

Opcionalmente, para ejecutar la suite de 27 pruebas unitarias del backend:
```bash
docker compose exec backend python -m unittest discover -s tests -v
```

## Cuentas de prueba

Todas usan la contraseña `SEED_PASSWORD` del `.env`, salvo el administrador, que usa `ADMIN_PASSWORD`. Incluya al menos dos cuentas por rol.

| Rol | Correo | Datos semilla asociados |
|---|---|---|
| admin | (valor de `ADMIN_EMAIL`) | Acceso exclusivo al panel de administración (`/admin`) para validar/rechazar profesionales; excluido de referidos, créditos y directorio público (separación de funciones). |
| paciente | `paciente1@healthsync.test` | Saldo: 300.00 créditos; código de referido `HS-PAC100` (150 pts); dispositivo `FitBand Pro` con 5 métricas iniciales; 2 alertas activas (`heart-rate > 120`, `oxygen-saturation < 92` con notificación a `profesional1`); 1 consulta completada con notas clínicas, 1 consulta agendada con consentimiento y 1 transferencia enviada (25.00 cr). |
| paciente | `paciente2@healthsync.test` | Saldo: 150.00 créditos; código de referido `HS-PAC200` (50 pts); dispositivo `Watch Health S2`; 1 transferencia recibida (25.00 cr). |
| profesional | `profesional1@healthsync.test` | Especialidad: Cardiología; tarifa: 50.00 créditos; saldo: 100.00 créditos; código de referido `HS-PROF10`; 1 consulta completada con `paciente1`; profesional vinculado en alertas de `paciente1`. |
| profesional | `profesional2@healthsync.test` | Especialidad: Medicina Interna; tarifa: 40.00 créditos; saldo: 80.00 créditos; código de referido `HS-PROF20`; 1 consulta agendada con `paciente1`. |

## Estado de los módulos

| Módulo | Estado (completo / parcial / no implementado) | Observaciones |
|---|---|---|
| Registro y verificación (20%) | completo | Registro con verificación dual de contraseña, fecha de nacimiento, carga validada de foto de tarjeta profesional (PNG/JPG/WEBP), panel de administración para aprobar/rechazar con notificación por correo en Mailpit, programa de referidos con canje de puntos por suscripción premium y bot de validación en C++ (`worker`, cada 60 s). |
| Sincronización de dispositivos wearables (10%) | completo | Vinculación/desvinculación de dispositivos e importación y normalización desde la API simulada Open mHealth (`heart-rate`, `step-count`, `oxygen-saturation`, `sleep-duration`) persistidas en `metricas_wearable` y visibles en el perfil de salud del paciente. |
| Consultas médicas virtuales (30%) | completo | Directorio de profesionales activos, agenda con validación de fechas futuras y cobro atómico en créditos, consentimiento explícito para compartir historial de métricas del wearable (HTTP 403 sin permiso), registro de diagnóstico resumido y notas clínicas, e historial compartido. |
| Alertas de salud programadas (30%) | completo | Configuración de umbrales por métrica y operador con autorización opcional de notificación a un profesional vinculado, robot de monitoreo en C++ (`worker-alertas`, cada 1 s) con deduplicación por lectura y envío de alertas por correo en Mailpit. |
| Transferencias de crédito (10%) | completo | Consulta de saldo e historial, y transferencias atómicas entre usuarios activos (`paciente` y `profesional`) con validaciones de saldo/monto y notificación por correo. |

## Limitaciones conocidas

- La sincronización de wearables consume por defecto el simulador local de Open mHealth (`mock-api`) incluido en la plantilla, según lo indicado en `casos/healthsync/README.md`.
- La alerta SCA `CVE-2026-138148` sobre la dependencia transitiva de compilación `picomatch@4.0.7` en el frontend no cuenta con versión parcheada en npm a la fecha; solo interviene en la etapa de build de Docker y no existe en tiempo de ejecución en `nginx`.

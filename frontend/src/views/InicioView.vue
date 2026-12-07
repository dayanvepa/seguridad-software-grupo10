<script setup>
import { sesion } from "@/sesion";
</script>

<template>
  <div class="col-lg-10">
    <div class="p-4 bg-light border rounded mb-4">
      <h1 class="h3 mb-2">HealthSync — Plataforma de Salud Digital</h1>
      <p class="mb-3 text-secondary">
        Integración de dispositivos wearables con Open mHealth, consultas médicas virtuales con
        profesionales verificados, alertas programadas de salud y transferencias de créditos.
      </p>
      <div v-if="!sesion.usuario" class="d-flex gap-2">
        <RouterLink class="btn btn-dark" to="/ingresar">Ingresar</RouterLink>
        <RouterLink class="btn btn-outline-dark" to="/registro">Crear cuenta</RouterLink>
        <RouterLink class="btn btn-outline-secondary" to="/directorio">Ver directorio</RouterLink>
      </div>
      <div v-else class="d-flex flex-wrap gap-2">
        <RouterLink class="btn btn-dark" to="/panel">Ir a mi Panel</RouterLink>
        <RouterLink v-if="sesion.usuario.rol === 'paciente'" class="btn btn-outline-dark" to="/wearables">Wearables</RouterLink>
        <RouterLink v-if="['paciente', 'profesional'].includes(sesion.usuario.rol)" class="btn btn-outline-dark" to="/consultas">Consultas</RouterLink>
        <RouterLink v-if="['paciente', 'profesional'].includes(sesion.usuario.rol)" class="btn btn-outline-dark" to="/alertas">Alertas</RouterLink>
        <RouterLink v-if="['paciente', 'profesional'].includes(sesion.usuario.rol)" class="btn btn-outline-dark" to="/creditos">Créditos</RouterLink>
        <RouterLink v-if="sesion.usuario.rol === 'admin'" class="btn btn-outline-dark" to="/admin">Administración</RouterLink>
      </div>
    </div>

    <div class="row g-3">
      <div class="col-md-6">
        <div class="card h-100">
          <div class="card-body">
            <h2 class="h6 card-title">Registro, Verificación y Referidos</h2>
            <p class="card-text small text-secondary">
              Registro para pacientes y profesionales con validación de tarjeta profesional por
              administradores y bot automático en C++ (cada minuto), más programa de puntos por referidos.
            </p>
          </div>
        </div>
      </div>
      <div class="col-md-6">
        <div class="card h-100">
          <div class="card-body">
            <h2 class="h6 card-title">Wearables y Open mHealth</h2>
            <p class="card-text small text-secondary">
              Vinculación de dispositivos y sincronización de frecuencia cardíaca, pasos diarios,
              saturación de oxígeno y horas de sueño.
            </p>
          </div>
        </div>
      </div>
      <div class="col-md-6">
        <div class="card h-100">
          <div class="card-body">
            <h2 class="h6 card-title">Consultas Médicas Virtuales</h2>
            <p class="card-text small text-secondary">
              Agenda con cobro en créditos, consentimiento explícito para compartir métricas del
              wearable, notas clínicas y diagnóstico en historial.
            </p>
          </div>
        </div>
      </div>
      <div class="col-md-6">
        <div class="card h-100">
          <div class="card-body">
            <h2 class="h6 card-title">Alertas Programadas y Transferencias</h2>
            <p class="card-text small text-secondary">
              Robot de monitoreo en C++ (cada segundo) que evalúa umbrales y envía alertas por
              correo, además de transferencias de créditos entre usuarios.
            </p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

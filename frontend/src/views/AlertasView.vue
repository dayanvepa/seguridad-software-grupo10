<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const esPaciente = computed(() => sesion.usuario?.rol === "paciente");

const alertas = ref([]);
const historial = ref([]);
const profesionales = ref([]);
const mensaje = ref("");
const error = ref("");

const nueva = ref({
  tipo_metrica: "heart-rate",
  operador: ">",
  umbral: 120,
  notificar_profesional: false,
  profesional_id: "",
});

async function cargar() {
  error.value = "";
  try {
    historial.value = (await api("/alertas/historial")).historial;
    if (esPaciente.value) {
      alertas.value = (await api("/alertas")).alertas;
      profesionales.value = (await api("/consultas/profesionales")).profesionales;
      if (profesionales.value.length && !nueva.value.profesional_id) {
        nueva.value.profesional_id = profesionales.value[0].id;
      }
    }
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);

async function crearAlerta() {
  mensaje.value = "";
  error.value = "";
  try {
    const cuerpo = { ...nueva.value };
    if (!cuerpo.notificar_profesional) cuerpo.profesional_id = null;
    const res = await api("/alertas", { metodo: "POST", cuerpo });
    mensaje.value = res.mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function alternarAlerta(a) {
  error.value = "";
  try {
    await api(`/alertas/${a.id}`, { metodo: "PUT", cuerpo: { activa: !a.activa } });
    a.activa = !a.activa;
  } catch (e) {
    error.value = e.message;
  }
}

async function eliminarAlerta(id) {
  mensaje.value = "";
  error.value = "";
  try {
    await api(`/alertas/${id}`, { metodo: "DELETE" });
    mensaje.value = "Alerta eliminada.";
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}
</script>

<template>
  <div class="col-lg-11">
    <h1 class="h3 mb-3">Alertas de Salud Programadas</h1>
    <p class="text-secondary small">
      El robot de monitoreo en C++ evalúa cada segundo las métricas más recientes contra los umbrales
      configurados y envía notificaciones por correo electrónico.
    </p>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <!-- Configuración (solo paciente) -->
    <template v-if="esPaciente">
      <div class="card mb-4">
        <div class="card-body">
          <h2 class="h5 mb-3">Configurar nueva alerta</h2>
          <form class="row g-3" @submit.prevent="crearAlerta">
            <div class="col-md-4">
              <label class="form-label">Métrica</label>
              <select v-model="nueva.tipo_metrica" class="form-select">
                <option value="heart-rate">Frecuencia cardíaca (beats/min)</option>
                <option value="oxygen-saturation">Saturación de oxígeno (%)</option>
                <option value="step-count">Pasos diarios (steps)</option>
                <option value="sleep-duration">Horas de sueño (h)</option>
              </select>
            </div>
            <div class="col-md-2">
              <label class="form-label">Condición</label>
              <select v-model="nueva.operador" class="form-select">
                <option value=">">&gt; Mayor que</option>
                <option value="<">&lt; Menor que</option>
                <option value=">=">&gt;= Mayor o igual</option>
                <option value="<=">&lt;= Menor o igual</option>
              </select>
            </div>
            <div class="col-md-2">
              <label class="form-label">Umbral</label>
              <input v-model.number="nueva.umbral" type="number" step="0.1" class="form-control" required />
            </div>
            <div class="col-md-4">
              <label class="form-label">Profesional vinculado</label>
              <select v-model="nueva.profesional_id" class="form-select" :disabled="!nueva.notificar_profesional">
                <option v-for="p in profesionales" :key="p.id" :value="p.id">
                  {{ p.nombre }} ({{ p.especialidad }})
                </option>
              </select>
            </div>
            <div class="col-12">
              <div class="form-check">
                <input id="notifProf" v-model="nueva.notificar_profesional" type="checkbox" class="form-check-input" />
                <label class="form-check-label" for="notifProf">
                  Autorizar también la notificación por correo al profesional de salud seleccionado
                </label>
              </div>
            </div>
            <div class="col-12">
              <button class="btn btn-dark">Guardar alerta</button>
            </div>
          </form>
        </div>
      </div>

      <div class="card mb-4">
        <div class="card-body">
          <h2 class="h5 mb-3">Mis reglas de alerta</h2>
          <div class="table-responsive">
            <table class="table table-sm table-bordered align-middle mb-0">
              <thead class="table-light">
                <tr>
                  <th>Métrica</th>
                  <th>Condición</th>
                  <th>Notificar profesional</th>
                  <th>Estado</th>
                  <th>Última activación</th>
                  <th>Acciones</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="a in alertas" :key="a.id">
                  <td>{{ a.tipo_metrica }}</td>
                  <td class="fw-semibold">{{ a.operador }} {{ a.umbral }}</td>
                  <td>{{ a.notificar_profesional ? (a.profesional_nombre || "Sí") : "No" }}</td>
                  <td>
                    <span class="badge" :class="a.activa ? 'text-bg-success' : 'text-bg-secondary'">
                      {{ a.activa ? "Activa" : "Pausada" }}
                    </span>
                  </td>
                  <td class="small">{{ a.ultima_activacion ? a.ultima_activacion.replace("T", " ") : "Nunca" }}</td>
                  <td>
                    <div class="d-flex gap-2">
                      <button class="btn btn-outline-secondary btn-sm" @click="alternarAlerta(a)">
                        {{ a.activa ? "Pausar" : "Activar" }}
                      </button>
                      <button class="btn btn-outline-danger btn-sm" @click="eliminarAlerta(a.id)">Eliminar</button>
                    </div>
                  </td>
                </tr>
                <tr v-if="!alertas.length">
                  <td colspan="6" class="text-center text-secondary">No tiene alertas configuradas.</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </template>

    <!-- Historial de alertas disparadas -->
    <div class="card">
      <div class="card-body">
        <div class="d-flex justify-content-between align-items-center mb-3">
          <h2 class="h5 mb-0">Historial de alertas disparadas</h2>
          <button class="btn btn-outline-dark btn-sm" @click="cargar">Actualizar</button>
        </div>
        <div class="table-responsive">
          <table class="table table-sm table-striped mb-0">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Paciente</th>
                <th>Métrica</th>
                <th>Lectura</th>
                <th>Umbral</th>
                <th>Notificaciones</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="h in historial" :key="h.id">
                <td class="small">{{ h.disparada_en.replace("T", " ") }}</td>
                <td>{{ h.paciente_nombre }}</td>
                <td>{{ h.tipo_metrica }}</td>
                <td class="fw-bold text-danger">{{ h.valor_registrado }} {{ h.unidad }}</td>
                <td>{{ h.operador }} {{ h.umbral }}</td>
                <td class="small">
                  <span v-if="h.notificado_paciente" class="badge text-bg-info me-1">Paciente</span>
                  <span v-if="h.notificado_profesional" class="badge text-bg-warning">Profesional ({{ h.profesional_nombre }})</span>
                </td>
              </tr>
              <tr v-if="!historial.length">
                <td colspan="6" class="text-center text-secondary">Aún no se han disparado alertas.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

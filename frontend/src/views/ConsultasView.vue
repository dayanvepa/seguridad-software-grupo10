<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const esPaciente = computed(() => sesion.usuario?.rol === "paciente");
const esProfesional = computed(() => sesion.usuario?.rol === "profesional");

const profesionales = ref([]);
const consultas = ref([]);
const mensaje = ref("");
const error = ref("");

// Formulario agendar (paciente)
const nueva = ref({
  profesional_id: "",
  fecha_hora: "",
  motivo: "",
  consentimiento_wearable: true,
});

function obtenerFechaMinimaLocal() {
  const ahora = new Date(Date.now() + 60 * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${ahora.getFullYear()}-${pad(ahora.getMonth() + 1)}-${pad(ahora.getDate())}T${pad(ahora.getHours())}:${pad(ahora.getMinutes())}`;
}
const fechaMinima = ref(obtenerFechaMinimaLocal());

// Panel clínico (profesional)
const consultaActiva = ref(null);
const notasForm = ref({ diagnostico_resumido: "", notas_clinicas: "", estado: "completada" });
const metricasPaciente = ref([]);
const errorMetricas = ref("");

async function cargar() {
  error.value = "";
  try {
    consultas.value = (await api("/consultas")).consultas;
    if (esPaciente.value) {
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

async function agendar() {
  mensaje.value = "";
  error.value = "";
  const fechaSeleccionada = new Date(nueva.value.fecha_hora);
  if (Number.isNaN(fechaSeleccionada.getTime()) || fechaSeleccionada.getTime() <= Date.now()) {
    error.value = "La fecha y hora de la consulta debe ser posterior al momento actual.";
    return;
  }
  try {
    const cuerpo = {
      ...nueva.value,
      fecha_hora: fechaSeleccionada.toISOString(),
    };
    const res = await api("/consultas", { metodo: "POST", cuerpo });
    mensaje.value = `${res.mensaje} Nuevo saldo: ${res.nuevo_saldo.toFixed(2)} créditos.`;
    nueva.value.motivo = "";
    fechaMinima.value = obtenerFechaMinimaLocal();
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function cambiarConsentimiento(c) {
  mensaje.value = "";
  error.value = "";
  try {
    const nuevoValor = !c.consentimiento_wearable;
    await api(`/consultas/${c.id}/consentimiento`, {
      metodo: "PUT",
      cuerpo: { consentimiento_wearable: nuevoValor },
    });
    c.consentimiento_wearable = nuevoValor;
    mensaje.value = "Consentimiento actualizado.";
  } catch (e) {
    error.value = e.message;
  }
}

async function abrirAtencion(c) {
  consultaActiva.value = c;
  notasForm.value = {
    diagnostico_resumido: c.diagnostico_resumido || "",
    notas_clinicas: c.notas_clinicas || "",
    estado: c.estado === "agendada" ? "en_curso" : c.estado,
  };
  metricasPaciente.value = [];
  errorMetricas.value = "";
  try {
    const datos = await api(`/consultas/${c.id}/metricas-paciente`);
    metricasPaciente.value = datos.metricas;
  } catch (e) {
    errorMetricas.value = e.message;
  }
}

async function guardarNotas() {
  if (!consultaActiva.value) return;
  mensaje.value = "";
  error.value = "";
  try {
    const res = await api(`/consultas/${consultaActiva.value.id}/notas`, {
      metodo: "PUT",
      cuerpo: notasForm.value,
    });
    mensaje.value = res.mensaje;
    consultaActiva.value = null;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}
</script>

<template>
  <div class="col-lg-11">
    <h1 class="h3 mb-3">Consultas Médicas Virtuales</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <!-- Agendar consulta (solo paciente) -->
    <div v-if="esPaciente" class="card mb-4">
      <div class="card-body">
        <h2 class="h5 mb-3">Agendar nueva consulta</h2>
        <form class="row g-3" @submit.prevent="agendar">
          <div class="col-md-6">
            <label class="form-label">Profesional de salud</label>
            <select v-model="nueva.profesional_id" class="form-select" required>
              <option v-for="p in profesionales" :key="p.id" :value="p.id">
                {{ p.nombre }} — {{ p.especialidad || "Medicina General" }} ({{ p.tarifa_consulta }} créditos)
              </option>
            </select>
          </div>
          <div class="col-md-6">
            <label class="form-label">Fecha y hora</label>
            <input v-model="nueva.fecha_hora" type="datetime-local" :min="fechaMinima" class="form-control" required />
          </div>
          <div class="col-12">
            <label class="form-label">Motivo de la consulta</label>
            <input v-model="nueva.motivo" class="form-control" placeholder="Describa brevemente el motivo" required />
          </div>
          <div class="col-12">
            <div class="form-check">
              <input id="consentimiento" v-model="nueva.consentimiento_wearable" type="checkbox" class="form-check-input" />
              <label class="form-check-label" for="consentimiento">
                Otorgo consentimiento explícito para que el profesional acceda a mi historial de métricas del wearable durante esta consulta.
              </label>
            </div>
          </div>
          <div class="col-12">
            <button class="btn btn-dark" :disabled="!profesionales.length">Confirmar y pagar consulta</button>
          </div>
        </form>
      </div>
    </div>

    <!-- Atención clínica (solo profesional) -->
    <div v-if="esProfesional && consultaActiva" class="card border-primary mb-4">
      <div class="card-header d-flex justify-content-between align-items-center bg-primary text-white">
        <span>Consulta #{{ consultaActiva.id }} — Paciente: {{ consultaActiva.paciente_nombre }}</span>
        <button class="btn-close btn-close-white" @click="consultaActiva = null"></button>
      </div>
      <div class="card-body">
        <p class="small mb-3"><strong>Motivo:</strong> {{ consultaActiva.motivo }}</p>

        <h3 class="h6">Historial de métricas del wearable del paciente</h3>
        <div v-if="errorMetricas" class="alert alert-warning py-2 small">{{ errorMetricas }}</div>
        <div v-else-if="metricasPaciente.length" class="table-responsive mb-3" style="max-height: 200px">
          <table class="table table-sm table-bordered mb-0">
            <thead class="table-light">
              <tr>
                <th>Fecha</th>
                <th>Métrica</th>
                <th>Valor</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in metricasPaciente" :key="m.id">
                <td>{{ m.registrado_en.replace("T", " ") }}</td>
                <td>{{ m.tipo_metrica }}</td>
                <td>{{ m.valor }} {{ m.unidad }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="text-secondary small">El paciente aún no tiene métricas importadas.</p>

        <h3 class="h6 mt-3">Registro clínico</h3>
        <form class="row g-3" @submit.prevent="guardarNotas">
          <div class="col-md-8">
            <label class="form-label">Diagnóstico resumido</label>
            <input v-model="notasForm.diagnostico_resumido" class="form-control" required />
          </div>
          <div class="col-md-4">
            <label class="form-label">Estado</label>
            <select v-model="notasForm.estado" class="form-select">
              <option value="en_curso">En curso</option>
              <option value="completada">Completada</option>
            </select>
          </div>
          <div class="col-12">
            <label class="form-label">Notas clínicas</label>
            <textarea v-model="notasForm.notas_clinicas" class="form-control" rows="3" required></textarea>
          </div>
          <div class="col-12">
            <button class="btn btn-primary">Guardar notas clínicas</button>
          </div>
        </form>
      </div>
    </div>

    <!-- Historial de consultas -->
    <div class="card">
      <div class="card-body">
        <h2 class="h5 mb-3">Historial de consultas</h2>
        <div class="table-responsive">
          <table class="table table-bordered align-middle mb-0">
            <thead class="table-light">
              <tr>
                <th>Fecha</th>
                <th>{{ esPaciente ? "Profesional" : "Paciente" }}</th>
                <th>Motivo</th>
                <th>Estado</th>
                <th>Costo</th>
                <th>Wearable</th>
                <th>Diagnóstico / Notas</th>
                <th v-if="esProfesional">Acción</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="c in consultas" :key="c.id">
                <td class="text-nowrap small">{{ c.fecha_hora.replace("T", " ").slice(0, 16) }}</td>
                <td>
                  <div class="fw-semibold">{{ esPaciente ? c.profesional_nombre : c.paciente_nombre }}</div>
                  <div v-if="esPaciente" class="small text-secondary">{{ c.profesional_especialidad }}</div>
                </td>
                <td class="small">{{ c.motivo }}</td>
                <td><span class="badge text-bg-secondary">{{ c.estado }}</span></td>
                <td>{{ c.costo_creditos }} cr</td>
                <td>
                  <span class="badge" :class="c.consentimiento_wearable ? 'text-bg-success' : 'text-bg-light text-dark border'">
                    {{ c.consentimiento_wearable ? "Autorizado" : "Sin permiso" }}
                  </span>
                  <div v-if="esPaciente" class="mt-1">
                    <button class="btn btn-link btn-sm p-0" @click="cambiarConsentimiento(c)">
                      {{ c.consentimiento_wearable ? "Revocar" : "Autorizar" }}
                    </button>
                  </div>
                </td>
                <td class="small">
                  <div v-if="c.diagnostico_resumido"><strong>Dx:</strong> {{ c.diagnostico_resumido }}</div>
                  <div v-if="c.notas_clinicas" class="text-secondary">{{ c.notas_clinicas }}</div>
                  <span v-if="!c.diagnostico_resumido && !c.notas_clinicas" class="text-muted">Pendiente</span>
                </td>
                <td v-if="esProfesional">
                  <button class="btn btn-outline-primary btn-sm" @click="abrirAtencion(c)">Atender / Notas</button>
                </td>
              </tr>
              <tr v-if="!consultas.length">
                <td :colspan="esProfesional ? 8 : 7" class="text-center text-secondary">No hay consultas registradas.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const dispositivos = ref([]);
const resumen = ref({});
const metricas = ref([]);
const filtroTipo = ref("");
const diasSync = ref(3);

const nuevo = ref({
  nombre_dispositivo: "",
  fabricante: "Fitbit",
  identificador_externo: "",
});

const mensaje = ref("");
const error = ref("");
const sincronizando = ref(false);

async function cargarDispositivos() {
  dispositivos.value = (await api("/wearables/dispositivos")).dispositivos;
}

async function cargarMetricas() {
  const qs = filtroTipo.value ? `?tipo=${encodeURIComponent(filtroTipo.value)}` : "";
  const datos = await api(`/wearables/metricas${qs}`);
  resumen.value = datos.resumen;
  metricas.value = datos.metricas;
}

async function cargarTodo() {
  error.value = "";
  try {
    await Promise.all([cargarDispositivos(), cargarMetricas()]);
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargarTodo);

async function vincular() {
  mensaje.value = "";
  error.value = "";
  try {
    const res = await api("/wearables/dispositivos", { metodo: "POST", cuerpo: nuevo.value });
    mensaje.value = res.mensaje;
    nuevo.value = { nombre_dispositivo: "", fabricante: "Fitbit", identificador_externo: "" };
    await cargarDispositivos();
  } catch (e) {
    error.value = e.message;
  }
}

async function desvincular(id) {
  mensaje.value = "";
  error.value = "";
  try {
    await api(`/wearables/dispositivos/${id}`, { metodo: "DELETE" });
    mensaje.value = "Dispositivo desvinculado.";
    await cargarDispositivos();
  } catch (e) {
    error.value = e.message;
  }
}

async function sincronizar(dispositivoId = null) {
  mensaje.value = "";
  error.value = "";
  sincronizando.value = true;
  try {
    const cuerpo = { dias: diasSync.value };
    if (dispositivoId) cuerpo.dispositivo_id = dispositivoId;
    const res = await api("/wearables/sincronizar", { metodo: "POST", cuerpo });
    mensaje.value = res.mensaje;
    await cargarTodo();
  } catch (e) {
    error.value = e.message;
  } finally {
    sincronizando.value = false;
  }
}
</script>

<template>
  <div class="col-lg-11">
    <h1 class="h3 mb-3">Dispositivos Wearables y Perfil de Salud</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <!-- Resumen de métricas -->
    <div class="row g-3 mb-4">
      <div v-for="(info, clave) in resumen" :key="clave" class="col-md-3">
        <div class="card h-100">
          <div class="card-body">
            <div class="small text-secondary">{{ info.etiqueta }}</div>
            <div class="fs-4 fw-bold">
              {{ info.valor !== null ? `${info.valor} ${info.unidad}` : "Sin datos" }}
            </div>
            <div class="small text-muted">{{ info.registrado_en ? info.registrado_en.replace("T", " ") : "—" }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- Vincular dispositivo -->
    <div class="card mb-4">
      <div class="card-body">
        <h2 class="h5 mb-3">Vincular dispositivo wearable</h2>
        <form class="row g-2" @submit.prevent="vincular">
          <div class="col-md-4">
            <input v-model="nuevo.nombre_dispositivo" class="form-control" placeholder="Nombre (ej. Apple Watch S9)" required />
          </div>
          <div class="col-md-3">
            <input v-model="nuevo.fabricante" class="form-control" placeholder="Fabricante" required />
          </div>
          <div class="col-md-3">
            <input v-model="nuevo.identificador_externo" class="form-control" placeholder="ID externo (opcional)" />
          </div>
          <div class="col-md-2">
            <button class="btn btn-dark w-100">Vincular</button>
          </div>
        </form>

        <div class="mt-3">
          <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-2">
            <h3 class="h6 mb-0">Mis dispositivos vinculados</h3>
            <div class="d-flex align-items-center gap-2">
              <label class="small text-secondary mb-0">Días a importar:</label>
              <input v-model.number="diasSync" type="number" min="1" max="30" class="form-control form-control-sm" style="width: 75px" />
              <button class="btn btn-primary btn-sm" :disabled="sincronizando || !dispositivos.length" @click="sincronizar()">
                {{ sincronizando ? "Sincronizando..." : "Sincronizar desde Open mHealth" }}
              </button>
            </div>
          </div>
          <ul class="list-group">
            <li v-for="d in dispositivos" :key="d.id" class="list-group-item d-flex justify-content-between align-items-center">
              <div>
                <strong>{{ d.nombre_dispositivo }}</strong> ({{ d.fabricante }})
                <span class="small text-secondary ms-2">ID externo: {{ d.identificador_externo }}</span>
                <div class="small text-muted">
                  Última sincronización: {{ d.ultima_sincronizacion ? d.ultima_sincronizacion.replace("T", " ") : "Nunca" }}
                </div>
              </div>
              <div class="d-flex gap-2">
                <button class="btn btn-outline-primary btn-sm" :disabled="sincronizando" @click="sincronizar(d.id)">Sincronizar</button>
                <button class="btn btn-outline-danger btn-sm" @click="desvincular(d.id)">Desvincular</button>
              </div>
            </li>
            <li v-if="!dispositivos.length" class="list-group-item text-secondary">
              No tiene dispositivos vinculados todavía.
            </li>
          </ul>
        </div>
      </div>
    </div>

    <!-- Historial de métricas -->
    <div class="card">
      <div class="card-body">
        <div class="d-flex justify-content-between align-items-center mb-3">
          <h2 class="h5 mb-0">Historial de métricas importadas</h2>
          <select v-model="filtroTipo" class="form-select form-select-sm" style="width: 220px" @change="cargarMetricas">
            <option value="">Todas las métricas</option>
            <option value="heart-rate">Frecuencia cardíaca</option>
            <option value="step-count">Pasos diarios</option>
            <option value="oxygen-saturation">Saturación de oxígeno</option>
            <option value="sleep-duration">Horas de sueño</option>
          </select>
        </div>
        <div class="table-responsive">
          <table class="table table-sm table-striped mb-0">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Métrica</th>
                <th>Valor</th>
                <th>Unidad</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in metricas" :key="m.id">
                <td>{{ m.registrado_en.replace("T", " ") }}</td>
                <td>{{ m.tipo_metrica }}</td>
                <td class="fw-semibold">{{ m.valor }}</td>
                <td>{{ m.unidad }}</td>
              </tr>
              <tr v-if="!metricas.length">
                <td colspan="4" class="text-center text-secondary">No hay métricas registradas.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

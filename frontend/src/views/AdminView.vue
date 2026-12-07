<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const profesionales = ref([]);
const mensaje = ref("");
const error = ref("");
const tarjetaActivaUrl = ref("");
const tarjetaActivaNombre = ref("");

async function cargar() {
  error.value = "";
  try {
    profesionales.value = (await api("/admin/profesionales")).profesionales;
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);

async function aprobar(prof) {
  mensaje.value = "";
  error.value = "";
  try {
    const res = await api(`/admin/profesionales/${prof.id}/aprobar`, { metodo: "POST" });
    mensaje.value = res.mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function rechazar(prof) {
  mensaje.value = "";
  error.value = "";
  try {
    const res = await api(`/admin/profesionales/${prof.id}/rechazar`, { metodo: "POST" });
    mensaje.value = res.mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

function verTarjeta(prof) {
  tarjetaActivaNombre.value = prof.nombre;
  tarjetaActivaUrl.value = `/api/admin/profesionales/${prof.id}/tarjeta?t=${Date.now()}`;
}
</script>

<template>
  <div class="col-lg-11">
    <h1 class="h3 mb-3">Panel de Administración — Validación de Profesionales</h1>
    <p class="text-secondary small">
      Gestione las solicitudes de registro de profesionales de salud. El bot en C++ también valida
      automáticamente cada minuto las solicitudes cuya documentación esté completa.
    </p>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="table-responsive">
      <table class="table table-bordered align-middle bg-white">
        <thead class="table-light">
          <tr>
            <th>Nombre</th>
            <th>Correo</th>
            <th>Especialidad</th>
            <th>Nacimiento</th>
            <th>Tarjeta</th>
            <th>Estado</th>
            <th>Acciones</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in profesionales" :key="p.id">
            <td>{{ p.nombre }}</td>
            <td>{{ p.email }}</td>
            <td>{{ p.especialidad || "—" }}</td>
            <td>{{ p.fecha_nacimiento || "—" }}</td>
            <td>
              <button v-if="p.tiene_tarjeta" class="btn btn-outline-secondary btn-sm" @click="verTarjeta(p)">
                Ver foto
              </button>
              <span v-else class="text-muted small">Sin archivo</span>
            </td>
            <td>
              <span
                class="badge"
                :class="{
                  'text-bg-warning': p.estado === 'pendiente',
                  'text-bg-success': p.estado === 'activo',
                  'text-bg-danger': p.estado === 'rechazado',
                  'text-bg-secondary': p.estado === 'suspendido',
                }"
              >
                {{ p.estado }}
              </span>
            </td>
            <td>
              <div class="d-flex gap-2">
                <button
                  v-if="p.estado !== 'activo'"
                  class="btn btn-success btn-sm"
                  @click="aprobar(p)"
                >
                  Aprobar
                </button>
                <button
                  v-if="p.estado !== 'rechazado'"
                  class="btn btn-outline-danger btn-sm"
                  @click="rechazar(p)"
                >
                  Rechazar
                </button>
              </div>
            </td>
          </tr>
          <tr v-if="!profesionales.length">
            <td colspan="7" class="text-center text-secondary">No hay profesionales registrados.</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="tarjetaActivaUrl" class="card mt-3">
      <div class="card-header d-flex justify-content-between align-items-center">
        <span>Tarjeta profesional de {{ tarjetaActivaNombre }}</span>
        <button class="btn-close" @click="tarjetaActivaUrl = ''"></button>
      </div>
      <div class="card-body text-center">
        <img :src="tarjetaActivaUrl" alt="Tarjeta profesional" class="img-fluid rounded border" style="max-height: 360px" />
      </div>
    </div>
  </div>
</template>

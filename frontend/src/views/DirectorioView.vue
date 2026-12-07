<script setup>
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api";

const route = useRoute();
const router = useRouter();
const termino = ref(route.query.q || "");
const rolFiltro = ref(route.query.rol || "profesional");
const buscado = ref("");
const resultados = ref([]);
const error = ref("");

async function buscar() {
  error.value = "";
  const query = {};
  if (termino.value) query.q = termino.value;
  if (rolFiltro.value) query.rol = rolFiltro.value;
  router.replace({ query });
  try {
    const params = new URLSearchParams();
    if (termino.value) params.set("q", termino.value);
    if (rolFiltro.value) params.set("rol", rolFiltro.value);
    resultados.value = (await api(`/directorio?${params.toString()}`)).resultados;
    buscado.value = termino.value;
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(buscar);
</script>

<template>
  <div class="col-lg-9">
    <h1 class="h3 mb-3">Directorio de HealthSync</h1>
    <form class="row g-2 mb-3" @submit.prevent="buscar">
      <div class="col-md-6">
        <input v-model="termino" class="form-control" placeholder="Buscar por nombre" />
      </div>
      <div class="col-md-4">
        <select v-model="rolFiltro" class="form-select" @change="buscar">
          <option value="profesional">Profesionales de salud</option>
          <option value="">Todos los usuarios activos</option>
          <option value="paciente">Pacientes</option>
        </select>
      </div>
      <div class="col-md-2">
        <button class="btn btn-dark w-100">Buscar</button>
      </div>
    </form>
    <p v-if="buscado" class="text-secondary">
      Resultados para: <strong>{{ buscado }}</strong>
    </p>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <ul class="list-group">
      <li
        v-for="cuenta in resultados"
        :key="cuenta.id"
        class="list-group-item d-flex justify-content-between align-items-center"
      >
        <div>
          <div class="fw-semibold">{{ cuenta.nombre }}</div>
          <div v-if="cuenta.rol === 'profesional'" class="small text-secondary">
            Especialidad: {{ cuenta.especialidad || "Medicina General" }} · Tarifa: {{ cuenta.tarifa_consulta }} créditos
          </div>
        </div>
        <span class="badge text-bg-secondary">{{ cuenta.rol }}</span>
      </li>
      <li v-if="!resultados.length" class="list-group-item text-secondary">
        No se encontraron usuarios activos con esos criterios.
      </li>
    </ul>
  </div>
</template>

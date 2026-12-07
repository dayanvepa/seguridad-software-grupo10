<script setup>
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { sesion } from "@/sesion";
import { api } from "@/api";

const router = useRouter();
const nombreCaso = ref("HealthSync");

onMounted(async () => {
  try {
    nombreCaso.value = (await api("/config")).nombre;
  } catch {
    /* El backend aún no responde; se mantiene el nombre por defecto. */
  }
  await sesion.verificar();
});

async function salir() {
  await sesion.salir();
  router.push({ name: "inicio" });
}
</script>

<template>
  <nav class="navbar navbar-expand-lg navbar-dark bg-dark mb-4">
    <div class="container">
      <RouterLink class="navbar-brand fw-semibold" to="/">{{ nombreCaso }}</RouterLink>
      <ul class="navbar-nav me-auto flex-row flex-wrap gap-2">
        <li class="nav-item">
          <RouterLink class="nav-link" to="/directorio">Directorio</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario">
          <RouterLink class="nav-link" to="/panel">Panel</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario?.rol === 'paciente'">
          <RouterLink class="nav-link" to="/wearables">Wearables</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario && ['paciente', 'profesional'].includes(sesion.usuario.rol)">
          <RouterLink class="nav-link" to="/consultas">Consultas</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario && ['paciente', 'profesional'].includes(sesion.usuario.rol)">
          <RouterLink class="nav-link" to="/alertas">Alertas</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario && ['paciente', 'profesional'].includes(sesion.usuario.rol)">
          <RouterLink class="nav-link" to="/creditos">Créditos</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario?.rol === 'admin'">
          <RouterLink class="nav-link" to="/admin">Administración</RouterLink>
        </li>
      </ul>
      <div v-if="sesion.usuario" class="d-flex align-items-center gap-3 text-white">
        <span class="small">{{ sesion.usuario.nombre }} ({{ sesion.usuario.rol }})</span>
        <button class="btn btn-outline-light btn-sm" @click="salir">Salir</button>
      </div>
      <div v-else class="d-flex gap-2">
        <RouterLink class="btn btn-outline-light btn-sm" to="/ingresar">Ingresar</RouterLink>
        <RouterLink class="btn btn-light btn-sm" to="/registro">Registrarse</RouterLink>
      </div>
    </div>
  </nav>
  <main class="container pb-5">
    <RouterView />
  </main>
</template>

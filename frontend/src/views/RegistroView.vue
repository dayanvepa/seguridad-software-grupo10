<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "@/api";

const roles = ref({});
const formulario = ref({
  nombre: "",
  email: "",
  password: "",
  confirmar_password: "",
  fecha_nacimiento: "",
  rol: "",
  codigo_referido: "",
  especialidad: "Medicina General",
  tarifa_consulta: 50,
});
const archivoTarjeta = ref(null);
const mensaje = ref("");
const error = ref("");

const rolesPublicos = computed(() =>
  Object.entries(roles.value)
    .filter(([, datos]) => datos.registro_publico)
    .map(([clave, datos]) => ({ clave, etiqueta: datos.etiqueta })),
);

onMounted(async () => {
  try {
    roles.value = (await api("/config")).roles;
    if (rolesPublicos.value.length) formulario.value.rol = rolesPublicos.value[0].clave;
  } catch (e) {
    error.value = e.message;
  }
});

function alSeleccionarArchivo(evento) {
  archivoTarjeta.value = evento.target.files?.[0] || null;
}

async function registrar() {
  mensaje.value = "";
  error.value = "";
  if (formulario.value.password !== formulario.value.confirmar_password) {
    error.value = "Las contraseñas no coinciden.";
    return;
  }
  try {
    const fd = new FormData();
    fd.append("nombre", formulario.value.nombre);
    fd.append("email", formulario.value.email);
    fd.append("password", formulario.value.password);
    fd.append("confirmar_password", formulario.value.confirmar_password);
    fd.append("fecha_nacimiento", formulario.value.fecha_nacimiento);
    fd.append("rol", formulario.value.rol);
    if (formulario.value.codigo_referido.trim()) {
      fd.append("codigo_referido", formulario.value.codigo_referido.trim());
    }
    if (formulario.value.rol === "profesional") {
      fd.append("especialidad", formulario.value.especialidad);
      fd.append("tarifa_consulta", String(formulario.value.tarifa_consulta));
      if (archivoTarjeta.value) {
        fd.append("tarjeta_profesional", archivoTarjeta.value);
      }
    }

    const res = await api("/auth/registro", { metodo: "POST", cuerpo: fd });
    mensaje.value = `${res.mensaje} Su código de referido es: ${res.codigo_referido}`;
    formulario.value.password = "";
    formulario.value.confirmar_password = "";
    archivoTarjeta.value = null;
  } catch (e) {
    error.value = e.message;
  }
}
</script>

<template>
  <div class="col-md-7">
    <h1 class="h3 mb-3">Registro en HealthSync</h1>
    <form @submit.prevent="registrar">
      <div class="mb-3">
        <label class="form-label" for="nombre">Nombre completo</label>
        <input id="nombre" v-model="formulario.nombre" class="form-control" required />
      </div>
      <div class="mb-3">
        <label class="form-label" for="email">Correo electrónico</label>
        <input id="email" v-model="formulario.email" type="email" class="form-control" autocomplete="email" required />
      </div>
      <div class="row g-3 mb-3">
        <div class="col-md-6">
          <label class="form-label" for="password">Contraseña (mín. 6 caracteres)</label>
          <input id="password" v-model="formulario.password" type="password" class="form-control" autocomplete="new-password" minlength="6" required />
        </div>
        <div class="col-md-6">
          <label class="form-label" for="confirmar_password">Confirmar contraseña</label>
          <input id="confirmar_password" v-model="formulario.confirmar_password" type="password" class="form-control" autocomplete="new-password" minlength="6" required />
        </div>
      </div>
      <div class="mb-3">
        <label class="form-label" for="fecha_nacimiento">Fecha de nacimiento</label>
        <input id="fecha_nacimiento" v-model="formulario.fecha_nacimiento" type="date" class="form-control" required />
      </div>
      <div class="row g-3 mb-3">
        <div class="col-md-6">
          <label class="form-label" for="rol">Tipo de cuenta</label>
          <select id="rol" v-model="formulario.rol" class="form-select">
            <option v-for="rol in rolesPublicos" :key="rol.clave" :value="rol.clave">{{ rol.etiqueta }}</option>
          </select>
        </div>
        <div class="col-md-6">
          <label class="form-label" for="codigo_referido">Código de referido (opcional)</label>
          <input id="codigo_referido" v-model="formulario.codigo_referido" class="form-control" placeholder="Ej. HS-PAC100" />
        </div>
      </div>

      <div v-if="formulario.rol === 'profesional'" class="border rounded p-3 mb-3 bg-light">
        <h2 class="h6 mb-3">Documentación de profesional de salud</h2>
        <div class="row g-3 mb-3">
          <div class="col-md-7">
            <label class="form-label" for="especialidad">Especialidad</label>
            <input id="especialidad" v-model="formulario.especialidad" class="form-control" required />
          </div>
          <div class="col-md-5">
            <label class="form-label" for="tarifa">Tarifa por consulta (créditos)</label>
            <input id="tarifa" v-model.number="formulario.tarifa_consulta" type="number" min="1" max="10000" step="0.5" class="form-control" required />
          </div>
        </div>
        <div>
          <label class="form-label" for="tarjeta">Foto de tarjeta profesional (PNG, JPG o WEBP, máx. 2 MB)</label>
          <input id="tarjeta" type="file" accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp" class="form-control" @change="alSeleccionarArchivo" required />
          <div class="form-text">
            Su cuenta quedará pendiente hasta que un administrador o el bot de validación verifique sus credenciales.
          </div>
        </div>
      </div>

      <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
      <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
      <button class="btn btn-dark">Registrarse</button>
    </form>
  </div>
</template>

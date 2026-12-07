<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const cuenta = ref(null);
const nombre = ref("");
const fechaNacimiento = ref("");
const especialidad = ref("");
const tarifaConsulta = ref(50);

const referidosInfo = ref(null);
const mesesCanje = ref(1);
const resumenSalud = ref(null);

const mensaje = ref("");
const mensajeRef = ref("");
const error = ref("");

async function cargarDatos() {
  try {
    cuenta.value = (await api(`/cuentas/${sesion.usuario.id}`)).cuenta;
    nombre.value = cuenta.value.nombre || "";
    fechaNacimiento.value = cuenta.value.fecha_nacimiento || "";
    especialidad.value = cuenta.value.especialidad || "";
    tarifaConsulta.value = cuenta.value.tarifa_consulta ?? 50;
    if (cuenta.value.rol !== "admin") {
      referidosInfo.value = await api("/referidos");
    } else {
      referidosInfo.value = null;
    }
    if (cuenta.value.rol === "paciente") {
      resumenSalud.value = (await api("/wearables/metricas?limite=1")).resumen;
    } else {
      resumenSalud.value = null;
    }
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargarDatos);

async function guardarPerfil() {
  mensaje.value = "";
  error.value = "";
  try {
    const cuerpo = { nombre: nombre.value };
    if (fechaNacimiento.value) cuerpo.fecha_nacimiento = fechaNacimiento.value;
    if (cuenta.value?.rol === "profesional") {
      cuerpo.especialidad = especialidad.value;
      cuerpo.tarifa_consulta = tarifaConsulta.value;
    }
    cuenta.value = (await api(`/cuentas/${sesion.usuario.id}`, { metodo: "PUT", cuerpo })).cuenta;
    sesion.iniciar({ ...sesion.usuario, nombre: cuenta.value.nombre });
    mensaje.value = "Perfil actualizado correctamente.";
  } catch (e) {
    error.value = e.message;
  }
}

async function canjearPuntos() {
  mensajeRef.value = "";
  error.value = "";
  try {
    const res = await api("/referidos/canjear", {
      metodo: "POST",
      cuerpo: { meses: mesesCanje.value },
    });
    mensajeRef.value = res.mensaje;
    await cargarDatos();
  } catch (e) {
    error.value = e.message;
  }
}
</script>

<template>
  <div class="col-lg-9">
    <h1 class="h3 mb-3">Mi Panel</h1>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div v-if="cuenta" class="row g-3 mb-4">
      <div class="col-md-4">
        <div class="card">
          <div class="card-body">
            <div class="small text-secondary">Usuario</div>
            <div class="fw-semibold">{{ cuenta.nombre }}</div>
            <span class="badge text-bg-dark mt-1">{{ cuenta.rol }}</span>
          </div>
        </div>
      </div>
      <template v-if="cuenta.rol !== 'admin'">
        <div class="col-md-4">
          <div class="card">
            <div class="card-body">
              <div class="small text-secondary">Saldo disponible</div>
              <div class="fs-5 fw-bold">{{ Number(cuenta.saldo_creditos).toFixed(2) }} créditos</div>
              <RouterLink class="small" to="/creditos">Gestionar créditos</RouterLink>
            </div>
          </div>
        </div>
        <div class="col-md-4">
          <div class="card">
            <div class="card-body">
              <div class="small text-secondary">Suscripción Premium</div>
              <div class="fw-semibold">{{ cuenta.premium_hasta ? `Activa hasta ${cuenta.premium_hasta}` : "Plan estándar" }}</div>
              <div class="small text-secondary">Puntos: {{ cuenta.puntos_referido }}</div>
            </div>
          </div>
        </div>
      </template>
      <div v-else class="col-md-8">
        <div class="card h-100">
          <div class="card-body d-flex flex-column justify-content-center">
            <div class="small text-secondary">Funciones administrativas</div>
            <div class="fw-semibold mb-2">Gestión y verificación de profesionales de salud</div>
            <div>
              <RouterLink class="btn btn-dark btn-sm" to="/admin">Ir al panel de administración</RouterLink>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="card mb-4">
      <div class="card-body">
        <h2 class="h5 mb-3">Mi perfil</h2>
        <form class="row g-3" @submit.prevent="guardarPerfil">
          <div class="col-md-6">
            <label class="form-label">Nombre</label>
            <input v-model="nombre" class="form-control" required />
          </div>
          <div class="col-md-6">
            <label class="form-label">Fecha de nacimiento</label>
            <input v-model="fechaNacimiento" type="date" class="form-control" />
          </div>
          <template v-if="cuenta?.rol === 'profesional'">
            <div class="col-md-6">
              <label class="form-label">Especialidad</label>
              <input v-model="especialidad" class="form-control" />
            </div>
            <div class="col-md-6">
              <label class="form-label">Tarifa por consulta (créditos)</label>
              <input v-model.number="tarifaConsulta" type="number" min="1" step="0.5" class="form-control" />
            </div>
          </template>
          <div class="col-12">
            <button class="btn btn-dark">Guardar cambios</button>
          </div>
        </form>
        <div v-if="mensaje" class="alert alert-success py-2 mt-3 mb-0">{{ mensaje }}</div>
      </div>
    </div>

    <div v-if="referidosInfo" class="card mb-4">
      <div class="card-body">
        <h2 class="h5 mb-2">Programa de referidos</h2>
        <p class="small text-secondary">
          Comparte tu código con nuevos usuarios. Por cada registro completado con tu código acumulas
          <strong>{{ referidosInfo.puntos_por_mes }} puntos</strong>, canjeables por 1 mes de suscripción premium.
        </p>
        <div class="d-flex flex-wrap align-items-center gap-3 mb-3">
          <div>
            <span class="small text-secondary d-block">Tu código de referido</span>
            <code class="fs-5">{{ referidosInfo.codigo_referido }}</code>
          </div>
          <div>
            <span class="small text-secondary d-block">Puntos acumulados</span>
            <span class="fs-5 fw-bold">{{ referidosInfo.puntos_referido }}</span>
          </div>
          <form class="d-flex align-items-end gap-2 ms-auto" @submit.prevent="canjearPuntos">
            <div>
              <label class="form-label small mb-1">Meses a canjear</label>
              <input v-model.number="mesesCanje" type="number" min="1" max="24" class="form-control form-control-sm" style="width: 90px" />
            </div>
            <button class="btn btn-outline-dark btn-sm" :disabled="referidosInfo.puntos_referido < referidosInfo.puntos_por_mes">
              Canjear por Premium
            </button>
          </form>
        </div>
        <div v-if="mensajeRef" class="alert alert-success py-2">{{ mensajeRef }}</div>
        <div v-if="referidosInfo.referidos.length">
          <h3 class="h6 mt-3">Usuarios referidos</h3>
          <ul class="list-group list-group-flush">
            <li v-for="r in referidosInfo.referidos" :key="r.id" class="list-group-item px-0 d-flex justify-content-between">
              <span>{{ r.nombre }} ({{ r.rol }})</span>
              <span class="badge text-bg-success">+{{ r.puntos_otorgados }} pts</span>
            </li>
          </ul>
        </div>
      </div>
    </div>

    <div v-if="resumenSalud" class="card">
      <div class="card-body">
        <div class="d-flex justify-content-between align-items-center mb-3">
          <h2 class="h5 mb-0">Perfil de Salud (Métricas de Wearables)</h2>
          <RouterLink class="btn btn-dark btn-sm" to="/wearables">Vincular y sincronizar wearables</RouterLink>
        </div>
        <div class="row g-3">
          <div v-for="(info, clave) in resumenSalud" :key="clave" class="col-md-3">
            <div class="border rounded p-2 h-100 bg-light">
              <div class="small text-secondary">{{ info.etiqueta }}</div>
              <div class="fw-bold">
                {{ info.valor !== null ? `${info.valor} ${info.unidad}` : "Sin datos" }}
              </div>
              <div class="small text-muted">{{ info.registrado_en ? info.registrado_en.replace("T", " ") : "—" }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

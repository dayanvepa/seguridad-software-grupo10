<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const saldo = ref(0);
const transferencias = ref([]);
const destinatarioEmail = ref("");
const monto = ref(10);
const concepto = ref("Apoyo para consultas médicas");
const mensaje = ref("");
const error = ref("");

async function cargar() {
  error.value = "";
  try {
    const datos = await api("/creditos/saldo");
    saldo.value = datos.saldo_creditos;
    transferencias.value = datos.transferencias;
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);

async function transferir() {
  mensaje.value = "";
  error.value = "";
  try {
    const res = await api("/creditos/transferir", {
      metodo: "POST",
      cuerpo: {
        destinatario_email: destinatarioEmail.value,
        monto: monto.value,
        concepto: concepto.value,
      },
    });
    mensaje.value = `${res.mensaje} Nuevo saldo: ${res.nuevo_saldo.toFixed(2)} créditos.`;
    destinatarioEmail.value = "";
    monto.value = 10;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}
</script>

<template>
  <div class="col-lg-10">
    <h1 class="h3 mb-3">Créditos y Transferencias</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="card mb-4">
      <div class="card-body d-flex justify-content-between align-items-center">
        <div>
          <div class="small text-secondary">Saldo actual</div>
          <div class="fs-3 fw-bold">{{ Number(saldo).toFixed(2) }} créditos</div>
        </div>
        <button class="btn btn-outline-dark btn-sm" @click="cargar">Actualizar saldo</button>
      </div>
    </div>

    <div class="card mb-4">
      <div class="card-body">
        <h2 class="h5 mb-3">Transferir créditos a otro usuario</h2>
        <form class="row g-3" @submit.prevent="transferir">
          <div class="col-md-5">
            <label class="form-label">Correo del destinatario</label>
            <input v-model="destinatarioEmail" type="email" class="form-control" placeholder="ej. paciente2@healthsync.test" required />
          </div>
          <div class="col-md-2">
            <label class="form-label">Monto</label>
            <input v-model.number="monto" type="number" min="0.5" step="0.5" class="form-control" required />
          </div>
          <div class="col-md-5">
            <label class="form-label">Concepto</label>
            <input v-model="concepto" class="form-control" required />
          </div>
          <div class="col-12">
            <button class="btn btn-dark">Enviar transferencia</button>
          </div>
        </form>
      </div>
    </div>

    <div class="card">
      <div class="card-body">
        <h2 class="h5 mb-3">Historial de transferencias</h2>
        <div class="table-responsive">
          <table class="table table-sm table-striped mb-0">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Tipo</th>
                <th>Contraparte</th>
                <th>Concepto</th>
                <th class="text-end">Monto</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="t in transferencias" :key="t.id">
                <td class="small">{{ t.creado_en.replace("T", " ") }}</td>
                <td>
                  <span class="badge" :class="t.tipo === 'enviada' ? 'text-bg-danger' : 'text-bg-success'">
                    {{ t.tipo }}
                  </span>
                </td>
                <td>
                  {{ t.tipo === "enviada" ? `${t.destinatario_nombre} (${t.destinatario_email})` : `${t.remitente_nombre} (${t.remitente_email})` }}
                </td>
                <td>{{ t.concepto }}</td>
                <td class="text-end fw-semibold">
                  {{ t.tipo === "enviada" ? "-" : "+" }}{{ Number(t.monto).toFixed(2) }} cr
                </td>
              </tr>
              <tr v-if="!transferencias.length">
                <td colspan="5" class="text-center text-secondary">No hay transferencias registradas.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

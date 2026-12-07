// Estado de la sesión en el navegador. La cookie de sesión es HttpOnly,
// por lo que la validez real se confirma contra /api/auth/yo.
import { reactive } from "vue";
import { api } from "./api";

function leerGuardado() {
  try {
    return JSON.parse(localStorage.getItem("usuario"));
  } catch {
    return null;
  }
}

export const sesion = reactive({
  usuario: leerGuardado(),

  iniciar(usuario) {
    this.usuario = usuario;
    localStorage.setItem("usuario", JSON.stringify(usuario));
  },

  async verificar() {
    if (!this.usuario) return null;
    try {
      const datos = await api("/auth/yo");
      this.iniciar(datos.usuario);
      return datos.usuario;
    } catch {
      this.usuario = null;
      localStorage.removeItem("usuario");
      return null;
    }
  },

  async salir() {
    await api("/auth/salir", { metodo: "POST" }).catch(() => {});
    this.usuario = null;
    localStorage.removeItem("usuario");
  },

  activa() {
    return this.usuario !== null;
  },
});

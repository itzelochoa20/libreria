// static/js/base.js
console.log("¡JavaScript cargado!");

document.getElementById("anio").textContent = new Date().getFullYear();

// Reto: marcar como activo el enlace de la página actual
document.querySelectorAll(".nav-link").forEach((enlace) => {
  if (enlace.getAttribute("href") === window.location.pathname) {
    enlace.classList.add("active");
    enlace.setAttribute("aria-current", "page");
  }
});

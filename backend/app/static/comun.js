// Funciones compartidas por todas las páginas de InvestigIA.
// Se usan desde las otras páginas como IA.anunciar(...), IA.enlace(...), etc.
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };

  // Lee un texto en voz alta con el lector de pantalla (región viva).
  // urgente = true usa role="alert", que interrumpe lo que se esté leyendo.
  function anunciar(texto, urgente) {
    var region = $(urgente ? "alerta" : "anuncio");
    region.textContent = "";
    setTimeout(function () { region.textContent = texto; }, 100);
  }

  function numero(n) { return Number(n).toLocaleString("es-DO"); }

  var nombresIdioma = null;
  try { nombresIdioma = new Intl.DisplayNames(["es"], { type: "language" }); } catch (e) {}
  function nombreIdioma(codigo) {
    if (!codigo) return null;
    try { return nombresIdioma ? nombresIdioma.of(codigo) : codigo; } catch (e) { return codigo; }
  }

  // Un párrafo con etiqueta en negrita: "Autores: ..."
  function dato(etiqueta, contenido) {
    var p = document.createElement("p");
    p.className = "dato";
    var b = document.createElement("b");
    b.textContent = etiqueta + ": ";
    p.appendChild(b);
    if (typeof contenido === "string") p.appendChild(document.createTextNode(contenido));
    else p.appendChild(contenido);
    return p;
  }

  // Enlace que se abre en otra pestaña y lo avisa al lector de pantalla.
  function enlace(url, texto) {
    var a = document.createElement("a");
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener";
    a.textContent = texto;
    var aviso = document.createElement("span");
    aviso.className = "solo-lector";
    aviso.textContent = " (se abre en otra pestaña)";
    a.appendChild(aviso);
    return a;
  }

  // Convierte las partes de una referencia APA en texto con cursivas (<i>).
  function referenciaAPA(partes) {
    var span = document.createElement("span");
    partes.forEach(function (parte) {
      if (parte.cursiva) {
        var i = document.createElement("i");
        i.textContent = parte.texto;
        span.appendChild(i);
      } else {
        span.appendChild(document.createTextNode(parte.texto));
      }
    });
    return span;
  }

  // Envía y recibe datos de la API. Si hay error, lanza el mensaje del servidor.
  function api(url, opciones) {
    opciones = opciones || {};
    if (opciones.datos !== undefined) {
      opciones.body = JSON.stringify(opciones.datos);
      opciones.headers = { "Content-Type": "application/json" };
    }
    return fetch(url, opciones).then(function (respuesta) {
      return respuesta.json().catch(function () { return {}; }).then(function (cuerpo) {
        if (!respuesta.ok) {
          var error = new Error(typeof cuerpo.detail === "string" ? cuerpo.detail : "Algo salió mal en el servidor.");
          error.estado = respuesta.status;  // por ejemplo 401: no ha entrado con su cuenta
          throw error;
        }
        return cuerpo;
      });
    }, function () {
      throw new Error("No se pudo conectar con el servidor de InvestigIA.");
    });
  }

  // ---------- Configuración: alto contraste y tamaño del texto ----------
  function guardar(clave, valor) { try { localStorage.setItem("investigia-" + clave, valor); } catch (e) {} }
  function leer(clave) { try { return localStorage.getItem("investigia-" + clave); } catch (e) { return null; } }
  var raiz = document.documentElement;
  function aplicarTamano(valor) {
    raiz.classList.remove("texto-150", "texto-200");
    if (valor && valor !== "100") raiz.classList.add("texto-" + valor);
  }
  // Se aplica de inmediato, antes de que la página termine de cargar.
  if (leer("contraste") === "si") raiz.classList.add("alto-contraste");
  aplicarTamano(leer("tamano"));

  document.addEventListener("DOMContentLoaded", function () {
    var contraste = $("contraste"), tamano = $("tamano");
    if (!contraste || !tamano) return;
    contraste.checked = leer("contraste") === "si";
    if (leer("tamano")) tamano.value = leer("tamano");
    contraste.addEventListener("change", function () {
      raiz.classList.toggle("alto-contraste", contraste.checked);
      guardar("contraste", contraste.checked ? "si" : "no");
      anunciar(contraste.checked ? "Alto contraste activado" : "Alto contraste desactivado");
    });
    tamano.addEventListener("change", function () {
      aplicarTamano(tamano.value);
      guardar("tamano", tamano.value);
      anunciar("Tamaño del texto: " + tamano.value + " por ciento");
    });
  });

  // ---------- Cuenta de la persona usuaria ----------
  // Pregunta una sola vez quién entró; todas las partes de la página usan la misma respuesta.
  var usuario = api("/api/auth/yo").then(function (r) { return r.usuario; }, function () { return null; });

  function salir() {
    // Al salir borramos también la clave de IA guardada en este navegador.
    try { localStorage.removeItem("investigia-ia"); } catch (e) {}
    try { sessionStorage.removeItem("investigia-ia"); } catch (e) {}
    api("/api/auth/salir", { method: "POST" }).then(function () { window.location.href = "/"; },
      function () { window.location.href = "/"; });
  }

  // Agrega a la navegación «Entrar» o «Salir», según si la persona entró.
  function mostrarCuentaEnNavegacion(u) {
    var lista = document.querySelector("nav.principal ul");
    if (!lista) return;
    var li = document.createElement("li");
    if (u) {
      var boton = document.createElement("button");
      boton.type = "button";
      boton.className = "enlace";
      boton.textContent = "Salir (" + u.nombre + ")";
      boton.addEventListener("click", salir);
      li.appendChild(boton);
    } else {
      var a = document.createElement("a");
      a.href = "/entrar?volver=" + encodeURIComponent(window.location.pathname);
      a.textContent = "Entrar";
      if (window.location.pathname === "/entrar") a.setAttribute("aria-current", "page");
      li.appendChild(a);
    }
    lista.appendChild(li);
  }

  // Para páginas que necesitan cuenta: si nadie entró, cambia el contenido por
  // un aviso con el enlace para entrar, y no sigue cargando la página.
  function exigirCuenta() {
    return usuario.then(function (u) {
      if (u) return u;
      var main = document.querySelector("main");
      main.textContent = "";
      var seccion = document.createElement("section");
      seccion.setAttribute("aria-labelledby", "titulo-sin-cuenta");
      var h2 = document.createElement("h2");
      h2.id = "titulo-sin-cuenta";
      h2.textContent = "Entra con tu cuenta para usar esta página";
      var p = document.createElement("p");
      p.textContent = "Cada persona tiene su propia biblioteca, colecciones y análisis. Puedes buscar sin cuenta, " +
        "pero para guardar y analizar necesitas entrar.";
      var enlace = document.createElement("a");
      enlace.href = "/entrar?volver=" + encodeURIComponent(window.location.pathname);
      enlace.textContent = "Entrar o crear una cuenta";
      var p2 = document.createElement("p");
      p2.appendChild(enlace);
      seccion.appendChild(h2);
      seccion.appendChild(p);
      seccion.appendChild(p2);
      main.appendChild(seccion);
      return new Promise(function () {});  // la página se queda aquí
    });
  }

  document.addEventListener("DOMContentLoaded", function () { usuario.then(mostrarCuentaEnNavegacion); });

  window.IA = {
    anunciar: anunciar, numero: numero, nombreIdioma: nombreIdioma, dato: dato,
    enlace: enlace, referenciaAPA: referenciaAPA, api: api,
    usuario: usuario, exigirCuenta: exigirCuenta
  };
})();

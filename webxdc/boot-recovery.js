// Startup recovery watchdog (external so CSP needs no unsafe-inline).
// Independent, ES5 recovery: also works when a later script cannot be parsed.
(function () {
  function report() {
    if (window.__michiflinBootReady) return;
    var node = document.getElementById("startup-recovery");
    if (!node) return;
    var language = (navigator.language || "en").toLowerCase();
    try { var pref = JSON.parse(localStorage.getItem("mf.prefs") || "{}");
      if (pref && (pref.lang === "es" || pref.lang === "en")) language = pref.lang;
    } catch (_) {}
    var es = language.indexOf("es") === 0;
    node.querySelector("h2").textContent = es ? "No se pudo iniciar la miniapp" : "The miniapp could not start";
    node.querySelector("p").textContent = es ? "Tus datos se conservaron. Cierra esta vista y escribe /app en el chat privado para pedir una copia nueva. Si sigue igual, actualiza Android System WebView y Delta Chat. Código: inicio-local." : "Your data was kept. Close this view and type /app in the private chat for a fresh copy. If this continues, update your system WebView and Delta Chat. Code: local-startup.";
    node.hidden = false;
    var boot = document.getElementById("boot-mark"); if (boot) boot.remove();
    var app=document.getElementById("app");if(app)app.inert=false;
  }
  window.addEventListener("load", function () { setTimeout(report, 1500); });
  // A blocked messenger script can prevent the load event indefinitely.
  // This independent watchdog still offers local recovery without mail I/O.
  setTimeout(report, 8000);
})();

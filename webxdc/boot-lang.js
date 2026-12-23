// Load only the resolved language dictionary (external for CSP).
/* Load only the resolved language (~75-80 KB of parse saved). The other
   dictionary loads on demand from Settings via ensureLanguage(). Deferred
   scripts below keep their order; boot() also waits for the dictionary, so
   a slow language file can never race the first render. */
(function () {
  var lang = "en";
  try {
    var pref = JSON.parse(localStorage.getItem("mf.prefs") || "{}");
    if (pref.lang === "es" || pref.lang === "en") lang = pref.lang;
    else {
      var tags = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || "en"];
      for (var i = 0; i < tags.length; i++) {
        var primary = String(tags[i] || "").toLowerCase().replace("_", "-").split("-")[0];
        if (primary === "es" || primary === "spa") { lang = "es"; break; }
        if (primary === "en" || primary === "eng") break;
      }
    }
  } catch (_) {}
  var node = document.createElement("script");
  node.src = "i18n/" + lang + ".js";
  node.dataset.lazySrc = node.src;
  node.onload = function () { node.dataset.loaded = "1"; };
  node.async = false;
  document.head.appendChild(node);
})();

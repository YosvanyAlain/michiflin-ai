// Boot theme before first paint (external so CSP needs no unsafe-inline).
(function(){
  var theme="system";
  try{theme=JSON.parse(localStorage.getItem("mf.prefs")||"{}").theme||"system";}catch(_){}
  var dark=theme==="dark"||(theme==="system"&&window.matchMedia&&matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.setAttribute("data-boot-theme",dark?"dark":"light");
})();

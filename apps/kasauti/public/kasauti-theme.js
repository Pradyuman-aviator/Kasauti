(function () {
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  let preference = "system";

  function read() {
    try {
      const saved = localStorage.getItem("theme");
      return saved === "light" || saved === "dark" ? saved : "system";
    } catch {
      return "system";
    }
  }

  function apply() {
    const dark = preference === "dark" || (preference === "system" && system.matches);
    document.documentElement.classList.toggle("dark", dark);
    document.documentElement.classList.toggle("light", !dark);
    const control = document.querySelector("[data-kasauti-theme]");
    if (control) control.value = preference;
  }

  preference = read();
  apply();
  system.addEventListener("change", apply);
  window.addEventListener("storage", function (event) {
    if (event.key === "theme" || event.key === null) {
      preference = read();
      apply();
    }
  });
  document.addEventListener("DOMContentLoaded", function () {
    apply();
    document.querySelector("[data-kasauti-theme]")?.addEventListener("change", function (event) {
      preference = event.target.value;
      try { localStorage.setItem("theme", preference); } catch { /* Use the current page preference. */ }
      apply();
    });
  });
})();

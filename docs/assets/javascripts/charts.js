(function () {
  var instances = {};

  function getThemeColors() {
    var isDark = document.body.getAttribute("data-md-color-scheme") === "slate";
    return {
      text: isDark ? "#e2e8f0" : "#334155",
      grid: isDark ? "rgba(148, 163, 184, 0.18)" : "rgba(100, 116, 139, 0.16)",
    };
  }

  function renderAllCharts() {
    if (typeof Chart === "undefined") return;
    var colors = getThemeColors();
    var scripts = document.querySelectorAll("script.bundang-chart-config[type='application/json']");

    scripts.forEach(function (scriptEl) {
      var targetId = scriptEl.getAttribute("data-target");
      var canvas = document.getElementById(targetId);
      if (!canvas) return;

      if (instances[targetId]) {
        instances[targetId].destroy();
      }

      var cfg;
      try {
        cfg = JSON.parse(scriptEl.textContent);
      } catch (e) {
        console.error("Failed to parse chart config for", targetId, e);
        return;
      }

      cfg.options = cfg.options || {};
      cfg.options.responsive = true;
      cfg.options.maintainAspectRatio = false;
      cfg.options.plugins = cfg.options.plugins || {};
      cfg.options.plugins.legend = cfg.options.plugins.legend || {};
      cfg.options.plugins.legend.labels = Object.assign(
        { color: colors.text, usePointStyle: true },
        cfg.options.plugins.legend.labels || {}
      );
      if (cfg.options.plugins.title) {
        cfg.options.plugins.title.color = colors.text;
      }

      if (cfg.options.scales) {
        Object.keys(cfg.options.scales).forEach(function (axisKey) {
          var axis = cfg.options.scales[axisKey];
          axis.ticks = Object.assign({ color: colors.text }, axis.ticks || {});
          axis.grid = Object.assign({ color: colors.grid }, axis.grid || {});
          if (axis.title) {
            axis.title.color = colors.text;
          }
        });
      }

      instances[targetId] = new Chart(canvas.getContext("2d"), cfg);
    });
  }

  if (typeof document$ !== "undefined") {
    document$.subscribe(renderAllCharts);
  } else {
    document.addEventListener("DOMContentLoaded", renderAllCharts);
  }

  // Re-render charts if user toggles light/dark theme
  var observer = new MutationObserver(function (mutations) {
    mutations.forEach(function (m) {
      if (m.attributeName === "data-md-color-scheme") {
        renderAllCharts();
      }
    });
  });
  if (document.body) {
    observer.observe(document.body, { attributes: true });
  }
})();

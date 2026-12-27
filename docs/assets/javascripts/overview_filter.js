(function () {
  var REGION_COLORS = {
    "구성남": "#0d9488",
    "분당": "#2563eb",
    "수지": "#db2777",
    "송파": "#7c3aed",
    "잠실": "#ea580c",
  };

  function parseEok(text) {
    var m = String(text || "").match(/(\d+(?:\.\d+)?)\s*억/);
    return m ? parseFloat(m[1]) : null;
  }

  function findNextTable(el) {
    var cur = el.nextElementSibling;
    while (cur) {
      if (cur.tagName === "TABLE") return cur;
      var inner = cur.querySelector ? cur.querySelector("table") : null;
      if (inner) return inner;
      cur = cur.nextElementSibling;
    }
    return null;
  }

  function setupOverviewFilters() {
    var toolbar = document.getElementById("overview-table-filters");
    if (!toolbar) return;

    var table = findNextTable(toolbar);
    if (!table || !table.tBodies || !table.tBodies[0]) return;

    var rows = Array.prototype.slice.call(table.tBodies[0].rows);
    if (!rows.length) return;

    // Locate column indices dynamically from headers
    var headers = Array.prototype.slice.call(table.querySelectorAll("thead th")).map(function (th) {
      return (th.textContent || "").trim();
    });
    var idxRegion = 0;
    var idxSale = headers.indexOf("매매 일반 최저");
    if (idxSale < 0) idxSale = 3;
    var idxTradeGap = headers.indexOf("실거래 대비");

    var regionOrder = [];
    var regionCounts = {};
    var rowMeta = rows.map(function (tr) {
      var cells = tr.cells;
      var regText = cells[idxRegion] ? (cells[idxRegion].textContent || "").trim() : "";
      var saleEok = cells[idxSale] ? parseEok(cells[idxSale].textContent) : null;
      var gapText = idxTradeGap >= 0 && cells[idxTradeGap] ? (cells[idxTradeGap].textContent || "").trim() : "";
      var belowTrade = gapText.indexOf("▼") !== -1;

      if (regText) {
        if (!regionCounts[regText]) {
          regionOrder.push(regText);
          regionCounts[regText] = 0;
        }
        regionCounts[regText] += 1;
      }
      return {
        tr: tr,
        region: regText,
        saleEok: saleEok,
        belowTrade: belowTrade,
      };
    });

    var state = {
      region: "ALL",
      maxEok: null,
      belowTrade: false,
    };

    var chipsHtml =
      '<button type="button" class="ovf-chip is-active" data-ovf-region="ALL">전체 <span>' +
      rows.length +
      "</span></button>";
    regionOrder.forEach(function (reg) {
      var color = REGION_COLORS[reg] || "#475569";
      chipsHtml +=
        '<button type="button" class="ovf-chip" data-ovf-region="' +
        reg +
        '" style="--chip-color:' +
        color +
        ';">' +
        '<span class="ovf-dot"></span>' +
        reg +
        " <span>" +
        regionCounts[reg] +
        "</span></button>";
    });

    toolbar.innerHTML =
      '<div class="ovf-group">' +
      chipsHtml +
      "</div>" +
      '<div class="ovf-group">' +
      '  <button type="button" class="ovf-chip ovf-chip--toggle" data-ovf-budget="13" title="매매 일반 최저가 13억 이하 단지만 보기">13억 이하만</button>' +
      '  <button type="button" class="ovf-chip ovf-chip--toggle" data-ovf-below-trade="1" title="최근 실거래가보다 최저 호가가 낮은 단지만 보기">실거래 이하만</button>' +
      '  <span class="ovf-count" id="ovf-visible-count">' +
      rows.length +
      " / " +
      rows.length +
      "곳</span>" +
      "</div>";

    function applyFilter() {
      var visible = 0;
      rowMeta.forEach(function (m) {
        var ok = true;
        if (state.region !== "ALL" && m.region !== state.region) ok = false;
        if (state.maxEok !== null && (m.saleEok === null || m.saleEok > state.maxEok)) ok = false;
        if (state.belowTrade && !m.belowTrade) ok = false;
        m.tr.style.display = ok ? "" : "none";
        if (ok) visible += 1;
      });
      var cntEl = document.getElementById("ovf-visible-count");
      if (cntEl) cntEl.textContent = visible + " / " + rows.length + "곳";
    }

    toolbar.addEventListener("click", function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest("button") : null;
      if (!btn) return;

      if (btn.hasAttribute("data-ovf-region")) {
        state.region = btn.getAttribute("data-ovf-region") || "ALL";
        toolbar.querySelectorAll("[data-ovf-region]").forEach(function (b) {
          b.classList.toggle("is-active", b === btn);
        });
        applyFilter();
        return;
      }

      if (btn.hasAttribute("data-ovf-budget")) {
        var cap = parseFloat(btn.getAttribute("data-ovf-budget"));
        state.maxEok = state.maxEok === cap ? null : cap;
        btn.classList.toggle("is-active", state.maxEok !== null);
        applyFilter();
        return;
      }

      if (btn.hasAttribute("data-ovf-below-trade")) {
        state.belowTrade = !state.belowTrade;
        btn.classList.toggle("is-active", state.belowTrade);
        applyFilter();
      }
    });
  }

  if (typeof document$ !== "undefined") {
    document$.subscribe(setupOverviewFilters);
  } else {
    document.addEventListener("DOMContentLoaded", setupOverviewFilters);
  }
})();

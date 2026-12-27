(function () {
  var REGION_COLORS = {
    "구성남": "#0d9488",
    "분당": "#2563eb",
    "수지": "#db2777",
    "송파": "#7c3aed",
    "잠실": "#ea580c",
  };

  function subtractMonthsIso(isoDate, months) {
    var m = String(isoDate || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return null;
    var y = parseInt(m[1], 10);
    var mo = parseInt(m[2], 10) - 1;
    var d = parseInt(m[3], 10);
    var target = new Date(Date.UTC(y, mo - months, 1));
    var lastDay = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
    target.setUTCDate(Math.min(d, lastDay));
    var yy = target.getUTCFullYear();
    var mm = String(target.getUTCMonth() + 1).padStart(2, "0");
    var dd = String(target.getUTCDate()).padStart(2, "0");
    return yy + "-" + mm + "-" + dd;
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

  function setupSoldAuctionFilters() {
    var toolbar = document.getElementById("sold-auction-filters");
    if (!toolbar) return;

    var table = findNextTable(toolbar);
    if (!table || !table.tBodies || !table.tBodies[0]) return;

    var rows = Array.prototype.slice.call(table.tBodies[0].rows);
    if (!rows.length) return;

    var headers = Array.prototype.slice.call(table.querySelectorAll("thead th")).map(function (th) {
      return (th.textContent || "").trim();
    });
    var idxRegion = 0;
    var idxComplex = headers.indexOf("단지명");
    if (idxComplex < 0) idxComplex = 1;
    var idxDate = headers.indexOf("매각기일");
    if (idxDate < 0) idxDate = headers.length - 2;

    var refDate = toolbar.getAttribute("data-ref-date") || "";
    var compMonths = parseInt(toolbar.getAttribute("data-comp-months") || "2", 10) || 2;
    var cutoff2m = subtractMonthsIso(refDate, compMonths);
    var cutoff6m = subtractMonthsIso(refDate, 6);

    var regionOrder = [];
    var regionCounts = {};
    var complexSet = {};
    var complexList = [];

    var rowMeta = rows.map(function (tr) {
      var cells = tr.cells;
      var reg = cells[idxRegion] ? (cells[idxRegion].textContent || "").trim() : "";
      var cname = cells[idxComplex] ? (cells[idxComplex].textContent || "").trim() : "";
      var dateText = cells[idxDate] ? (cells[idxDate].textContent || "").trim() : "";

      if (reg) {
        if (!regionCounts[reg]) {
          regionOrder.push(reg);
          regionCounts[reg] = 0;
        }
        regionCounts[reg] += 1;
      }
      if (cname && !complexSet[cname]) {
        complexSet[cname] = true;
        complexList.push(cname);
      }

      return { tr: tr, region: reg, complex: cname, date: dateText };
    });

    complexList.sort();

    var state = {
      region: "ALL",
      complex: "ALL",
      period: "ALL",
    };

    var chipsHtml =
      '<button type="button" class="ovf-chip is-active" data-saf-region="ALL">전체 <span>' +
      rows.length +
      "</span></button>";
    regionOrder.forEach(function (reg) {
      var color = REGION_COLORS[reg] || "#475569";
      chipsHtml +=
        '<button type="button" class="ovf-chip" data-saf-region="' +
        reg +
        '" style="--chip-color:' +
        color +
        ';"><span class="ovf-dot"></span>' +
        reg +
        " <span>" +
        regionCounts[reg] +
        "</span></button>";
    });

    var selectHtml = '<select class="ovf-select" data-saf-complex="1" aria-label="단지 선택"><option value="ALL">전체 단지</option>';
    complexList.forEach(function (cname) {
      selectHtml += '<option value="' + cname.replace(/"/g, "&quot;") + '">' + cname + "</option>";
    });
    selectHtml += "</select>";

    toolbar.innerHTML =
      '<div class="ovf-group">' +
      chipsHtml +
      "</div>" +
      '<div class="ovf-group">' +
      selectHtml +
      '  <button type="button" class="ovf-chip is-active" data-saf-period="ALL">전체 기간</button>' +
      '  <button type="button" class="ovf-chip" data-saf-period="2M" title="호가 비교 대상 구간">최근 ' +
      compMonths +
      "개월</button>" +
      '  <button type="button" class="ovf-chip" data-saf-period="6M">최근 6개월</button>' +
      '  <span class="ovf-count" id="saf-visible-count">' +
      rows.length +
      " / " +
      rows.length +
      "건</span>" +
      "</div>";

    function applyFilter() {
      var visible = 0;
      rowMeta.forEach(function (m) {
        var ok = true;
        if (state.region !== "ALL" && m.region !== state.region) ok = false;
        if (state.complex !== "ALL" && m.complex !== state.complex) ok = false;
        if (state.period === "2M" && cutoff2m && (!m.date || m.date < cutoff2m)) ok = false;
        if (state.period === "6M" && cutoff6m && (!m.date || m.date < cutoff6m)) ok = false;
        m.tr.style.display = ok ? "" : "none";
        if (ok) visible += 1;
      });
      var cntEl = document.getElementById("saf-visible-count");
      if (cntEl) cntEl.textContent = visible + " / " + rows.length + "건";
    }

    toolbar.addEventListener("click", function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest("button") : null;
      if (!btn) return;
      if (btn.hasAttribute("data-saf-region")) {
        state.region = btn.getAttribute("data-saf-region") || "ALL";
        toolbar.querySelectorAll("[data-saf-region]").forEach(function (b) {
          b.classList.toggle("is-active", b === btn);
        });
        applyFilter();
        return;
      }
      if (btn.hasAttribute("data-saf-period")) {
        state.period = btn.getAttribute("data-saf-period") || "ALL";
        toolbar.querySelectorAll("[data-saf-period]").forEach(function (b) {
          b.classList.toggle("is-active", b === btn);
        });
        applyFilter();
      }
    });

    var selectEl = toolbar.querySelector("[data-saf-complex]");
    if (selectEl) {
      selectEl.addEventListener("change", function () {
        state.complex = selectEl.value || "ALL";
        applyFilter();
      });
    }
  }

  if (typeof document$ !== "undefined") {
    document$.subscribe(setupSoldAuctionFilters);
  } else {
    document.addEventListener("DOMContentLoaded", setupSoldAuctionFilters);
  }
})();

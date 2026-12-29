(function () {
  "use strict";
  var root = document.documentElement;
  root.classList.add("js");

  var dataEl = document.getElementById("site-data");
  var data = {};
  if (dataEl) {
    try {
      data = JSON.parse(dataEl.textContent || "{}");
    } catch (_err) {
      data = {};
    }
  }

  /* 1. Theme toggle */
  var themeBtn = document.getElementById("theme-toggle");
  function currentTheme() {
    var explicit = root.getAttribute("data-theme");
    if (explicit === "light" || explicit === "dark") return explicit;
    return window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  }
  function syncThemeLabel() {
    if (!themeBtn) return;
    var active = currentTheme();
    themeBtn.textContent = active === "dark" ? "Light mode" : "Dark mode";
    themeBtn.setAttribute(
      "aria-label",
      active === "dark" ? "Switch to light mode" : "Switch to dark mode"
    );
  }
  try {
    var saved = localStorage.getItem("rf-theme");
    if (saved === "light" || saved === "dark") {
      root.setAttribute("data-theme", saved);
    }
  } catch (_err) {}
  syncThemeLabel();
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try {
        localStorage.setItem("rf-theme", next);
      } catch (_err) {}
      syncThemeLabel();
    });
  }

  /* 2. Floating tooltip for SVG marks */
  var tip = document.getElementById("chart-tooltip");
  function showTip(text, clientX, clientY) {
    if (!tip || !text) return;
    tip.textContent = text;
    tip.classList.add("visible");
    var pad = 12;
    var rect = tip.getBoundingClientRect();
    var left = clientX + 14;
    var top = clientY - rect.height - 12;
    if (left + rect.width + pad > window.innerWidth) {
      left = Math.max(pad, clientX - rect.width - 14);
    }
    if (top < pad) {
      top = Math.min(window.innerHeight - rect.height - pad, clientY + 16);
    }
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }
  function hideTip() {
    if (tip) tip.classList.remove("visible");
  }
  document.addEventListener("pointermove", function (e) {
    var target = e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
    if (target) {
      showTip(target.getAttribute("data-tip"), e.clientX, e.clientY);
    } else {
      hideTip();
    }
  });
  document.addEventListener("focusin", function (e) {
    var target = e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
    if (target) {
      var r = target.getBoundingClientRect();
      showTip(target.getAttribute("data-tip"), r.left + r.width / 2, r.top);
    }
  });
  document.addEventListener("focusout", function (e) {
    if (e.target && e.target.closest && e.target.closest("[data-tip]")) {
      hideTip();
    }
  });

  /* Helpers */
  function fmtThousands(thousands) {
    var val = Number(thousands) * 1000;
    if (!isFinite(val)) return "—";
    if (Math.abs(val) >= 1e6) return (val / 1e6).toPrecision(3) + "M";
    if (Math.abs(val) >= 1000) return Math.round(val).toLocaleString("en-GB");
    return Math.round(val).toString();
  }
  function fmtPctDelta(val, base) {
    if (!base || !isFinite(val)) return "";
    var diff = (val - base) / base;
    if (Math.abs(diff) < 0.005) return "same as default";
    var sign = diff > 0 ? "+" : "";
    return sign + (diff * 100).toFixed(0) + "% vs default";
  }

  /* 3. Sensitivity metric switcher */
  var sensContainer = document.getElementById("sens-bars");
  var sensTabs = document.querySelectorAll("[data-sens-metric]");
  function renderSensitivity(metric) {
    if (!sensContainer || !data.sensitivity || !data.sensitivity[metric]) return;
    var rows = data.sensitivity[metric];
    while (sensContainer.firstChild) sensContainer.removeChild(sensContainer.firstChild);
    rows.forEach(function (r) {
      var rowEl = document.createElement("div");
      rowEl.className = "sens-row";

      var nameEl = document.createElement("div");
      nameEl.className = "sens-name";
      var codeEl = document.createElement("code");
      codeEl.textContent = r.input;
      codeEl.title = r.input;
      var tagEl = document.createElement("span");
      tagEl.className = "tag " + r.status;
      tagEl.textContent = r.status;
      nameEl.appendChild(codeEl);
      nameEl.appendChild(tagEl);

      var track = document.createElement("div");
      track.className = "sens-track";
      var zero = document.createElement("span");
      zero.className = "sens-zero";
      var bar = document.createElement("span");
      var v = Number(r.value);
      var w = Math.min(50, Math.abs(v) * 50);
      bar.className = "sens-bar " + (v >= 0 ? "pos" : "neg");
      if (v >= 0) {
        bar.style.left = "50%";
        bar.style.width = w.toFixed(1) + "%";
      } else {
        bar.style.left = (50 - w).toFixed(1) + "%";
        bar.style.width = w.toFixed(1) + "%";
      }
      track.appendChild(zero);
      track.appendChild(bar);

      var valEl = document.createElement("div");
      valEl.className = "sens-val";
      valEl.textContent = (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(2);

      rowEl.appendChild(nameEl);
      rowEl.appendChild(track);
      rowEl.appendChild(valEl);
      sensContainer.appendChild(rowEl);
    });
  }
  sensTabs.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var metric = btn.getAttribute("data-sens-metric");
      sensTabs.forEach(function (b) {
        b.setAttribute("aria-selected", b === btn ? "true" : "false");
      });
      renderSensitivity(metric);
    });
  });

  /* 4. Policy & Model Structure Explorer */
  var caseButtons = document.querySelectorAll("[data-case-name]");
  var exCard = document.getElementById("explorer-card");
  function renderCase(name) {
    if (!exCard || !data.cases) return;
    var item = data.cases.find(function (c) {
      return c.case === name;
    });
    var def = data.cases.find(function (c) {
      return c.case === "default";
    });
    if (!item || !def) return;

    document.getElementById("ex-title").textContent = item.label;
    document.getElementById("ex-rationale").textContent = item.rationale;
    var badge = document.getElementById("ex-badge");
    if (item.case === "default") {
      badge.className = "tag estimated";
      badge.textContent = "Reference case";
    } else if (item.material) {
      badge.className = "tag material";
      badge.textContent = "Material shift (KS ≥ 0.10)";
    } else {
      badge.className = "tag minor";
      badge.textContent = "Minor shift (KS < 0.10)";
    }

    document.getElementById("ex-ships-2030").textContent = fmtThousands(item.shipments_2030);
    document.getElementById("ex-ships-2030-d").textContent =
      item.case === "default" ? "median, all uses" : fmtPctDelta(item.shipments_2030, def.shipments_2030);
    document.getElementById("ex-ships-2035").textContent = fmtThousands(item.shipments_2035);
    document.getElementById("ex-ships-2035-d").textContent =
      item.case === "default" ? "median, all uses" : fmtPctDelta(item.shipments_2035, def.shipments_2035);
    document.getElementById("ex-hours-2035").textContent =
      Math.round(item.paid_hours_2035).toLocaleString("en-GB") + "M";
    document.getElementById("ex-hours-2035-d").textContent =
      item.case === "default" ? "mobile robots, V1" : fmtPctDelta(item.paid_hours_2035, def.paid_hours_2035);
    function fmtKs(val) {
      return val >= 0.095 && val < 0.1 ? val.toFixed(3) : val.toFixed(2);
    }
    var maxKs = Math.max(item.distance_shipments, item.distance_hours);
    document.getElementById("ex-ks").textContent = fmtKs(maxKs);
    document.getElementById("ex-ks-d").textContent =
      "ships " + fmtKs(item.distance_shipments) + " · hrs " + fmtKs(item.distance_hours);

    var regBox = document.getElementById("ex-regions");
    while (regBox.firstChild) regBox.removeChild(regBox.firstChild);
    var maxUnits = 1;
    data.cases.forEach(function (c) {
      ["china_units", "us_units", "europe_units"].forEach(function (k) {
        if (c[k] > maxUnits) maxUnits = c[k];
      });
    });
    var regions = [
      { key: "china", label: "China" },
      { key: "us", label: "US" },
      { key: "europe", label: "Europe" },
    ];
    regions.forEach(function (rg) {
      var u = item[rg.key + "_units"];
      var bu = def[rg.key + "_units"];
      var yr = item[rg.key + "_10k_year"] || "—";
      var row = document.createElement("div");
      row.className = "region-bar-row";

      var nameEl = document.createElement("div");
      nameEl.className = "region-name";
      nameEl.textContent = rg.label;

      var track = document.createElement("div");
      track.className = "region-track";
      var fill = document.createElement("span");
      fill.className = "region-fill";
      fill.style.width = Math.min(100, (u / maxUnits) * 100).toFixed(1) + "%";
      var marker = document.createElement("span");
      marker.className = "region-base-marker";
      marker.style.left = Math.min(100, (bu / maxUnits) * 100).toFixed(1) + "%";
      marker.title = "Default: " + fmtThousands(bu);
      track.appendChild(fill);
      track.appendChild(marker);

      var stats = document.createElement("div");
      stats.className = "region-stats";
      stats.textContent = fmtThousands(u) + " units · 10k: " + yr;

      row.appendChild(nameEl);
      row.appendChild(track);
      row.appendChild(stats);
      regBox.appendChild(row);
    });
  }
  caseButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var name = btn.getAttribute("data-case-name");
      caseButtons.forEach(function (b) {
        b.setAttribute("aria-pressed", b === btn ? "true" : "false");
      });
      renderCase(name);
    });
  });

  /* 5. Predictions filter & sort */
  var predTbody = document.getElementById("pred-tbody");
  var predCount = document.getElementById("pred-count");
  var predEmpty = document.getElementById("pred-empty");
  var predFilterBtns = document.querySelectorAll("[data-pred-filter]");
  var predSortSel = document.getElementById("pred-sort");
  var activePredFilter = "all";

  function applyPredFilterAndSort() {
    if (!predTbody) return;
    var rows = Array.prototype.slice.call(predTbody.querySelectorAll("tr"));
    var sortBy = predSortSel ? predSortSel.value : "id";
    rows.sort(function (a, b) {
      if (sortBy === "prob-desc") {
        return parseFloat(b.getAttribute("data-prob")) - parseFloat(a.getAttribute("data-prob"));
      }
      if (sortBy === "prob-asc") {
        return parseFloat(a.getAttribute("data-prob")) - parseFloat(b.getAttribute("data-prob"));
      }
      if (sortBy === "date") {
        return a.getAttribute("data-date").localeCompare(b.getAttribute("data-date"));
      }
      return a.getAttribute("data-id").localeCompare(b.getAttribute("data-id"));
    });
    var visible = 0;
    rows.forEach(function (tr) {
      var dom = tr.getAttribute("data-domain");
      var st = tr.getAttribute("data-status");
      var show =
        activePredFilter === "all" ||
        activePredFilter === dom ||
        activePredFilter === st;
      tr.classList.toggle("hidden", !show);
      if (show) visible++;
      predTbody.appendChild(tr);
    });
    if (predCount) {
      predCount.textContent = visible + " of " + rows.length + " shown";
    }
    if (predEmpty) {
      predEmpty.classList.toggle("hidden", visible > 0);
    }
  }
  predFilterBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      activePredFilter = btn.getAttribute("data-pred-filter") || "all";
      predFilterBtns.forEach(function (b) {
        b.setAttribute("aria-pressed", b === btn ? "true" : "false");
      });
      applyPredFilterAndSort();
    });
  });
  if (predSortSel) {
    predSortSel.addEventListener("change", applyPredFilterAndSort);
  }
  applyPredFilterAndSort();

  /* 6. Assumptions filter & search */
  var asGroupSel = document.getElementById("as-group");
  var asStatusSel = document.getElementById("as-status");
  var asSearch = document.getElementById("as-search");
  var asCount = document.getElementById("as-count");
  var asEmpty = document.getElementById("as-empty");
  var asBoxes = Array.prototype.slice.call(document.querySelectorAll("[data-as-group-box]"));

  function applyAssumptionsFilter() {
    if (!asBoxes.length) return;
    var g = asGroupSel ? asGroupSel.value : "all";
    var s = asStatusSel ? asStatusSel.value : "all";
    var q = asSearch ? asSearch.value.trim().toLowerCase() : "";
    var filtering = g !== "all" || s !== "all" || q.length > 0;
    var totalShown = 0;
    var totalAll = 0;

    asBoxes.forEach(function (box) {
      var boxGroup = box.getAttribute("data-as-group-box");
      var groupMatch = g === "all" || g === boxGroup;
      var rows = Array.prototype.slice.call(box.querySelectorAll("tbody tr"));
      var boxShown = 0;
      rows.forEach(function (tr) {
        totalAll++;
        var rowStatus = tr.getAttribute("data-status");
        var rowText = (tr.getAttribute("data-search") || "").toLowerCase();
        var show =
          groupMatch &&
          (s === "all" || rowStatus === s) &&
          (!q || rowText.indexOf(q) !== -1);
        tr.classList.toggle("hidden", !show);
        if (show) {
          boxShown++;
          totalShown++;
        }
      });
      box.classList.toggle("hidden", boxShown === 0);
      if (filtering && boxShown > 0 && box.tagName === "DETAILS") {
        box.open = true;
      }
    });
    if (asCount) {
      asCount.textContent = totalShown + " of " + totalAll + " inputs";
    }
    if (asEmpty) {
      asEmpty.classList.toggle("hidden", totalShown > 0);
    }
  }
  if (asGroupSel) asGroupSel.addEventListener("change", applyAssumptionsFilter);
  if (asStatusSel) asStatusSel.addEventListener("change", applyAssumptionsFilter);
  if (asSearch) asSearch.addEventListener("input", applyAssumptionsFilter);
  applyAssumptionsFilter();
})();

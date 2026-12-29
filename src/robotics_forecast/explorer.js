/* Assumption Explorer: sends choices to the worker and draws the results. */
(function () {
  "use strict";
  var form = document.getElementById("explorer-form");
  var out = document.getElementById("explorer-results");
  var status = document.getElementById("x-status");
  var source = document.getElementById("site-data");
  if (!form || !out || !source) return;
  var data;
  try {
    data = JSON.parse(source.textContent).explorer;
  } catch (_err) {
    return;
  }
  var base = data.default;
  var years = base.years;
  var SVG = "http://www.w3.org/2000/svg";
  var W = 340, H = 200, L = 46, R = 10, T = 10, B = 24;
  var SHOWN = [2026, 2030, 2035];

  /* Small helpers */
  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    return fill(node, attrs, children);
  }
  function svg(tag, attrs, children) {
    return fill(document.createElementNS(SVG, tag), attrs, children);
  }
  function fill(node, attrs, children) {
    Object.keys(attrs || {}).forEach(function (k) {
      node.setAttribute(k, attrs[k]);
    });
    [].concat(children === undefined ? [] : children).forEach(function (c) {
      node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return node;
  }
  function number(v) {
    if (v === null) return "never";
    if (v === 0) return "0";
    var digits = Math.abs(v) >= 100 ? 0 : Math.abs(v) >= 10 ? 1 : 2;
    return Number(v.toPrecision(3)).toLocaleString("en-GB", { maximumFractionDigits: digits });
  }
  function short(v) {
    if (v >= 1e6) return v / 1e6 + "M";
    if (v >= 1e3) return v / 1e3 + "k";
    return String(Number(v.toPrecision(2)));
  }
  function percent(v) {
    return Math.round(v * 100) + "%";
  }
  function at(series, year) {
    return series[years.indexOf(year)];
  }

  /* Charts. Each has a table, so the drawing is one image to assistive tools. */
  function x(i) {
    return L + 6 + (i / (years.length - 1)) * (W - L - R - 12);
  }
  function scale(series) {
    var values = [];
    series.forEach(function (s) {
      ["p10", "p50", "p90"].forEach(function (k) {
        (s[k] || []).forEach(function (v) {
          if (v !== null && v > 0) values.push(v);
        });
      });
    });
    if (!values.length) values = [1];
    var low = Math.min.apply(null, values);
    // A payback of centuries would flatten the rest of the chart.
    var high = Math.min(Math.max.apply(null, values), low * 1e4);
    var from = Math.log10(low), to = Math.log10(high);
    if (to - from < 0.3) {
      from -= 0.15;
      to += 0.15;
    }
    var steps = to - from > 2 ? [1] : [1, 2, 5];
    var ticks = [];
    for (var e = Math.floor(from); e <= Math.ceil(to); e++) {
      steps.forEach(function (s) {
        var v = Number((s * Math.pow(10, e)).toPrecision(1));
        if (Math.log10(v) >= from - 1e-9 && Math.log10(v) <= to + 1e-9) ticks.push(v);
      });
    }
    return {
      ticks: ticks,
      y: function (v) {
        var share = v === null ? 1 : (Math.log10(Math.max(v, 1e-9)) - from) / (to - from);
        return H - B - Math.max(0, Math.min(1, share)) * (H - T - B);
      },
    };
  }
  function yearLabels() {
    return SHOWN.map(function (year) {
      return svg("text", { x: x(years.indexOf(year)), y: H - 6, "text-anchor": "middle" }, String(year));
    });
  }
  function frame(label, marks) {
    return svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": label }, marks);
  }
  function lines(label, series) {
    var s = scale(series.map(function (one) { return one.fan; }));
    var marks = [];
    s.ticks.forEach(function (v) {
      marks.push(svg("line", { class: "grid", x1: L, x2: W - R, y1: s.y(v), y2: s.y(v) }));
      marks.push(svg("text", { x: L - 6, y: s.y(v) + 4, "text-anchor": "end" }, short(v)));
    });
    series.forEach(function (one) {
      if (!one.band) return;
      var up = one.fan.p90.map(function (v, i) { return x(i) + "," + s.y(v); });
      var down = one.fan.p10.map(function (v, i) { return x(i) + "," + s.y(v); });
      marks.push(svg("polygon", { class: "band " + one.css, points: up.concat(down.reverse()).join(" ") }));
    });
    series.forEach(function (one) {
      var points = [];
      one.fan.p50.forEach(function (v, i) {
        if (v !== null) points.push(x(i) + "," + s.y(v));
      });
      marks.push(svg("polyline", { class: "line " + one.css, points: points.join(" ") }));
    });
    years.forEach(function (year, i) {
      var tip = series.map(function (one) { return one.name + " " + number(one.fan.p50[i]); });
      marks.push(svg("rect", {
        class: "hit", x: x(i) - 14, y: T, width: 28, height: H - T - B,
        "data-tip": year + " median · " + tip.join(" · "),
      }));
    });
    return frame(label, marks.concat(yearLabels()));
  }
  function stacks(label, limits) {
    var marks = [];
    [0, 0.5, 1].forEach(function (v) {
      var y = H - B - v * (H - T - B);
      marks.push(svg("line", { class: "grid", x1: L, x2: W - R, y1: y, y2: y }));
      marks.push(svg("text", { x: L - 6, y: y + 4, "text-anchor": "end" }, percent(v)));
    });
    years.forEach(function (year, i) {
      var top = H - B;
      data.limits.forEach(function (pair) {
        var share = limits[pair[0]][i];
        if (share < 0.002) return;
        var height = share * (H - T - B);
        top -= height;
        marks.push(svg("rect", {
          class: "stack-rect", x: x(i) - 11, y: top, width: 22, height: height,
          fill: "var(--lim-" + pair[0] + ")",
          "data-tip": year + " · " + pair[1] + ": " + percent(share) + " of runs",
        }));
      });
    });
    return frame(label, marks.concat(yearLabels()));
  }
  function legend(items) {
    return el("ul", { class: "legend" }, items.map(function (item) {
      return el("li", {}, [el("span", { class: "key " + item[0] }), item[1]]);
    }));
  }
  function table(caption, head, rows) {
    return el("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": caption },
      el("table", {}, [
        el("caption", {}, caption),
        el("thead", {}, el("tr", {}, head.map(function (h, i) {
          return el("th", i ? { scope: "col", class: "n" } : { scope: "col" }, h);
        }))),
        el("tbody", {}, rows.map(function (row) {
          return el("tr", {}, row.map(function (cell, i) {
            return i ? el("td", { class: "n" }, cell) : el("th", { scope: "row" }, cell);
          }));
        })),
      ]));
  }
  function card(title, note, children) {
    return el("div", { class: "chart-card" }, [
      el("h4", { class: "chart-title" }, title),
      el("p", { class: "chart-sub" }, note),
    ].concat(children));
  }
  function details(title, child) {
    return el("details", {}, [el("summary", {}, title), child]);
  }

  /* Results. `now` is null until the visitor has run something. */
  function draw(now) {
    var shown = now || base;
    var open = {};
    out.querySelectorAll("details").forEach(function (d) {
      open[d.firstChild.textContent] = d.open;
    });
    out.textContent = "";
    var keys = [["s1", "Default median"], ["range-s1", "Default 80% range"]];
    if (now) keys.push(["s2", "Your median"], ["range-s2", "Your 80% range"]);

    out.appendChild(el("h3", {}, "Main measures"));
    out.appendChild(legend(keys));
    out.appendChild(el("div", { class: "chart-grid" }, data.kpis.map(function (k) {
      var series = [{ name: "default", css: "s1", band: true, fan: base.kpis[k[0]] }];
      if (now) series.push({ name: "yours", css: "s2", band: true, fan: now.kpis[k[0]] });
      return card(k[1], k[2] + ", log scale", lines(k[1] + ", 2026 to 2035. Figures are in the table below.", series));
    })));
    var rows = [];
    data.kpis.forEach(function (k) {
      [["default", base]].concat(now ? [["yours", now]] : []).forEach(function (run) {
        var fan = run[1].kpis[k[0]];
        rows.push([k[1] + " (" + k[2] + "), " + run[0]].concat(SHOWN.map(function (y) {
          return number(at(fan.p50, y)) + " (" + number(at(fan.p10, y)) + " to " + number(at(fan.p90, y)) + ")";
        })));
      });
    });
    out.appendChild(details("Main measures: data table",
      table("Median, with 10% to 90% range", ["Measure"].concat(SHOWN.map(String)), rows)));

    out.appendChild(el("h3", {}, "Scenarios"));
    out.appendChild(table("Share of runs in each scenario",
      ["Scenario", "Default"].concat(now ? ["Yours"] : []),
      data.scenarios.map(function (name, i) {
        return [name, percent(base.scenarios[i])].concat(now ? [percent(now.scenarios[i])] : []);
      })));

    out.appendChild(el("h3", {}, "What limits humanoid output"));
    out.appendChild(legend(data.limits.map(function (p) { return ["swatch lim-" + p[0], p[1]]; })));
    var limits = [["Default", base]].concat(now ? [["Your choices", now]] : []);
    out.appendChild(el("div", { class: "chart-grid" }, limits.map(function (run) {
      return card(run[0], "share of runs, worldwide",
        stacks("What limits output: " + run[0] + ". Figures are in the table below.", run[1].limits));
    })));
    out.appendChild(details("Limits: data table", table("Share of runs held back by each limit",
      ["Limit"].concat(SHOWN.map(String)),
      limits.reduce(function (all, run) {
        return all.concat(data.limits.map(function (p) {
          return [p[1] + ", " + run[0].toLowerCase()].concat(SHOWN.map(function (y) {
            return percent(at(run[1].limits[p[0]], y));
          }));
        }));
      }, []))));

    out.appendChild(el("h3", {}, "Rival models"));
    var rivals = [
      ["Trend line", "s1", shown.models.trend],
      ["Cost and supply only", "s4", shown.models.supply],
      ["Full causal", "s2", shown.models.full],
    ];
    out.appendChild(el("div", { class: "chart-grid wide" }, card("Humanoid shipments, all uses",
      "median robots a year, log scale" + (now ? ", with your choices" : ""), [
        legend([["s1", "Trend line"], ["dash", "Cost and supply only"], ["s2", "Full causal"]]),
        lines("Humanoid shipments in three models. Figures are in the table below.",
          rivals.map(function (m) { return { name: m[0].toLowerCase(), css: m[1], fan: { p50: m[2].p50 } }; })),
      ])));
    out.appendChild(el("p", {}, "The trend line has no inputs in common with the form, so it never moves. " +
      "It supplies the published forecasts of industrial installations. The published " +
      "forecasts of humanoid shipments come from the cost and supply model."));
    out.appendChild(details("Rival models: data table", table("Median, with 10% to 90% range",
      ["Model"].concat(SHOWN.map(String)), rivals.map(function (m) {
        return [m[0]].concat(SHOWN.map(function (y) {
          return number(at(m[2].p50, y)) + " (" + number(at(m[2].p10, y)) + " to " + number(at(m[2].p90, y)) + ")";
        }));
      }))));

    out.appendChild(el("h3", {}, "Where the robots go, and which type"));
    function split(group, pairs) {
      return pairs.map(function (p) {
        return [p[1]].concat(SHOWN.map(function (y) {
          var before = percent(at(base[group][p[0]], y));
          return now ? before + " → " + percent(at(now[group][p[0]], y)) : before;
        }));
      });
    }
    out.appendChild(table("Average share of mobile robots delivered to factories and warehouses" +
      (now ? ", default → yours" : ""),
      ["Share"].concat(SHOWN.map(String)),
      split("regions", data.regions).concat(split("types", data.types))));
    out.querySelectorAll("details").forEach(function (d) {
      d.open = Boolean(open[d.firstChild.textContent]);
    });
  }

  /* Form */
  var worker = null, latest = 0, loaded = false;
  function choices() {
    var found = {};
    form.querySelectorAll("select").forEach(function (s) {
      if (s.value) found[s.name] = s.name === "policy" || s.name === "lab_feedback" ? s.value : Number(s.value);
    });
    return found;
  }
  function fail(message) {
    status.textContent = "The model could not run here (" + message + "). You can run it on your own " +
      "computer with the steps in the project’s README.";
    if (worker) worker.terminate();
    worker = null;
    loaded = false;
  }
  function run() {
    var picked = choices();
    var id = ++latest;
    if (!Object.keys(picked).length) {
      status.textContent = "Showing the default assumptions. Change at least one input to compare.";
      draw(null);
      return;
    }
    status.textContent = loaded ? "Running…" : "Downloading Python and the model. This happens once…";
    try {
      if (!worker) {
        worker = new Worker("explorer-worker.js?v=" + data.version, { type: "module" });
        worker.onerror = function (e) { fail(e.message || "the worker did not start"); };
        worker.onmessage = function (e) {
          if (e.data.error) {
            if (e.data.id === latest) fail(e.data.error);
            return;
          }
          loaded = true;
          if (e.data.id !== latest) return;
          draw(e.data.result);
          status.textContent = "Done. " + summary(e.data.result);
        };
      }
      worker.postMessage({ id: id, choices: picked, modules: data.modules, version: data.version });
    } catch (error) {
      fail(String(error.message || error));
    }
  }
  function summary(now) {
    function change(key) {
      return number(at(base.kpis[key].p50, 2035)) + " to " + number(at(now.kpis[key].p50, 2035));
    }
    return "For 2035, the median for humanoid shipments goes from " + change("shipments") +
      " and for paid robot-hours from " + change("paid_hours") + " million.";
  }
  function link() {
    var names = Object.keys(choices()).filter(function (n) { return n !== "policy" && n !== "lab_feedback"; });
    document.getElementById("x-challenge").href = data.challenge +
      (names.length ? "&input=" + encodeURIComponent(names.join(", ")) : "");
  }
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    run();
  });
  form.addEventListener("change", function () {
    link();
    if (loaded) run();
  });
  form.addEventListener("reset", function () {
    // The fields clear after this event.
    setTimeout(function () {
      link();
      run();
    }, 0);
  });
  draw(null);
})();

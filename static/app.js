(() => {
  "use strict";

  // ---------- tiny DOM helper (uses textContent, so output is always escaped) ----------
  const el = (tag, props = {}, ...kids) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else node.setAttribute(k, v);
    }
    kids.flat().forEach(kid => kid != null && node.append(kid));
    return node;
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  // ---------- navigation ----------
  function show(id) {
    $$(".panel").forEach(p => p.classList.toggle("is-active", p.id === id));
    $$(".nav-btn").forEach(b => b.classList.toggle("is-active", b.dataset.target === id));
    window.scrollTo({ top: 0 });
  }
  $$(".nav-btn").forEach(b => b.addEventListener("click", () => show(b.dataset.target)));

  // ---------- example chips ----------
  $$(".chips[data-fill] button").forEach(btn =>
    btn.addEventListener("click", () => {
      const input = document.getElementById(btn.parentElement.dataset.fill);
      input.value = btn.textContent;
      input.focus();
    })
  );
  $$(".chips[data-subnet] button").forEach(btn =>
    btn.addEventListener("click", () => {
      $("#subnet-ip").value = btn.dataset.ip;
      $("#subnet-prefix").value = btn.dataset.prefix;
    })
  );

  // ---------- result rendering ----------
  const field = (label, value, mono = true) =>
    el("div", { class: "field" },
      el("dt", { text: label }),
      el("dd", { class: mono ? "mono" : "", text: value })
    );

  const listField = (label, items) =>
    items && items.length ? field(label, items.join("\n")) : null;

  function guidanceBox(g) {
    return el("div", { class: "guidance" },
      el("div", { class: "guidance-title", text: g.text }),
      el("ul", {}, g.steps.map(s => el("li", { text: s })))
    );
  }

  function banner(ok, message) {
    return el("div", { class: "banner " + (ok ? "good" : "bad") },
      el("span", { class: "dot", "aria-hidden": "true" }),
      el("span", { text: message })
    );
  }

  const renderers = {
    dns(d) {
      return el("dl", { class: "fields" },
        field("Domain", d.domain),
        field("IP address", d.primary_ip),
        d.ipv4.length > 1 ? listField("All IPv4 addresses", d.ipv4) : null,
        listField("IPv6 addresses", d.ipv6),
        d.canonical !== d.domain ? field("Canonical name", d.canonical) : null,
        listField("Aliases", d.aliases)
      );
    },
    ping(d) {
      const wrap = el("div", {});
      const stats = el("dl", { class: "fields" },
        field("Host", d.host),
        field("Packets", `${d.sent} sent, ${d.received} received, ${d.lost} lost (${d.loss_percent}% loss)`),
        d.avg_ms != null ? field("Response time", `min ${d.min_ms} ms / avg ${d.avg_ms} ms / max ${d.max_ms} ms`) : null
      );
      wrap.append(stats);
      if (d.times && d.times.length) {
        const peak = Math.max(...d.times, 1);
        wrap.append(el("div", { class: "bars", role: "img", "aria-label": "Response time of each reply" },
          d.times.map(t => {
            const bar = el("div", { class: "bar" },
              el("span", { class: "bar-fill", style: `height:${Math.max(8, (t / peak) * 100)}%` }),
              el("span", { class: "bar-label", text: `${t} ms` })
            );
            return bar;
          })
        ));
      }
      if (d.raw) {
        const det = el("details", { class: "raw" }, el("summary", { text: "Show raw ping output" }), el("pre", { text: d.raw }));
        wrap.append(det);
      }
      return wrap;
    },
    subnet(d) {
      return el("dl", { class: "fields grid2" },
        field("Network address", d.network),
        field("Subnet mask", d.mask),
        field("Broadcast address", d.broadcast),
        field("Usable host addresses", d.usable.toLocaleString()),
        field("First usable host", d.first_host),
        field("Last usable host", d.last_host),
        field("CIDR notation", d.cidr),
        field("Total addresses", d.total.toLocaleString()),
        field("Wildcard mask", d.wildcard),
        field("Address type", `${d.type}, class ${d.class}`, false),
        field("Mask in binary", d.mask_binary)
      );
    },
  };

  function render(kind, resp) {
    const box = $("#" + kind + "-result");
    box.replaceChildren();
    box.append(banner(resp.ok, resp.message));
    if (resp.data) {
      try { box.append(renderers[kind](resp.data)); } catch (e) { console.error(e); }
    }
    (resp.notes || []).forEach(n => box.append(el("p", { class: "note", text: n })));
    if (resp.guidance) box.append(guidanceBox(resp.guidance));
    box.classList.add("show");
  }

  // ---------- history + troubleshooting tab ----------
  const history = [];
  const LABELS = { dns: "DNS lookup", ping: "Ping test", subnet: "Subnet calculator" };

  function refreshHelp() {
    const list = $("#history");
    list.replaceChildren();
    history.slice().reverse().forEach(h => {
      list.append(el("li", { class: h.ok ? "h-ok" : "h-bad" },
        el("span", { class: "h-time", text: h.time }),
        el("span", { class: "h-main" },
          el("strong", { text: LABELS[h.kind] }),
          el("span", { class: "mono", text: " " + h.input })
        ),
        el("span", { class: "h-out", text: h.ok ? "OK" : (h.guidance || "Failed") })
      ));
    });
    $("#history-empty").hidden = history.length > 0;

    const failures = history.filter(h => !h.ok);
    const badge = $("#help-badge");
    badge.hidden = failures.length === 0;
    badge.textContent = failures.length;

    const latest = $("#latest-guidance");
    latest.replaceChildren();
    const last = failures[failures.length - 1];
    if (last && last.guidanceObj) {
      latest.className = "";
      latest.append(
        el("p", { class: "latest-for" }, el("strong", { text: last.guidanceObj.result }), ` while running ${LABELS[last.kind].toLowerCase()} on `, el("span", { class: "mono", text: last.input })),
        guidanceBox(last.guidanceObj)
      );
    } else {
      latest.className = "empty";
      latest.textContent = "Nothing to fix yet. Run a diagnostic and any problem will show up here.";
    }
  }

  $("#clear-history").addEventListener("click", () => { history.length = 0; refreshHelp(); });

  // ---------- form handling ----------
  async function run(kind, form, body, inputLabel) {
    const btn = $(".go", form);
    const original = btn.textContent;
    btn.disabled = true;
    btn.textContent = kind === "ping" ? "Pinging..." : "Working...";
    const box = $("#" + kind + "-result");
    box.classList.add("show");
    box.replaceChildren(el("div", { class: "banner wait" }, el("span", { class: "dot" }), el("span", { text: "Running diagnostic..." })));

    let resp;
    try {
      const r = await fetch("/api/" + kind, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      resp = await r.json();
    } catch (err) {
      resp = { ok: false, message: "Could not reach the NetXpert server. Make sure app.py is still running.", guidance: null };
    }

    render(kind, resp);
    history.push({
      kind, input: inputLabel, ok: resp.ok,
      time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      guidance: resp.guidance ? resp.guidance.text : null,
      guidanceObj: resp.guidance,
    });
    refreshHelp();
    btn.disabled = false;
    btn.textContent = original;
  }

  $("#dns-form").addEventListener("submit", e => {
    e.preventDefault();
    const v = $("#dns-input").value;
    run("dns", e.target, { domain: v }, v.trim());
  });
  $("#ping-form").addEventListener("submit", e => {
    e.preventDefault();
    const v = $("#ping-input").value;
    run("ping", e.target, { host: v }, v.trim());
  });
  $("#subnet-form").addEventListener("submit", e => {
    e.preventDefault();
    const ip = $("#subnet-ip").value, prefix = $("#subnet-prefix").value;
    run("subnet", e.target, { ip, prefix }, `${ip.trim()} /${prefix.trim().replace(/^\//, "")}`);
  });

  refreshHelp();
})();

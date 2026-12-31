// serve/web/sumorun.js - SumoServe's parts of the page: the Monitor, the context-compression control, Advanced
// settings (every option, grouped, each with its ⓘ), "Save and restart server" with its progress, and the page's
// state when the server is not running. Uses app.js's helpers ($, esc, fmt, kfmt, ctxfmt, gb, toast, headers,
// contextParts). No network beyond this server.
// Copyright Efficiency Solutions LLC. PolyForm Shield License 1.0.0 (see sumorun/LICENSE.md).
"use strict";

const SumoServe = (() => {
  let st = null;              // GET sumorun/state
  let hosted = true;          // false: a server started without the SumoServe app (no settings routes)
  let draft = {};             // Advanced settings: key -> new value
  let engineDraft = {};       // the Monitor's compression / context control
  let restarting = false;
  let offline = false;
  let lastM = null;
  const LOAD_KEY = "sumorun.loadSecs";
  // a mark that nobody sees: by it SumoServe finds this tab when its icon is clicked (sumorun/front.py)
  if (["127.0.0.1", "localhost"].includes(location.hostname)) document.title += "\u200b";

  // ------------------------------------------------------------------ helpers
  const schemaOf = (k) => (st && st.schema.find((s) => s.key === k)) || null;
  const level = (id) => (st && st.compression.levels.find((l) => l.id === id)) || null;
  const choiceText = (s, v) => { const c = (s.choices || []).find(([x]) => String(x) === String(v)); return c ? c[1] : String(v ?? "–"); };
  const gib = (x, d = 1) => (x == null ? "–" : `${fmt(x, d)} GB`);
  const pctOf = (a, b) => (b ? Math.max(0, Math.min(100, (100 * a) / b)) : 0);
  const secs = (s) => (s == null ? "–" : s < 60 ? `${fmt(s, s < 10 ? 1 : 0)} s` : `${fmt(s / 60, 1)} min`);

  async function api(path, body) {
    const r = await fetch(path, body === undefined ? {headers: headers()} :
      {method: "POST", headers: headers(true), body: JSON.stringify(body)});
    let b = {};
    try { b = await r.json(); } catch (e) { /* empty */ }
    if (!r.ok) throw Object.assign(new Error((b.error || {}).message || `HTTP ${r.status}`), {status: r.status});
    return b;
  }

  const TYPED_KEY = "sumoserve.typed";
  function reopen() {         // the message being typed comes along
    try { sessionStorage.setItem(TYPED_KEY, $("input").value); } catch (e) { /* not kept */ }
    location.reload();
  }
  let ran = "";               // the version this page came from
  async function loadState() {
    try {
      st = await api("sumorun/state");
      hosted = true;
      if (ran && st.page !== ran) { reopen(); return; }     // updated: the new version brings its own page
      ran = st.page;
    } catch (e) {
      if (e.status === 404) hosted = false;
      st = null;
    }
    $("sr-settings-btn").hidden = !hosted;
    $("sr-open-settings").hidden = !hosted;
    $("sr-engine").hidden = !hosted;
    renderEngine();
    renderPending();
    renderAbout();
    renderNoModel();
    if (lastM) metrics(lastM);
    if (window.SumoBench) SumoBench.now();   // opened on #bench, the tab was painted before this answer came
    if (st && st.download && st.download.state === "downloading") pollDownload();
    if (st && st.drafter && st.drafter.job.state === "downloading") pollDrafter();
    if (st) showUpdates(st.updates);
  }

  // ------------------------------------------------------------------ the ⓘ tips
  const tip = $("sr-tip");
  function tipHtml(key) {
    if (key.startsWith("model:")) {              // what to know about one model of the list
      const m = ((st && st.models) || []).find((x) => x.id === key.slice(6));
      return ((m && m.known_issues) || []).map((x) => `<div>${esc(x)}</div>`).join("");
    }
    if (key === "compression" && st) {
      const ctx = Number(currentVal("context_length"));
      const rows = st.compression.levels.map((l) => {
        const x = (st.compression.by_context[String(ctx)] || []).find((y) => y.id === l.id) || l;
        return `<tr><td><b>${esc(l.label)}</b></td><td>${esc(gib(x.kv_gib, 2))}</td><td>${esc(fmt(l.same_top_token, 2))}%</td><td>${esc(l.facts_1m)}</td></tr>`;
      }).join("");
      return `${esc(st.compression.info)}<table><tr><td></td><td>RAM at ${esc(ctxfmt(ctx))}</td><td>same answer</td><td>facts at 1M</td></tr>${rows}</table>` +
        `<div style="margin-top:6px;opacity:.75">Measured ${esc(st.compression.measured)}. Max gave the test's one made-up answer, at 1M.</div>`;
    }
    const s = schemaOf(key);
    return s ? esc(s.help) : "";
  }
  function showTip(btn) {
    const html = tipHtml(btn.dataset.tip);
    if (!html) return;
    tip.innerHTML = html;
    tip.hidden = false;
    const r = btn.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    let x = Math.min(window.innerWidth - w - 12, Math.max(12, r.left + r.width / 2 - w / 2));
    let y = r.bottom + 8;
    if (y + h > window.innerHeight - 8) y = r.top - h - 8;
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
    btn.setAttribute("aria-expanded", "true");
  }
  function hideTip() {
    tip.hidden = true;
    document.querySelectorAll('.sr-i[aria-expanded="true"]').forEach((b) => b.setAttribute("aria-expanded", "false"));
  }
  document.addEventListener("mouseover", (e) => { const b = e.target.closest(".sr-i"); if (b) showTip(b); });
  document.addEventListener("mouseout", (e) => { if (e.target.closest(".sr-i")) hideTip(); });
  document.addEventListener("focusin", (e) => { const b = e.target.closest(".sr-i"); if (b) showTip(b); else hideTip(); });
  document.addEventListener("click", (e) => { const b = e.target.closest(".sr-i"); if (b) { e.preventDefault(); showTip(b); } });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { hideTip(); openDrawer(false); } });
  const infoBtn = (key, label) => `<button class="sr-i" type="button" data-tip="${esc(key)}" aria-label="About ${esc(label)}">i</button>`;

  // ------------------------------------------------------------------ Monitor
  const KPIS = [
    {id: "write", label: "Writing", unit: "tok/s", c: 1},
    {id: "read", label: "Prompt reading", unit: "tok/s", c: 2},
    {id: "gpu", label: "GPU load", unit: "%", c: 1},
    {id: "vram", label: "Graphics memory", unit: "GB", c: 2},
    {id: "ram", label: "System RAM", unit: "GB", c: 3},
    {id: "temp", label: "GPU temperature", unit: "°C", c: 4},
  ];
  $("sr-kpis").innerHTML = KPIS.map((k) => `<div class="st-card sr-kpi" data-c="${k.c}" id="sr-kpi-${k.id}">
      <span class="sr-k">${esc(k.label)}</span><span class="sr-kpi__v"><span id="sr-kv-${k.id}">–</span><small>${esc(k.unit)}</small></span>
      <span class="sr-kpi__s" id="sr-ks-${k.id}">&nbsp;</span>
      <svg class="sr-spark" viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true"><path class="f" id="sr-kf-${k.id}"/><path id="sr-kl-${k.id}"/></svg></div>`).join("");

  function spark(id, series, max) {
    const v = (series || []).filter((x) => x != null && Number.isFinite(x)).slice(-60);
    const line = $(`sr-kl-${id}`), fill = $(`sr-kf-${id}`);
    if (v.length < 2) { line.setAttribute("d", ""); fill.setAttribute("d", ""); return; }
    const top = Math.max(max || 0, ...v) || 1;
    const pts = v.map((x, i) => [(100 * i) / (v.length - 1), 38 - (34 * x) / top]);
    const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(2)},${y.toFixed(2)}`).join("");
    line.setAttribute("d", d);
    fill.setAttribute("d", `${d}L100,40L0,40Z`);
  }
  function kpi(id, value, sub, series, max) {
    $(`sr-kv-${id}`).textContent = value == null ? "–" : value;
    $(`sr-ks-${id}`).textContent = sub || " ";
    spark(id, series, max);
  }

  function heroState(live) {
    if (restarting) return ["loading", "Restarting", ""];
    if (offline) return ["down", "Not running", "Open SumoServe to start it"];
    if (!live || !live.state) return ["idle", "Connecting…", ""];
    if (noModel()) return ["idle", "No model connected", "Download and connect one in settings"];
    if (live.state === "unloaded" && live.stopped) return ["idle", "Stopped", "The next message loads the model (about a minute)"];
    if (live.state === "unloaded") return ["idle", "Ready · model unloaded", "The next message loads it (about a minute)"];
    if (live.state === "reading") return ["busy", "Reading the prompt", live.prompt_total ? `${fmt(pctOf(live.prompt_read, live.prompt_total))}% of ${kfmt(live.prompt_total)} tokens` : ""];
    if (live.state === "generating") return ["busy", "Writing", `${fmt(live.tok_s, 1)} tokens/s`];
    if (live.queued > 0) return ["busy", `${live.queued} waiting`, ""];
    return ["ready", "Running", "Ready for requests"];
  }

  let lastOk = Date.now();
  // a poll that hangs (a frozen server, a port that drops instead of refusing) counts too: no answer in 8 s = gone
  setInterval(() => { if (Date.now() - lastOk > 8000) setOffline(true); }, 1000);
  let lastSince = null;       // metrics totals.since: when this server process started
  function metrics(m) {
    lastM = m;
    lastOk = Date.now();
    if (offline) setOffline(false);
    // a new server process that this page did not restart (the API, another tab, the tray): read what it runs now
    const born = (m.totals || {}).since;
    if (born && lastSince && born !== lastSince && !restarting) { lastSince = born; loadState(); }
    else if (born) lastSince = born;
    const live = m.live || {}, hw = m.hardware || {}, hs = m.hardware_static || {}, eng = m.engine || {}, h = m.history || {};
    const totals = m.totals || {}, reqs = m.requests || [], last = reqs[0];
    markLoaded();
    if (typeof tab !== "undefined" && tab !== "monitor") return;
    const [dot, title, sub] = heroState(live);
    $("sr-dot").dataset.s = dot;
    $("sr-state").textContent = title;
    const model = st && st.model && st.model.title ? `${st.model.title} · ${st.model.quant}` : (eng.model || "");
    $("sr-sub").textContent = [model, sub].filter(Boolean).join(" · ") || " ";
    const run = (st && st.running && Object.keys(st.running).length ? st.running : st && st.values) || {};
    const ctx = eng.max_context || run.context_length;
    $("sr-f-ctx").textContent = ctx ? ctxfmt(ctx) : "–";
    const lv = level(run.compression);
    $("sr-f-comp").textContent = lv ? lv.label : "–";
    $("sr-f-kv").textContent = lv && ctx ? gib((lv.kv_gib_1m * ctx) / 1048576, ctx < 262144 ? 2 : 1) : "–";
    $("sr-f-gpu").textContent = hs.gpu_name ? hs.gpu_name.replace(/^NVIDIA (GeForce )?/, "") : "–";
    $("sr-f-req").textContent = fmt(totals.requests || 0);

    // KPIs: live while it works, else the averages of the loaded model since it loaded (the server's load_totals:
    // one engine process, token-weighted); nothing while the model is not loaded
    const loaded = live.state !== "unloaded" && eng.loaded !== false;
    const lt = loaded ? m.load_totals || {} : {};
    const avgDecode = lt.decode_ms > 0 && lt.output_tokens > Math.max(1, lt.requests || 0) ? lt.output_tokens / (lt.decode_ms / 1000) : null;
    const readTokens = (lt.prompt_tokens || 0) - (lt.reused || 0);
    const avgRead = lt.prompt_ms > 0 && readTokens > 0 ? readTokens / (lt.prompt_ms / 1000) : null;
    const writing = live.state === "generating" ? live.tok_s : avgDecode;
    kpi("write", writing == null ? null : fmt(writing, 1),
        !loaded ? "model not loaded" : live.state === "generating" ? "now" : avgDecode != null ? "average since it loaded" : "no answers yet", h.tok_s);
    const reading = live.state === "reading" || live.state === "generating" ? live.prefill_tok_s_mean : avgRead;
    kpi("read", reading == null ? null : fmt(reading),
        !loaded ? "model not loaded" : live.state === "reading" ? "now" : avgRead != null ? "average since it loaded" : "no prompts yet", h.prefill_tok_s_mean);
    kpi("gpu", hw.gpu_util == null ? null : fmt(hw.gpu_util), hs.gpu_name || "", h.gpu_util, 100);
    kpi("vram", hw.gpu_mem_used == null ? null : gb(hw.gpu_mem_used), hw.gpu_mem_total ? `of ${gb(hw.gpu_mem_total, 0)} GB` : "", h.gpu_mem_used, hw.gpu_mem_total);
    kpi("ram", hw.ram_used == null ? null : gb(hw.ram_used), hw.ram_total ? `of ${gb(hw.ram_total, 0)} GB · CPU ${fmt(hw.cpu)}%` : "", h.ram_used, hw.ram_total);
    kpi("temp", hw.gpu_temp == null ? null : fmt(hw.gpu_temp), hw.gpu_power != null ? `${fmt(hw.gpu_power)} W${hw.gpu_power_limit ? ` of ${fmt(hw.gpu_power_limit)} W` : ""}` : "", h.gpu_temp, 95);

    // context window
    const c = contextParts(live, eng, last, live.queued > 0 ? "queued" : live.state);
    $("sr-ctx-pct").textContent = c.pct == null ? "–" : `${c.pct}%`;
    $("sr-ctx-sub").textContent = c.ctx ? `${kfmt(c.used)} of ${ctxfmt(c.ctx)} tokens` : "–";
    $("sr-ctx-state").textContent = live.state === "reading" ? "reading" : live.state === "generating" ? "writing" : live.state === "unloaded" ? "unloaded" : last ? "last request" : "idle";
    const bars = $("sr-ctxbar").children;
    [c.cached, c.read, c.answer].forEach((v, i) => { bars[i].style.width = `${c.ctx ? (100 * v * c.scale) / c.ctx : 0}%`; });
    $("sr-l-c").textContent = kfmt(c.cached);
    $("sr-l-r").textContent = kfmt(c.read);
    $("sr-l-a").textContent = kfmt(c.answer);
    $("sr-l-f").textContent = c.ctx ? kfmt(c.free) : "–";
    const cacheBytes = (eng.expert_cache_mib || 0) * 1048576;
    // the engine's last report stays in its info after an unload: only a loaded model has experts on the card
    $("sr-m-exp").textContent = !loaded ? "model not loaded" : eng.expert_slots ? `${fmt(eng.expert_slots)} experts · ${gb(cacheBytes)} GB` : "–";
    $("sr-m-exp-bar").style.width = `${loaded ? pctOf(cacheBytes, hw.gpu_mem_total) : 0}%`;
    $("sr-m-ram").textContent = hw.ram_total ? `${gb(hw.ram_used)} of ${gb(hw.ram_total, 0)} GB` : "–";
    $("sr-m-ram-bar").style.width = `${pctOf(hw.ram_used, hw.ram_total)}%`;
    $("sr-m-vram").textContent = hw.gpu_mem_total ? `${gb(hw.gpu_mem_used)} of ${gb(hw.gpu_mem_total, 0)} GB` : "–";
    $("sr-m-vram-bar").style.width = `${pctOf(hw.gpu_mem_used, hw.gpu_mem_total)}%`;

    // requests
    const badge = {stop: ["", "Done"], length: ["", "Max tokens"], cancel: ["st-badge--queued", "Stopped"],
                   disconnect: ["st-badge--queued", "Closed"], error: ["st-badge--error", "Error"], timeout: ["st-badge--queued", "Timeout"]};
    $("sr-req-sum").textContent = reqs.length ? `last ${Math.min(12, reqs.length)}` : "";
    $("sr-req-body").innerHTML = !reqs.length ? `<tr><td colspan="8" class="muted">No requests yet</td></tr>` :
      reqs.slice(0, 12).map((r) => {
        const [cls, text] = badge[r.finish] || ["", r.finish || "–"];
        const t = new Date(r.time * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"});
        const fresh = r.prompt_tokens == null ? null : Math.max(0, r.prompt_tokens - (r.reused || 0));
        const rate = fresh > 0 && r.prompt_ms > 0 ? fresh / (r.prompt_ms / 1000) : null;
        return `<tr><td>${esc(t)}</td><td><span class="st-badge ${cls}">${esc(text)}</span></td><td class="num">${fmt(r.prompt_tokens)}</td>
          <td class="num">${fmt(r.reused)}</td><td class="num">${fmt(r.output_tokens)}</td><td class="num">${fmt(rate)}</td>
          <td class="num">${fmt(r.decode_tok_s, 1)}</td><td class="num">${r.prompt_ms != null ? secs(r.prompt_ms / 1000) : "–"}</td></tr>`;
      }).join("");

    // since start, this PC
    const since = totals.since ? Math.max(0, Date.now() / 1000 - totals.since) : null;
    $("sr-since").textContent = since == null ? "" : since < 3600 ? `${fmt(since / 60)} min` : `${fmt(since / 3600, 1)} h`;
    // the model started with another drafter than the setting's, or with none: say so, with the server's reason
    const other = loaded && run.drafting && run.drafting !== "off" && eng.drafting && eng.drafting !== run.drafting;
    const whyNot = other ? String(eng.drafting_note || "").replace(/^Drafting: \S+ \((.*?)\.?\)$/, "$1").replace(/DFlash2/g, "DFlash 2") : "";
    $("sr-draft-off").hidden = !other;
    $("sr-draft-off").textContent = other ? `Drafting: ${drafterName(eng.drafting)}${whyNot ? `. ${whyNot[0].toUpperCase()}${whyNot.slice(1)}` : ""}.` : "";
    const drafts = totals.drafts_offered ? `${fmt((100 * totals.drafts_accepted) / totals.drafts_offered)}%` : "–";
    $("sr-totals").innerHTML = [
      ["Requests", fmt(totals.requests || 0)], ["Prompt tokens", kfmt(totals.prompt_tokens || 0)],
      ["Reused from cache", totals.prompt_tokens ? `${fmt((100 * (totals.reused || 0)) / totals.prompt_tokens)}%` : "–"],
      ["Tokens written", kfmt(totals.output_tokens || 0)], ["Draft guesses kept", drafts],
    ].map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");
    const link = hw.gpu_pcie_gen_max || hw.gpu_pcie_gen ? `PCIe Gen${hw.gpu_pcie_gen_max || hw.gpu_pcie_gen} x${hw.gpu_pcie_width || "?"}` : "–";
    $("sr-pc").innerHTML = [
      [st && st.system === "macOS" ? "Chip" : "Graphics card", hs.gpu_name || "–"], ["Link", link],
      ["Processor", hs.cpu_name ? `${hs.cpu_name.replace(/ \d+-Core Processor$/, "")} · ${hs.threads || hs.cores} threads` : "–"],
      ["RAM", hw.ram_total ? `${gb(hw.ram_total, 0)} GB` : "–"],
    ].map(([k, v]) => `<dt>${esc(k)}</dt><dd title="${esc(v)}">${esc(v)}</dd>`).join("");
  }

  // ------------------------------------------------------------------ the compression control (Monitor)
  function currentVal(k) {
    if (k in engineDraft) return engineDraft[k];
    if (k in draft) return draft[k];
    return st ? st.values[k] : null;
  }
  function renderEngine() {
    if (!st) return;
    const run = Object.keys(st.running || {}).length ? st.running : st.values;
    const comp = currentVal("compression"), ctx = Number(currentVal("context_length"));
    const rows = st.compression.by_context[String(ctx)] || st.compression.levels;
    const card = (st.compression.measured.match(/ on an? (.+)$/) || [])[1];      // the card the numbers are from, not this PC's
    $("sr-comp-measured").textContent = card ? `measured: ${card}` : `measured ${st.compression.measured.split(",")[0]}`;
    $("sr-comp").innerHTML = rows.map((l) => `<button type="button" role="radio" data-v="${esc(l.id)}" aria-checked="${l.id === comp}"
        data-running="${l.id === run.compression}"><span>${esc(l.label)}</span><small>${esc(gib(l.kv_gib, l.kv_gib < 10 ? 2 : 1))}</small></button>`).join("");
    $("sr-cost").innerHTML = rows.map((l) => `<tr class="${l.id === comp ? "on" : ""}"><td><b>${esc(l.label)}</b> <span class="muted small">${esc(l.kv)}</span></td>
        <td>${esc(gib(l.kv_gib, 2))}</td><td>${esc(fmt(l.same_top_token, 2))}%</td>
        <td>${l.read_vs_none ? `${l.read_vs_none > 0 ? "+" : ""}${l.read_vs_none}%` : "fastest"}</td>
        <td>${fmt(l.write_tps_1m)} t/s</td><td>${esc(l.facts_1m)}</td></tr>`).join("");
    const s = schemaOf("context_length");
    $("sr-ctx").innerHTML = s.choices.map(([v, t]) => `<option value="${v}"${String(v) === String(ctx) ? " selected" : ""}>${esc(t)}${String(v) === String(run.context_length) ? " (running)" : ""}</option>`).join("");
    const lv = level(comp);
    $("sr-comp-note").textContent = lv ? `${lv.summary} ${lv.note}` : "";
    const changed = String(comp) !== String(run.compression) || String(ctx) !== String(run.context_length);
    $("sr-engine-apply").hidden = !changed;
  }
  $("sr-comp").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-v]");
    if (!b) return;
    engineDraft.compression = b.dataset.v;
    renderEngine();
  });
  $("sr-ctx").addEventListener("change", () => { engineDraft.context_length = Number($("sr-ctx").value); renderEngine(); });
  $("sr-engine-apply").addEventListener("click", () => saveAndMaybeRestart({...engineDraft}, true));

  // ------------------------------------------------------------------ pending restart banner
  function renderPending() {
    const p = (st && st.pending_restart) || [];
    $("sr-pending").hidden = !p.length || restarting;
    if (p.length) {
      const names = p.map((k) => (schemaOf(k) || {label: k}).label);
      $("sr-pending-text").textContent = `${names.length === 1 ? "A saved change" : `${names.length} saved changes`} (${names.join(", ")}) take${names.length === 1 ? "s" : ""} effect after a restart.`;
    }
  }
  $("sr-pending-restart").addEventListener("click", () => restart());

  // ------------------------------------------------------------------ no model connected (skipped at the first start)
  const noModel = () => !!(st && st.no_model);
  function renderNoModel() {
    const d = (st && st.download) || {}, on = d.state === "downloading";
    $("sr-nomodel").hidden = !noModel();
    $("sr-nomodel-text").textContent = on
      ? `Downloading ${d.title}: ${Math.floor(pctOf(d.done, d.total))}%. SumoServe connects it when it is done.`
      : "No models connected, download and connect in settings";
  }
  $("sr-nomodel-btn").onclick = () => {
    openDrawer(true);
    const box = $("sr-g-models");
    if (box) box.scrollIntoView({block: "start"});
  };

  // ------------------------------------------------------------------ the top bar's strip: updates and new models
  let up = {}, upTimer = 0, upModel = null, updating = false;
  let checked = "", checking = false;     // Check now in About: its answer
  const ext = (href, text) => (/^https:\/\//.test(href || "") ? `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(text)}</a>` : "");
  const stripBtn = (act, text, kind = "secondary") => `<button class="st-btn st-btn--${kind}" type="button" data-up="${act}">${text}</button>`;
  const stripX = `<button class="st-btn st-btn--icon" type="button" data-up="close" title="Close" aria-label="Close"><svg class="st-icon st-icon--sm"><use href="web/sprite.svg#i-close"/></svg></button>`;
  function stripHtml(a) {
    const part = a === up.parts, notes = ext(a.notes, "What's new");
    const name = !part ? `SumoServe ${esc(a.version)}` : a.engine ? "A newer engine for your model" : "A small SumoServe update";
    if (a.state === "updated") return `<span>Updated to ${esc(a.version)}. ${notes}</span>${stripX}`;
    if (a.state === "downloading") {
      const pct = Math.floor(pctOf(a.done, a.total));
      return `<span class="sr-strip__fit">${a.checking != null ? "Checking the download" : `Downloading ${pct}%`}</span>
        <div class="st-progress"><div class="st-progress__bar" style="width:${pct}%"></div></div><span></span>${stripBtn("cancel", "Cancel")}`;
    }
    if (a.state === "waiting") return `<span>${name} installs when the answer is finished.</span>${stripBtn("cancel", "Cancel")}`;
    if (part && a.state === "ready") return `<span>The update is ready. SumoServe uses it when no model is loaded.</span>${stripX}`;
    if (a.state === "ready") return `<span>${a.error ? `${name} did not install. ${esc(a.error)}` : `${name} is ready. ${notes}`}</span>${stripBtn("restart", a.error ? "Try again" : "Restart to update", "primary")}${stripX}`;
    if (a.state === "failed") return `<span>${name} did not download. ${esc(a.error)}</span>${stripBtn("download", "Try again")}${stripX}`;
    return `<span>${name} is available. ${notes}</span>${stripBtn("download", "Download", "primary")}${stripX}`;
  }
  function tell(r) {                      // an answer about updates; from another version: its own page tells it
    if (ran && r.page !== ran && !updating) { reopen(); return; }
    showUpdates(r.updates);
  }
  function showUpdates(u) {
    if (updating) return;                 // a late answer: the page that opens next shows it
    clearTimeout(upTimer);
    if (up.app && up.app.state === "updated" && !(u && u.app)) u = {...u, app: up.app};     // told once: it stays on this page until closed
    up = u || {};
    const box = $("sr-strip"), a = up.app || up.parts;
    // a model's notice is shown once: the server forgets it now, this page keeps it until it is closed (then the next)
    if (up.model && !upModel && !a) {
      upModel = up.model;
      api("sumorun/updates/close", {what: "model", which: upModel.id}).catch(() => { /* shown again next time */ });
      if (st) loadModels();
    }
    const html = a ? stripHtml(a) : upModel ? `<span>${esc(upModel.title)} is now available! ${ext(upModel.page, "Read the specs")}</span>${stripX}` : "";
    if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
    box.hidden = !html;
    if (a && a.state !== "updated") checked = "";      // the strip has the answer
    renderChecked();
    if (a && a.state === "updated" && !a.told) { a.told = true; api("sumorun/updates/close", {what: "app", which: a.version}).catch(() => { /* shown again next time */ }); }
    const fast = a && (a.state === "downloading" || a.state === "waiting");
    upTimer = setTimeout(pollUpdates, fast ? 1000 : 30000);
  }
  async function pollUpdates() {
    if (restarting || offline || !hosted) { upTimer = setTimeout(pollUpdates, 5000); return; }
    const was = up.app;
    let r;
    try { r = await api("sumorun/updates"); } catch (e) {
      if (was && was.state === "waiting") { installing(was); return; }      // the server ended to install it
      upTimer = setTimeout(pollUpdates, 5000);
      return;
    }
    tell(r);
  }
  async function loadModels() {
    try { const s = await api("sumorun/state"); st.models = s.models; st.models_later = s.models_later; refreshModels(); } catch (e) { /* the next load has them */ }
  }
  // The server is gone and the setup runs: this page waits for the new version and opens again where it was.
  async function installing(a) {
    if (restarting) return;
    restarting = updating = true;
    clearTimeout(upTimer);
    $("sr-strip").hidden = true;
    overlay(`Updating to SumoServe ${a.version}`, "stop", "SumoServe installs the update and starts again.", null);
    $("sr-steps").innerHTML = "";
    const t0 = Date.now();
    while (Date.now() - t0 < 900000) {
      await wait(1000);
      let u;
      try { u = (await api("sumorun/updates")).updates; } catch (e) { continue; }
      if (!u.app || u.app.state !== "waiting") { reopen(); return; }      // "waiting" is only said by the server that ends
    }
    updating = false;
    failRestart("The update did not finish within 15 minutes.");
  }
  $("sr-strip").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-up]");
    if (!b) return;
    const act = b.dataset.up;
    b.disabled = true;
    try {
      if (act === "close" && !up.app && !up.parts) { upModel = null; showUpdates({...up, model: null}); return; }
      if (act === "close" && up.app && up.app.state === "updated") { up.app = null; showUpdates(up); return; }
      const r = await api(`sumorun/updates/${act}`, up.app ? {what: "app", which: up.app.version} : {what: "parts"});
      tell(r);
    } catch (err) {
      b.disabled = false;
      toast("error", act === "restart" ? "Not restarted" : "Update", err.message, 7000);
    }
  });

  // ------------------------------------------------------------------ Advanced settings
  function inputFor(s, v) {
    const id = `sr-in-${s.key}`;
    if (s.kind === "bool") return `<button class="st-toggle" id="${id}" type="button" role="switch" aria-checked="${!!v}" aria-label="${esc(s.label)}"></button>`;
    if (s.kind === "choice") return `<select class="st-input" id="${id}">${s.choices.map(([x, t]) => `<option value="${esc(x)}"${String(x) === String(v) ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
    const type = s.kind === "secret" ? "password" : s.kind === "text" ? "text" : "number";
    const lim = (s.min != null ? ` min="${s.min}"` : "") + (s.max != null ? ` max="${s.max}"` : "") + (s.kind === "int" ? ' step="1"' : s.kind === "number" ? ' step="any"' : "");
    return `<input class="st-input" id="${id}" type="${type}"${lim} value="${v == null ? "" : esc(v)}" placeholder="${esc(s.placeholder || "")}" spellcheck="false">`;
  }
  // DFlash 2 under the Drafting setting: its download with progress and Cancel, or why MTP is used
  const drafterName = (k) => ({mtp: "MTP", dflash2: "DFlash 2", off: "off"}[k] || k);
  function drafterHtml() {
    const d = (st && st.drafter) || {}, j = d.job || {};
    const btn = (act, text) => `<button class="st-btn st-btn--secondary sr-model-btn" type="button" data-drafter="${act}">${text}</button>`;
    if (j.state === "downloading") return `<div class="sr-model-line"><div class="sr-drafter__bar"><div class="st-progress"><div class="st-progress__bar" id="sr-df-bar" style="width:${pctOf(j.done, j.total)}%"></div></div>
      <p class="sr-note" id="sr-df-text">${esc(drafterText(j))}</p></div>${btn("cancel", "Cancel")}</div>`;
    const chosen = (draft.drafting !== undefined ? draft.drafting : (st || {values: {}}).values.drafting) === "dflash2";
    if (!chosen) return "";
    const about = `<p class="sr-note">Faster for code and JSON, slightly slower for chat.${d.offered && !d.ready ? " It downloads once (0.79 GB)." : ""}</p>`;
    if (!d.note || draft.drafting !== undefined) return about;
    return `${about}<div class="sr-model-line"><p class="sr-note">${esc(d.note)}</p>${d.offered ? btn("download", j.state === "failed" ? "Try again" : "Download") : ""}</div>`;
  }
  const drafterText = (j) => `${j.checking != null ? "Checking and preparing DFlash 2" : dlText(j).replace(/ [\d.,]+ of [\d.,]+ GB/, ` DFlash 2 · ${fmt((j.done || 0) / 1e6)} of ${fmt((j.total || 0) / 1e6)} MB`)}. MTP is used until it is ready.`;
  function refreshDrafter() { const box = $("sr-drafter"); if (box) box.innerHTML = drafterHtml(); }
  let drafterPolling = false;
  async function pollDrafter() {
    if (drafterPolling) return;
    drafterPolling = true;
    try {
      for (;;) {
        await wait(1000);
        let j;
        try { j = (await api("sumorun/download")).drafter || {}; } catch (e) { continue; }
        if (st && st.drafter) st.drafter.job = j;
        if (j.state === "downloading") {
          const bar = $("sr-df-bar"), txt = $("sr-df-text");
          if (bar) { bar.style.width = `${pctOf(j.done, j.total)}%`; txt.textContent = drafterText(j); } else refreshDrafter();
          continue;
        }
        await loadState();
        refreshDrafter();
        if (j.state !== "done") $("sr-foot-msg").textContent = "";
        if (j.state === "failed") toast("error", "DFlash 2 could not be downloaded", `${String(j.error).replace(/\.$/, "")}. MTP is used.`, 9000);
        if (j.state !== "done" || !st || st.values.drafting !== "dflash2") return;
        while (["reading", "generating"].includes(((lastM || {}).live || {}).state)) await wait(1000);      // an answer is never cut off
        if (!restarting && st.pending_restart.length) { openDrawer(false); restart(true); }
        return;
      }
    } finally { drafterPolling = false; }
  }
  async function drafterAction(act) {
    try {
      const r = await api(`sumorun/drafter/${act}`, {});
      if (st && st.drafter) st.drafter.job = r.drafter;
    } catch (e) { toast("error", act === "cancel" ? "Cancel failed" : "Download failed", e.message, 7000); return; }
    refreshDrafter();
    pollDrafter();
  }
  // The model picker: a dropdown like Context length, one title per model family and each build's numbers
  // inline under it, holding the models on this PC (prepared, or all files found); under it, every model, a row each,
  // with Installed Yes/No and Download (its tip: the Hugging Face address of each file it downloads). Download runs in
  // the background while the server keeps running, with its progress and Cancel; when it is done the
  // model moves into the dropdown, and Use this model prepares it the first time like every other model.
  function modelsSection() {
    const all = ((st && st.models) || []).slice();
    if (!all.length) return "";
    const mem = (m) => m.memory_gb || m.prepared_gb;
    const famName = (m) => m.family_title || m.title;
    const famInfo = (m) => [m.maker, m.size].filter(Boolean).join(" · ");
    const families = (list) => {
      const fams = [];
      for (const m of list.slice().sort((a, b) => mem(a) - mem(b) || a.download_gb - b.download_gb)) {
        const key = m.family || "qwen4";
        let f = fams.find((x) => x.key === key);
        if (!f) fams.push((f = {key, head: m, list: []}));
        f.list.push(m);
      }
      return fams.sort((a, b) => mem(a.list[0]) - mem(b.list[0]));
    };
    const here = all.filter((m) => m.current || m.prepared || m.on_disk);
    const opt = (m) => `<option value="${esc(m.id)}"${m.current ? ` selected data-now` : ""}>${esc(m.build_title || m.build)} · card ${gib(m.card_gib, 0)} · memory ${gib(mem(m), 0)}${m.uncensored ? " · uncensored" : ""}${m.beta ? " · beta" : ""}${m.current ? ` · ${inMemory() ? "loaded" : "selected"}` : m.prepared ? "" : " · prepares first"}</option>`;
    const group = (f) => `<optgroup label="${esc([famName(f.head), famInfo(f.head)].filter(Boolean).join(" · "))}">${f.list.map(opt).join("")}</optgroup>`;
    const dl = (st && st.download) || {}, busy = dl.state === "downloading";
    const row = (m) => {
      const inst = here.includes(m), mine = busy && dl.id === m.id;
      const btn = inst ? `<button class="st-btn st-btn--danger sr-model-btn" type="button" data-remove="${esc(m.id)}"${busy ? " disabled" : ""}>Remove</button>` : mine ? `<button class="st-btn st-btn--secondary sr-model-btn" type="button" data-cancel="1">Cancel</button>`
        : `<button class="st-btn st-btn--secondary sr-model-btn" type="button" data-download="${esc(m.id)}"${busy ? " disabled" : ""} title="${esc((m.urls || []).join("\n"))}">${all.some((x) => x.newer === m.id) ? "Update" : "Download"}</button>`;
      const [, build, from] = /^(.*?)(\s*\([^()]*\))?$/.exec(m.build_title || m.build);
      const info = (m.known_issues || []).length ? infoBtn(`model:${m.id}`, m.build_title || m.build) : "";
      const tied = (t) => info ? esc(t).replace(/\S+$/, (w) => `<span class="sr-tied">${w}${m.beta ? `<span class="sr-tag">Beta</span>` : ""}${info}</span>`) : esc(t);      // the i stays on the last word's line
      const now = m.current ? ` <span class="sr-tag sr-now">${inMemory() ? "Loaded" : "Selected"}</span>` : "";
      return `<tr class="sr-build${m.current && inMemory() ? " on" : ""}"${m.current ? " data-now" : ""}><td>${from ? `${esc(build)}<span class="muted">${tied(from)}</span>` : tied(build)}${now}</td><td>${gib(m.card_gib, 0)}</td><td>${gib(mem(m), 0)}</td><td>${gib(inst ? m.download_gb : m.need_gb ?? m.download_gb)}</td>
        <td>${inst ? "Yes" : "No"}</td><td class="sr-btn-cell">${btn}</td></tr>` + (mine ? `<tr class="sr-dl"><td colspan="6">
        <div class="st-progress"><div class="st-progress__bar" id="sr-dl-bar" style="width:${pctOf(dl.done, dl.total)}%"></div></div>
        <span class="muted" id="sr-dl-text">${esc(dlText(dl))}</span></td></tr>` : "");
    };
    const list = `<h4 class="sr-model-head">Models</h4>
      <table class="sr-cost sr-models"><thead><tr><th>Model</th><th>Card</th><th>Memory</th><th>Download</th><th>Installed</th><th></th></tr></thead>
      <tbody>${families(all).map((f) => `<tr class="sr-fam"><th colspan="6" scope="colgroup"><b>${esc(famName(f.head))}</b><span class="muted">${esc(famInfo(f.head))}</span></th></tr>${f.list.map(row).join("")}`).join("")}${((st && st.models_later) || []).map((m) => `<tr><td colspan="4">${ext(m.hf, `${m.title} ${m.build_title}`)}</td><td colspan="2" class="muted">Comes with a SumoServe update</td></tr>`).join("")}</tbody></table>
      <p class="sr-note">Card: graphics memory required. Memory: card and PC memory combined. Download: total size, or the remaining size for a model not yet on this computer.</p>`;
    const folder = (id, label, value, hint, note) => `<div class="sr-row sr-model-pick"><label for="${id}">${label}</label>
      <div class="sr-model-line"><input class="st-input" id="${id}" type="text" value="${esc(value)}" placeholder="${esc(hint)}" spellcheck="false"${busy ? " disabled" : ""}>
        <button class="st-btn st-btn--secondary sr-model-btn" type="button" data-browse="${id}"${busy ? " disabled" : ""}>Browse...</button></div>
      <p class="sr-note">${note}</p></div>`;
    const folders = folder("sr-dir", "Download folder", ((st && st.folders) || {}).download || "", "", "New models go here, with the copy SumoServe prepares. Models already on this computer stay where they are.") +
      folder("sr-mine", "Connect model files you already have", "", st && st.system === "Windows" ? "D:\\Models" : "~/Models", "Choose their folder. SumoServe finds the models in it and leaves the files in place.");
    return `<div id="sr-g-models"><div class="sr-row sr-model-pick"><label for="sr-model">Model</label>
      <div class="sr-model-line"><select class="st-input" id="sr-model"${here.length ? "" : " disabled"}>${families(here).map(group).join("") || "<option>No models connected</option>"}</select>
        <button class="st-btn st-btn--primary sr-model-btn" type="button" id="sr-model-use" hidden>Use this model</button>
        <button class="st-btn st-btn--secondary sr-model-btn" type="button" id="sr-model-check" data-verify="1"${here.length ? "" : " hidden"}>Check files</button></div></div>${list}${folders}</div>`;
  }
  const dlText = (d) => d.checking != null ? `Checking the file · ${fmt(d.checking)}%` : `Downloading ${fmt((d.done || 0) / 1e9, 1)} of ${fmt((d.total || 0) / 1e9, 1)} GB${d.bps ? ` · ${fmt(d.bps / 1e6, 0)} MB/s` : ""}`;
  const inMemory = () => !!lastM && !offline && !restarting && (lastM.live || {}).state !== "unloaded" && (lastM.engine || {}).loaded !== false;
  function markLoaded() {         // in place: an open dropdown and an unsaved pick stay as they are
    const on = inMemory(), row = document.querySelector(".sr-models tr[data-now]"), opt = document.querySelector("#sr-model option[data-now]");
    if (!row || row.classList.contains("on") === on) return;
    row.classList.toggle("on", on);
    row.querySelector(".sr-now").textContent = on ? "Loaded" : "Selected";
    if (opt) opt.textContent = opt.textContent.replace(/(loaded|selected)$/, on ? "loaded" : "selected");
  }
  function refreshModels() {
    const box = $("sr-g-models");
    if (!box) return;
    box.outerHTML = modelsSection();
    pickChanged();
  }
  let polling = false;
  async function pollDownload() {
    if (polling) return;
    polling = true;
    try {
      for (;;) {
        await wait(1000);
        let d;
        try { d = (await api("sumorun/download")).download || {}; } catch (e) { continue; }
        if (st) st.download = d;
        renderNoModel();
        if (d.state === "downloading") {
          const bar = $("sr-dl-bar"), txt = $("sr-dl-text");
          if (bar) bar.style.width = `${pctOf(d.done, d.total)}%`;
          if (txt) txt.textContent = dlText(d);
          continue;
        }
        if (d.state === "done" && noModel()) { followSetup("Connecting the model", d.title); return; }
        if (d.state === "done") toast("success", "Downloaded", `${d.title} is ready. Select it in Model to use it.`, 6000);
        if (d.state === "failed") toast("error", "Download failed", d.error, 9000);
        await loadState();
        refreshModels();
        return;
      }
    } finally { polling = false; }
  }
  async function downloadAction(id) {
    try {
      const r = id ? await api("sumorun/models/download", {id}) : await api("sumorun/models/cancel", {});
      if (st) st.download = r.download;
    } catch (e) {
      toast("error", id ? "Download failed" : "Cancel failed", e.message, 7000);
      return;
    }
    refreshModels();
    renderNoModel();
    pollDownload();
  }
  async function browseAction(id) {
    try {
      const r = await api("sumorun/pick-folder", {start: $(id).value, title: id === "sr-dir" ? "Download models to this folder" : "Select the folder that contains the model files"});
      if (r.path) { $(id).value = r.path; await folderAction(id); }
    } catch (e) {
      toast("error", "Folder not opened", `${e.message} Enter the folder path instead.`, 7000);
    }
  }
  async function folderAction(id) {
    const path = $(id).value.trim();
    if (!path) return;
    try {
      if (id === "sr-dir") {
        st.folders = (await api("sumorun/models/folder", {path})).folders;
        toast("success", "Download folder", `New models go to ${st.folders.download}.`, 5000);
      } else {
        const r = await api("sumorun/models/connect", {path});
        if (r.restarting) { followSetup("Connecting the model", r.found[0]); return; }
        toast("success", "Connected", `${r.found.join(", ")}. Select it in Model to use it.`, 7000);
      }
    } catch (e) {
      toast("error", id === "sr-dir" ? "Folder not changed" : "Not connected", e.message, 9000);
      return;
    }
    await loadState();
    refreshModels();
  }
  async function removeAction(id) {
    const m = ((st && st.models) || []).find((x) => x.id === id);
    if (!m) return;
    const then = m.current ? st.next_model ? ` It is the model in use: SumoServe goes on with ${st.next_model}.` : " It is the model in use, and no other model is ready on this computer: SumoServe goes on without one." : "";
    if (!(await askConfirm(`${m.build_title || m.build}: its files and prepared folder will be deleted from this computer.${then}`, "Remove",
      {title: `Remove ${m.title}?`}))) return;
    try {
      const r = (await api("sumorun/models/remove", {id})).removed || {};
      if (r.restarting) { followSetup("Removing the model", `${m.title} ${m.build_title}`); return; }
      toast("success", "Removed", `${r.title} was removed from this computer. ${fmt(r.freed_gb || 0, 1)} GB freed.`, 6000);
    } catch (e) {
      toast("error", "Remove failed", e.message, 7000);
    }
    await loadState();
    refreshModels();
  }
  function pickChanged() {
    const sel = $("sr-model"), m = sel && st.models.find((x) => x.id === sel.value);
    if (!m) return;
    $("sr-model-use").hidden = !!m.current;
    $("sr-model-use").dataset.use = m.id;
    $("sr-model-check").hidden = !m.current;
  }
  async function modelAction(id) {
    const m = st.models.find((x) => (id ? x.id === id : x.current));
    if (!m) return;
    const name = `${m.title} ${m.build_title}`;
    const fetches = id && !m.prepared && !m.on_disk;
    const words = id ? `Switch to ${name}?${fetches ? ` It downloads up to ${gib(m.download_gb)} first.` : ""}` : "Check the model files?";
    if (!(await askConfirm(words, id ? "Switch" : "Check"))) return;
    const title = id ? noModel() ? "Connecting the model" : "Switching the model" : "Checking the model files";
    openDrawer(false);
    overlay(title, "stop", id ? name : m.build_title, 8);
    try {
      await api(id ? "sumorun/models/use" : "sumorun/models/verify", id ? {id} : {});
    } catch (e) {
      $("sr-overlay").hidden = true;
      toast("error", id ? "Model switch failed" : "Model check failed", e.message, 7000);
      return;
    }
    followSetup(title, id ? name : m.build_title);
  }
  async function followSetup(title, name) {
    openDrawer(false);
    overlay(title, "stop", name, 8);
    const t0 = Date.now();
    while (Date.now() - t0 < 60000) { if (!(await healthNow())) break; await wait(500); }
    // the app serves its setup page on this port while it works: show it (it comes back here when ready)
    while (Date.now() - t0 < 240000) {
      try { if ((await fetch("./", {cache: "no-store"})).ok) break; } catch (e) { /* not up yet */ }
      await wait(700);
    }
    location.reload();
  }
  function buildDrawer() {
    if (!st) return;
    $("sr-nav").innerHTML = st.groups.map((g, i) => `<button class="sr-chip" type="button" data-g="${esc(g.id)}" aria-current="${i === 0}">${esc(g.label)}</button>`).join("");
    $("sr-form").innerHTML = st.groups.map((g) => {
      const rows = st.schema.filter((s) => s.group === g.id).map((s) => {
        const v = s.key in draft ? draft[s.key] : st.values[s.key];
        const tag = s.restart ? "" : `<span class="sr-tag">applies now</span>`;
        // The start at sign-in: off for a reason other than the switch (the system's own settings, another copy) says so
        const sw = s.key === "start_with_windows" && st.start_with_windows;
        const why = sw && !sw.on && sw.reason !== "off"
          ? `<p class="sr-note" id="sr-why-start">Off: ${esc(sw.reason)}.${/test data folder/.test(sw.reason) ? "" : ` ${esc(sw.fix || "Turn it on to resolve this.")}`}</p>` : "";
        const drafting = s.key === "drafting";       // DFlash 2 is listed only where it can run
        const shown = drafting ? {...s, choices: s.choices.filter(([x]) => x !== "dflash2" || (st.drafter || {}).offered || v === x)} : s;
        const more = drafting ? `<div class="sr-drafter" id="sr-drafter">${drafterHtml()}</div>` : "";
        return `<div class="sr-row" data-k="${esc(s.key)}"><label for="sr-in-${esc(s.key)}">${esc(s.label)}${infoBtn(s.key, s.label)}${tag}</label>${inputFor(shown, v)}${why}${more}</div>`;
      }).join("");
      return `<section class="sr-group" id="sr-g-${esc(g.id)}"><h3>${esc(g.label)}</h3><p>${esc(g.help)}</p>${rows}${g.id === "model" ? modelsSection() : ""}</section>`;
    }).join("") + (st.model && st.model.prepared ? `<section class="sr-group"><h3>Files</h3><p>Model storage locations.</p>
        <div class="sr-paths">${[st.model.files.shard1, st.model.files.shard2, st.model.prepared.trunk].filter(Boolean).map(esc).join("<br>")}</div></section>` : "");
    markDirty();
  }
  function readInput(s) {
    const el = $(`sr-in-${s.key}`);
    if (s.kind === "bool") return el.getAttribute("aria-checked") === "true";
    const t = el.value.trim();
    if (s.kind === "choice") { const c = s.choices.find(([x]) => String(x) === t); return c ? c[0] : t; }
    if (s.kind === "int" || s.kind === "number") return t === "" ? null : Number(t);
    return t;
  }
  function markDirty() {
    if (!st) return;
    let need = false, n = 0;
    for (const s of st.schema) {
      const row = document.querySelector(`.sr-row[data-k="${s.key}"]`);
      if (!row) continue;
      const v = readInput(s), cur = st.values[s.key];
      const dirty = JSON.stringify(v ?? null) !== JSON.stringify(cur ?? null) && !(s.kind === "secret" && v === cur);
      row.dataset.dirty = String(dirty);
      if (dirty) { draft[s.key] = v; n++; if (s.restart) need = true; } else delete draft[s.key];
    }
    $("sr-save").disabled = !n;
    $("sr-save").textContent = need ? "Save and restart server" : "Save";
    $("sr-foot-msg").textContent = !n ? "No changes." : `${n} change${n > 1 ? "s" : ""}${need ? ": the server restarts to use them (about a minute)" : ""}.`;
    refreshDrafter();
  }
  $("sr-form").addEventListener("input", markDirty);
  $("sr-form").addEventListener("change", (e) => {
    if (e.target.id === "sr-model") pickChanged();
    else if (e.target.id === "sr-dir" || e.target.id === "sr-mine") folderAction(e.target.id);
    else markDirty();
  });
  $("sr-form").addEventListener("click", (e) => {
    const mb = e.target.closest(".sr-model-btn");
    if (mb && mb.dataset.drafter) { drafterAction(mb.dataset.drafter); return; }
    if (mb && mb.dataset.browse) { browseAction(mb.dataset.browse); return; }
    if (mb && mb.dataset.remove) { removeAction(mb.dataset.remove); return; }
    if (mb && (mb.dataset.download || mb.dataset.cancel)) { downloadAction(mb.dataset.download || ""); return; }
    if (mb) { modelAction(mb.dataset.verify ? "" : mb.dataset.use || ""); return; }
    const t = e.target.closest(".st-toggle");
    if (t) { t.setAttribute("aria-checked", String(t.getAttribute("aria-checked") !== "true")); markDirty(); }
  });
  $("sr-nav").addEventListener("click", (e) => {
    const b = e.target.closest(".sr-chip");
    if (!b) return;
    document.querySelectorAll(".sr-chip").forEach((x) => x.setAttribute("aria-current", String(x === b)));
    $(`sr-g-${b.dataset.g}`).scrollIntoView({block: "start"});
  });
  function openDrawer(on) {
    if (on && !st) return;
    if (on) { draft = {}; buildDrawer(); }
    $("sr-drawer").dataset.open = String(!!on);
    $("sr-drawer").setAttribute("aria-hidden", String(!on));
    $("sr-scrim").hidden = !on;
    if (!on) hideTip();
  }
  $("sr-settings-btn").onclick = () => openDrawer(true);
  $("sr-open-settings").onclick = () => openDrawer(true);
  $("sr-drawer-close").onclick = () => openDrawer(false);
  $("sr-cancel").onclick = () => openDrawer(false);
  $("sr-scrim").onclick = () => openDrawer(false);
  $("sr-save").onclick = () => saveAndMaybeRestart({...draft}, false);

  async function saveAndMaybeRestart(changes, fromMonitor) {
    document.querySelectorAll(".sr-row[data-error]").forEach((r) => { r.removeAttribute("data-error"); r.querySelector(".sr-err")?.remove(); });
    let res;
    try {
      res = await api("sumorun/settings", {set: changes});
    } catch (e) {
      const k = Object.keys(changes).find((key) => (schemaOf(key) || {}).label && e.message.startsWith(schemaOf(key).label));
      const row = k && document.querySelector(`.sr-row[data-k="${k}"]`);
      if (row && !fromMonitor) { row.dataset.error = "1"; row.insertAdjacentHTML("beforeend", `<div class="sr-err">${esc(e.message)}</div>`); }
      toast("error", "Could not save", e.message, 7000);
      return;
    }
    engineDraft = {};
    draft = {};
    await loadState();
    const fetching = ((res.drafter || {}).job || {}).state;
    if (fetching === "downloading" || (fetching === "failed" && changes.drafting === "dflash2")) {      // one restart, when DFlash 2 is here
      openDrawer(true);
      $("sr-foot-msg").textContent = "Saved. The server restarts when DFlash 2 is ready.";
      pollDrafter();
      return;
    }
    openDrawer(false);
    if (res.restart) restart(true);
    else toast("success", "Saved", res.changed.length ? `${res.changed.map((k) => (schemaOf(k) || {label: k}).label).join(", ")} applied.` : "Nothing changed.", 3500);
  }

  // ------------------------------------------------------------------ restart with progress, and the server gone
  const STEPS = [["save", "Settings saved"], ["stop", "Stopping the server"], ["start", "Starting the server"],
                 ["load", "Loading the model"], ["ready", "Ready"]];
  function overlay(title, at, detail, pct) {
    $("sr-overlay").hidden = false;
    $("sr-ov-title").textContent = title;
    const idx = STEPS.findIndex(([k]) => k === at);
    $("sr-steps").innerHTML = STEPS.map(([k, t], i) => `<li data-s="${at === "fail" ? (i === 0 ? "done" : "") : i < idx ? "done" : i === idx ? (k === "ready" ? "done" : "now") : ""}">${esc(t)}</li>`).join("");
    $("sr-ov-detail").textContent = detail || "";
    const prog = $("sr-ov-prog");
    if (pct == null) prog.dataset.indeterminate = ""; else delete prog.dataset.indeterminate;
    $("sr-ov-bar").style.width = `${pct == null ? 35 : pct}%`;
  }
  async function healthNow(base = "") {
    try {
      const r = await fetch(`${base}health`, {cache: "no-store"});
      return r.ok ? await r.json() : null;
    } catch (e) { return null; }
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

  async function restart(saved) {
    if (restarting) return;
    restarting = true;
    renderPending();
    const newPort = st && st.values.port, oldPort = Number(location.port || 80);
    const base = newPort && Number(newPort) !== oldPort ? `${location.protocol}//${location.hostname}:${newPort}/` : "";
    overlay("Restarting SumoServe", "stop", "Restarting with the saved settings.", 8);
    try {
      await api("sumorun/restart", {});
    } catch (e) {
      restarting = false;
      $("sr-overlay").hidden = true;
      toast("error", "Restart failed", e.message, 7000);
      return;
    }
    const t0 = Date.now();
    // 1. wait until the old server is gone
    while (Date.now() - t0 < 60000) {
      if (!(await healthNow())) break;
      await wait(500);
    }
    // 2. until the new one answers
    overlay("Restarting SumoServe", "start", "Starting the server.", 30);
    let h = null;
    while (Date.now() - t0 < 240000) {
      h = base ? await healthAt(base) : await healthNow();
      if (h) break;
      await wait(700);
    }
    if (!h) return failRestart("The server did not restart within 4 minutes.");
    if (base) { location.href = base; return; }
    // 3. until the model is loaded (the app loads it at once when "Load the model when SumoServe starts" is on)
    const expect = Number(localStorage.getItem(LOAD_KEY)) || 60;
    const tl = Date.now();
    while (!h.loaded && st && st.values.load_on_start && Date.now() - tl < 600000) {
      const s = (Date.now() - tl) / 1000;
      overlay("Restarting SumoServe", "load", `Loading ${h.model || "the model"} · ${fmt(s)} s (last time ${fmt(expect)} s)`, Math.min(95, 35 + (60 * s) / expect));
      await wait(1000);
      h = (await healthNow()) || h;
    }
    if (h.loaded) localStorage.setItem(LOAD_KEY, String(Math.round((Date.now() - tl) / 1000)));
    overlay("SumoServe is ready", "ready", h.loaded ? `${h.model} is loaded.` : "The model loads with the next message.", 100);
    await loadState();
    await wait(1100);
    lastOk = Date.now();                       // the polls paused while it restarted: not a server that went away
    restarting = false;
    $("sr-overlay").hidden = true;
    renderPending();
  }
  async function healthAt(base) {
    try { await fetch(`${base}health`, {mode: "no-cors", cache: "no-store"}); return {loaded: false}; } catch (e) { return null; }
  }
  function failRestart(msg) {
    overlay("SumoServe did not restart", "fail", `${msg} Open SumoServe to try again.`, 0);
    lastOk = Date.now();
    restarting = false;
  }

  function setOffline(on) {
    if (restarting || on === offline) return;
    if (on && up.app && up.app.state === "waiting") { installing(up.app); return; }     // it ended to install the update
    offline = on;
    if (on) {
      $("sr-overlay").hidden = false;
      $("sr-ov-title").textContent = "SumoServe is not running";
      $("sr-steps").innerHTML = "";
      $("sr-ov-detail").textContent = "SumoServe was stopped or the computer restarted. Open SumoServe again. This page reconnects automatically.";
      $("sr-ov-prog").dataset.indeterminate = "";
      $("sr-dot").dataset.s = "down";
      $("sr-state").textContent = "Not running";
    } else {
      $("sr-overlay").hidden = true;
      loadState();
    }
  }
  function unreachable(n) { if (n >= 3) setOffline(true); }

  // ------------------------------------------------------------------ About
  const CHECK = `<button class="st-btn st-btn--secondary" id="sr-check" type="button">Check now</button><span class="muted small" id="sr-checked" role="status"></span>`;
  function renderChecked() {
    if (!$("sr-check")) return;
    $("sr-check").disabled = checking;
    if ($("sr-checked").textContent !== checked) $("sr-checked").textContent = checked;
  }
  $("sr-about-facts").addEventListener("click", async (e) => {
    if (!e.target.closest("#sr-check") || checking) return;
    checking = true;
    checked = "Checking for updates";
    renderChecked();
    try {
      const r = await api("sumorun/updates/check", {});
      checked = r.answer;
      tell(r);
    } catch (err) { checked = err.message; }
    checking = false;
    renderChecked();
  });
  function renderAbout() {
    if (!st) return;
    const files = st.model.files || {};
    $("sr-about-facts").innerHTML = [
      ["Version", st.version], ["Model", st.model.title ? `${st.model.title} (${st.model.quant}, ${st.model.license})` : "–"],
      ["Context compression", (level(st.values.compression) || {}).label || "–"],
      ["Model file", files.shard1 || "–"],
    ].map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}${k === "Version" && st.updates.by_hand ? CHECK : ""}</dd>`).join("");
    renderChecked();
  }

  try {
    const typed = sessionStorage.getItem(TYPED_KEY);
    sessionStorage.removeItem(TYPED_KEY);
    if (typed && !$("input").value) { $("input").value = typed; $("input").dispatchEvent(new Event("input", {bubbles: true})); }
  } catch (e) { /* nothing kept */ }
  loadState();
  return {metrics, unreachable, restart, openDrawer, noModel, state: () => st};
})();
window.SumoServe = SumoServe;

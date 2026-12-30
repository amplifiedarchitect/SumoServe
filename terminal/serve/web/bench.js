// serve/web/bench.js - SumoServe's Benchmark tab: one standard test, the same on every PC, run on the
// model and the settings the server runs now; each run is kept (POST sumorun/bench/save, the data folder) and the
// history under it opens any run again. Every step is one request through the normal API, and its numbers are the
// server's own record of that request (GET /metrics, what the Monitor's Recent requests show), found by its token
// counts. Uses app.js's helpers ($, esc, fmt, kfmt, ctxfmt, gb, toast, headers, health) and SumoServe.state().
// Copyright Efficiency Solutions LLC. PolyForm Shield License 1.0.0 (see sumorun/LICENSE.md).
"use strict";

const SumoBench = (() => {
  const VERSION = 1;
  // The standard workload, version 1. The text is made from a fixed word list and seed, so every PC reads the same
  // tokens on the same model; a line unique to the run starts each long prompt, so nothing is reused from the cache.
  const VOCAB = ("river stone light window garden market winter harbor engine paper silver forest morning signal bridge " +
    "station letter mountain valley copper island lantern orchard meadow thunder candle compass ladder canvas furnace " +
    "village quarry granite marble ribbon pocket cabinet theater museum tunnel highway airport factory library chapter " +
    "number measure balance pattern history weather journey promise question answer reason picture shadow mirror " +
    "planet ocean desert canyon glacier volcano prairie lagoon harvest season minute evening shelter blanket kettle " +
    "basket bottle needle thread button saddle anchor rudder sail cargo ticket counter bakery butcher tailor painter " +
    "farmer sailor miner doctor teacher student builder driver keeper walker runner singer reader writer clerk guard " +
    "quiet bright narrow heavy gentle sudden careful honest silent golden wooden frozen distant hidden broken ancient " +
    "carries follows finds keeps opens closes builds paints counts measures watches answers remembers crosses gathers " +
    "under above beside behind across through toward around between without before after during inside outside").split(" ");
  const SHORT = "Write a short story of about 300 words about a lighthouse keeper who finds a message in a bottle.";
  const READ_TOKENS = 8192, LONG_TOKENS = 32768;   // the long prompts' sizes in this model's own tokens
  let runs = [];
  let shown = null;               // the run in the result card
  let busy = null;                // {abort, step}
  let loaded = false;
  let own = new Set();            // the server's record ids of this run's own requests

  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const num = (x, d = 0) => (x == null || !Number.isFinite(x) ? "–" : fmt(x, d));
  const secs = (s) => (s == null || !Number.isFinite(s) ? "–" : s < 60 ? `${fmt(s, s < 10 ? 2 : 1)} s` : `${fmt(s / 60, 1)} min`);

  function words(n, seed) {
    let x = seed >>> 0;
    const out = [];
    for (let i = 0; i < n; i++) {
      x = (Math.imul(x, 1664525) + 1013904223) >>> 0;
      let w = VOCAB[(x >>> 12) % VOCAB.length];
      if (i % 14 === 0) w = w[0].toUpperCase() + w.slice(1);
      out.push(i % 14 === 13 ? `${w}.` : w);
    }
    return out.join(" ");
  }

  // the picture: 7 red circles and 4 blue squares on white, drawn the same every time (1024 x 768)
  function picture() {
    const c = document.createElement("canvas");
    c.width = 1024; c.height = 768;
    const g = c.getContext("2d");
    g.fillStyle = "#ffffff"; g.fillRect(0, 0, 1024, 768);
    g.fillStyle = "#d62828";
    for (const [x, y] of [[150, 160], [420, 120], [760, 190], [260, 430], [560, 380], [860, 520], [430, 640]]) {
      g.beginPath(); g.arc(x, y, 62, 0, Math.PI * 2); g.fill();
    }
    g.fillStyle = "#1d4ed8";
    for (const [x, y] of [[60, 560], [640, 560], [880, 60], [120, 300]]) g.fillRect(x, y, 90, 90);
    return c.toDataURL("image/png");
  }

  // ------------------------------------------------------------------ one request and its record
  async function ask(content, maxTokens, signal) {
    const t0 = Date.now() / 1000;
    const r = await fetch("v1/chat/completions", {method: "POST", headers: headers(true), signal,
      body: JSON.stringify({model: health.model, messages: [{role: "user", content}], stream: false,
                            max_tokens: maxTokens, temperature: 0, reasoning_effort: "none"})});
    let b = {};
    try { b = await r.json(); } catch (e) { /* empty */ }
    if (!r.ok) throw new Error((b.error || {}).message || `HTTP ${r.status}`);
    const u = b.usage || {};
    const answer = String((((b.choices || [])[0] || {}).message || {}).content || "").trim();
    const found = await recordFor(t0, u);
    return {answer, usage: u, wall_s: Date.now() / 1000 - t0, ...found};
  }
  async function recordFor(t0, u) {
    for (let i = 0; i < 12; i++) {
      try {
        const m = await (await fetch("metrics?requests=all", {headers: headers()})).json();
        const list = (m.requests || []).filter((x) => x.time >= t0 - 2 && !own.has(x.id));
        const hit = list.find((x) => x.prompt_tokens === u.prompt_tokens && x.output_tokens === u.completion_tokens)
          || list.find((x) => x.output_tokens === u.completion_tokens) || null;
        if (hit) { own.add(hit.id); return {rec: hit, others: list.filter((x) => x !== hit && x.time >= t0).length}; }
      } catch (e) { /* the next try */ }
      await wait(300);
    }
    return {rec: null, others: 0};
  }
  function stepResult(key, label, res, extra = {}) {
    const r = res.rec || {}, u = res.usage || {};
    const prompt = r.prompt_tokens ?? u.prompt_tokens ?? null;
    const read = prompt == null ? null : Math.max(0, prompt - (r.reused || 0));
    return {key, label, prompt_tokens: prompt, read_tokens: read, reused: r.reused ?? null,
            output_tokens: r.output_tokens ?? u.completion_tokens ?? null,
            reading_tps: read > 0 && r.prompt_ms > 0 ? read / (r.prompt_ms / 1000) : null,
            writing_tps: r.decode_tok_s ?? null,
            first_token_s: r.first_engine_token_s ?? (r.prompt_ms != null ? r.prompt_ms / 1000 : null),
            duration_s: r.duration_s ?? res.wall_s,
            drafts: r.drafts_offered ? r.drafts_accepted / r.drafts_offered : null,
            others: res.others, recorded: !!res.rec, ...extra};
  }

  // ------------------------------------------------------------------ the run
  function snapshot() {
    const st = SumoServe.state() || {};
    const run = st.running && Object.keys(st.running).length ? st.running : (st.values || {});
    const settings = (st.schema || []).filter((s) => s.kind !== "secret" && s.key in run).map((s) => {
      const v = run[s.key], c = (s.choices || []).find(([x]) => String(x) === String(v));
      return {key: s.key, group: s.group, label: s.label, value: v,
              text: c ? c[1] : s.kind === "bool" ? (v ? "On" : "Off") : String(v ?? "–")};
    });
    const cur = (st.models || []).find((m) => m.current) || {};
    return {st, run, settings, model: {id: cur.id || null, title: cur.title || health.model, build: cur.build_title || cur.build || "",
            family: cur.family_title || ""}};
  }
  // Loads the model (the first request waits for it) and measures this model's tokens per word of the test text, so
  // the long prompts are 8K and 32K of its own tokens on every model (tokenizers differ: 1.3 to 7 tokens a word).
  async function calibrate(sig) {
    const a = await ask("Reply with OK.", 4, sig);
    const b = await ask(`${words(400, 3)}\n\nReply with OK.`, 4, sig);
    const p0 = a.usage.prompt_tokens || 0, p1 = b.usage.prompt_tokens || 0;
    return {base: p0, perWord: p1 > p0 ? (p1 - p0) / 400 : 1.3};
  }
  const wordsFor = (cal, tokens) => Math.max(50, Math.round((tokens - cal.base - 40) / cal.perWord));
  function plan(snap, cal) {
    const ctx = Number(health.max_context || snap.run.context_length || 0);
    const vision = snap.run.vision !== false && health.images !== false;
    const nonce = () => `Run ${Date.now().toString(36)}. Read the text below.\n\n`;
    const fits = (t) => ctx >= t + 1024;
    return [
      {key: "short", label: "Short answer", run: async (sig) => stepResult("short", "Short answer", await ask(SHORT, 400, sig))},
      fits(READ_TOKENS) ? {key: "read8k", label: "Reading 8K tokens", run: async (sig) => stepResult("read8k", "Reading 8K tokens",
        await ask(`${nonce()}${words(wordsFor(cal, READ_TOKENS), 8)}\n\nWhat is the first word of the text? One word.`, 8, sig))}
        : {key: "read8k", label: "Reading 8K tokens", skip: `the context is ${ctxfmt(ctx)}`},
      fits(LONG_TOKENS) ? {key: "long32k", label: "Long context: 32K tokens", run: async (sig) => stepResult("long32k", "Long context: 32K tokens",
        await ask(`${nonce()}${words(wordsFor(cal, LONG_TOKENS), 32)}\n\nSummarize the text above in three sentences.`, 128, sig))}
        : {key: "long32k", label: "Long context: 32K tokens", skip: `the context is ${ctxfmt(ctx)}, it needs over 32K`},
      vision ? {key: "picture", label: "Picture", run: async (sig) => {
        const res = await ask([{type: "text", text: "How many red circles are in this picture? Answer with one number."},
                               {type: "image_url", image_url: {url: picture()}}], 512, sig);   // room for a model that always thinks first
        return stepResult("picture", "Picture", res, {answer: res.answer.slice(0, 40), right: /(^|\D)7(\D|$)|seven/i.test(res.answer)});
      }} : {key: "picture", label: "Picture", skip: "Read pictures is off"},
    ];
  }
  async function start() {
    if (busy) { busy.abort.abort(); return; }
    const snap = snapshot();
    let pcInfo = {};
    try {
      const m = await (await fetch("metrics", {headers: headers()})).json();
      const hs = m.hardware_static || {}, hw = m.hardware || {};
      pcInfo = {gpu: hs.gpu_name || null, gpu_gb: hw.gpu_mem_total ? hw.gpu_mem_total / 1073741824 : null,
                cpu: hs.cpu_name || null, threads: hs.threads || hs.cores || null, ram_gb: hw.ram_total ? hw.ram_total / 1073741824 : null};
    } catch (e) { /* the run still counts */ }
    busy = {abort: new AbortController()};
    own = new Set();
    paintBusy(true);
    $("sb-failed").hidden = true;
    const out = [];
    let steps = [];
    const began = Date.now();
    const clock = () => { const s = Math.floor((Date.now() - began) / 1000); $("sb-step-n").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
    let ticking = 0;
    const loading = (on) => { clearInterval(ticking); $("sb-bar").parentElement.toggleAttribute("data-indeterminate", on); };
    try {
      $("sb-step").textContent = "Loading the model. This can take a few minutes.";
      loading(true);
      clock();
      ticking = setInterval(clock, 1000);
      const cal = await calibrate(busy.abort.signal);
      loading(false);
      steps = plan(snap, cal);
      const todo = steps.filter((s) => s.run);
      for (let i = 0; i < todo.length; i++) {
        const s = todo[i];
        $("sb-step").textContent = s.label;
        $("sb-step-n").textContent = `${i + 1} of ${todo.length}`;
        $("sb-bar").style.width = `${(100 * (i + 1)) / (todo.length + 1)}%`;
        out.push(await s.run(busy.abort.signal));
      }
    } catch (e) {
      const stopped = e.name === "AbortError";
      busy = null;
      loading(false);
      paintBusy(false);
      if (stopped) toast("info", "Benchmark stopped", "Nothing was saved.", 6000);
      $("sb-failed").hidden = stopped;                       // it stays until the next run: a person may look much later
      $("sb-failed-why").textContent = stopped ? "" : e.message;
      return;
    }
    for (const s of steps.filter((x) => x.skip)) out.push({key: s.key, label: s.label, skipped: s.skip});
    const by = Object.fromEntries(out.map((s) => [s.key, s]));
    const run = {version: VERSION, time: Date.now() / 1000, app: snap.st.version || null, model: snap.model, pc: pcInfo,
      settings: snap.settings, steps: out,
      summary: {writing_tps: by.short?.writing_tps ?? null, first_token_s: by.short?.first_token_s ?? null,
                reading_tps: by.read8k?.reading_tps ?? null, long_reading_tps: by.long32k?.reading_tps ?? null,
                long_writing_tps: by.long32k?.writing_tps ?? null, picture_s: by.picture?.duration_s ?? null,
                picture_right: by.picture?.right ?? null,
                context_length: snap.run.context_length ?? null, compression: (snap.settings.find((x) => x.key === "compression") || {}).text || null}};
    $("sb-bar").style.width = "100%";
    try {
      const r = await fetch("sumorun/bench/save", {method: "POST", headers: headers(true), body: JSON.stringify(run)});
      const b = await r.json();
      if (!r.ok) throw new Error((b.error || {}).message || `HTTP ${r.status}`);
      runs.unshift(b.run);
      shown = b.run;
    } catch (e) {
      shown = run;
      toast("error", "Could not save the run", e.message, 6000);
    }
    busy = null;
    paintBusy(false);
    paint();
  }

  // ------------------------------------------------------------------ the page
  function paintBusy(on) {
    $("sb-progress").hidden = !on;
    $("sb-run").innerHTML = on ? `<svg class="st-icon st-icon--sm"><use href="web/sprite.svg#i-stop"/></svg>Stop`
                               : `<svg class="st-icon st-icon--sm"><use href="web/sprite.svg#i-gauge"/></svg>Run benchmark`;
    $("sb-run").classList.toggle("st-btn--primary", !on);
    $("sb-run").classList.toggle("st-btn--secondary", on);
    $("sb-dot").dataset.s = on ? "busy" : "idle";
    if (!on) $("sb-bar").style.width = "0%";
  }
  function paintNow() {
    const snap = snapshot(), s = (k) => (snap.settings.find((x) => x.key === k) || {}).text || "–";
    $("sb-facts").innerHTML = [["Model", [snap.model.title, snap.model.build].filter(Boolean).join(" · ") || "–"],
      ["Context", s("context_length")], ["Compression", s("compression")], ["Drafting", s("drafting")],
      ["Read pictures", s("vision")]].map(([k, v]) => `<div><dt>${esc(k)}</dt><dd title="${esc(v)}">${esc(v)}</dd></div>`).join("");
  }
  const TILES = [
    ["writing_tps", "Writing", "tok/s", (v) => num(v, 1)], ["reading_tps", "Reading 8K", "tok/s", (v) => num(v)],
    ["first_token_s", "First token", "", secs], ["long_reading_tps", "Reading 32K", "tok/s", (v) => num(v)],
    ["long_writing_tps", "Writing at 32K", "tok/s", (v) => num(v, 1)], ["picture_s", "Picture", "", secs],
  ];
  function paint() {
    $("sb-count").textContent = runs.length ? `${runs.length} run${runs.length > 1 ? "s" : ""}` : "";
    $("sb-history-body").innerHTML = !runs.length ? `<tr><td colspan="8" class="muted">No runs yet</td></tr>` : runs.map((r) => {
      const s = r.summary || {}, when = new Date(r.time * 1000);
      return `<tr data-id="${esc(r.id)}" class="${shown && shown.id === r.id ? "on" : ""}"><td>${esc(when.toLocaleDateString([], {month: "short", day: "numeric"}))} ${esc(when.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}))}</td>
        <td>${esc([r.model?.title, r.model?.build].filter(Boolean).join(" · "))}</td><td>${s.context_length ? esc(ctxfmt(s.context_length)) : "–"}</td><td>${esc(s.compression || "–")}</td>
        <td class="num">${num(s.reading_tps)}</td><td class="num">${num(s.writing_tps, 1)}</td><td class="num">${secs(s.first_token_s)}</td><td class="num">${secs(s.picture_s)}</td></tr>`;
    }).join("");
    $("sb-result").hidden = !shown;
    if (!shown) return;
    const r = shown, s = r.summary || {}, when = new Date(r.time * 1000);
    $("sb-result-title").textContent = [r.model?.title, r.model?.build].filter(Boolean).join(" · ") || "Result";
    $("sb-result-when").textContent = when.toLocaleString([], {month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"});
    $("sb-tiles").innerHTML = TILES.map(([k, label, unit, f]) => `<div class="st-card sr-kpi"><span class="sr-k">${esc(label)}</span>
      <span class="sr-kpi__v"><span>${esc(f(s[k]))}</span><small>${esc(f(s[k]) === "–" ? "" : unit)}</small></span>
      <span class="sr-kpi__s">${k === "picture_s" && s.picture_right != null ? (s.picture_right ? "counted right" : "counted wrong") : "&nbsp;"}</span></div>`).join("");
    $("sb-steps-body").innerHTML = (r.steps || []).map((x) => x.skipped
      ? `<tr><td>${esc(x.label)}</td><td colspan="6" class="muted sb-skip">Skipped: ${esc(x.skipped)}</td></tr>`
      : `<tr><td>${esc(x.label)}${x.others ? ` <span class="muted small">(${x.others} other request${x.others > 1 ? "s" : ""} ran too)</span>` : ""}</td>
        <td>${num(x.prompt_tokens)}</td><td>${num(x.output_tokens)}</td><td>${num(x.reading_tps)}</td><td>${num(x.writing_tps, 1)}</td>
        <td>${secs(x.first_token_s)}</td><td>${secs(x.duration_s)}</td></tr>`).join("");
    const pc = r.pc || {};
    // the settings that change speed (the Model and Memory groups); every setting is kept in the run
    $("sb-settings").innerHTML = [
      ...(r.settings || []).filter((x) => !x.group || x.group === "model" || x.group === "memory").map((x) => [x.label, x.text]),
      ["Graphics card", pc.gpu ? `${pc.gpu}${pc.gpu_gb ? ` · ${fmt(pc.gpu_gb, 0)} GB` : ""}` : "–"],
      ["Processor", pc.cpu ? `${pc.cpu}${pc.threads ? ` · ${pc.threads} threads` : ""}` : "–"],
      ["RAM", pc.ram_gb ? `${fmt(pc.ram_gb, 0)} GB` : "–"], ["SumoServe", r.app || "–"],
    ].map(([k, v]) => `<div><dt>${esc(k)}</dt><dd title="${esc(v)}">${esc(v)}</dd></div>`).join("");
  }
  async function load() {
    try {
      const r = await fetch("sumorun/bench", {headers: headers()});
      if (r.status === 404) { $("tab-btn-bench").hidden = true; return; }
      runs = ((await r.json()).runs) || [];
      if (!shown && runs.length) shown = runs[0];
      loaded = true;
    } catch (e) { /* shown empty */ }
    paint();
  }
  $("sb-run").addEventListener("click", start);
  $("sb-history-body").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (!tr) return;
    shown = runs.find((r) => r.id === tr.dataset.id) || shown;
    paint();
    $("sb-result").scrollIntoView({block: "start", behavior: "smooth"});
  });
  function show() {
    paintNow();
    if (!loaded) load(); else paint();
  }
  if (location.hash === "#bench") setTimeout(() => (typeof showTab === "function" ? showTab("bench") : show()), 0);
  return {show, now: paintNow};
})();
window.SumoBench = SumoBench;

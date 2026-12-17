// One recipe: ingredients scaled to the chosen number of portions, tick boxes, steps, timers taken
// from the step text, and the cooking view (one step at a time, large text). The screen is kept
// on while the page is open, where the browser allows it (needs https, e.g. tailscale serve).
(function () {
  const id = Number(location.pathname.split("/")[2]);
  const TICKS = `ruokalista.ticks.${id}`, PORTIONS = `ruokalista.portions.${id}`, COOK_ITEMS = "ruokalista.cookItems";
  let V, R, portions, HOL = [];
  let ticks = JSON.parse(sessionStorage.getItem(TICKS) || '{"items":[],"steps":[]}');
  let cookAt = 0;

  const saveTicks = () => sessionStorage.setItem(TICKS, JSON.stringify(ticks));
  const factor = () => (R && R.portions ? portions / R.portions : 1);

  // ---------------- amounts ----------------
  const FRACTIONS = [[0.25, "¼"], [1 / 3, "⅓"], [0.5, "½"], [2 / 3, "⅔"], [0.75, "¾"]];
  /** The recipe's own amount as written; a scaled amount rounded to something you can measure. */
  function amountText(x, scaled) {
    if (x == null) return "";
    if (!scaled) return L.num(x);
    if (x >= 100) return L.num(Math.round(x / 5) * 5, 0);
    if (x >= 10) return L.num(Math.round(x), 0);
    const whole = Math.floor(x), frac = x - whole;
    for (const [v, s] of FRACTIONS) if (Math.abs(frac - v) < 0.04) return (whole ? whole + " " : "") + s;
    if (frac > 0.96) return String(whole + 1);
    if (frac < 0.04 && whole) return String(whole);
    return L.num(x, x < 1 ? 2 : 1);
  }

  // ---------------- timers ----------------
  // "20 min", "1,5 h", "10–15 minuuttia", "1 tunti", "45 minutes" (a range uses its first number)
  const TIMER_RE = /(\d+(?:[.,]\d+)?)(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?\s*(minuuttia|minuutin|minuutti|minutes?|mins?|min|tuntia|tunnin|tunti|hours?|hrs?|h)(?![\p{L}])/giu;
  function timersIn(step) {
    const find = (text) => [...(text || "").matchAll(TIMER_RE)].map((m) => {
      const n = parseFloat(m[1].replace(",", "."));
      const sec = Math.round(/^(h|t)/i.test(m[2]) ? n * 3600 : n * 60);
      return { sec, text: m[0] };
    }).filter((t) => t.sec > 0 && t.sec <= 24 * 3600);
    const main = L.main === "fi" ? step.text_fi : step.text_en;
    const found = find(main);
    return found.length ? found : find(L.main === "fi" ? step.text_en : step.text_fi);
  }

  // The timers live on the server: they go on when the page is closed, every device sees them, and
  // ntfy rings the phones when one runs out. This page beeps too, for those that run out while it's open.
  const POLL_MS = 15000;
  let running = [];                 // from the server: {id, name_fi, name_en, total, end_at, sent}
  let skew = 0;                     // server clock − this device's clock, ms
  const alarms = new Map();         // id → interval of a timer ringing here
  const quiet = new Set();          // ran out before this page saw it: shown, not rung
  let seen = new Set();
  let audio = null, tick = null, poll = null;
  const leftOf = (t) => (t.end_at * 1000 - (Date.now() + skew)) / 1000;
  const clock = (s) => { s = Math.max(0, Math.round(s)); const m = Math.floor(s / 60);
    return m >= 60 ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}` : `${m}:${String(s % 60).padStart(2, "0")}`; };

  function beep() {
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      for (let i = 0; i < 3; i++) {
        const o = audio.createOscillator(), g = audio.createGain();
        o.frequency.value = 880; o.connect(g); g.connect(audio.destination);
        const t0 = audio.currentTime + i * 0.35;
        g.gain.setValueAtTime(0.3, t0); g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.3);
        o.start(t0); o.stop(t0 + 0.3);
      }
    } catch { /* no sound available */ }
    navigator.vibrate?.([300, 150, 300, 150, 300]);
  }

  function takeTimers(d) {
    skew = d.now * 1000 - Date.now();
    running = d.timers;
    const ids = new Set(running.map((t) => t.id));
    for (const t of running) if (!seen.has(t.id) && leftOf(t) <= 0) quiet.add(t.id);
    seen = ids;
    for (const [tid, a] of alarms) if (!ids.has(tid)) { clearInterval(a); alarms.delete(tid); }   // closed elsewhere
    if (running.length && !tick) tick = setInterval(drawTimers, 500);
    drawTimers();
  }

  async function loadTimers() {
    try { takeTimers(await api.get("/api/timers")); } catch { /* offline: keep what we have */ }
  }

  async function startTimer(sec, name) {
    try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); audio.resume(); } catch { /* ignore */ }
    const recipe = R ? [R.name_fi || R.name_en, R.name_en || R.name_fi] : ["", ""];
    try {
      takeTimers(await api.post("/api/timers/start", { seconds: sec, recipe_id: id,
        name_fi: `${recipe[0]} · ${name[0]}`, name_en: `${recipe[1]} · ${name[1]}`,
        click: `${location.origin}/recipes/${id}` }));
    } catch (e) { toast(e.message, true); }
  }

  async function closeTimer(t) {
    clearInterval(alarms.get(t.id)); alarms.delete(t.id);
    running = running.filter((x) => x.id !== t.id);
    drawTimers();
    try { takeTimers(await api.post("/api/timers/dismiss", { id: t.id })); } catch (e) { toast(e.message, true); }
  }

  function drawTimers() {
    const box = $("timers");
    for (const t of running) {
      if (leftOf(t) > 0 || quiet.has(t.id) || alarms.has(t.id)) continue;
      beep(); toast(L.both("timer_done"));
      alarms.set(t.id, setInterval(beep, 4000));   // keeps ringing until closed
    }
    box.replaceChildren(...running.map((t) => {
      const left = leftOf(t), done = left <= 0;
      return h("div", { class: "timer" + (done ? " done" : "") + (done && quiet.has(t.id) ? " old" : "") },
        h(t.recipe_id && t.recipe_id !== id ? "a" : "span", { class: "tname", href: t.recipe_id && t.recipe_id !== id ? `/recipes/${t.recipe_id}` : null },
          L.bi(t.name_fi, t.name_en, { inline: true })),
        h("b", { class: "tleft" }, done ? L.t("timer_done", { inline: true }) : clock(left)),
        h("button", { type: "button", class: "small icon", "aria-label": L.both("close"), onclick: () => closeTimer(t) }, "✕"));
    }));
    if (!running.length) { clearInterval(tick); tick = null; }
  }

  function timerButtons(step, n) {
    return timersIn(step).map((t) => h("button", { type: "button", class: "small timer-btn",
      onclick: (e) => { e.stopPropagation(); startTimer(t.sec, [`Vaihe ${n} · ${t.text}`, `Step ${n} · ${t.text}`]); } },
    "⏱ ", t.text));
  }

  // ---------------- keep the screen on ----------------
  let lock = null;
  async function keepAwake() {
    if (!("wakeLock" in navigator) || document.visibilityState !== "visible" || lock) return;
    try {
      lock = await navigator.wakeLock.request("screen");
      $("wake").hidden = false;
      lock.addEventListener("release", () => { lock = null; $("wake").hidden = true; });
    } catch { /* not allowed, e.g. plain http or battery saver */ }
  }

  // ---------------- drawing ----------------
  function renderItems(ul) {
    const f = factor(), scaled = Math.abs(f - 1) > 1e-9;
    if (!R.items.length) { ul.replaceChildren(h("li", { class: "muted" }, L.t("no_items"))); return; }
    const amountOf = (it) => [amountText(it.amount == null ? null : it.amount * f, scaled), it.unit ? unitText(V, it.unit) : ""].filter(Boolean).join(" ");
    // an ingredient and the lines that can replace it are one line: "Piimä tai Viili" (one tick box, the first line's)
    const rows = [];
    R.items.forEach((it, i) => {
      const prev = rows[rows.length - 1];
      if (it.alt && prev && !prev.heading) prev.alts.push(it); else rows.push({ ...it, i, alts: [] });
    });
    const OR = "\u0001";                       // marks "tai" / "or" in the text, drawn smaller
    const orMarked = (s) => {
      const frag = document.createDocumentFragment();
      s.split(OR).forEach((p, k) => frag.append(k % 2 ? h("span", { class: "or" }, p) : p));
      return frag;
    };
    ul.replaceChildren(...rows.map((it) => {
      if (it.heading) return h("li", { class: "heading" }, h("h3", {}, L.bi(it.note_fi, it.note_en)));
      const i = it.i;
      const done = ticks.items.includes(i);
      const box = h("input", { type: "checkbox", checked: done, onchange: () => {
        ticks.items = box.checked ? [...ticks.items, i] : ticks.items.filter((x) => x !== i);
        saveTicks(); renderItems($("items")); renderItems($("cookItems"));
      } });
      const amt = amountOf(it);
      // the options' own amounts only when they differ: "Vaniljauute tai 2 tl vaniljasokeri"
      const names = (lang, word) => [it, ...it.alts].map((x, k) => {
        const name = (lang === "fi" ? x.name_fi || x.name_en : x.name_en || x.name_fi) || "";
        const own = k && amountOf(x) !== amt ? amountOf(x) + " " : "";
        return (k ? ` ${OR}${word}${OR} ` : "") + own + name;
      }).join("");
      const notes = (lang) => [it, ...it.alts].map((x, k) => {
        const n = lang === "fi" ? x.note_fi : x.note_en;
        return n && k ? `${lang === "fi" ? x.name_fi : x.name_en || x.name_fi}: ${n}` : n;
      }).filter(Boolean).join(" · ");
      return h("li", { class: "item" + (done ? " done" : "") + (it.alts.length ? " options" : "") },
        h("label", {}, box,
          h("span", { class: "amt" }, amt),
          h("span", { class: "what" },
            L.bi(names("fi", "tai"), names("en", "or"), { hl: orMarked }),
            notes("fi") || notes("en") ? L.bi(notes("fi"), notes("en"), { cls: "note" }) : null),
          [it, ...it.alts].some((x) => x.perishable) ? h("span", { class: "fresh", title: L.both("perishable") }, "⏳") : null));
    }));
  }

  function renderSteps() {
    const ol = $("steps");
    if (!R.steps.length) { ol.replaceChildren(h("li", { class: "muted" }, L.t("no_steps"))); return; }
    ol.replaceChildren(...R.steps.map((s, i) => {
      const done = ticks.steps.includes(i);
      return h("li", { class: "step" + (done ? " done" : ""), tabindex: 0, role: "checkbox", "aria-checked": String(done),
        onclick: () => toggleStep(i),
        onkeydown: (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggleStep(i); } } },
      L.bi(s.text_fi, s.text_en, { tag: "div" }),
      h("div", { class: "row" }, timerButtons(s, i + 1)));
    }));
  }

  function toggleStep(i) {
    ticks.steps = ticks.steps.includes(i) ? ticks.steps.filter((x) => x !== i) : [...ticks.steps, i];
    saveTicks(); renderSteps();
  }

  const fiDate = (iso) => { const d = new Date(iso + "T12:00:00"); return `${d.getDate()}.${d.getMonth() + 1}.${d.getFullYear()}`; };
  const enDate = (iso) => new Date(iso + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

  function render() {
    document.title = `${L.text(R.name_fi, R.name_en)} · Ruokalista`;
    $("name").replaceChildren(L.bi(R.name_fi, R.name_en));
    const star = $("star");
    star.textContent = R.favourite ? "★" : "☆";
    star.classList.toggle("on", R.favourite);
    star.setAttribute("aria-pressed", String(R.favourite));
    star.setAttribute("aria-label", L.both("favourite"));
    star.title = L.both("favourite");
    const meal = ["food", "breakfast"].includes(R.category);   // leftovers matter only for meals
    const time = (key, min) => (min ? h("span", { class: "badge" }, L.t(key, { inline: true }), ` ${min} min`) : null);
    $("badges").replaceChildren(...[
      h("span", { class: "badge" }, label(V, "categories", R.category, { inline: true })),
      R.category === "food" && R.dish !== "complete" ? h("span", { class: "badge dish" }, label(V, "dishes", R.dish, { inline: true })) : null,
      R.category === "food" && R.day_type !== "either" ? h("span", { class: "badge" }, label(V, "day_types", R.day_type, { inline: true })) : null,
      R.season !== "any" ? h("span", { class: "badge" }, label(V, "seasons", R.season, { inline: true })) : null,
      R.main_ingredient ? h("span", { class: "badge" }, label(V, "main_ingredients", R.main_ingredient, { inline: true })) : null,
      R.perishable ? h("span", { class: "badge fresh" }, "⏳ ", L.t("perishable", { inline: true })) : null,
      R.not_for_kids ? h("span", { class: "badge kids" }, L.t("not_for_kids", { inline: true })) : null,
      R.special ? h("span", { class: "badge special" }, "✦ ", L.t("special", { inline: true })) : null,
      time("prep", R.prep_min), time("cooking_time", R.cook_min),
      meal ? h("span", { class: "badge" }, L.bi(`Säilyy ${R.keeps_days} pv`, `Keeps ${R.keeps_days} days`, { inline: true })) : null,
      meal && R.reheats ? h("span", { class: "badge" }, "↻ ", L.t("reheats", { inline: true })) : null,
      ...Object.entries(R.holidays || {}).map(([k, mode]) => {
        const x = HOL.find((y) => y.key === k);
        return x ? h("span", { class: "badge hol" }, "✶ ", L.bi(x.fi, x.en, { inline: true }), " · ",
          L.t(mode === "always" ? "hol_always" : "hol_sometimes", { inline: true })) : null;
      }),
      R.history?.length ? h("span", { class: "badge", title: R.history.slice(0, 12).map((d) => L.text(fiDate(d), enDate(d))).join(", ") },
        "✓ ", L.bi(`Tehty ${R.history.length} ${R.history.length === 1 ? "kerran" : "kertaa"}, viimeksi ${fiDate(R.history[0])}`,
          `Cooked ${R.history.length === 1 ? "once" : R.history.length + " times"}, last ${enDate(R.history[0])}`, { inline: true })) : null,
      R.cook_ahead ? h("span", { class: "badge" }, L.bi(`Tehdään ${R.cook_ahead} pv etukäteen`, `Made ${R.cook_ahead} day${R.cook_ahead > 1 ? "s" : ""} ahead`, { inline: true })) : null,
      R.order_days && (R.order_fi || R.order_en) ? h("span", { class: "badge" }, "📞 ", L.bi(R.order_fi, R.order_en, { inline: true }),
        ` (${R.order_days} ${L.tt("days_before")})`) : null,
    ].filter(Boolean));
    const desc = $("desc");
    desc.hidden = !R.desc_fi && !R.desc_en;
    desc.replaceChildren(L.bi(R.desc_fi, R.desc_en, { tag: "span" }));
    $("editLink").href = `/recipes/${R.id}/edit`;
    $("portions").value = portions;
    renderItems($("items"));
    renderItems($("cookItems"));
    renderSteps();
    drawPhotos();
    $("notesPanel").hidden = !R.notes;
    $("notes").textContent = R.notes;
    const src = $("source");
    src.hidden = !R.source_url;
    if (R.source_url) src.replaceChildren(L.t("source", { inline: true }), ": ",
      h("a", { href: R.source_url, target: "_blank", rel: "noopener noreferrer" }, (() => {
        try { return new URL(R.source_url).hostname; } catch { return R.source_url; }
      })()));
    if (!$("cook").hidden) renderCook();
    drawTimers();
  }

  function setPortions(p) {
    p = Math.min(100, Math.max(0.5, Math.round(p * 2) / 2));
    if (!Number.isFinite(p)) return;
    portions = p;
    sessionStorage.setItem(PORTIONS, String(p));
    $("portions").value = p;
    renderItems($("items"));
    renderItems($("cookItems"));
  }

  // ---------------- our own photos ----------------
  /** The phone's photo made smaller before sending: about 1600 px on the long side, JPEG. */
  async function shrink(file) {
    let src = await createImageBitmap(file, { imageOrientation: "from-image" }).catch(() => null);
    if (!src) {
      src = new Image();
      src.src = URL.createObjectURL(file);
      await src.decode();
    }
    const w = src.width || src.naturalWidth, hh = src.height || src.naturalHeight;
    const k = Math.min(1, 1600 / Math.max(w, hh));
    const c = document.createElement("canvas");
    c.width = Math.round(w * k);
    c.height = Math.round(hh * k);
    c.getContext("2d").drawImage(src, 0, 0, c.width, c.height);
    return new Promise((ok, fail) => c.toBlob((b) => (b ? ok(b) : fail(new Error("JPEG"))), "image/jpeg", 0.82));
  }

  async function upload(file) {
    if (!file) return;
    toast(L.both("photo_saving"));
    try {
      const blob = await shrink(file);
      const taken = new Date().toLocaleDateString("sv-SE");        // today, YYYY-MM-DD
      const r = await fetch(`/api/photos/upload?recipe=${R.id}&taken=${taken}`, { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || "HTTP " + r.status);
      R.photos = d.photos;
      drawPhotos();
      toast(L.both("photo_saved"));
    } catch (e) { toast(e.message, true); }
  }

  async function photoAction(url, body) {
    try { R.photos = (await api.post(url, body)).photos; drawPhotos(); } catch (e) { toast(e.message, true); }
  }

  function drawPhotos() {
    const photos = R.photos || [];
    const cover = photos.find((p) => p.cover);
    $("hero").hidden = !cover;
    if (cover) $("hero").src = cover.url;
    $("photosPanel").hidden = false;
    const day = (iso) => new Date(iso + "T12:00:00").toLocaleDateString(L.main === "fi" ? "fi-FI" : "en-GB", { day: "numeric", month: "short", year: "numeric" });
    $("gallery").replaceChildren(...(photos.length ? photos.map((p) => h("figure", { class: "photo" + (p.cover ? " cover" : "") },
      h("a", { href: p.url, target: "_blank", rel: "noopener" }, h("img", { src: p.url, alt: L.text(R.name_fi, R.name_en), loading: "lazy" })),
      h("figcaption", {}, h("span", { class: "muted" }, day(p.taken)),
        p.cover ? h("span", { class: "badge" }, "★ ", L.t("cover", { inline: true }))
          : h("button", { type: "button", class: "small ghost", onclick: () => photoAction("/api/photos/cover", { id: p.id }) }, L.t("make_cover", { inline: true })),
        h("button", { type: "button", class: "small ghost danger icon", "aria-label": L.both("delete"), title: L.both("delete"),
          onclick: () => { if (confirm(L.both("delete_photo_q"))) photoAction("/api/photos/delete", { id: p.id }); } }, "✕"))))
      : [h("p", { class: "muted" }, L.t("no_photos"))]));
  }

  // ---------------- cooking view ----------------
  function renderCook() {
    const n = R.steps.length;
    const box = $("cookStep");
    $("cookStepNo").replaceChildren(L.t("step", { inline: true }), ` ${Math.min(cookAt + 1, n)} / ${n}`);
    if (!n) { box.replaceChildren(h("p", {}, L.t("no_steps"))); $("cookItems").hidden = false; }
    else {
      const s = R.steps[cookAt];
      box.replaceChildren(L.bi(s.text_fi, s.text_en, { tag: "div" }));
      $("cookTimers").replaceChildren(...timerButtons(s, cookAt + 1));
    }
    $("prevBtn").disabled = cookAt === 0;
    $("nextBtn").replaceChildren(...(cookAt >= n - 1 ? [L.t("done", { inline: true })] : [L.t("next", { inline: true }), " →"]));
  }

  function openCook(open) {
    $("cook").hidden = !open;
    document.body.classList.toggle("cooking", open);
    if (open) {
      cookAt = Math.min(cookAt, Math.max(0, R.steps.length - 1));
      renderCook();
      $("nextBtn").focus();
      keepAwake();
    } else $("cookBtn").focus();
  }

  function go(d) {
    if (d > 0 && cookAt >= R.steps.length - 1) { ticks.steps = R.steps.map((_, i) => i); saveTicks(); renderSteps(); openCook(false); return; }
    if (d > 0 && !ticks.steps.includes(cookAt)) { ticks.steps.push(cookAt); saveTicks(); renderSteps(); }
    cookAt = Math.min(Math.max(0, cookAt + d), R.steps.length - 1);
    renderCook();
  }

  // ---------------- start ----------------
  async function load() {
    try {
      [V, R] = await Promise.all([vocab(), api.get(`/api/recipe?id=${id}`)]);
      if (Object.keys(R.holidays || {}).length) HOL = (await api.get("/api/holidays").catch(() => ({ holidays: [] }))).holidays;
    } catch (e) {
      $("main").replaceChildren(h("p", { class: "empty" }, L.t("not_found")), h("p", { class: "empty muted" }, e.message));
      return;
    }
    // opened from the menu: the amount it says ("cook ×1.25"), else what was chosen here last
    const fromMenu = Number(new URLSearchParams(location.search).get("scale"));
    portions = fromMenu > 0 && fromMenu <= 20 ? Math.round(R.portions * fromMenu * 100) / 100
      : Number(sessionStorage.getItem(PORTIONS)) || R.portions;
    showOffline($("main"));
    render();
    keepAwake();
    if (location.hash === "#cook") openCook(true);
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("less").onclick = () => setPortions(portions - 1);
    $("more").onclick = () => setPortions(portions + 1);
    $("portions").addEventListener("change", (e) => setPortions(Number(String(e.target.value).replace(",", "."))));
    $("resetTicks").onclick = () => { ticks = { items: [], steps: [] }; saveTicks(); render(); };
    $("star").onclick = async () => {
      try { R.favourite = (await api.post("/api/recipes/favourite", { id: R.id, favourite: !R.favourite })).favourite; render(); }
      catch (e) { toast(e.message, true); }
    };
    $("cookBtn").onclick = () => openCook(true);
    document.querySelectorAll(".photo-btn").forEach((b) => { b.onclick = () => $("camera").click(); });
    $("pickPhoto").onclick = () => $("library").click();
    for (const id of ["camera", "library"]) $(id).addEventListener("change", (e) => { upload(e.target.files[0]); e.target.value = ""; });
    $("cookStop").onclick = () => openCook(false);
    $("prevBtn").onclick = () => go(-1);
    $("nextBtn").onclick = () => go(1);
    // the ingredients are open while cooking, unless closed on this device
    const showCookItems = (show) => {
      $("cookItems").hidden = !show;
      $("cookIngBtn").setAttribute("aria-expanded", String(show));
    };
    showCookItems(localStorage.getItem(COOK_ITEMS) !== "0");
    $("cookIngBtn").onclick = () => {
      const show = $("cookItems").hidden;
      showCookItems(show);
      localStorage.setItem(COOK_ITEMS, show ? "1" : "0");
    };
    document.addEventListener("keydown", (e) => {
      if ($("cook").hidden) return;
      if (e.key === "Escape") openCook(false);
      else if (e.key === "ArrowRight") go(1);
      else if (e.key === "ArrowLeft") go(-1);
    });
    document.addEventListener("visibilitychange", () => {
      keepAwake();
      if (document.visibilityState === "visible") loadTimers();   // back from the lock screen: catch up
    });
    // timers started on another phone show up here too
    poll = setInterval(() => { if (document.visibilityState === "visible") loadTimers(); }, POLL_MS);
    L.onChange(() => { if (R) render(); });
    loadTimers();
    load();
  });
})();

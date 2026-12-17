// Recipe editor: Finnish and English side by side, ingredient lines picked from the dictionary
// with a search in both languages (new ingredients can be added on the spot), headings, steps.
// In the order a recipe is written: what it is, ingredients, steps, then what the weekly menu needs
// (the main ingredient guessed from the ingredients). Everything typed is kept as a draft on this
// device, so going to another page (or the phone closing the app) loses nothing.
(function () {
  const m = location.pathname.match(/^\/recipes\/(\d+)\/edit$/);
  const recipeId = m ? Number(m[1]) : null;
  const DRAFT = "ruokalista.recipeDraft." + (recipeId || "new");
  const DRAFT_DAYS = 14;
  let V, ING = new Map();          // ingredient id -> ingredient
  let HOL = [];                    // holidays with their own food
  let rec = { category: "food", dish: "complete", day_type: "either", season: "any", main_ingredient: "" };
  let items = [], steps = [];      // the lines being edited
  let dirty = false, ready = false, draftTimer = null;
  let mainByHand = false;          // the main ingredient was chosen, not guessed

  const touch = () => {
    dirty = true;
    if (!ready) return;
    autoMain();
    clearTimeout(draftTimer);
    draftTimer = setTimeout(keepDraft, 400);
  };
  const val = (id) => $(id).value;

  // ---------------- draft: kept on this device until saved or discarded ----------------
  const TEXT_FIELDS = ["name_fi", "name_en", "desc_fi", "desc_en", "source_url", "notes", "portions", "keeps_days",
    "prep_min", "cook_min", "cook_ahead", "order_days", "order_fi", "order_en"];
  const CHECKS = ["reheats", "not_for_kids", "special", "favourite"];
  function keepDraft() {
    const fields = {};
    for (const k of TEXT_FIELDS) fields[k] = val(k);
    for (const k of CHECKS) fields[k] = $(k).checked;
    try {
      localStorage.setItem(DRAFT, JSON.stringify({ t: Date.now(), updated: rec.updated || null, mainByHand,
        rec: { ...rec, ...fields }, items, steps }));
    } catch { /* storage full or off: the page still works */ }
  }
  function takeDraft() {
    try {
      const d = JSON.parse(localStorage.getItem(DRAFT) || "null");
      // too old, or the recipe was saved elsewhere since: not used
      if (!d || Date.now() - d.t > DRAFT_DAYS * 864e5 || (recipeId && d.updated !== (rec.updated || null))) return null;
      return d;
    } catch { return null; }
  }
  const dropDraft = () => { clearTimeout(draftTimer); localStorage.removeItem(DRAFT); };

  // ---------------- main ingredient: guessed from the ingredients until chosen by hand ----------------
  // the first meat or fish line decides; checked in this order, so "jauheliha" is minced, not beef
  const MAIN_RULES = [
    ["game", /hirv|poro|peura|riista|villisi|moose|reindeer|venison|\belk\b|wild boar/],
    ["minced", /jauhelih|minced|ground (beef|meat|pork)/],
    ["sausage", /makkar|nakki|sausage|chorizo|frankfurter|wiener/],
    ["seafood", /katkarap|simpuk|rapu|ayriai|mustekal|kalmari|shrimp|prawn|mussel|crab|squid|lobster/],
    ["chicken", /kana|broiler|kalkkun|chicken|turkey/],
    ["beef", /nauta|naudan|harka|vasikk|beef|veal|steak/],
    ["pork", /sika|sian|porsa|possu|kassler|pekoni|kinkku|pork|bacon|ham\b/],
    ["fish", /kala|lohi|turska|silak|muikku|tonnik|seiti|kirjolohi|salmon|fish|\bcod\b|tuna|herring|trout/],
  ];
  const MEATY = new Set(["meat", "fish", "deli", "frozen", "canned"]);
  function guessMain() {
    const lines = items.filter((r) => !r.heading && ING.get(r.ingredient_id));
    for (const r of lines) {
      const g = ING.get(r.ingredient_id);
      if (!MEATY.has(g.section)) continue;
      const name = fold(`${g.name_fi} ${g.name_en}`);
      const hit = MAIN_RULES.find(([, re]) => re.test(name));
      if (hit) return hit[0];
    }
    if (lines.length >= 3 && !lines.some((r) => ["meat", "fish"].includes(ING.get(r.ingredient_id).section))) return "vegetarian";
    return "";
  }
  function autoMain() {
    if (mainByHand || rec.category !== "food") return;
    const g = guessMain();
    if (g !== rec.main_ingredient) { rec.main_ingredient = g; drawMain(); }
  }
  function drawMain() {
    $("main_ingredient").replaceChildren(...V.main_ingredients.filter((x) => x.key).map((x) => {
      const on = rec.main_ingredient === x.key;
      return h("button", { type: "button", class: "who" + (on ? " on" : ""), role: "radio", "aria-checked": String(on),
        onclick: () => { rec.main_ingredient = on ? "" : x.key; mainByHand = true; touch(); drawMain(); } },
      L.text(x.fi, x.en));
    }));
    const guessed = !mainByHand && rec.main_ingredient;
    $("mainHint").replaceChildren(L.t(guessed ? "main_guessed" : rec.main_ingredient ? "main_hint" : "main_pick"));
  }

  // ---------------- choice buttons (category, day type, season) ----------------
  function seg(id, list, key) {
    $(id).replaceChildren(...list.map((x) => h("button", { type: "button", role: "radio", "aria-checked": String(rec[key] === x.key),
      class: rec[key] === x.key ? "on" : "",
      onclick: () => { rec[key] = x.key; touch(); segs(); } }, L.bi(x.fi, x.en, { inline: true }))));
  }
  function segs() {
    seg("category", V.categories, "category");
    seg("dish", V.dishes, "dish");
    seg("day_type", V.day_types, "day_type");
    seg("season", V.seasons, "season");
    // planning details only for the categories they apply to
    document.querySelectorAll("[data-for]").forEach((el) => { el.hidden = !el.dataset.for.split(" ").includes(rec.category); });
    $("planPanel").hidden = !["food", "breakfast"].includes(rec.category);
    drawHolidays();
  }

  // ---------------- holidays: always / sometimes ----------------
  function drawHolidays() {
    rec.holidays = rec.holidays || {};
    const modes = [{ key: "", fi: "–", en: "–" }, { key: "always", fi: "Aina", en: "Always" }, { key: "sometimes", fi: "Joskus", en: "Sometimes" }];
    const shown = HOL.filter((x) => x.active || rec.holidays[x.key]);
    $("holidays").replaceChildren(...shown.map((x) => h("div", { class: "hol-row" + (rec.holidays[x.key] ? " on" : "") },
      L.bi(x.fi, x.en, { inline: true }),
      h("div", { class: "seg", role: "radiogroup", "aria-label": L.text(x.fi, x.en) }, modes.map((m) => {
        const on = (rec.holidays[x.key] || "") === m.key;
        return h("button", { type: "button", role: "radio", "aria-checked": String(on), class: on ? "on" : "",
          onclick: () => { if (m.key) rec.holidays[x.key] = m.key; else delete rec.holidays[x.key]; touch(); drawHolidays(); } },
        L.bi(m.fi, m.en, { inline: true }));
      })))));
  }

  const both = (x) => (L.main === "fi" ? `${x.fi} / ${x.en}` : `${x.en} / ${x.fi}`);
  const ingName = (g) => (g ? [L.text(g.name_fi, g.name_en), L.main === "fi" ? g.name_en : g.name_fi].filter((s, i, a) => s && a.indexOf(s) === i).join(" / ") : "");

  // ---------------- ingredient picker ----------------
  function picker(row, onPicked) {
    const input = h("input", { type: "text", class: "pick", value: ingName(ING.get(row.ingredient_id)) || row.search || "",
      placeholder: L.both("choose_ingredient"), "aria-autocomplete": "list", role: "combobox", "aria-expanded": "false" });
    const missing = () => input.classList.toggle("missing", !row.ingredient_id && !!input.value.trim());
    missing();
    const list = h("ul", { class: "picklist", role: "listbox", hidden: true });
    let options = [], at = 0;

    function show() {
      const q = input.value;
      const scored = [];
      for (const g of ING.values()) {
        if (V.by.sections[g.section]?.food === false) continue;       // diapers aren't ingredients
        const s = matchScore(q, [g.name_fi, g.name_en]);
        if (s) scored.push([s, g]);
      }
      scored.sort((a, b) => b[0] - a[0] || fold(L.text(a[1].name_fi, a[1].name_en)).localeCompare(fold(L.text(b[1].name_fi, b[1].name_en)), L.main));
      const hl = highlighter(q);
      options = scored.slice(0, 8).map(([, g]) => ({ g, el: h("li", { role: "option" },
        L.bi(g.name_fi, g.name_en, { inline: true, hl }), g.perishable ? h("span", { class: "fresh" }, " ⏳") : null) }));
      if (q.trim() && !scored.some(([s, g]) => fold(g.name_fi) === fold(q) || fold(g.name_en) === fold(q))) {
        options.push({ add: q.trim(), el: h("li", { role: "option", class: "addnew" }, "＋ ", L.t("add_as_new", { inline: true }), `: “${q.trim()}”`) });
      }
      at = 0;
      list.replaceChildren(...options.map((o, i) => { o.el.onmousedown = (e) => { e.preventDefault(); choose(i); }; return o.el; }));
      mark();
      list.hidden = !options.length;
      input.setAttribute("aria-expanded", String(!list.hidden));
    }
    function mark() { options.forEach((o, i) => o.el.classList.toggle("at", i === at)); options[at]?.el.scrollIntoView({ block: "nearest" }); }
    function hide() { list.hidden = true; input.setAttribute("aria-expanded", "false"); }
    async function choose(i) {
      const o = options[i];
      if (!o) return;
      hide();
      let g = o.g;
      if (o.add) {
        // a pasted recipe has both names ready; otherwise the typed text goes into the main language's
        // name, and the other one is filled in the dialog
        g = await ingredientDialog(row.new && fold(o.add) === fold(row.new.name_fi || row.new.name_en) ? row.new : L.main === "fi" ? { name_fi: o.add } : { name_en: o.add });
        if (!g || g.deleted) { input.focus(); return; }
        ING.set(g.id, g);
      }
      row.ingredient_id = g.id;
      input.value = ingName(g);
      missing();
      touch();
      onPicked?.(g);
    }
    input.addEventListener("focus", () => { input.select(); if (!row.ingredient_id && input.value.trim()) show(); });
    input.addEventListener("input", () => { row.ingredient_id = null; row.search = input.value; missing(); touch(); show(); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); if (list.hidden) show(); else { at = Math.min(at + 1, options.length - 1); mark(); } }
      else if (e.key === "ArrowUp") { e.preventDefault(); at = Math.max(at - 1, 0); mark(); }
      else if (e.key === "Enter") { if (!list.hidden) { e.preventDefault(); choose(at); } }
      else if (e.key === "Escape") hide();
    });
    input.addEventListener("blur", () => {
      hide();
      // leaving the box without choosing puts back the chosen ingredient's name (or empties it)
      if (!row.ingredient_id) input.value = input.value.trim() ? input.value : "";
      else input.value = ingName(ING.get(row.ingredient_id));
    });
    return h("div", { class: "picker" }, input, list);
  }

  // ---------------- lines ----------------
  function moveButtons(arr, i, redraw) {
    const mv = (d) => { const j = i + d; if (j < 0 || j >= arr.length) return; [arr[i], arr[j]] = [arr[j], arr[i]]; touch(); redraw(); };
    return h("div", { class: "rowbtns" },
      h("button", { type: "button", class: "small icon ghost", "aria-label": L.both("move_up"), title: L.both("move_up"), disabled: i === 0, onclick: () => mv(-1) }, "↑"),
      h("button", { type: "button", class: "small icon ghost", "aria-label": L.both("move_down"), title: L.both("move_down"), disabled: i === arr.length - 1, onclick: () => mv(1) }, "↓"),
      h("button", { type: "button", class: "small icon ghost danger", "aria-label": L.both("remove"), title: L.both("remove"),
        onclick: () => { arr.splice(i, 1); touch(); redraw(); } }, "✕"));
  }
  const bind = (obj, key, el) => { el.addEventListener("input", () => { obj[key] = el.value; touch(); }); return el; };

  function drawItems() {
    $("items").replaceChildren(...items.map((row, i) => {
      if (row.heading) {
        return h("div", { class: "irow heading" },
          bind(row, "note_fi", h("input", { type: "text", value: row.note_fi || "", lang: "fi", maxlength: 120, placeholder: L.both("heading_fi") })),
          bind(row, "note_en", h("input", { type: "text", value: row.note_en || "", lang: "en", maxlength: 120, placeholder: L.both("heading_en") })),
          moveButtons(items, i, drawItems));
      }
      const unit = h("select", { "aria-label": L.both("unit"), onchange: (e) => { row.unit = e.target.value; touch(); } },
        V.units.map((u) => h("option", { value: u.key, selected: u.key === (row.unit || "") }, u.key === "" ? "–" : u.fi === u.en ? u.fi : both(u))));
      // "or the line above" (butter or margarine): only under another ingredient line
      const canOr = i > 0 && !items[i - 1].heading;
      const alt = canOr && !!row.alt;
      const orBtn = canOr ? h("button", { type: "button", class: "small orbtn" + (alt ? " on" : ""), "aria-pressed": String(alt),
        title: L.both("or_line"), "aria-label": L.both("or_line"), onclick: () => { row.alt = !alt; touch(); drawItems(); } }, L.tt("or")) : null;
      return h("div", { class: "irow" + (alt ? " alt" : "") },
        h("div", { class: "pickcell" }, orBtn, picker(row)),
        h("div", { class: "amount" },
          bind(row, "amount", h("input", { type: "text", inputmode: "decimal", value: row.amount ?? "", "aria-label": L.both("amount"), placeholder: L.tt("amount") })),
          unit),
        h("div", { class: "notes" },
          bind(row, "note_fi", h("input", { type: "text", value: row.note_fi || "", lang: "fi", maxlength: 120, placeholder: L.both("note_fi") })),
          bind(row, "note_en", h("input", { type: "text", value: row.note_en || "", lang: "en", maxlength: 120, placeholder: L.both("note_en") }))),
        moveButtons(items, i, drawItems));
    }));
  }

  function drawSteps() {
    const grow = (el) => { el.style.height = "auto"; el.style.height = el.scrollHeight + 2 + "px"; };
    $("steps").replaceChildren(...steps.map((s, i) => {
      const ta = (lang) => {
        const el = bind(s, "text_" + lang, h("textarea", { rows: 2, lang, maxlength: 4000, value: s["text_" + lang] || "",
          placeholder: L.both(lang === "fi" ? "step_fi" : "step_en") }));
        el.addEventListener("input", () => grow(el));
        requestAnimationFrame(() => grow(el));
        return el;
      };
      return h("li", { class: "srow" }, h("div", { class: "two" }, ta("fi"), ta("en")), moveButtons(steps, i, drawSteps));
    }));
  }

  // ---------------- form <-> recipe ----------------
  function fill() {
    for (const k of ["name_fi", "name_en", "desc_fi", "desc_en", "source_url", "notes"]) $(k).value = rec[k] || "";
    $("portions").value = rec.portions ?? 4;
    $("keeps_days").value = rec.keeps_days ?? 2;
    $("prep_min").value = rec.prep_min ?? "";
    $("cook_min").value = rec.cook_min ?? "";
    $("reheats").checked = rec.reheats ?? true;
    $("not_for_kids").checked = !!rec.not_for_kids;
    $("special").checked = !!rec.special;
    $("favourite").checked = !!rec.favourite;
    $("cook_ahead").value = rec.cook_ahead ?? 0;
    $("order_days").value = rec.order_days ?? "";
    $("order_fi").value = rec.order_fi || "";
    $("order_en").value = rec.order_en || "";
    // folded sections open when they have something in them
    $("holidayPanel").open = Object.keys(rec.holidays || {}).length > 0 || rec.cook_ahead > 0 || !!rec.order_days || !!rec.order_fi || !!rec.order_en;
    $("morePanel").open = ["desc_fi", "desc_en", "source_url", "notes"].some((k) => (rec[k] || "").trim());
  }

  function collect() {
    const num = (s) => (String(s ?? "").trim() === "" ? null : String(s).trim().replace(",", "."));
    const lines = [];
    for (const [i, r] of items.entries()) {
      if (r.heading) { lines.push({ heading: true, note_fi: r.note_fi || "", note_en: r.note_en || "" }); continue; }
      const empty = !r.ingredient_id && !num(r.amount) && !(r.note_fi || "").trim() && !(r.note_en || "").trim() && !(r.search || "").trim();
      if (empty) continue;
      if (!r.ingredient_id) throw new Error(L.main === "fi" ? `Rivi ${i + 1}: valitse ainesosa listasta / Line ${i + 1}: choose an ingredient from the list`
        : `Line ${i + 1}: choose an ingredient from the list / Rivi ${i + 1}: valitse ainesosa listasta`);
      lines.push({ ingredient_id: r.ingredient_id, amount: num(r.amount), unit: r.unit || "", note_fi: r.note_fi || "", note_en: r.note_en || "",
        alt: !!r.alt && i > 0 && !items[i - 1].heading });
    }
    return {
      id: recipeId,
      name_fi: val("name_fi"), name_en: val("name_en"), desc_fi: val("desc_fi"), desc_en: val("desc_en"),
      category: rec.category, dish: rec.dish || "complete", day_type: rec.day_type, season: rec.season,
      main_ingredient: rec.main_ingredient || "",
      portions: num(val("portions")), keeps_days: num(val("keeps_days")) ?? 0,
      reheats: $("reheats").checked, not_for_kids: $("not_for_kids").checked, special: $("special").checked, favourite: $("favourite").checked,
      prep_min: num(val("prep_min")), cook_min: num(val("cook_min")),
      source_url: val("source_url").trim(), notes: val("notes"),
      holidays: rec.holidays || {}, cook_ahead: num(val("cook_ahead")) ?? 0, order_days: num(val("order_days")),
      order_fi: val("order_fi"), order_en: val("order_en"),
      items: lines, steps: steps.map((s) => ({ text_fi: s.text_fi || "", text_en: s.text_en || "" })),
    };
  }

  function showError(msg) {
    const el = $("error");
    el.textContent = msg;
    el.hidden = !msg;
    if (msg) el.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  async function save(e) {
    e.preventDefault();
    showError("");
    let body;
    try { body = collect(); } catch (ex) { showError(ex.message); return; }
    $("save").disabled = true;
    try {
      const saved = await api.post("/api/recipes/save", body);
      dirty = false;
      dropDraft();
      location.href = `/recipes/${saved.id}`;
    } catch (ex) { showError(ex.message); }
    finally { $("save").disabled = false; }
  }

  function redrawAll() {
    $("title").replaceChildren(L.t(recipeId ? "edit_recipe" : "new_recipe"));
    segs(); drawMain(); drawItems(); drawSteps();
  }

  async function load() {
    try {
      const [v, ings, r, hol] = await Promise.all([vocab(), api.get("/api/ingredients"),
        recipeId ? api.get(`/api/recipe?id=${recipeId}`) : Promise.resolve(null), api.get("/api/holidays")]);
      V = v;
      HOL = hol.holidays;
      ING = new Map(ings.ingredients.map((g) => [g.id, g]));
      if (r) {
        rec = r;
        items = r.items.map((it) => ({ ...it }));
        steps = r.steps.map((s) => ({ ...s }));
        $("delete").hidden = false;
        $("cancel").href = `/recipes/${recipeId}`;
        mainByHand = !!r.main_ingredient;
      } else {
        items = [{ unit: "" }, { unit: "" }, { unit: "" }];
        steps = [{}];
      }
    } catch (ex) { showError(ex.message); return; }
    const d = takeDraft();
    if (d) {
      rec = d.rec;
      items = d.items;
      steps = d.steps.length ? d.steps : [{}];
      mainByHand = !!d.mainByHand;
      dirty = true;
      $("draftNote").hidden = false;
    }
    fill();
    redrawAll();
    ready = true;
    if (!recipeId && !d) $("name_fi").focus();
  }

  // ---------------- import from a web address ----------------
  async function importUrl() {
    const url = prompt(L.both("import_url_q"), "https://");
    if (!url || url === "https://") return;
    $("importBtn").disabled = true;
    try {
      const d = await api.post("/api/recipes/import", { url });
      rec = { ...rec, ...d };
      items = d.items.map((it) => ({ ...it }));
      steps = d.steps.length ? d.steps.map((s) => ({ ...s })) : [{}];
      touch();
      fill();
      redrawAll();
      toast(L.both(d.unmatched ? "import_check" : "import_done"));
    } catch (e) { showError(e.message); }
    finally { $("importBtn").disabled = false; }
  }

  // ---------------- paste a recipe written by Claude ----------------
  /** Copies text. The clipboard API only works over https, so on the home address the old way is used;
   *  the text box must be inside the open window, which keeps focus to itself. */
  async function copyText(text, host) {
    try { await navigator.clipboard.writeText(text); return true; } catch { /* no https, or not allowed */ }
    const ta = h("textarea", { class: "offscreen", readonly: true, value: text });
    host.append(ta);
    ta.focus();
    ta.setSelectionRange(0, text.length);
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { /* shown for copying by hand instead */ }
    ta.remove();
    return ok;
  }

  function pasteDialog() {
    // read before the tap on "copy": phones only allow copying right at a tap
    let help = null;
    const copy = h("button", { type: "button", disabled: true }, L.t("paste_copy", { inline: true }));
    const byHand = h("textarea", { rows: 4, readonly: true, hidden: true });
    const box = h("textarea", { rows: 7, spellcheck: "false", autocapitalize: "off", "aria-label": L.both("paste_recipe") });
    const err = h("p", { class: "error", role: "alert", hidden: true });
    const fail = (msg) => { err.textContent = msg; err.hidden = !msg; };
    const use = h("button", { type: "submit", class: "primary" }, L.t("paste_use", { inline: true }));
    const dlg = h("dialog", { class: "pastedlg" }, h("form", { method: "dialog" },
      h("h2", {}, L.t("paste_recipe")),
      h("p", { class: "hint" }, L.t("paste_step1")), h("div", {}, copy), byHand,
      h("p", { class: "hint" }, L.t("paste_step2")), box, err,
      h("div", { class: "actions" },
        h("button", { type: "button", onclick: () => dlg.close() }, L.t("cancel", { inline: true })), use)));
    api.get("/api/recipes/paste-help").then((d) => { help = d.text; copy.disabled = false; }).catch((e) => fail(e.message));
    copy.onclick = async () => {
      if (await copyText(help, dlg)) { toast(L.both("paste_copied")); return; }
      byHand.value = help;
      byHand.hidden = false;
      byHand.select();
      toast(L.both("paste_copy_failed"), true);
    };
    dlg.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      fail("");
      use.disabled = true;
      try {
        const d = await api.post("/api/recipes/paste", { text: box.value });
        if (dirty && !confirm(L.both("paste_replace"))) return;
        // a new recipe from the start: nothing stays from what was on the form before
        rec = { ...d };
        items = d.items;
        steps = d.steps.length ? d.steps : [{}];
        mainByHand = !!d.main_ingredient;
        fill();
        touch();
        redrawAll();
        dlg.close();
        toast(L.both(d.unmatched ? "paste_check" : "paste_done"));
      } catch (ex) { fail(ex.message); }
      finally { use.disabled = false; }
    });
    dlg.addEventListener("close", () => dlg.remove());
    document.body.append(dlg);
    dlg.showModal();
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("importRow").hidden = !!recipeId;
    $("importBtn").onclick = importUrl;
    $("pasteBtn").onclick = () => { if (ready) pasteDialog(); };
    $("form").addEventListener("submit", save);
    $("form").addEventListener("input", touch);
    // Enter in a one-line box shouldn't save the whole recipe half-written
    $("form").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.tagName === "INPUT") e.preventDefault(); });
    $("addItem").onclick = () => { items.push({ unit: "" }); touch(); drawItems(); $("items").lastChild?.querySelector(".pick")?.focus(); };
    $("addHeading").onclick = () => { items.push({ heading: true }); touch(); drawItems(); $("items").lastChild?.querySelector("input")?.focus(); };
    $("addStep").onclick = () => { steps.push({}); touch(); drawSteps(); $("steps").lastChild?.querySelector("textarea")?.focus(); };
    $("delete").onclick = async () => {
      if (!confirm(L.both("delete_recipe_q"))) return;
      try { await api.post("/api/recipes/delete", { id: recipeId }); dirty = false; dropDraft(); location.href = "/recipes"; }
      catch (ex) { showError(ex.message); }
    };
    // cancel and "discard changes" throw the draft away; leaving any other way keeps it
    $("cancel").addEventListener("click", (e) => {
      if (dirty && !confirm(L.both("unsaved"))) { e.preventDefault(); return; }
      dirty = false;
      dropDraft();
    });
    $("draftDiscard").onclick = () => { dropDraft(); dirty = false; location.reload(); };
    // the phone may close the app in the background without any warning: keep what's there now
    document.addEventListener("visibilitychange", () => { if (document.hidden && dirty && ready) keepDraft(); });
    window.addEventListener("pagehide", () => { if (dirty && ready) keepDraft(); });
    L.onChange(() => { if (V) redrawAll(); });
    load();
  });
})();

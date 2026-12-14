// The shopping list of a confirmed week: the grocery store and its extra run, by store section in the
// order we walk through the store, then the other shops (butcher, pharmacy, clothes shop…). Both of us can tick items at the same time: the list is read again every
// few seconds while it's open. Lines from recipes follow the plan; we add regular and own items here.
(function () {
  const HIDE = "ruokalista.hideTicked";
  const SHOP = "ruokalista.shopFilter";
  const POLL_MS = 5000;
  let D = null, V = null, ING = [];
  let hideTicked = localStorage.getItem(HIDE) === "1";
  let shopFilter = localStorage.getItem(SHOP) || "all";        // "all" or a shop id
  let arranging = false, busy = 0, lastJson = "";
  // the next list is shown: things collected any day for the next shop, before that week has a plan
  let onNext = false;
  const showingNext = () => onNext || !D?.plan;

  // ---------------- small helpers ----------------
  const dayLabel = (iso) => L.day(iso);
  const amountsText = (as) => as.map((a) => `${L.num(a.amount)} ${unitText(V, a.unit)}`.trim()).join(" + ");
  // in packages when the dictionary knows the size: "2 × 400 g", with what the recipes need beside it
  const amountsView = (as) => as.map((a, i) => h("span", { class: "a" }, i ? " + " : "",
    a.packs ? [`${a.packs} × ${L.num(a.pack)} ${unitText(V, a.unit)}`, h("small", { class: "need" }, ` (${L.num(a.amount)})`)]
      : `${L.num(a.amount)} ${unitText(V, a.unit)}`.trim()));
  const nameOf = (x) => L.text(x.fi, x.en);
  const shopById = (id) => D.shops.find((s) => s.id === id);
  const mainShop = () => D.shops.find((s) => s.main) || D.shops[0];

  // the day the list was last chosen: a page left open on the phone must not stay on last week's list
  const dayNow = () => new Date().toDateString();
  let day = dayNow();

  function take(v) {
    lastJson = JSON.stringify(v);
    D = v;
    render();
  }

  async function load(planId) {
    try {
      const v = await api.get("/api/groceries" + (planId ? "?plan=" + planId : ""));
      onNext = false;
      take(v);
      day = dayNow();
    } catch (e) { $("main").replaceChildren(h("p", { class: "empty" }, e.message)); return; }
  }

  /** The list again, quietly: someone else may have ticked something. On a new day the server
   *  chooses the week again. */
  async function refresh() {
    if (!D || busy || arranging || document.querySelector("dialog[open]") || document.visibilityState !== "visible") return;
    try {
      const today = dayNow();
      const v = await api.get("/api/groceries" + (D.plan && today === day ? "?plan=" + D.plan.id : ""));
      if (busy) return;
      if (today !== day) onNext = false;
      day = today;
      if (JSON.stringify(v) !== lastJson) take(v);
    } catch { /* offline for a moment: try again next time */ }
  }

  async function call(url, body) {
    busy++;
    try {
      const v = await api.post(url, body);
      if (v.lines || v.next) take({ ...D, ...v });
      return v;
    } catch (e) { toast(e.message, true); return null; }
    finally { busy--; }
  }

  // ---------------- header ----------------
  function drawPeriod() {
    const nav = $("prev").parentElement;
    nav.hidden = false;
    $("next").disabled = showingNext();          // the next list is the last one
    $("prev").disabled = showingNext() ? !D.plan : !D.plans.some((p) => p.start < D.plan.start);
    if (showingNext()) {
      $("range").replaceChildren(L.t("next_list"));
      $("periodInfo").replaceChildren(h("a", { class: "badge", href: "/plan?start=" + D.next_week },
        L.t("plan_the_week", { inline: true }), " ", dayLabel(D.next_week), " →"));
      return;
    }
    $("range").replaceChildren(dayLabel(D.plan.start), " – ", dayLabel(D.plan.end));
    $("periodInfo").replaceChildren(...[
      h("span", { class: "badge" }, "🛒 ", L.t("shopping_on", { inline: true }), " ", dayLabel(D.plan.shop_date)),
      D.extra_run ? h("span", { class: "badge" }, L.t("extra_run", { inline: true }), " ", dayLabel(D.extra_run)) : null,
      h("a", { class: "badge", href: "/plan?start=" + D.plan.start }, L.t("plan", { inline: true }), " →"),
    ].filter(Boolean));
  }

  // ---------------- the lists ----------------
  function lineView(ln) {
    const own = ln.items.filter((x) => x.source === "own");
    return h("li", { class: "line" + (ln.ticked ? " ticked" : "") },
      h("button", { type: "button", class: "tickbox", "aria-pressed": String(ln.ticked), "aria-label": L.text(ln.fi, ln.en),
        onclick: () => tick(ln, !ln.ticked) },
        h("span", { class: "box", "aria-hidden": "true" }, ln.ticked ? "✓" : ""),
        h("span", { class: "lname" }, L.bi(ln.fi, ln.en),
          ln.for.length ? h("small", { class: "for" }, "→\u00a0", ln.for.join(", ")) : null,
          ln.recipes.length ? h("small", { class: "from" }, ln.recipes.map(nameOf).join(", ")) : null,
          ln.was ? h("small", { class: "was" }, L.tt("more_needed"), ": ", amountsText(ln.was), " → ", amountsText(ln.amounts)) : null),
        h("span", { class: "amt" }, amountsView(ln.amounts),
          ln.regular ? h("span", { class: "reg", title: L.both("regular_item") }, " ↻") : null)),
      ln.shops.length > 1 ? h("select", { class: "small shopsel", "aria-label": L.both("bought_in"), title: L.both("move_to_shop"),
        onchange: (e) => call("/api/groceries/shop", { plan: D.plan.id, key: ln.key, shop: Number(e.target.value) }) },
        ln.shops.map((id) => h("option", { value: id, selected: id === ln.shop }, L.text(shopById(id)?.name_fi, shopById(id)?.name_en)))) : null,
      own.length ? h("button", { type: "button", class: "icon ghost small danger", title: L.both("remove"),
        "aria-label": L.both("remove"), onclick: () => call("/api/groceries/remove", { id: own[own.length - 1].id }) }, "✕") : null);
  }

  /** What's been collected for the next shop. */
  function nextPanel() {
    const amount = (x) => x.amount != null ? `${L.num(x.amount)} ${unitText(V, x.unit)}`.trim() : "";
    const row = (x) => {
      const shop = shopById(x.shop);
      return h("li", { class: "line nextline" },
        h("span", { class: "lname" }, L.bi(x.fi, x.en),
          x.for.length ? h("small", { class: "for" }, "→\u00a0", x.for.join(", ")) : null,
          shop && !shop.main ? h("small", { class: "muted" }, "🏪 ", L.text(shop.name_fi, shop.name_en)) : null),
        h("span", { class: "amt" }, amount(x)),
        D.plan ? h("button", { type: "button", class: "small", title: L.both("move_to_list"), "aria-label": `${L.both("move_to_list")} ${L.text(x.fi, x.en)}`, onclick: async () => {
          if (await call("/api/groceries/next/move", { id: x.id, plan: D.plan.id })) toast(L.both("moved_to_list"));
        } }, "← 🛒 ", dayLabel(D.plan.start)) : null,
        h("button", { type: "button", class: "icon ghost small danger", title: L.both("remove"), "aria-label": L.both("remove"),
          onclick: () => call("/api/groceries/next/remove", { id: x.id }) }, "✕"));
    };
    return h("section", { class: "panel" },
      h("p", { class: "hint" }, L.t("next_list_hint")),
      D.plan && D.next.length ? h("p", { class: "hint" }, L.t("next_move_hint")) : null,
      D.next.length ? h("ul", { class: "lines" }, D.next.map(row)) : h("p", { class: "empty" }, L.t("next_list_empty")));
  }

  function sections(lines) {
    const by = {};
    for (const ln of lines) (by[ln.section] = by[ln.section] || []).push(ln);
    const sortLines = (a, b) => (a.ticked - b.ticked) || nameOf(a).localeCompare(nameOf(b), L.main);
    return D.section_order.filter((k) => by[k]).map((k) => {
      const ls = by[k].sort(sortLines).filter((ln) => !hideTicked || !ln.ticked);
      const s = V.by.sections[k] || { fi: k, en: k };
      const left = by[k].filter((ln) => !ln.ticked).length;
      if (!ls.length) return null;
      return h("section", { class: "sect" + (left ? "" : " done") },
        h("h3", {}, L.bi(s.fi, s.en, { inline: true }), h("small", { class: "muted" }, left ? ` ${left}` : " ✓")),
        h("ul", { class: "lines" }, ls.map(lineView)));
    });
  }

  function listPanel(list, title, date, hint, shop) {
    const lines = D.lines.filter((ln) => ln.list === list && !ln.pantry && (list === "extra" || ln.shop === shop.id));
    if (!lines.length && (list === "extra" || !shop.main)) return null;
    const left = lines.filter((ln) => !ln.ticked).length;
    return h("section", { class: "panel glist " + list + (shop && !shop.main ? " othershop" : "") },
      h("div", { class: "panel-head" },
        h("h2", {}, title, date ? h("span", { class: "muted" }, " · ", dayLabel(date)) : null),
        h("span", { class: "badge" + (left ? "" : " alldone") }, left ? `${lines.length - left} / ${lines.length}` : "✓")),
      hint ? h("p", { class: "hint" }, hint) : null,
      lines.length ? sections(lines) : h("p", { class: "empty" }, L.t("list_empty")),
      hideTicked && lines.some((ln) => ln.ticked) && !left ? h("p", { class: "muted" }, L.t("all_ticked")) : null);
  }

  function pantryPanel() {
    const lines = D.lines.filter((ln) => ln.pantry);
    if (!lines.length) return null;
    const left = lines.filter((ln) => !ln.ticked).length;
    if (shopFilter !== "all" && Number(shopFilter) !== mainShop().id) return null;
    return h("details", { class: "panel pantry" },
      h("summary", {}, h("strong", {}, L.t("check_pantry", { inline: true })), h("span", { class: "muted" }, ` ${left}/${lines.length}`)),
      h("p", { class: "hint" }, L.t("check_pantry_hint")),
      h("ul", { class: "lines" }, lines.sort((a, b) => nameOf(a).localeCompare(nameOf(b), L.main)).map(lineView)));
  }

  async function tick(ln, on) {
    ln.ticked = on;                       // at once on this phone; the server's answer follows
    render();
    await call("/api/groceries/tick", { plan: D.plan.id, key: ln.key, ticked: on });
  }

  /** The shops with something on the list, to show one at a time. */
  function shopChips() {
    const lines = D.lines.filter((ln) => !ln.pantry);
    const here = D.shops.filter((s) => lines.some((ln) => ln.shop === s.id));
    if (here.length < 2) { shopFilter = "all"; return null; }
    if (shopFilter !== "all" && !here.some((s) => s.id === Number(shopFilter))) shopFilter = "all";
    const chip = (key, label, ls) => {
      const on = String(shopFilter) === String(key);
      const left = ls.filter((ln) => !ln.ticked).length;
      return h("button", { type: "button", class: "chip" + (on ? " on" : ""), "aria-pressed": String(on), onclick: () => {
        shopFilter = String(key);
        localStorage.setItem(SHOP, shopFilter);
        render();
      } }, label, h("span", { class: "n" }, left ? ` ${left}` : " ✓"));
    };
    return h("div", { class: "chips shopchips", role: "group", "aria-label": L.both("shops") },
      chip("all", L.t("all_shops", { inline: true }), lines),
      here.map((s) => chip(s.id, L.text(s.name_fi, s.name_en), lines.filter((ln) => ln.shop === s.id))));
  }

  // ---------------- arranging the store sections ----------------
  function arrangePanel() {
    const order = [...D.section_order];
    const present = new Set(D.lines.map((ln) => ln.section));
    const ul = h("ul", { class: "arrange" });
    const save = async () => {
      const keys = [...ul.children].map((li) => li.dataset.key);
      const v = await call("/api/groceries/order", { order: keys });
      if (v) { D.section_order = v.section_order; lastJson = ""; }
    };
    const move = (li, d) => {
      const to = d < 0 ? li.previousElementSibling : li.nextElementSibling?.nextElementSibling ?? null;
      if (d < 0 && !to) return;
      ul.insertBefore(li, to);
      li.querySelector(d < 0 ? ".up" : ".down")?.focus();
      save();
    };
    for (const k of order) {
      const s = V.by.sections[k];
      const handle = h("span", { class: "handle", "aria-hidden": "true", title: L.both("drag") }, "⠿");
      const li = h("li", { "data-key": k, class: present.has(k) ? "here" : "" },
        handle, h("span", { class: "sname" }, L.bi(s.fi, s.en, { inline: true })),
        h("span", { class: "rowbtns" },
          h("button", { type: "button", class: "small icon ghost up", "aria-label": L.both("move_up"), onclick: () => move(li, -1) }, "↑"),
          h("button", { type: "button", class: "small icon ghost down", "aria-label": L.both("move_down"), onclick: () => move(li, 1) }, "↓")));
      // drag by the handle, with a finger or a mouse
      let dragging = false;
      handle.addEventListener("pointerdown", (e) => {
        dragging = true;
        handle.setPointerCapture(e.pointerId);
        li.classList.add("dragging");
        e.preventDefault();
      });
      handle.addEventListener("pointermove", (e) => {
        if (!dragging) return;
        const over = document.elementFromPoint(e.clientX, e.clientY)?.closest("li[data-key]");
        if (!over || over === li || over.parentElement !== ul) return;
        const r = over.getBoundingClientRect();
        ul.insertBefore(li, e.clientY > r.top + r.height / 2 ? over.nextElementSibling : over);
      });
      const drop = () => { if (!dragging) return; dragging = false; li.classList.remove("dragging"); save(); };
      handle.addEventListener("pointerup", drop);
      handle.addEventListener("pointercancel", drop);
      ul.append(li);
    }
    return h("section", { class: "panel" },
      h("h2", {}, L.t("arrange")),
      h("p", { class: "hint" }, L.t("arrange_hint")),
      ul,
      h("div", { class: "row actions" }, h("button", { type: "button", class: "primary", onclick: () => { arranging = false; render(); } },
        L.t("done_arranging", { inline: true }))));
  }

  // ---------------- whole page ----------------
  function render() {
    L.fill();
    drawPeriod();
    const main = $("main");
    $("addbar").hidden = false;
    $("toolbar").hidden = showingNext();
    fillList();
    if (showingNext()) {
      main.replaceChildren(nextPanel());
      if (!D.plan) main.append(h("section", { class: "panel empty" },
        h("p", {}, L.t("no_list")),
        h("a", { class: "btn primary", href: D.draft ? "/plan?start=" + D.draft : "/plan" }, L.t("plan", { inline: true }), " →")));
      showOffline(main);
      return;
    }
    $("nextCount").textContent = D.next.length ? ` ${D.next.length}` : "";
    $("hideTicked").setAttribute("aria-pressed", String(hideTicked));
    $("arrange").setAttribute("aria-pressed", String(arranging));
    const all = D.lines.filter((ln) => !ln.pantry);
    const done = all.filter((ln) => ln.ticked).length;
    $("progress").replaceChildren(all.length ? h("span", {}, `${done} / ${all.length} `, L.t("ticked", { inline: true })) : "");
    const parts = [];
    if (D.plan.status !== "confirmed") parts.push(h("p", { class: "note" }, L.t("not_confirmed")));
    if (arranging) parts.push(arrangePanel());
    else {
      const main = mainShop();
      const show = (s) => shopFilter === "all" || Number(shopFilter) === s.id;
      parts.push(shopChips());
      if (show(main)) {
        parts.push(listPanel("main", shopName(main, { inline: true }), D.plan.shop_date, null, main));
        parts.push(listPanel("extra", L.t("extra_run", { inline: true }), D.extra_run, L.t("extra_run_hint")));
      }
      for (const s of D.shops) if (!s.main && show(s)) parts.push(listPanel("main", shopName(s, { inline: true }), null, null, s));
      parts.push(pantryPanel());
      if (done) parts.push(h("div", { class: "row" }, h("button", { type: "button", class: "ghost small", onclick: () => {
        if (confirm(L.both("untick_all_q"))) call("/api/groceries/untick", { plan: D.plan.id });
      } }, L.t("untick_all", { inline: true }))));
    }
    main.replaceChildren(...parts.filter(Boolean));
    showOffline(main);
  }

  // ---------------- adding items ----------------
  /** Where a new item goes: the grocery store, its extra run, or another shop. */
  function fillList() {
    const sel = $("list");
    const was = sel.value;
    const main = D?.shops ? mainShop() : null;
    const opts = [h("option", { value: "main" }, main ? L.text(main.name_fi, main.name_en) : L.tt("main_shop"))];
    if (D?.extra_run && !showingNext()) opts.push(h("option", { value: "extra" }, L.tt("extra_run")));
    for (const s of D?.shops || []) if (!s.main) opts.push(h("option", { value: "shop:" + s.id }, L.text(s.name_fi, s.name_en)));
    sel.replaceChildren(...opts);
    if ([...sel.options].some((o) => o.value === was)) sel.value = was;
    else if (shopFilter !== "all" && main && Number(shopFilter) !== main.id) sel.value = "shop:" + shopFilter;
    sel.hidden = opts.length < 2;
  }
  const sources = () => ({ ingredients: ING, texts: D?.own_texts || [] });

  function unitOptions(sel, value = "") {
    sel.replaceChildren(...V.units.map((u) => h("option", { value: u.key, selected: u.key === value }, u.key === "" ? "–" : unitText(V, u.key))));
  }

  async function addItem(x) {
    const amount = $("amount").value.trim();
    const where = $("list").value || "main";
    const next = showingNext();
    const body = { amount: amount || null, unit: amount ? $("unit").value : "" };
    if (!next) Object.assign(body, { plan: D.plan.id, list: where === "extra" ? "extra" : "main" });
    if (where.startsWith("shop:")) body.shop = Number(where.slice(5));
    if (x.ingredient_id) body.ingredient_id = x.ingredient_id; else Object.assign(body, { text_fi: x.text_fi, text_en: x.text_en });
    const g = x.ingredient_id ? ING.find((i) => i.id === x.ingredient_id) : null;
    if (g && body.shop && !g.shops.includes(body.shop)) delete body.shop;      // not sold there: its usual shop
    if (g?.per_person && D.members.length) {
      const who = await forWhomDialog(L.text(g.name_fi, g.name_en));
      if (who === null) return;
      body.for = who;
    }
    const v = await call(next ? "/api/groceries/next/add" : "/api/groceries/add", body);
    if (!v) return;
    $("amount").value = "";
    if (v.already) toast(L.both("already_on_list"));
    else if (x.isNew) offerDictionary(x, next ? v.id : Math.max(...v.lines.flatMap((ln) => ln.items.map((i) => i.id))), next);
    if (v.suggest_regular && confirm(`${L.text(v.suggest_regular.text_fi, v.suggest_regular.text_en)}: ${L.both("make_regular_q")}`)) {
      try { await api.post("/api/regulars/save", { ...v.suggest_regular, every: "week" }); toast(L.both("regular_added")); }
      catch (e) { toast(e.message, true); }
    }
  }

  /** A new item of our own: offer to save it in the dictionary, with the other language filled in. */
  function offerDictionary(x, id, next) {
    const bar = h("div", { class: "note offer" },
      h("span", {}, `“${x.text_fi || x.text_en}”: `, L.t("save_to_dictionary_q", { inline: true })),
      h("button", { type: "button", class: "small", onclick: async () => {
        bar.remove();
        const g = await ingredientDialog({ name_fi: x.text_fi, name_en: x.text_en, section: "other" });
        if (g?.id) {
          ING = (await api.get("/api/ingredients")).ingredients;
          await call(next ? "/api/groceries/next/link" : "/api/groceries/link", { id, ingredient_id: g.id });
        }
      } }, L.t("save", { inline: true }), "…"),
      h("button", { type: "button", class: "small ghost", onclick: () => bar.remove() }, L.t("no", { inline: true })));
    document.querySelector(".offer")?.remove();
    $("addbar").after(bar);
  }

  // ---------------- regular items ----------------
  async function regularsManager() {
    let regs = (await api.get("/api/regulars")).regulars;
    const box = h("div", { class: "regs" });
    const save = async (r, change) => {
      try { regs = (await api.post("/api/regulars/save", { ...r, ...change })).regulars; } catch (e) { toast(e.message, true); }
      draw();
    };
    function draw() {
      box.replaceChildren(...(regs.length ? regs.map((r) => {
        const every = h("select", { class: "small", onchange: (e) => save(r, { every: e.target.value }) },
          EVERY.map((k) => h("option", { value: k, selected: r.every === k }, L.tt("every_" + k))));
        const amount = h("input", { type: "text", inputmode: "decimal", class: "amount", value: r.amount != null ? L.num(r.amount) : "",
          "aria-label": L.both("amount"), onchange: (e) => save(r, { amount: e.target.value.trim().replace(",", ".") || null }) });
        const unit = h("select", { class: "small", "aria-label": L.both("unit"), onchange: (e) => save(r, { unit: e.target.value }) });
        unitOptions(unit, r.unit);
        const g = r.ingredient_id ? ING.find((i) => i.id === r.ingredient_id) : null;
        const who = g?.per_person && D?.members?.length
          ? whoPicker(D.members, [...(r.for || [])], (ids) => save(r, { for: ids })) : null;
        return h("div", { class: "reg-row" + (who ? " haswho" : "") },
          h("span", { class: "rname" }, L.bi(r.text_fi, r.text_en)), amount, unit, every,
          h("button", { type: "button", class: "icon ghost small danger", "aria-label": L.both("remove"), title: L.both("remove"), onclick: async () => {
            try { regs = (await api.post("/api/regulars/delete", { id: r.id })).regulars; } catch (e) { toast(e.message, true); }
            draw();
          } }, "✕"),
          who);
      }) : [h("p", { class: "muted" }, L.t("no_regulars"))]));
    }
    const search = itemSearch({ sources, placeholder: "add_regular", onPick: (x) => save({}, {
      ingredient_id: x.ingredient_id || null, text_fi: x.text_fi || "", text_en: x.text_en || "", every: "week" }) });
    draw();
    const dlg = h("dialog", { class: "wide" },
      h("form", { method: "dialog" },
        h("h2", {}, L.t("regulars")),
        h("p", { class: "hint" }, L.t("regulars_hint")),
        search.el,
        box,
        h("div", { class: "actions" },
          D?.plan ? h("button", { type: "button", onclick: async () => {
            dlg.close();
            const v = await moreDialog(D.plan.id);
            if (v) take({ ...D, ...v });
          } }, L.t("add_regulars_now", { inline: true })) : null,
          h("button", { type: "submit", class: "primary" }, L.t("close", { inline: true })))));
    dlg.addEventListener("close", () => {
      dlg.remove();
      if (location.hash) history.replaceState(null, "", location.pathname + location.search);
      if (D?.plan) load(D.plan.id);
    });
    document.body.append(dlg);
    dlg.showModal();
  }

  // ---------------- start ----------------
  document.addEventListener("DOMContentLoaded", async () => {
    try {
      V = await vocab();
      ING = (await api.get("/api/ingredients")).ingredients;
    } catch (e) { $("main").replaceChildren(h("p", { class: "empty" }, e.message)); return; }
    unitOptions($("unit"), "kpl");
    fillList();
    $("search").replaceWith(itemSearch({ sources, onPick: addItem }).el);
    $("prev").onclick = () => {
      if (showingNext()) { onNext = false; render(); return; }
      const p = [...D.plans].reverse().find((x) => x.start < D.plan.start);
      if (p) load(p.id);
    };
    $("next").onclick = () => {
      const p = D.plans.find((x) => x.start > D.plan.start);
      if (p) load(p.id); else { onNext = true; render(); }
    };
    $("nextBtn").onclick = async () => {
      const last = D.plans[D.plans.length - 1];         // it comes after the last week, also seen from an older one
      if (last && last.start > D.plan.start) await load(last.id);
      onNext = true;
      render();
    };
    $("hideTicked").onclick = () => { hideTicked = !hideTicked; localStorage.setItem(HIDE, hideTicked ? "1" : "0"); render(); };
    $("arrange").onclick = () => { arranging = !arranging; render(); };
    $("regularsBtn").onclick = () => regularsManager().catch((e) => toast(e.message, true));
    $("moreBtn").onclick = async () => { const v = await moreDialog(D.plan.id); if (v) take({ ...D, ...v }); };
    L.onChange(() => { fillList(); unitOptions($("unit"), $("unit").value); if (D) render(); });
    setInterval(refresh, POLL_MS);
    document.addEventListener("visibilitychange", refresh);
    // The address used to keep the week that was shown, and phones reopen the last address: the
    // page always starts from the week we're shopping for, other weeks are behind the arrows.
    // The plan page asks for its own week with ?show=, once.
    const show = new URLSearchParams(location.search).get("show");
    if (location.search) history.replaceState(null, "", "/groceries" + location.hash);
    await load(show);
    if (location.hash === "#regulars") regularsManager().catch((e) => toast(e.message, true));
  });
})();

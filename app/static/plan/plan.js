// The weekly planner: first "who's home for lunch", then the suggested week, day by day.
// Every change goes to the server, which sends the whole plan back; this page only draws it.
(function () {
  const WD = { fi: ["su", "ma", "ti", "ke", "to", "pe", "la"], en: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] };
  const EXTRAS = ["baked", "drink", "preserve"];
  let D = null, V = null, R = {};          // the plan view, vocab, recipes by id
  let people = null, guests = null;        // being edited on the "who's home" panel
  let editingPeople = false;

  // ---------------- small helpers ----------------
  const dd = (iso) => new Date(iso + "T12:00:00");
  function dayLabel(iso, long = false) {
    const d = dd(iso);
    const fi = `${WD.fi[d.getDay()]} ${d.getDate()}.${d.getMonth() + 1}.`;
    const en = `${WD.en[d.getDay()]} ${d.getDate()} ${d.toLocaleString("en-GB", { month: "short" })}`;
    return long ? L.bi(fi, en, { inline: true }) : (L.main === "fi" ? fi : en);
  }
  const mealName = (m, inline = true) => L.t("meal_" + m, { inline });
  const recipeName = (r, opts) => L.bi(r.name_fi, r.name_en, opts);
  const sessionById = (id) => D.plan.sessions.find((s) => s.id === id);
  const memberName = (id) => (D.members.find((m) => m.id === Number(id)) || {}).name || "?";
  const warnList = (ws) => ws && ws.length
    ? h("ul", { class: "warns" }, ws.map((w) => h("li", { class: w.code === "repeat" ? "soft" : "" }, L.bi(w.fi, w.en, { inline: true }))))
    : null;

  async function call(url, body) {
    try {
      const v = await api.post(url, body);
      D = { ...D, ...v };
      render();
      return true;
    } catch (e) { toast(e.message, true); return false; }
  }

  async function load(start) {
    try {
      D = await api.get("/api/plan" + (start ? "?start=" + start : ""));
    } catch (e) {
      $("main").replaceChildren(h("p", { class: "empty" }, e.message));
      return;
    }
    history.replaceState(null, "", "/plan?start=" + D.start);
    editingPeople = false;
    people = guests = null;
    render();
  }

  // ---------------- the period header ----------------
  function drawPeriod() {
    const fr = D.frame;
    $("range").replaceChildren(dayLabel(fr.start), " – ", dayLabel(fr.end));
    const season = V.by.seasons[D.season_mode];
    $("periodInfo").replaceChildren(...[
      h("span", { class: "badge" }, L.t("shopping_on", { inline: true }), " ", dayLabel(fr.shop_date)),
      fr.extra_run ? h("span", { class: "badge" + (fr.extra_run.moved ? " fresh" : ""), title: fr.extra_run.moved ? L.both("extra_run_moved") : null },
        L.t("extra_run", { inline: true }), " ", dayLabel(fr.extra_run.date), fr.extra_run.moved ? " ⇠" : "") : null,
      season ? h("span", { class: "badge" }, D.season_mode === "summer" ? "☀ " : "❄ ", L.bi(season.fi, season.en, { inline: true })) : null,
      D.plan ? h("span", { class: "badge status " + D.plan.status }, L.t("status_" + D.plan.status, { inline: true })) : null,
    ].filter(Boolean));
  }

  // ---------------- who's home ----------------
  function peoplePanel(onDone, doneLabel, secondary) {
    const lunchDays = D.frame.days.filter((d) => d.meals.includes("lunch"));
    const dinnerDays = D.frame.days.filter((d) => d.meals.includes("dinner"));
    const usual = D.defaults;

    function grid(days, part, member) {
      const list = people[part][member.id] ?? (part === "lunch" ? usual.lunch[member.id] || [] : []);
      return h("div", { class: "ticks" }, days.map((d) => {
        const on = list.includes(d.date);
        return h("button", { type: "button", class: "tick" + (on ? " on" : "") + (d.type === "weekend" ? " we" : ""), "aria-pressed": String(on),
          onclick: () => {
            const cur = new Set(people[part][member.id] ?? list);
            if (cur.has(d.date)) cur.delete(d.date); else cur.add(d.date);
            people[part][member.id] = [...cur].sort();
            redraw();
          } }, h("span", { class: "tday" }, dayLabel(d.date)));
      }));
    }
    const differs = (m) => JSON.stringify(people.lunch[m.id] ?? usual.lunch[m.id]) !== JSON.stringify(usual.lunch[m.id] || []);
    const box = h("section", { class: "panel people" });

    function redraw() {
      const [first, ...rest] = D.members;
      const row = (m, part, days) => h("div", { class: "prow" }, h("div", { class: "pname" }, m.name), grid(days, part, m));
      const guestRows = Object.entries(guests).map(([key, g]) => {
        const [day, meal] = key.split(" ");
        const num = (k) => h("input", { type: "number", min: 0, max: 50, step: 1, inputmode: "numeric", value: g[k],
          onchange: (e) => { g[k] = Math.max(0, Math.min(50, parseInt(e.target.value, 10) || 0)); } });
        return h("div", { class: "grow" },
          h("span", {}, dayLabel(day), " ", mealName(meal)),
          h("label", { class: "field" }, L.t("adults"), num("adults")),
          h("label", { class: "field" }, L.t("kids"), num("kids")),
          h("button", { type: "button", class: "icon ghost danger", title: L.both("remove_meal"), onclick: () => { delete guests[key]; redraw(); } }, "✕"));
      });
      const slotSel = h("select", {}, D.frame.days.flatMap((d) => d.meals.map((m) =>
        h("option", { value: `${d.date} ${m}` }, `${dayLabel(d.date)} · ${L.tt("meal_" + m)}`))));
      box.replaceChildren(...[
        h("h2", {}, L.t("who_home")),
        h("p", { class: "hint" }, L.t("who_home_hint")),
        D.members.length ? null : h("p", { class: "note" }, L.t("no_family"), " ", h("a", { href: "/settings" }, L.t("settings", { inline: true }))),
        first ? row(first, "lunch", lunchDays) : null,
        rest.length ? h("details", { open: rest.some(differs) }, h("summary", {}, L.t("others", { inline: true })),
          rest.map((m) => row(m, "lunch", lunchDays))) : null,
        D.members.length ? h("details", { open: Object.values(people.dinner_away).some((x) => x.length) },
          h("summary", {}, L.t("away_dinner", { inline: true })),
          h("p", { class: "hint" }, L.t("away_dinner_hint")),
          D.members.map((m) => row(m, "dinner_away", dinnerDays))) : null,
        h("details", { open: Object.keys(guests).length > 0 },
          h("summary", {}, L.t("guests", { inline: true })),
          h("p", { class: "hint" }, L.t("guests_hint")),
          guestRows,
          h("div", { class: "row" }, slotSel,
            h("button", { type: "button", onclick: () => { if (!guests[slotSel.value]) guests[slotSel.value] = { adults: 1, kids: 0 }; redraw(); } },
              "+ ", L.t("add_guests", { inline: true })))),
        h("div", { class: "row actions" },
          secondary,
          h("button", { type: "button", class: "primary", onclick: onDone }, doneLabel)),
      ].filter((c) => c != null));
    }
    redraw();
    return box;
  }

  function startPanel() {
    people = people || JSON.parse(JSON.stringify(D.defaults));
    guests = guests || {};
    const create = (suggest) => call("/api/plan/create", { start: D.start, attendance: people, guests, suggest });
    return peoplePanel(() => create(true), L.t("suggest_menu", { inline: true }),
      h("button", { type: "button", class: "ghost", onclick: () => create(false) }, L.t("start_empty", { inline: true })));
  }

  // ---------------- the plan ----------------
  function toolbar() {
    const p = D.plan;
    const confirmed = p.status === "confirmed";
    return h("div", { class: "toolbar" },
      h("button", { type: "button", onclick: () => { if (confirm(L.both("suggest_again_q"))) call("/api/plan/suggest", { id: p.id }); } },
        "⟳ ", L.t("suggest_again", { inline: true })),
      h("button", { type: "button", "aria-pressed": String(editingPeople), onclick: () => {
        editingPeople = !editingPeople;
        people = JSON.parse(JSON.stringify(p.attendance));
        guests = JSON.parse(JSON.stringify(p.guests));
        render();
      } }, "👪 ", L.t("edit_people", { inline: true })),
      h("span", { class: "spacer" }),
      h("button", { type: "button", class: "ghost danger", onclick: async () => {
        if (confirm(L.both("delete_plan_q"))) { await call("/api/plan/delete", { id: p.id }); people = guests = null; }
      } }, L.t("delete_plan", { inline: true })),
      h("button", { type: "button", class: confirmed ? "" : "primary", onclick: () => confirmed ? call("/api/plan/status", { id: p.id, confirmed: false }) : confirmWeek() },
        confirmed ? L.t("unconfirm", { inline: true }) : h("span", {}, "✓ ", L.t("confirm_week", { inline: true }))),
      confirmed ? h("a", { class: "btn primary", href: "/groceries?plan=" + p.id }, "🛒 ", L.t("grocery_list", { inline: true })) : null);
  }

  /** Confirm week: the grocery list is made, regular items are offered, then the list opens. */
  async function confirmWeek() {
    if (!(await call("/api/plan/status", { id: D.plan.id, confirmed: true }))) return;
    await regularsDialog(D.plan.id);
    location.href = "/groceries?plan=" + D.plan.id;
  }

  function summary() {
    const p = D.plan;
    const parts = [];
    if (p.extra_run) {
      parts.push(h("section", { class: "panel extra" },
        h("h2", {}, "🛒 ", L.t("extra_run", { inline: true }), " · ", dayLabel(p.extra_run.date)),
        h("p", { class: "hint" }, L.t("extra_run_hint")),
        h("ul", { class: "extra-items" }, p.extra_run.items.map((i) =>
          h("li", {}, L.bi(i.fi, i.en, { inline: true }), h("small", {}, " – ", i.recipes.map((r) => L.text(r.fi, r.en)).join(", ")))))));
    }
    if (p.reminders?.length) {
      parts.push(h("section", { class: "panel reminders" },
        h("h2", {}, "📞 ", L.t("remember", { inline: true })),
        h("ul", { class: "extra-items" }, p.reminders.map((r) => h("li", { class: r.by <= D.today ? "due" : "" },
          h("strong", {}, L.bi(r.note_fi, r.note_en, { inline: true })),
          h("small", {}, " – ", h("a", { href: `/recipes/${r.recipe_id}` }, L.text(r.fi, r.en)), " · ",
            L.tt("by"), " ", dayLabel(r.by), " · ", L.text(r.holiday_fi, r.holiday_en), " ", dayLabel(r.date),
            r.mode === "sometimes" ? ` (${L.tt("if_making")})` : ""))))));
    }
    for (const hol of p.holidays || []) parts.push(holidayPanel(hol));
    const ws = p.warnings;
    parts.push(h("section", { class: "panel checks" + (ws.length ? " has" : "") },
      ws.length ? [h("h2", {}, L.t("things_to_check")), warnList(ws)] : h("p", { class: "ok" }, "✓ ", L.t("all_planned", { inline: true })),
      h("div", { class: "badges" },
        p.kids_count ? h("span", { class: "badge kids" }, `${p.kids_count}/${D.kids_limit} `, L.t("not_for_kids_n", { inline: true })) : null,
        p.piltti ? h("span", { class: "badge" }, "🍼 ", L.t("piltti_jars", { inline: true }), ` × ${p.piltti}`) : null)));
    return parts;
  }

  /** A holiday in this period: its dishes as tick boxes; baking and drinks are only offered. */
  function holidayPanel(hol) {
    const meals = hol.dishes.filter((d) => ["food", "breakfast"].includes(d.category));
    const extras = hol.dishes.filter((d) => !["food", "breakfast"].includes(d.category));
    const box = (d) => h("label", { class: "check" + (d.fits ? "" : " muted") },
      h("input", { type: "checkbox", checked: d.sessions.length > 0, disabled: !d.fits && !d.sessions.length,
        onchange: (e) => call("/api/plan/holiday", { plan_id: D.plan.id, holiday: hol.key, recipe_id: d.recipe_id, on: e.target.checked }) }),
      h("span", {}, L.bi(d.fi, d.en, { inline: true }),
        h("small", {}, [L.tt(d.mode === "always" ? "hol_always" : "hol_sometimes"),
          d.category !== "food" ? L.text(V.by.categories[d.category]?.fi, V.by.categories[d.category]?.en) : null,
          d.fits ? null : L.tt("hol_not_here")].filter(Boolean).join(" · "))));
    const days = hol.first === hol.last ? dayLabel(hol.first) : `${dayLabel(hol.first)} – ${dayLabel(hol.last)}`;
    return h("section", { class: "panel holiday" },
      h("h2", {}, "✶ ", L.bi(hol.fi, hol.en, { inline: true }), h("span", { class: "muted" }, " · ", days)),
      hol.meals.length ? h("p", { class: "hint" }, L.t("hol_meals", { inline: true }), ": ",
        hol.meals.map((m) => `${dayLabel(m.date)} ${L.tt("meal_" + m.meal).toLowerCase()}`).join(", ")) : null,
      hol.dishes.length ? null : h("p", { class: "hint" }, L.t("hol_no_recipes")),
      meals.length ? h("div", { class: "covers" }, meals.map(box)) : null,
      extras.length ? h("details", { open: extras.some((d) => d.sessions.length) },
        h("summary", {}, L.t("hol_extras_q", { inline: true })),
        h("div", { class: "covers" }, extras.map(box))) : null);
  }

  function sessionView(s, slot) {
    const first = s.slots[0];
    const isCook = first && first.date === slot.date && first.meal === slot.meal;
    const r = s.recipe;
    if (!isCook) {
      return h("div", { class: "sess left" },
        h("div", { class: "sname" }, h("span", { class: "lbl" }, "↺ ", L.t("leftovers", { inline: true }), ": "),
          h("a", { href: `/recipes/${s.recipe_id}` }, recipeName(r, { inline: true })),
          h("small", { class: "muted" }, " (", dayLabel(first.date), ")")),
        h("div", { class: "sbtns" },
          h("button", { type: "button", class: "icon ghost small", title: L.both("remove_leftovers"),
            onclick: () => saveSession(s, { slots: s.slots.filter((x) => !(x.date === slot.date && x.meal === slot.meal)) }) }, "✕")));
    }
    const food = r.category === "food";
    return h("div", { class: "sess cook" + (s.locked ? " locked" : "") },
      r.cover ? h("img", { class: "sthumb", src: r.cover, alt: "", loading: "lazy" }) : null,
      h("div", { class: "sname" },
        h("a", { href: `/recipes/${s.recipe_id}` }, recipeName(r)),
        h("div", { class: "badges" },
          h("span", { class: "badge scale", title: `${L.num(s.portions_needed)} ${L.tt("portions_short")}` }, `${L.tt("cook")} ×${L.num(s.scale)}`),
          r.perishable ? h("span", { class: "badge fresh" }, "⏳ ", s.window === "extra" ? L.t("from_extra_run", { inline: true }) : L.t("perishable", { inline: true })) : null,
          r.not_for_kids ? h("span", { class: "badge kids" }, L.t("not_for_kids", { inline: true }), s.piltti ? ` · 🍼×${s.piltti}` : "") : null,
          r.favourite ? h("span", { class: "badge fav" }, "★") : null,
          s.holiday ? h("span", { class: "badge hol" }, "✶") : null,
          s.cook_date && s.cook_date < first.date ? h("span", { class: "badge" }, L.t("made_on", { inline: true }), " ", dayLabel(s.cook_date)) : null),
        warnList(s.warnings)),
      h("div", { class: "sbtns" },
        h("button", { type: "button", class: "icon ghost small" + (s.locked ? " on" : ""), title: L.both(s.locked ? "unlock" : "lock"),
          "aria-pressed": String(s.locked), onclick: () => call("/api/plan/session/lock", { id: s.id, locked: !s.locked }) }, s.locked ? "🔒" : "🔓"),
        food ? h("button", { type: "button", class: "icon ghost small", title: L.both("swap"), onclick: () => call("/api/plan/session/swap", { id: s.id }) }, "⟳") : null,
        h("button", { type: "button", class: "icon ghost small", title: L.both("edit_meal"), onclick: () => editSession(s) }, "✎"),
        h("button", { type: "button", class: "icon ghost small danger", title: L.both("remove_meal"), onclick: () => call("/api/plan/session/delete", { id: s.id }) }, "✕")));
  }

  function slotView(slot) {
    const sess = slot.sessions.map(sessionById).filter(Boolean);
    const info = [`${slot.people} ${L.tt("people_short")}`];
    if (slot.people) info.push(`${L.num(slot.portions, 1)} ${L.tt("portions_short")}`);
    if (slot.guests) info.push(`+${slot.guests.adults + slot.guests.kids} ${L.tt("guests_short")}`);
    let body;
    if (sess.length) {
      body = sess.map((s) => sessionView(s, slot));
    } else if (slot.from_last_week) {
      body = h("p", { class: "muted gap" }, "↺ ", L.t("from_last_week", { inline: true }));
    } else if (!slot.people && slot.meal !== "breakfast") {
      body = h("p", { class: "muted gap" }, L.t("nobody_home", { inline: true }));
    } else {
      body = h("div", { class: "gap" + (slot.warning ? " bad" : "") },
        h("span", {}, L.t("nothing_planned", { inline: true })),
        h("button", { type: "button", class: "small", onclick: () => chooseFor(slot) }, L.t("choose", { inline: true })),
        slot.meal === "lunch" ? leftoverMenu(slot) : null);
    }
    return h("div", { class: "slot " + slot.meal + (sess.length ? "" : " empty") },
      h("div", { class: "meal" }, mealName(slot.meal, false), h("small", {}, info.join(" · "))),
      h("div", { class: "content" }, body));
  }

  // earlier dinners whose leftovers could cover a lunch
  function leftoverMenu(slot) {
    const options = D.plan.sessions.filter((s) => s.recipe.category === "food" && s.cook_date && s.cook_date < slot.date &&
      (dd(slot.date) - dd(s.cook_date)) / 864e5 <= Math.max(1, s.recipe.keeps_days));
    if (!options.length) return null;
    const sel = h("select", { class: "small", onchange: (e) => {
      const s = sessionById(Number(e.target.value));
      if (s) saveSession(s, { slots: [...s.slots, { date: slot.date, meal: slot.meal }] });
    } }, h("option", { value: "" }, L.tt("from_leftovers") + "…"),
      options.map((s) => h("option", { value: s.id }, `${L.text(s.recipe.name_fi, s.recipe.name_en)} (${dayLabel(s.cook_date)})`)));
    return sel;
  }

  function dayView(d) {
    const slots = D.plan.slots.filter((s) => s.date === d.date);
    const we = d.type === "weekend";
    const today = d.date === D.today;
    return h("section", { class: "panel day" + (we ? " we" : "") + (today ? " today" : "") },
      h("header", { class: "dhead" },
        h("h3", {}, dayLabel(d.date, true)),
        h("button", { type: "button", class: "daytype small" + (we ? " on" : ""), title: L.both("switch_day"),
          onclick: () => call("/api/plan/day", { plan_id: D.plan.id, date: d.date, type: we ? "weekday" : "weekend" }) },
          L.t(we ? "weekend_day" : "weekday_day", { inline: true })),
        d.fi && d.source !== "weekend" ? h("small", { class: "why" }, L.bi(d.fi, d.en, { inline: true })) : null,
        d.source === "manual" ? h("button", { type: "button", class: "small ghost", onclick: () => call("/api/plan/day", { plan_id: D.plan.id, date: d.date, type: null }) },
          "↺ ", L.t("reset_day", { inline: true })) : null,
        h("span", { class: "spacer" }),
        slots.some((s) => s.meal === "breakfast") ? null
          : h("button", { type: "button", class: "small ghost", onclick: () => chooseFor({ date: d.date, meal: "breakfast" }) }, "+ ", L.t("add_breakfast", { inline: true }))),
      slots.map(slotView));
  }

  function extrasView() {
    const xs = D.plan.sessions.filter((s) => EXTRAS.includes(s.recipe.category));
    return h("section", { class: "panel extras" },
      h("h2", {}, L.t("also_this_week")),
      h("p", { class: "hint" }, L.t("also_hint")),
      xs.length ? h("div", { class: "xlist" }, xs.map((s) => h("div", { class: "sess cook" },
        h("div", { class: "sname" },
          h("a", { href: `/recipes/${s.recipe_id}` }, recipeName(s.recipe)),
          h("div", { class: "badges" },
            label(V, "categories", s.recipe.category, { inline: true }),
            h("span", { class: "badge" }, s.cook_date ? dayLabel(s.cook_date) : L.t("sometime", { inline: true })),
            s.scale !== 1 ? h("span", { class: "badge scale" }, `×${L.num(s.scale)}`) : null),
          warnList(s.warnings)),
        h("div", { class: "sbtns" },
          h("button", { type: "button", class: "icon ghost small", title: L.both("edit_meal"), onclick: () => editSession(s) }, "✎"),
          h("button", { type: "button", class: "icon ghost small danger", title: L.both("remove_meal"), onclick: () => call("/api/plan/session/delete", { id: s.id }) }, "✕"))))) : null,
      h("div", { class: "row" }, EXTRAS.map((k) =>
        h("button", { type: "button", onclick: () => addExtra(k) }, "+ ", L.t("add_" + k, { inline: true })))));
  }

  function render() {
    L.fill();
    drawPeriod();
    const main = $("main");
    if (!D.plan) { main.replaceChildren(startPanel()); return; }
    const panels = [toolbar()];
    if (editingPeople) {
      panels.push(peoplePanel(async () => {
        if (await call("/api/plan/people", { id: D.plan.id, attendance: people, guests })) { editingPeople = false; render(); }
      }, L.t("save_people", { inline: true }), h("button", { type: "button", class: "ghost", onclick: () => { editingPeople = false; render(); } }, L.t("cancel", { inline: true }))));
    }
    panels.push(...summary());
    panels.push(h("div", { class: "days" }, D.frame.days.map(dayView)));
    panels.push(extrasView());
    main.replaceChildren(...panels);
    showOffline(main);
  }

  // ---------------- changing sessions ----------------
  function saveSession(s, change) {
    return call("/api/plan/session/save", {
      id: s.id, recipe_id: s.recipe_id, cook_date: s.cook_date, slots: s.slots, scale: s.scale_set ? s.scale : null,
      locked: true, ...change,
    });
  }

  async function chooseFor(slot) {
    const cats = slot.meal === "breakfast" ? ["breakfast"] : ["food"];
    const id = await pickRecipe({ categories: cats, date: slot.date, meal: slot.meal });
    if (id) call("/api/plan/session/save", { plan_id: D.plan.id, recipe_id: id, slots: [{ date: slot.date, meal: slot.meal }] });
  }

  async function addExtra(kind) {
    const res = await pickRecipe({ categories: [kind], withDay: true });
    if (res) call("/api/plan/session/save", { plan_id: D.plan.id, recipe_id: res.id ?? res, cook_date: res.day || null, slots: [] });
  }

  /** Recipe picker. Resolves with a recipe id (or {id, day} when withDay), or null. */
  async function pickRecipe({ categories, date, meal, session, withDay }) {
    let cands = {};
    try {
      const q = new URLSearchParams({ plan: D.plan.id });
      if (date) q.set("date", date);
      if (meal) q.set("meal", meal);
      if (session) q.set("session", session);
      cands = Object.fromEntries((await api.get("/api/plan/candidates?" + q)).candidates.map((c) => [c.id, c]));
    } catch (e) { toast(e.message, true); return null; }
    return new Promise((resolve) => {
      const list = Object.values(R).filter((r) => categories.includes(r.category));
      const search = h("input", { type: "search", placeholder: L.both("search_recipes"), autocomplete: "off" });
      const onlyFit = h("input", { type: "checkbox", checked: true });
      const daySel = withDay ? h("select", {}, h("option", { value: "" }, L.tt("sometime")),
        D.frame.days.map((d) => h("option", { value: d.date }, dayLabel(d.date)))) : null;
      const box = h("div", { class: "picks" });
      let result = null;
      const blocking = (c) => (c?.warnings || []).filter((w) => w.code !== "repeat");
      function draw() {
        const q = search.value;
        const rows = list
          .map((r) => ({ r, score: matchScore(q, [r.name_fi, r.name_en, ...(r.ingredient_names || [])]), c: cands[r.id] }))
          .filter((x) => x.score > 0 && (!onlyFit.checked || !blocking(x.c).length))
          .sort((a, b) => blocking(a.c).length - blocking(b.c).length || b.score - a.score ||
            L.text(a.r.name_fi, a.r.name_en).localeCompare(L.text(b.r.name_fi, b.r.name_en), L.main));
        const hl = highlighter(q);
        box.replaceChildren(...(rows.length ? rows.map(({ r, c }) => h("button", { type: "button", class: "pick", onclick: () => {
          result = withDay ? { id: r.id, day: daySel.value } : r.id;
          dlg.close();
        } },
          r.cover ? h("img", { class: "pthumb", src: r.cover, alt: "", loading: "lazy" }) : h("span", { class: "pthumb none", "aria-hidden": "true" }, "🍽"),
          h("span", { class: "pbody" },
            h("span", { class: "pname" }, L.bi(r.name_fi, r.name_en, { hl }), r.favourite ? h("span", { class: "fav" }, " ★") : null),
            h("span", { class: "badges" },
              r.perishable ? h("span", { class: "badge fresh" }, "⏳") : null,
              r.day_type !== "either" ? label(V, "day_types", r.day_type, { inline: true }) : null,
              r.season !== "any" ? label(V, "seasons", r.season, { inline: true }) : null),
            warnList(c?.warnings)))) : [h("p", { class: "empty" }, L.t("menu_empty"))]));
      }
      search.oninput = draw;
      onlyFit.onchange = draw;
      const dlg = h("dialog", { class: "picker" },
        h("form", { method: "dialog" },
          h("h2", {}, L.t("pick_recipe"), date ? h("small", { class: "muted" }, " · ", dayLabel(date), meal ? [" ", mealName(meal)] : null) : null),
          daySel ? h("label", { class: "field" }, L.t("cook_day"), daySel) : null,
          search,
          h("label", { class: "check" }, onlyFit, L.t("only_fitting", { inline: true })),
          box,
          h("div", { class: "actions" }, h("button", { type: "button", onclick: () => dlg.close() }, L.t("cancel", { inline: true })))));
      dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
      document.body.append(dlg);
      draw();
      dlg.showModal();
      search.focus();
    });
  }

  /** Change a session: recipe, the day it's cooked, which meals it covers, the amount. */
  function editSession(s) {
    const extra = EXTRAS.includes(s.recipe.category);
    let recipeId = s.recipe_id;
    const name = h("div", { class: "pname" }, recipeName(s.recipe));
    const change = h("button", { type: "button", class: "small", onclick: async () => {
      const id = await pickRecipe({ categories: [s.recipe.category], session: s.id, date: s.slots[0]?.date, meal: s.slots[0]?.meal });
      if (id) { recipeId = id; name.replaceChildren(recipeName(R[id])); }
    } }, L.t("change_recipe", { inline: true }));
    const scale = h("input", { type: "text", inputmode: "decimal", value: s.scale_set ? L.num(s.scale) : "", placeholder: `${L.num(s.scale)} (${L.tt("amount_hint").split(".")[0].toLowerCase()})` });
    const fields = [];
    let cookSel, boxes = [];
    if (extra) {
      cookSel = h("select", {}, h("option", { value: "" }, L.tt("sometime")),
        D.frame.days.map((d) => h("option", { value: d.date, selected: d.date === s.cook_date }, dayLabel(d.date))));
      fields.push(h("label", { class: "field" }, L.t("cook_day"), cookSel));
    } else {
      const all = D.plan.slots.filter((x) => x.meal !== "breakfast" || s.slots.some((y) => y.date === x.date && y.meal === "breakfast"));
      cookSel = h("select", {}, D.frame.days.map((d) => h("option", { value: d.date, selected: d.date === s.cook_date }, dayLabel(d.date))));
      const covers = h("div", { class: "covers" });
      const drawCovers = () => {
        const from = cookSel.value;
        const until = new Date(dd(from).getTime() + (Math.max(s.recipe.keeps_days, 1) + 1) * 864e5).toISOString().slice(0, 10);
        boxes = all.filter((x) => x.date >= from && x.date <= until).map((x) => {
          const on = s.slots.some((y) => y.date === x.date && y.meal === x.meal);
          const cb = h("input", { type: "checkbox", checked: on });
          cb.slot = { date: x.date, meal: x.meal };
          const others = x.sessions.filter((id) => id !== s.id).map(sessionById).filter(Boolean);
          return h("label", { class: "check" }, cb, h("span", {}, dayLabel(x.date), " ", mealName(x.meal),
            others.length ? h("small", {}, others.map((o) => L.text(o.recipe.name_fi, o.recipe.name_en)).join(", ")) : null));
        });
        covers.replaceChildren(...boxes);
      };
      cookSel.onchange = drawCovers;
      drawCovers();
      fields.push(h("label", { class: "field" }, L.t("cook_day"), cookSel), h("div", { class: "field" }, L.t("eaten_at"), covers));
    }
    const dlg = h("dialog", {},
      h("form", { method: "dialog" },
        h("h2", {}, L.t("edit_meal")),
        h("div", { class: "row" }, name, change),
        ...fields,
        h("label", { class: "field" }, L.t("amount"), scale, h("small", {}, L.t("amount_hint"))),
        h("div", { class: "actions" },
          h("button", { type: "button", onclick: () => dlg.close() }, L.t("cancel", { inline: true })),
          h("button", { type: "submit", class: "primary" }, L.t("save", { inline: true })))));
    dlg.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const slots = extra ? [] : boxes.map((b) => b.querySelector("input")).filter((cb) => cb.checked).map((cb) => cb.slot);
      const ok = await call("/api/plan/session/save", { id: s.id, recipe_id: recipeId, cook_date: cookSel.value || null, slots,
        scale: scale.value.trim() || null, locked: true });
      if (ok) dlg.close();
    });
    dlg.addEventListener("close", () => dlg.remove());
    document.body.append(dlg);
    dlg.showModal();
  }

  // ---------------- start ----------------
  document.addEventListener("DOMContentLoaded", async () => {
    try {
      V = await vocab();
      R = Object.fromEntries((await api.get("/api/recipes")).recipes.map((r) => [r.id, r]));
    } catch (e) { $("main").replaceChildren(h("p", { class: "empty" }, e.message)); return; }
    $("prev").onclick = () => load(D.prev);
    $("next").onclick = () => load(D.next);
    L.onChange(() => D && render());
    load(new URLSearchParams(location.search).get("start"));
  });
})();

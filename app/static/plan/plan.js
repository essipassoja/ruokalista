// The weekly planner: 1. who eats which meals, 2. special food we have this week, 3. the suggested week,
// day by day, where any meal can be changed.
// Every change goes to the server, which sends the whole plan back; this page only draws it.
(function () {
  const EXTRAS = ["baked", "drink", "preserve"];
  let D = null, V = null, R = {};          // the plan view, vocab, recipes by id
  let people = null, guests = null;        // being edited on the "who eats" panel
  let specials = null;                     // special food chosen: {recipe id: date or ""}
  let notCooked = null;                    // last week's dishes not cooked: Set of session ids, moved to this week
  let startStep = 1;                       // a new plan: 1 who eats, (2 last week), then special food
  let editingPeople = false, editingSpecials = false, editingLast = false;

  // ---------------- small helpers ----------------
  const dd = (iso) => new Date(iso + "T12:00:00");
  const dayLabel = L.day;
  const mealName = (m, inline = true) => L.t("meal_" + m, { inline });
  const recipeName = (r, opts) => L.bi(r.name_fi, r.name_en, opts);
  const sessionById = (id) => D.plan.sessions.find((s) => s.id === id);
  const memberName = (id) => (D.members.find((m) => m.id === Number(id)) || {}).name || "?";
  /** A confirmed week is only looked at: changing it starts with "Undo confirm". */
  const canEdit = () => D.plan.status !== "confirmed";
  const warnList = (ws) => ws && ws.length
    ? h("ul", { class: "warns" }, ws.map((w) => h("li", { class: w.code === "repeat" ? "soft" : "" }, L.bi(w.fi, w.en, { inline: true }))))
    : null;

  async function call(url, body) {
    try {
      const v = await api.post(url, body);
      D = { ...D, ...v };
      render();
      return true;
    } catch (e) {
      toast(e.message, true);
      await refreshIfConfirmed();
      return false;
    }
  }

  /** A change was refused: if the week was confirmed on another phone meanwhile, show it as it is now. */
  async function refreshIfConfirmed() {
    if (!D.plan || !canEdit()) return;
    try {
      const v = await api.get("/api/plan?start=" + D.start);
      if (v.plan?.status !== "confirmed") return;
      D = v;
      document.querySelectorAll("dialog[open]").forEach((d) => d.close());
      render();
    } catch { /* the first message already told that it didn't work */ }
  }

  async function load(start) {
    try {
      D = await api.get("/api/plan" + (start ? "?start=" + start : ""));
    } catch (e) {
      $("main").replaceChildren(h("p", { class: "empty" }, e.message));
      return;
    }
    history.replaceState(null, "", "/plan?start=" + D.start);
    editingPeople = editingSpecials = editingLast = false;
    people = guests = specials = notCooked = null;
    startStep = 1;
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

  // ---------------- step 1: who eats which meals ----------------
  /** A day × meal matrix: each cell has a button per family member, on when they eat that meal.
   *  It starts from the usual days in settings (D.defaults); people holds this week's answers. */
  function peoplePanel(onDone, doneLabel, secondary) {
    const usual = D.defaults;
    const lunchOf = (m) => people.lunch[m.id] ?? usual.lunch[m.id] ?? [];
    const awayOf = (m) => people.dinner_away[m.id] ?? [];
    const eats = (m, day, meal) => meal === "lunch" ? lunchOf(m).includes(day) : !awayOf(m).includes(day);
    const box = h("section", { class: "panel people" });
    people.out = people.out || [];

    function toggle(m, day, meal) {
      const part = meal === "lunch" ? "lunch" : "dinner_away";
      const cur = new Set(meal === "lunch" ? lunchOf(m) : awayOf(m));
      if (cur.has(day)) cur.delete(day); else cur.add(day);
      people[part][m.id] = [...cur].sort();
      redraw();
    }
    function cell(d, meal) {
      if (!d.meals.includes(meal)) return h("div", { class: "mcell none" }, "–");
      if (people.out.includes(`${d.date} ${meal}`)) return h("div", { class: "mcell out" }, "🍽 ", L.t("eating_out", { inline: true }));
      return h("div", { class: "mcell" }, D.members.map((m) => {
        const on = eats(m, d.date, meal);
        return h("button", { type: "button", class: "who" + (on ? " on" : ""), "aria-pressed": String(on),
          title: `${m.name} · ${L.tt("meal_" + meal)}`, onclick: () => toggle(m, d.date, meal) }, m.name);
      }));
    }

    function redraw() {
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
      // meals the whole family eats out: nothing cooked or bought for them
      const outSel = h("select", {}, D.frame.days.flatMap((d) => d.meals.filter((m) => !people.out.includes(`${d.date} ${m}`))
        .map((m) => h("option", { value: `${d.date} ${m}` }, `${dayLabel(d.date)} · ${L.tt("meal_" + m)}`))));
      const outBox = h("div", { class: "eat-out" },
        h("h3", {}, "🍽 ", L.t("eating_out_q", { inline: true })),
        h("p", { class: "hint" }, L.t("eating_out_hint")),
        people.out.length ? h("div", { class: "row" }, people.out.map((key) => {
          const [day, meal] = key.split(" ");
          return h("span", { class: "chip" }, `${dayLabel(day)} · ${L.tt("meal_" + meal)}`,
            h("button", { type: "button", class: "icon ghost small", "aria-label": L.both("remove_meal"),
              onclick: () => { people.out = people.out.filter((x) => x !== key); redraw(); } }, "✕"));
        })) : null,
        h("div", { class: "row" }, outSel,
          h("button", { type: "button", onclick: () => { if (outSel.value) { people.out = [...people.out, outSel.value].sort(); redraw(); } } },
            "+ ", L.t("add_eating_out", { inline: true }))));
      box.replaceChildren(...[
        h("h2", {}, L.t("who_home")),
        h("p", { class: "hint" }, L.t("who_home_hint")),
        outBox,
        D.members.length ? null : h("p", { class: "note" }, L.t("no_family"), " ", h("a", { href: "/settings" }, L.t("settings", { inline: true }))),
        D.members.length ? h("div", { class: "matrix" },
          h("div", { class: "mrow mhead" }, h("span", {}), h("span", {}, L.t("meal_lunch")), h("span", {}, L.t("meal_dinner"))),
          D.frame.days.map((d) => h("div", { class: "mrow" + (d.type === "weekend" ? " we" : "") },
            h("span", { class: "mday" }, dayLabel(d.date)), cell(d, "lunch"), cell(d, "dinner")))) : null,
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

  // ---------------- step 2: special food ----------------
  /** Special food recipes (moose, reindeer…) to tick, each for a chosen dinner or any. chosen: {recipe id: date or ""}. */
  function specialsPanel(chosen, buttons) {
    const box = h("section", { class: "panel specials" });
    const dinners = D.frame.days.filter((d) => d.meals.includes("dinner"));
    const onMenu = new Set((D.plan?.sessions || []).map((s) => s.recipe_id));
    const list = Object.values(R).filter((r) => r.special && r.category === "food" && r.dish !== "side")
      .sort((a, b) => L.text(a.name_fi, a.name_en).localeCompare(L.text(b.name_fi, b.name_en), L.main));
    function redraw() {
      box.replaceChildren(
        h("h2", {}, L.t("specials_q")),
        h("p", { class: "hint" }, L.t("specials_hint")),
        list.length ? h("div", { class: "splist" }, list.map((r) => {
          const on = r.id in chosen;
          const there = onMenu.has(r.id);
          const day = h("select", { class: "small", disabled: !on, onchange: (e) => { chosen[r.id] = e.target.value; } },
            h("option", { value: "" }, L.tt("any_dinner")),
            dinners.map((d) => h("option", { value: d.date, selected: chosen[r.id] === d.date }, `${dayLabel(d.date)} · ${L.tt("meal_dinner")}`)));
          return h("div", { class: "sprow" + (on ? " on" : "") },
            h("label", { class: "check" },
              h("input", { type: "checkbox", checked: on, disabled: there, onchange: (e) => {
                if (e.target.checked) chosen[r.id] = ""; else delete chosen[r.id];
                redraw();
              } }),
              r.cover ? h("img", { class: "sthumb", src: r.cover, alt: "", loading: "lazy" }) : null,
              h("span", { class: "spname" }, L.bi(r.name_fi, r.name_en),
                there ? h("span", { class: "badge" }, L.t("on_menu", { inline: true })) : null)),
            there ? null : day);
        })) : h("p", { class: "note" }, L.t("no_specials"), " ", h("a", { href: "/recipes" }, L.t("recipes", { inline: true }))),
        h("div", { class: "row actions" }, buttons));
    }
    redraw();
    return box;
  }
  const specialsList = (chosen) => Object.entries(chosen).map(([id, date]) => ({ recipe_id: Number(id), date: date || null }));

  // ---------------- step 2: last week's dishes ----------------
  /** Last week's dishes, ticked as cooked; unticked ones (in notCooked) move to this week. */
  function lastWeekPanel(notCooked, buttons) {
    const box = h("section", { class: "panel last-week" });
    function redraw() {
      box.replaceChildren(
        h("h2", {}, L.t("last_week_q")),
        h("p", { class: "hint" }, L.t("last_week_hint")),
        h("div", { class: "splist" }, D.carry_options.map((o) => {
          const moving = notCooked.has(o.id);
          return h("div", { class: "sprow" + (moving ? " moving" : "") },
            h("label", { class: "check" },
              h("input", { type: "checkbox", checked: !moving, onchange: (e) => {
                if (e.target.checked) notCooked.delete(o.id); else notCooked.add(o.id);
                redraw();
              } }),
              o.cover ? h("img", { class: "sthumb", src: o.cover, alt: "", loading: "lazy" }) : null,
              h("span", { class: "spname" }, L.bi(o.fi, o.en),
                o.sides.length ? h("small", { class: "muted" }, "＋ ", o.sides.map((s) => L.text(s.fi, s.en)).join(", ")) : null,
                h("small", { class: "muted" }, o.cook_date ? dayLabel(o.cook_date) : "", " · ",
                  moving ? h("strong", {}, "→ ", L.t("moves_here", { inline: true })) : L.t("cooked_it", { inline: true })))));
        })),
        h("div", { class: "row actions" }, buttons));
    }
    redraw();
    return box;
  }

  /** The steps of starting a week: last week's dishes are asked about only when there are some. */
  const stages = () => ["people", ...(D.carry_options?.length ? ["last"] : []), "specials"];

  function steps(stage) {
    const keys = [...stages(), "menu"];
    const n = keys.indexOf(stage);
    return h("ol", { class: "steps" }, keys.map((k, i) =>
      h("li", { class: i === n ? "on" : i < n ? "done" : "" }, h("span", { class: "snum" }, i < n ? "✓" : String(i + 1)), L.t("step_" + k, { inline: true }))));
  }

  /** No plan yet: who eats (and eating out), last week's uncooked dishes, special food, then the menu is made. */
  function startPanel() {
    people = people || JSON.parse(JSON.stringify(D.defaults));
    guests = guests || {};
    specials = specials || {};
    notCooked = notCooked || new Set();
    const create = (suggest) => call("/api/plan/create", { start: D.start, attendance: people, guests, suggest,
      specials: specialsList(specials), carry: [...notCooked] });
    const all = stages();
    const stage = all[Math.min(startStep, all.length) - 1];
    const goto = (n) => { startStep = n; render(); window.scrollTo(0, 0); };
    const back = h("button", { type: "button", class: "ghost", onclick: () => goto(startStep - 1) }, "← ", L.t("back", { inline: true }));
    const next = h("button", { type: "button", class: "primary", onclick: () => goto(startStep + 1) }, L.t("next", { inline: true }), " →");
    if (stage === "specials") {
      return [steps(stage), specialsPanel(specials, [
        back,
        h("span", { class: "spacer" }),
        h("button", { type: "button", class: "ghost", onclick: () => create(false) }, L.t("start_empty", { inline: true })),
        h("button", { type: "button", class: "primary", onclick: () => create(true) }, L.t("make_menu", { inline: true }), " →")])];
    }
    if (stage === "last") return [steps(stage), lastWeekPanel(notCooked, [back, h("span", { class: "spacer" }), next])];
    return [steps(stage), peoplePanel(() => goto(2), h("span", {}, L.t("next", { inline: true }), " →"))];
  }

  // ---------------- the plan ----------------
  function toolbar() {
    const p = D.plan;
    return h("div", { class: "toolbar" },
      h("button", { type: "button", "aria-pressed": String(editingPeople), onclick: () => {
        editingPeople = !editingPeople;
        people = JSON.parse(JSON.stringify(p.attendance));
        guests = JSON.parse(JSON.stringify(p.guests));
        render();
      } }, "👪 ", L.t("edit_people", { inline: true })),
      h("button", { type: "button", "aria-pressed": String(editingSpecials), onclick: () => {
        editingSpecials = !editingSpecials;
        specials = {};
        render();
      } }, "✦ ", L.t("step_specials", { inline: true })),
      // last week's dishes, also after the week was planned (only those not moved yet)
      D.carry_options?.length ? h("button", { type: "button", "aria-pressed": String(editingLast), onclick: () => {
        editingLast = !editingLast;
        notCooked = new Set();
        render();
      } }, "↪ ", L.t("step_last", { inline: true })) : null);
  }

  /** In the "Every meal is planned" box: suggest again, confirm and delete, or for a confirmed week the grocery list and undo. */
  function weekButtons() {
    const p = D.plan;
    return h("div", { class: "row week-actions" }, canEdit() ? [
      h("button", { type: "button", onclick: () => { if (confirm(L.both("suggest_again_q"))) call("/api/plan/suggest", { id: p.id }); } },
        "⟳ ", L.t("suggest_again", { inline: true })),
      h("button", { type: "button", class: "primary", onclick: confirmWeek }, "✓ ", L.t("confirm_week", { inline: true })),
      h("span", { class: "spacer" }),
      h("button", { type: "button", class: "ghost danger", onclick: async () => {
        if (confirm(L.both("delete_plan_q"))) { await call("/api/plan/delete", { id: p.id }); people = guests = null; }
      } }, L.t("delete_plan", { inline: true })),
    ] : [
      h("a", { class: "btn primary", href: "/groceries?show=" + p.id }, "🛒 ", L.t("grocery_list", { inline: true })),
      h("button", { type: "button", onclick: () => call("/api/plan/status", { id: p.id, confirmed: false }) }, L.t("unconfirm", { inline: true })),
    ]);
  }

  /** Confirm week: the grocery list is made, regular items are offered. The page stays on the week, now confirmed. */
  async function confirmWeek() {
    if (!(await call("/api/plan/status", { id: D.plan.id, confirmed: true }))) return;
    await moreDialog(D.plan.id, { afterConfirm: true });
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
        p.piltti ? h("span", { class: "badge" }, "🍼 ", L.t("piltti_jars", { inline: true }), ` × ${p.piltti}`) : null),
      weekButtons()));
    return parts;
  }

  /** A holiday in this period: its dishes as tick boxes; baking and drinks are only offered. */
  function holidayPanel(hol) {
    const meals = hol.dishes.filter((d) => ["food", "breakfast"].includes(d.category));
    const extras = hol.dishes.filter((d) => !["food", "breakfast"].includes(d.category));
    const box = (d) => h("label", { class: "check" + (d.fits ? "" : " muted") },
      h("input", { type: "checkbox", checked: d.sessions.length > 0, disabled: !canEdit() || (!d.fits && !d.sessions.length),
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
    const sides = D.plan.sessions.filter((x) => x.side_of === s.id);
    if (!isCook) {
      return h("div", { class: "sess left" },
        h("div", { class: "sname" }, h("span", { class: "lbl" }, "↺ ", L.t("leftovers", { inline: true }), ": "),
          h("a", { href: `/recipes/${s.recipe_id}` }, recipeName(r, { inline: true })),
          ...sides.flatMap((x) => [" + ", h("a", { href: `/recipes/${x.recipe_id}` }, recipeName(x.recipe, { inline: true }))]),
          h("small", { class: "muted" }, " (", dayLabel(first.date), ")")),
        !canEdit() ? null : h("div", { class: "sbtns" },
          h("button", { type: "button", class: "icon ghost small", title: L.both("change_meal"), onclick: () => cookInstead(s, slot) }, "⇄"),
          h("button", { type: "button", class: "icon ghost small", title: L.both("remove_leftovers"),
            onclick: () => saveSession(s, { slots: s.slots.filter((x) => !(x.date === slot.date && x.meal === slot.meal)) }) }, "✕")));
    }
    const food = r.category === "food";
    return h("div", { class: "sess cook" + (s.locked ? " locked" : "") + (s.moved ? " moved" : "") },
      r.cover ? h("img", { class: "sthumb", src: r.cover, alt: "", loading: "lazy" }) : null,
      h("div", { class: "sname" },
        h("a", { href: `/recipes/${s.recipe_id}` }, recipeName(r)),
        h("div", { class: "badges" },
          h("span", { class: "badge scale", title: `${L.num(s.portions_needed)} ${L.tt("portions_short")}` }, `${L.tt("cook")} ×${L.num(s.scale)}`),
          r.perishable ? h("span", { class: "badge fresh" }, "⏳ ", s.window === "extra" ? L.t("from_extra_run", { inline: true }) : L.t("perishable", { inline: true })) : null,
          r.not_for_kids ? h("span", { class: "badge kids" }, L.t("not_for_kids", { inline: true }), s.piltti ? ` · 🍼×${s.piltti}` : "") : null,
          r.favourite ? h("span", { class: "badge fav" }, "★") : null,
          s.holiday ? h("span", { class: "badge hol" }, "✶") : null,
          s.carried ? h("span", { class: "badge carried", title: L.both("carried_hint") }, "↪ ", L.t("carried_badge", { inline: true })) : null,
          s.moved ? h("span", { class: "badge moved" }, L.t("moved_badge", { inline: true })) : null,
          s.cook_date && s.cook_date < first.date ? h("span", { class: "badge" }, L.t("made_on", { inline: true }), " ", dayLabel(s.cook_date)) : null),
        warnList(s.warnings),
        sides.map(sideView),
        s.needs_side ? h("div", { class: "side missing" },
          h("span", { class: "slbl" }, "＋ ", L.t("no_side", { inline: true })),
          !canEdit() ? null : h("span", { class: "sidebtns" },
            h("button", { type: "button", class: "small", onclick: () => call("/api/plan/session/side", { id: s.id }) }, "⟳ ", L.t("suggest_side", { inline: true })),
            h("button", { type: "button", class: "small ghost", onclick: () => chooseSide(s) }, L.t("choose", { inline: true }), "…")))
          // any main can have (more) sides: several for a holiday dinner, or salad with a complete meal
          : food && canEdit() ? h("button", { type: "button", class: "small ghost addside", onclick: () => addSide(s) }, "＋ ", L.t("add_side", { inline: true })) : null),
      !canEdit() ? null : h("div", { class: "sbtns" },
        ...(food ? moveArrows(s) : []),
        h("button", { type: "button", class: "icon ghost small" + (s.locked ? " on" : ""), title: L.both(s.locked ? "unlock" : "lock"),
          "aria-pressed": String(s.locked), onclick: () => call("/api/plan/session/lock", { id: s.id, locked: !s.locked }) }, s.locked ? "🔒" : "🔓"),
        food ? h("button", { type: "button", class: "icon ghost small", title: L.both("swap"), onclick: () => call("/api/plan/session/swap", { id: s.id }) }, "⟳") : null,
        food && nextDinnerFree(s) ? h("button", { type: "button", class: "ghost small", title: L.both("extend_day_hint"),
          onclick: () => call("/api/plan/session/extend", { id: s.id }) }, L.t("extend_day", { inline: true })) : null,
        h("button", { type: "button", class: "icon ghost small", title: L.both("change_meal"), onclick: () => changeSession(s) }, "⇄"),
        h("button", { type: "button", class: "icon ghost small", title: L.both("edit_meal"), onclick: () => editSession(s) }, "✎"),
        h("button", { type: "button", class: "icon ghost small danger", title: L.both("remove_meal"), onclick: () => call("/api/plan/session/delete", { id: s.id }) }, "✕")));
  }

  /** The dinner after a dish's last dinner, if it's in this period and nothing is on it: "+1 day" can take it. */
  function nextDinnerFree(s) {
    const dinners = s.slots.filter((x) => x.meal === "dinner").map((x) => x.date).sort();
    if (!dinners.length) return false;
    const i = D.frame.days.findIndex((d) => d.date === dinners[dinners.length - 1]);
    const nxt = i >= 0 ? D.frame.days[i + 1] : null;
    const slot = nxt && D.plan.slots.find((x) => x.date === nxt.date && x.meal === "dinner");
    return Boolean(slot && !slot.sessions.length);
  }

  /** A side dish under its main: what it is, how much, and its own buttons. */
  function sideView(x) {
    return h("div", { class: "side" },
      h("span", { class: "slbl" }, "＋ ", h("a", { href: `/recipes/${x.recipe_id}` }, recipeName(x.recipe, { inline: true })),
        h("span", { class: "badge scale" }, `×${L.num(x.scale)}`)),
      !canEdit() ? null : h("span", { class: "sidebtns" },
        h("button", { type: "button", class: "icon ghost small", title: L.both("swap_side"), onclick: () => call("/api/plan/session/swap", { id: x.id }) }, "⟳"),
        h("button", { type: "button", class: "icon ghost small", title: L.both("change_side"), onclick: () => changeSession(x) }, "⇄"),
        h("button", { type: "button", class: "icon ghost small", title: L.both("edit_side"), onclick: () => editSession(x) }, "✎"),
        h("button", { type: "button", class: "icon ghost small danger", title: L.both("remove_side"), onclick: () => call("/api/plan/session/delete", { id: x.id }) }, "✕")),
      warnList(x.warnings));
  }

  function slotView(slot) {
    const sess = slot.sessions.map(sessionById).filter((s) => s && !s.side_of);   // sides are drawn with their main
    const info = [`${slot.people} ${L.tt("people_short")}`];
    if (slot.people) info.push(`${L.num(slot.portions, 1)} ${L.tt("portions_short")}`);
    if (slot.guests) info.push(`+${slot.guests.adults + slot.guests.kids} ${L.tt("guests_short")}`);
    let body;
    if (sess.length) {
      body = sess.map((s) => sessionView(s, slot));
      // several dishes for one meal: ham, fish and a casserole for Christmas dinner
      if (canEdit() && slot.meal !== "breakfast") body.push(h("button", { type: "button", class: "small ghost adddish",
        onclick: () => chooseFor(slot) }, "＋ ", L.t("add_dish", { inline: true })));
    } else if (slot.out) {
      body = h("p", { class: "muted gap out" }, "🍽 ", L.t("eating_out", { inline: true }));
    } else if (slot.from_last_week) {
      body = h("p", { class: "muted gap" }, "↺ ", L.t("from_last_week", { inline: true }));
    } else if (!slot.people && slot.meal !== "breakfast") {
      body = h("p", { class: "muted gap" }, L.t("nobody_home", { inline: true }));
    } else {
      body = h("div", { class: "gap" + (slot.warning ? " bad" : "") },
        h("span", {}, L.t("nothing_planned", { inline: true })),
        canEdit() ? h("button", { type: "button", class: "small", onclick: () => chooseFor(slot) }, L.t("choose", { inline: true })) : null,
        canEdit() && slot.meal === "lunch" ? leftoverMenu(slot) : null);
    }
    return h("div", { class: "slot " + slot.meal + (sess.length ? "" : " empty") },
      h("div", { class: "meal" }, mealName(slot.meal, false), h("small", {}, info.join(" · "))),
      h("div", { class: "content" }, body));
  }

  /** ↑ / ↓ on a dish: cooked one meal earlier or later; its leftovers stay where they are. Off where there's no
   *  meal to go to, or another dish is cooked there. */
  function moveArrows(s) {
    const first = s.slots[0];
    if (!first || first.meal === "breakfast" || s.side_of) return [];
    const order = D.plan.slots.filter((x) => x.meal !== "breakfast");
    const i = order.findIndex((x) => x.date === first.date && x.meal === first.meal);
    const arrow = (dir, sign, key) => {
      const to = order[i + dir];
      const taken = to && to.sessions.some((id) => {
        const o = sessionById(id);
        return o && o.id !== s.id && !o.side_of && o.slots[0]?.date === to.date && o.slots[0]?.meal === to.meal;
      });
      return h("button", { type: "button", class: "icon ghost small", disabled: i < 0 || !to || taken, title: L.both(key),
        "aria-label": L.both(key), onclick: () => call("/api/plan/session/move", { id: s.id, dir }) }, sign);
    };
    return [arrow(-1, "↑", "move_cook_up"), arrow(1, "↓", "move_cook_down")];
  }

  // earlier dinners whose leftovers could cover a lunch
  function leftoverMenu(slot) {
    const options = D.plan.sessions.filter((s) => s.recipe.category === "food" && !s.side_of && s.cook_date && s.cook_date < slot.date &&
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
    const typeName = L.t(we ? "weekend_day" : "weekday_day", { inline: true });
    return h("section", { class: "panel day" + (we ? " we" : "") + (today ? " today" : "") },
      h("header", { class: "dhead" },
        h("h3", {}, dayLabel(d.date, true)),
        !canEdit() ? h("span", { class: "badge" }, typeName) : h("button", { type: "button", class: "daytype small" + (we ? " on" : ""), title: L.both("switch_day"),
          onclick: () => call("/api/plan/day", { plan_id: D.plan.id, date: d.date, type: we ? "weekday" : "weekend" }) },
          typeName),
        d.fi && d.source !== "weekend" ? h("small", { class: "why" }, L.bi(d.fi, d.en, { inline: true })) : null,
        canEdit() && d.source === "manual" ? h("button", { type: "button", class: "small ghost", onclick: () => call("/api/plan/day", { plan_id: D.plan.id, date: d.date, type: null }) },
          "↺ ", L.t("reset_day", { inline: true })) : null,
        h("span", { class: "spacer" }),
        !canEdit() || slots.some((s) => s.meal === "breakfast") ? null
          : h("button", { type: "button", class: "small ghost", onclick: () => chooseFor({ date: d.date, meal: "breakfast" }) }, "+ ", L.t("add_breakfast", { inline: true }))),
      slots.map(slotView));
  }

  function extrasView() {
    const xs = D.plan.sessions.filter((s) => EXTRAS.includes(s.recipe.category));
    if (!canEdit() && !xs.length) return null;
    return h("section", { class: "panel extras" },
      h("h2", {}, L.t("also_this_week")),
      canEdit() ? h("p", { class: "hint" }, L.t("also_hint")) : null,
      xs.length ? h("div", { class: "xlist" }, xs.map((s) => h("div", { class: "sess cook" },
        h("div", { class: "sname" },
          h("a", { href: `/recipes/${s.recipe_id}` }, recipeName(s.recipe)),
          h("div", { class: "badges" },
            label(V, "categories", s.recipe.category, { inline: true }),
            h("span", { class: "badge" }, s.cook_date ? dayLabel(s.cook_date) : L.t("sometime", { inline: true })),
            s.scale !== 1 ? h("span", { class: "badge scale" }, `×${L.num(s.scale)}`) : null),
          warnList(s.warnings)),
        !canEdit() ? null : h("div", { class: "sbtns" },
          h("button", { type: "button", class: "icon ghost small", title: L.both("edit_meal"), onclick: () => editSession(s) }, "✎"),
          h("button", { type: "button", class: "icon ghost small danger", title: L.both("remove_meal"), onclick: () => call("/api/plan/session/delete", { id: s.id }) }, "✕"))))) : null,
      !canEdit() ? null : h("div", { class: "row" }, EXTRAS.map((k) =>
        h("button", { type: "button", onclick: () => addExtra(k) }, "+ ", L.t("add_" + k, { inline: true })))));
  }

  function render() {
    L.fill();
    drawPeriod();
    const main = $("main");
    if (!D.plan) { main.replaceChildren(...startPanel()); return; }
    if (!canEdit()) editingPeople = editingSpecials = editingLast = false;
    if (editingLast && !D.carry_options?.length) editingLast = false;
    const panels = canEdit() ? [toolbar()] : [];
    if (editingLast) {
      const close = () => { editingLast = false; notCooked = null; render(); };
      panels.push(lastWeekPanel(notCooked, [
        h("span", { class: "spacer" }),
        h("button", { type: "button", class: "ghost", onclick: close }, L.t("cancel", { inline: true })),
        h("button", { type: "button", class: "primary", onclick: async () => {
          if (!notCooked.size) return close();
          if (await call("/api/plan/carry", { id: D.plan.id, sessions: [...notCooked] })) close();
        } }, L.t("move_dishes", { inline: true }))]));
    }
    if (editingPeople) {
      panels.push(peoplePanel(async () => {
        if (await call("/api/plan/people", { id: D.plan.id, attendance: people, guests })) { editingPeople = false; render(); }
      }, L.t("save_people", { inline: true }), h("button", { type: "button", class: "ghost", onclick: () => { editingPeople = false; render(); } }, L.t("cancel", { inline: true }))));
    }
    if (editingSpecials) {
      const close = () => { editingSpecials = false; specials = null; render(); };
      panels.push(specialsPanel(specials, [
        h("span", { class: "spacer" }),
        h("button", { type: "button", class: "ghost", onclick: close }, L.t("cancel", { inline: true })),
        h("button", { type: "button", class: "primary", onclick: async () => {
          if (!Object.keys(specials).length) return close();
          if (await call("/api/plan/specials", { id: D.plan.id, specials: specialsList(specials) })) close();
        } }, L.t("add_to_menu", { inline: true }))]));
    }
    panels.push(...summary());
    panels.push(h("div", { class: "days" }, D.frame.days.map(dayView)));
    panels.push(extrasView());
    main.replaceChildren(...panels.filter(Boolean));
    showOffline(main);
  }

  // ---------------- which one to buy ----------------
  /** A recipe picked by hand that gives a choice (butter or margarine): which one goes on the grocery list?
   *  Each tap is saved at once; closing without choosing keeps the recipe's first. Suggested dishes are
   *  asked about in "What else?" when the week is confirmed. */
  async function askOptions(recipeId) {
    if (!R[recipeId]?.has_options || !D?.plan) return;
    const mine = (v) => v.choices.filter((c) => c.recipe_id === recipeId);
    let choices;
    try { choices = mine(await api.get("/api/groceries?plan=" + D.plan.id)); } catch (e) { toast(e.message, true); return; }
    if (!choices.length) return;
    return new Promise((resolve) => {
      const box = h("div");
      const draw = () => box.replaceChildren(choicesView(V, choices, D.plan.id, (v) => { choices = mine(v); draw(); }));
      draw();
      const dlg = h("dialog", {},
        h("form", { method: "dialog" },
          h("h2", {}, L.t("choose_options")),
          h("p", { class: "hint" }, L.t("choose_options_hint")),
          box,
          h("p", { class: "hint" }, L.t("choose_options_later")),
          h("div", { class: "actions" }, h("button", { type: "submit", class: "primary" }, L.t("choose_options_ok", { inline: true })))));
      dlg.addEventListener("close", () => { dlg.remove(); resolve(); });
      document.body.append(dlg);
      dlg.showModal();
    });
  }

  // ---------------- changing sessions ----------------
  function saveSession(s, change) {
    return call("/api/plan/session/save", {
      id: s.id, recipe_id: s.recipe_id, cook_date: s.cook_date, slots: s.slots, scale: s.scale_set ? s.scale : null,
      locked: true, ...change,
    });
  }

  /** Another dish for a meal, chosen from the list: same day and meals. */
  async function changeSession(s) {
    const first = s.slots[0];
    const id = await pickRecipe({ categories: [s.recipe.category], session: s.id, date: first?.date, meal: first?.meal,
      filter: s.side_of ? isSide : notSide });
    if (!id || id === s.recipe_id) return;
    if (!await saveSession(s, { recipe_id: id, scale: null, ask_side: !s.side_of })) return;
    await askOptions(id);
    if (!s.side_of) askSide(s.id);
  }

  /** Right after a main that needs a side is chosen by hand: which side dish? Chosen from the side
   *  dishes, or "suggest one", or (when it has one already) keep that one. */
  async function askSide(mainId) {
    const main = sessionById(mainId);
    if (!main || main.recipe.dish !== "needs_side" || !Object.values(R).some(isSide)) return;
    const had = D.plan.sessions.find((x) => x.side_of === main.id);
    const first = main.slots[0];
    const id = await pickRecipe({ categories: ["food"], filter: isSide, session: main.id, date: first?.date, meal: first?.meal,
      title: h("span", {}, L.t("pick_side"), h("small", { class: "muted" }, " · ", recipeName(main.recipe, { inline: true }))),
      cancelLabel: had ? h("span", {}, L.t("keep", { inline: true }), ": ", recipeName(had.recipe, { inline: true })) : L.t("later", { inline: true }),
      suggestLabel: L.t("suggest_side", { inline: true }) });
    if (id === "suggest") call(had ? "/api/plan/session/swap" : "/api/plan/session/side", { id: had ? had.id : main.id });
    else if (id && had) { if (id !== had.recipe_id && await saveSession(had, { recipe_id: id, scale: null })) askOptions(id); }
    else if (id && await call("/api/plan/session/save", { plan_id: D.plan.id, recipe_id: id, side_of: main.id, slots: [] })) askOptions(id);
  }
  /** The main just added for a meal, to ask for its side. */
  const mainAt = (recipeId, slot) => D.plan.sessions.find((x) => !x.side_of && x.recipe_id === recipeId &&
    x.slots.some((y) => y.date === slot.date && y.meal === slot.meal));

  /** A side dish chosen for a main that has none. */
  async function chooseSide(main) {
    const first = main.slots[0];
    const id = await pickRecipe({ categories: ["food"], session: main.id, date: first?.date, meal: first?.meal, filter: isSide });
    if (id && await call("/api/plan/session/save", { plan_id: D.plan.id, recipe_id: id, side_of: main.id, slots: [] })) askOptions(id);
  }

  /** One more side dish for a main, chosen or suggested. */
  async function addSide(main) {
    const first = main.slots[0];
    const has = new Set(D.plan.sessions.filter((x) => x.side_of === main.id).map((x) => x.recipe_id));
    const id = await pickRecipe({ categories: ["food"], session: main.id, date: first?.date, meal: first?.meal,
      filter: (r) => isSide(r) && !has.has(r.id),
      title: h("span", {}, L.t("add_side"), h("small", { class: "muted" }, " · ", recipeName(main.recipe, { inline: true }))),
      suggestLabel: L.t("suggest_side", { inline: true }) });
    if (id === "suggest") call("/api/plan/session/side", { id: main.id });
    else if (id && await call("/api/plan/session/save", { plan_id: D.plan.id, recipe_id: id, side_of: main.id, slots: [] })) askOptions(id);
  }

  /** A lunch of leftovers gets its own dish instead. */
  async function cookInstead(s, slot) {
    const id = await pickRecipe({ categories: ["food"], date: slot.date, meal: slot.meal, filter: notSide });
    if (!id) return;
    const rest = s.slots.filter((x) => !(x.date === slot.date && x.meal === slot.meal));
    if (await saveSession(s, { slots: rest }) &&
        await call("/api/plan/session/save", { plan_id: D.plan.id, recipe_id: id, slots: [{ date: slot.date, meal: slot.meal }], ask_side: true })) {
      await askOptions(id);
      const main = mainAt(id, slot);
      if (main) askSide(main.id);
    }
  }

  async function chooseFor(slot) {
    const cats = slot.meal === "breakfast" ? ["breakfast"] : ["food"];
    const id = await pickRecipe({ categories: cats, date: slot.date, meal: slot.meal, filter: notSide });
    if (!id) return;
    if (await call("/api/plan/session/save", { plan_id: D.plan.id, recipe_id: id, slots: [{ date: slot.date, meal: slot.meal }], ask_side: true })) {
      await askOptions(id);
      const main = mainAt(id, slot);
      if (main) askSide(main.id);
    }
  }

  async function addExtra(kind) {
    const res = await pickRecipe({ categories: [kind], withDay: true });
    const id = res && (res.id ?? res);
    if (id && await call("/api/plan/session/save", { plan_id: D.plan.id, recipe_id: id, cook_date: res.day || null, slots: [] })) askOptions(id);
  }

  /** Recipe picker. Resolves with a recipe id (or {id, day} when withDay), or null. */
  const notSide = (r) => r.dish !== "side";
  const isSide = (r) => r.category === "food" && r.dish === "side";

  async function pickRecipe({ categories, date, meal, session, withDay, filter, title, cancelLabel, suggestLabel }) {
    let cands = {};
    try {
      const q = new URLSearchParams({ plan: D.plan.id });
      if (date) q.set("date", date);
      if (meal) q.set("meal", meal);
      if (session) q.set("session", session);
      cands = Object.fromEntries((await api.get("/api/plan/candidates?" + q)).candidates.map((c) => [c.id, c]));
    } catch (e) { toast(e.message, true); return null; }
    return new Promise((resolve) => {
      const list = Object.values(R).filter((r) => categories.includes(r.category) && (!filter || filter(r)));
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
          h("h2", {}, title || L.t("pick_recipe"), date ? h("small", { class: "muted" }, " · ", dayLabel(date), meal ? [" ", mealName(meal)] : null) : null),
          daySel ? h("label", { class: "field" }, L.t("cook_day"), daySel) : null,
          search,
          h("label", { class: "check" }, onlyFit, L.t("only_fitting", { inline: true })),
          box,
          h("div", { class: "actions" },
            h("button", { type: "button", onclick: () => dlg.close() }, cancelLabel || L.t("cancel", { inline: true })),
            suggestLabel ? h("button", { type: "button", class: "primary", onclick: () => { result = "suggest"; dlg.close(); } }, "⟳ ", suggestLabel) : null)));
      dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
      document.body.append(dlg);
      draw();
      dlg.showModal();
      search.focus();
    });
  }

  /** Change a session: recipe, the day it's cooked, which meals it covers, the amount.
   *  A side dish: only the recipe and the amount, its day and meals are its main's. */
  function editSession(s) {
    const extra = EXTRAS.includes(s.recipe.category);
    let recipeId = s.recipe_id;
    const name = h("div", { class: "pname" }, recipeName(s.recipe));
    const change = h("button", { type: "button", class: "small", onclick: async () => {
      const id = await pickRecipe({ categories: [s.recipe.category], session: s.id, date: s.slots[0]?.date, meal: s.slots[0]?.meal,
        filter: s.side_of ? isSide : s.recipe.category === "food" ? notSide : null });
      if (id) { recipeId = id; name.replaceChildren(recipeName(R[id])); }
    } }, L.t("change_recipe", { inline: true }));
    const scale = h("input", { type: "text", inputmode: "decimal", value: s.scale_set ? L.num(s.scale) : "", placeholder: `${L.num(s.scale)} (${L.tt("amount_hint").split(".")[0].toLowerCase()})` });
    const fields = [];
    let cookSel, boxes = [];
    if (s.side_of) {
      fields.push(h("p", { class: "hint" }, L.t("side_follows")));
    } else if (extra) {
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
        const covered = (x) => s.slots.some((y) => y.date === x.date && y.meal === x.meal);
        // meals it already covers stay on the list even past its keeping time, so saving never drops them
        boxes = all.filter((x) => x.date >= from && (x.date <= until || covered(x))).map((x) => {
          const cb = h("input", { type: "checkbox", checked: covered(x) });
          const others = x.sessions.filter((id) => id !== s.id).map(sessionById).filter(Boolean);
          // the meal is kept beside the box, not on it: an element's own "slot" property only holds text
          return { cb, slot: { date: x.date, meal: x.meal }, el: h("label", { class: "check" }, cb, h("span", {}, dayLabel(x.date), " ", mealName(x.meal),
            others.length ? h("small", {}, others.map((o) => L.text(o.recipe.name_fi, o.recipe.name_en)).join(", ")) : null)) };
        });
        covers.replaceChildren(...boxes.map((b) => b.el));
      };
      cookSel.onchange = drawCovers;
      drawCovers();
      fields.push(h("label", { class: "field" }, L.t("cook_day"), cookSel), h("div", { class: "field" }, L.t("eaten_at"), covers));
    }
    const dlg = h("dialog", {},
      h("form", { method: "dialog" },
        h("h2", {}, L.t(s.side_of ? "edit_side" : "edit_meal")),
        h("div", { class: "row" }, name, change),
        ...fields,
        h("label", { class: "field" }, L.t("amount"), scale, h("small", {}, L.t("amount_hint"))),
        h("div", { class: "actions" },
          h("button", { type: "button", onclick: () => dlg.close() }, L.t("cancel", { inline: true })),
          h("button", { type: "submit", class: "primary" }, L.t("save", { inline: true })))));
    dlg.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const slots = s.side_of ? s.slots : extra ? [] : boxes.filter((b) => b.cb.checked).map((b) => b.slot);
      const changed = recipeId !== s.recipe_id && !s.side_of;
      const btn = dlg.querySelector("button[type=submit]");
      btn.disabled = true;          // the Pi can take a moment: show the press was noticed
      const ok = await call("/api/plan/session/save", { id: s.id, recipe_id: recipeId, cook_date: cookSel ? cookSel.value || null : s.cook_date, slots,
        scale: scale.value.trim() || null, locked: true, ask_side: changed });
      btn.disabled = false;
      if (ok) {
        dlg.close();
        if (recipeId !== s.recipe_id) await askOptions(recipeId);
        if (changed) askSide(s.id);
      }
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

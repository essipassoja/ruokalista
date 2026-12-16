// Today: lunch and dinner from the weekly menu, what to cook today (also ahead for a later day), and
// the next days below. A dish opens in the cooking view, scaled to the amount the menu says.
(function () {
  let D = null, V = null;
  const dayLabel = (iso) => L.day(iso);
  const cookLink = (x) => `/recipes/${x.recipe_id}` + (x.scale && x.scale !== 1 ? `?scale=${x.scale}` : "");

  function dish(x, big) {
    if (x.moved) {          // not cooked that day: moved to the next week
      return h("li", { class: "dish moved" }, h("a", { href: `/recipes/${x.recipe_id}` }, L.bi(x.fi, x.en, { inline: true })),
        " ", h("span", { class: "badge" }, L.t("moved_badge", { inline: true })));
    }
    if (x.leftovers) {
      return h("li", { class: "dish left" + (x.side ? " side" : "") }, h("span", { class: "lbl" }, x.side ? "＋ " : ["↺ ", L.t("leftovers", { inline: true }), ": "]),
        h("a", { href: `/recipes/${x.recipe_id}` }, L.bi(x.fi, x.en, { inline: !big })),
        h("small", { class: "muted" }, " (", dayLabel(x.cook_date), ")"));
    }
    return h("li", { class: "dish" + (x.side ? " side" : "") }, x.side ? h("span", { class: "lbl" }, "＋ ") : null,
      h("a", { href: cookLink(x) }, L.bi(x.fi, x.en, { inline: !big })),
      x.scale !== 1 ? h("span", { class: "badge scale" }, `${L.tt("cook")} ×${L.num(x.scale)}`) : null,
      x.holiday ? h("span", { class: "badge hol" }, "✶") : null);
  }

  function meals(day, big) {
    if (!day.plan) return h("p", { class: "muted" }, L.t("no_plan_day", { inline: true }));
    if (!day.meals.length) return h("p", { class: "muted" }, L.t("nothing_planned", { inline: true }));
    return h("div", { class: "meals" }, day.meals.map((m) => h("div", { class: "meal-row " + m.meal },
      h("div", { class: "mname" }, L.t("meal_" + m.meal, { inline: !big })),
      m.dishes.length ? h("ul", { class: "dishes" }, m.dishes.map((x) => dish(x, big)))
        : m.out ? h("p", { class: "muted" }, "🍽 ", L.t("eating_out", { inline: true }))
        : h("p", { class: "muted" + (m.missing ? " bad" : "") },
          m.from_last_week ? L.t("from_last_week", { inline: true })
            : m.people ? L.t("nothing_planned", { inline: true }) : L.t("nobody_home", { inline: true })))));
  }

  function cookList(day) {
    // made today for a later meal, and baking/drinks: today's dinner is already above
    const xs = day.cook.filter((c) => c.ahead || !c.for);
    if (!xs.length) return null;
    return h("div", { class: "cook" },
      h("h3", {}, "🔪 ", L.t("cook_today", { inline: true })),
      h("ul", { class: "dishes" }, xs.map((c) => h("li", { class: "dish" },
        h("a", { href: cookLink(c) }, L.bi(c.fi, c.en, { inline: true })),
        c.scale !== 1 ? h("span", { class: "badge scale" }, `×${L.num(c.scale)}`) : null,
        c.for ? h("small", { class: "muted" }, " → ", dayLabel(c.for.date), " ", L.tt("meal_" + c.for.meal).toLowerCase()) : null))));
  }

  function render() {
    L.fill();
    // the days of this week so far (to see what's still uncooked), today, then the coming days
    const at = Math.max(0, D.days.findIndex((d) => d.date === D.today));
    const past = D.days.slice(0, at), today = D.days[at], rest = D.days.slice(at + 1);
    const main = $("main");
    const noPlan = D.days.every((d) => !d.plan);
    main.replaceChildren(...[
      past.length ? h("div", { class: "past" },
        h("h2", { class: "past-head" }, L.t("earlier_this_week", { inline: true })),
        past.map((d) => h("section", { class: "panel day past-day" },
          h("h3", {}, dayLabel(d.date)), meals(d, false)))) : null,
      h("section", { class: "panel today", id: "todayPanel" },
        h("div", { class: "panel-head" }, h("h2", {}, dayLabel(today.date)),
          today.plan && today.type === "weekend" ? h("span", { class: "badge" }, L.t("weekend_day", { inline: true })) : null),
        meals(today, true),
        cookList(today)),
      noPlan ? h("section", { class: "panel" }, h("p", {}, L.t("no_plan_yet")),
        h("a", { class: "btn primary", href: "/plan" }, L.t("plan", { inline: true }), " →")) : null,
      h("div", { class: "next" }, rest.map((d) => h("section", { class: "panel day" },
        h("h3", {}, dayLabel(d.date)), meals(d, false), cookList(d)))),
      h("div", { class: "row links" },
        h("a", { class: "btn", href: "/plan" }, "📅 ", L.t("plan", { inline: true })),
        h("a", { class: "btn", href: "/groceries" }, "🛒 ", L.t("groceries", { inline: true })),
        h("a", { class: "btn", href: "/recipes" }, "📖 ", L.t("recipes", { inline: true }))),
    ].filter(Boolean));
    showOffline(main);
  }

  async function load() {
    try { D = await api.get("/api/today?days=7&week=1"); } catch (e) { $("main").replaceChildren(h("p", { class: "empty" }, e.message)); return; }
    const first = !$("todayPanel");
    render();
    // the earlier days are above: start the page at today
    if (first && D.days[0]?.date !== D.today) $("todayPanel")?.scrollIntoView({ block: "start" });
  }

  document.addEventListener("DOMContentLoaded", async () => {
    try { V = await vocab(); } catch { /* the menu works without */ }
    L.onChange(() => D && render());
    load();
    // a new day while the page is open (on a kitchen tablet)
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && D && D.today !== new Date().toISOString().slice(0, 10)) load(); });
  });
})();

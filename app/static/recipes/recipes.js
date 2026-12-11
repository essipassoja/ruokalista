// Recipe list: search in both languages (names and ingredients), filters, favourites.
(function () {
  const KEY = "ruokalista.recipeFilters";
  const SORTS = ["name", "last", "most", "longest"];
  const st = Object.assign({ q: "", cat: "all", fav: false, dish: "", day: "", season: "", main: "", fresh: false, kids: false, special: false, missing: false, sort: "name" },
    JSON.parse(sessionStorage.getItem(KEY) || "{}"));
  let V, recipes = [];

  const save = () => sessionStorage.setItem(KEY, JSON.stringify(st));

  function options(sel, list, value) {
    sel.replaceChildren(h("option", { value: "" }, L.both("all")),
      ...list.filter((x) => x.key !== "").map((x) => h("option", { value: x.key, selected: x.key === value },
        L.main === "fi" ? `${x.fi} / ${x.en}` : `${x.en} / ${x.fi}`)));
  }

  function controls() {
    const seg = $("catSeg");
    seg.replaceChildren(...[{ key: "all", fi: "Kaikki", en: "All" }, ...V.categories].map((c) =>
      h("button", { type: "button", class: st.cat === c.key ? "on" : "", "aria-pressed": String(st.cat === c.key),
        onclick: () => { st.cat = c.key; controls(); render(); } }, L.bi(c.fi, c.en, { inline: true }))));
    $("favBtn").setAttribute("aria-pressed", String(st.fav));
    options($("fDish"), V.dishes, st.dish);
    options($("fDay"), V.day_types, st.day);
    options($("fSeason"), V.seasons, st.season);
    options($("fMain"), V.main_ingredients, st.main);
    $("fFresh").checked = st.fresh; $("fKids").checked = st.kids; $("fSpecial").checked = st.special; $("fMissing").checked = st.missing;
    $("sort").replaceChildren(...SORTS.map((k) => h("option", { value: k, selected: st.sort === k }, L.both("sort_" + k))));
    const n = ["dish", "day", "season", "main"].filter((k) => st[k]).length + ["fresh", "kids", "special", "missing"].filter((k) => st[k]).length;
    $("moreBtn").classList.toggle("on", n > 0);
  }

  function visible() {
    const out = [];
    for (const r of recipes) {
      if (st.cat !== "all" && r.category !== st.cat) continue;
      if (st.fav && !r.favourite) continue;
      if (st.dish && (r.category !== "food" || r.dish !== st.dish)) continue;
      if (st.day && r.day_type !== st.day && r.day_type !== "either") continue;
      if (st.season && r.season !== st.season && r.season !== "any") continue;
      if (st.main && r.main_ingredient !== st.main) continue;
      if (st.fresh && !r.perishable) continue;
      if (st.kids && !r.not_for_kids) continue;
      if (st.special && !r.special) continue;
      if (st.missing && r.name_fi && r.name_en) continue;
      let score = 1;
      if (st.q.trim()) {
        // the name counts more than an ingredient inside the recipe
        const byName = matchScore(st.q, [r.name_fi, r.name_en]);
        score = byName ? byName + 10 : matchScore(st.q, r.ingredient_names);
        if (!score) continue;
      }
      out.push([score, r]);
    }
    const name = (r) => fold(L.text(r.name_fi, r.name_en));
    // when searching, the best match first; otherwise the chosen order (history: from confirmed weeks)
    const by = {
      name: () => 0,
      last: (a, b) => (b.last_cooked || "").localeCompare(a.last_cooked || ""),
      most: (a, b) => b.cooked - a.cooked,
      longest: (a, b) => (a.last_cooked || "0").localeCompare(b.last_cooked || "0"),
    }[st.sort] || (() => 0);
    out.sort((a, b) => b[0] - a[0] || by(a[1], b[1]) || name(a[1]).localeCompare(name(b[1]), L.main));
    return out.map((x) => x[1]);
  }

  const shortDate = (iso) => { const d = new Date(iso + "T12:00:00"); return L.main === "fi" ? `${d.getDate()}.${d.getMonth() + 1}.${String(d.getFullYear()).slice(2)}`
    : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "2-digit" }); };

  function card(r) {
    const hl = highlighter(st.q);
    const time = (r.prep_min || 0) + (r.cook_min || 0);
    const badges = h("div", { class: "badges" },
      r.category !== "food" ? h("span", { class: "badge" }, label(V, "categories", r.category, { inline: true })) : null,
      r.category === "food" && r.dish !== "complete" ? h("span", { class: "badge dish" }, label(V, "dishes", r.dish, { inline: true })) : null,
      r.category === "food" && r.day_type !== "either" ? h("span", { class: "badge" }, label(V, "day_types", r.day_type, { inline: true })) : null,
      r.season !== "any" ? h("span", { class: "badge" }, label(V, "seasons", r.season, { inline: true })) : null,
      r.perishable ? h("span", { class: "badge fresh" }, "⏳ ", L.t("perishable", { inline: true })) : null,
      r.not_for_kids ? h("span", { class: "badge kids" }, L.t("not_for_kids", { inline: true })) : null,
      r.special ? h("span", { class: "badge special" }, "✦ ", L.t("special", { inline: true })) : null,
      time ? h("span", { class: "badge" }, `⏱ ${time} min`) : null,
      r.cooked ? h("span", { class: "badge", title: L.both("cooked_times") }, `✓ ${r.cooked}× · ${shortDate(r.last_cooked)}`) : null);
    const star = h("button", { type: "button", class: "star" + (r.favourite ? " on" : ""), "aria-pressed": String(r.favourite),
      "aria-label": L.both("favourite"), title: L.both("favourite"),
      onclick: async () => {
        try {
          r.favourite = (await api.post("/api/recipes/favourite", { id: r.id, favourite: !r.favourite })).favourite;
          render();
        } catch (e) { toast(e.message, true); }
      } }, r.favourite ? "★" : "☆");
    return h("li", { class: "card" },
      h("a", { href: `/recipes/${r.id}`, class: "card-link" },
        r.cover ? h("img", { class: "thumb", src: r.cover, alt: "", loading: "lazy" }) : h("span", { class: "thumb none", "aria-hidden": "true" }, "🍽"),
        h("span", { class: "ctext" }, h("h2", {}, L.bi(r.name_fi, r.name_en, { hl })),
          !r.name_fi || !r.name_en ? h("span", { class: "badge" }, L.t("missing_translation", { inline: true })) : null)),
      badges, star);
  }

  function render() {
    save();
    const list = visible();
    $("list").replaceChildren(...list.map(card));
    const c = $("count");
    if (!recipes.length) c.replaceChildren(h("span", { class: "empty" }, L.t("no_recipes")));
    else if (!list.length) c.replaceChildren(L.t("no_matches"));
    else c.textContent = `${list.length} / ${recipes.length} ${L.text("reseptiä", "recipes")}`;
  }

  async function load() {
    try {
      [V, { recipes }] = await Promise.all([vocab(), api.get("/api/recipes")]);
    } catch (e) { toast(e.message, true); return; }
    showOffline($("main"));
    controls();
    render();
  }

  document.addEventListener("DOMContentLoaded", () => {
    const q = $("q");
    q.value = st.q;
    q.addEventListener("input", () => { st.q = q.value; render(); });
    $("favBtn").onclick = () => { st.fav = !st.fav; controls(); render(); };
    $("moreBtn").onclick = () => {
      const more = $("more");
      more.hidden = !more.hidden;
      $("moreBtn").setAttribute("aria-expanded", String(!more.hidden));
    };
    if (["dish", "day", "season", "main", "fresh", "kids", "special", "missing"].some((k) => st[k])) $("more").hidden = false;
    const bind = (id, key, prop = "value") => $(id).addEventListener("change", (e) => { st[key] = e.target[prop]; controls(); render(); });
    bind("fDish", "dish"); bind("fDay", "day"); bind("fSeason", "season"); bind("fMain", "main");
    bind("fFresh", "fresh", "checked"); bind("fKids", "kids", "checked"); bind("fSpecial", "special", "checked"); bind("fMissing", "missing", "checked");
    bind("sort", "sort");
    L.onChange(() => { if (V) { controls(); render(); } });
    load();
  });
})();

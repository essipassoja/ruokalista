// Ingredient dictionary: every ingredient once, in both languages, with its store section and
// whether it spoils easily. Grouped by store section; search in both languages.
(function () {
  const st = { q: "", missing: false, fresh: false, pantry: false };
  let V, ings = [], shops = [];

  function visible() {
    return ings.filter((g) => (!st.missing || !g.name_fi || !g.name_en) && (!st.fresh || g.perishable) && (!st.pantry || g.pantry)
      && (!st.q.trim() || matchScore(st.q, [g.name_fi, g.name_en])));
  }

  function row(g) {
    const hl = highlighter(st.q);
    const unit = V.by.units[g.buy_unit];
    return h("li", {},
      h("button", { type: "button", class: "ing", onclick: () => edit(g) },
        h("span", { class: "nm" }, L.bi(g.name_fi, g.name_en, { hl }),
          !g.name_fi || !g.name_en ? h("span", { class: "badge" }, L.t("missing_translation", { inline: true })) : null),
        h("span", { class: "badges" },
          g.perishable ? h("span", { class: "badge fresh" }, "⏳ ", L.t("perishable", { inline: true })) : null,
          g.pantry ? h("span", { class: "badge pantry" }, L.t("pantry", { inline: true })) : null,
          g.per_person ? h("span", { class: "badge", title: L.both("per_person") }, "👤") : null,
          (g.shops || []).some((id) => !shops.find((s) => s.id === id)?.main)
            ? h("span", { class: "badge" }, "🏪 ", g.shops.map((id) => { const s = shops.find((x) => x.id === id); return s ? L.text(s.name_fi, s.name_en) : ""; }).join(", ")) : null,
          unit && unit.key ? h("span", { class: "badge" }, (g.pack_size ? `📦 ${L.num(g.pack_size)} ` : "") + (unit.fi === unit.en ? unit.fi : `${L.text(unit.fi, unit.en)}`)) : null,
          h("span", { class: "badge used" }, g.used ? `${L.tt("used_in")}: ${g.used}` : L.tt("unused")))));
  }

  function render() {
    const list = visible();
    const groups = V.sections.map((s) => [s, list.filter((g) => g.section === s.key)]).filter(([, gs]) => gs.length);
    const name = (g) => fold(L.text(g.name_fi, g.name_en));
    $("list").replaceChildren(...groups.map(([s, gs]) => h("section", { class: "group" },
      h("h2", {}, L.bi(s.fi, s.en, { inline: true }), h("span", { class: "muted n" }, ` ${gs.length}`)),
      h("ul", { class: "ings" }, gs.sort((a, b) => name(a).localeCompare(name(b), L.main)).map(row)))));
    $("count").textContent = list.length === ings.length ? `${ings.length} ${L.text("ainesosaa", "ingredients")}`
      : `${list.length} / ${ings.length} ${L.text("ainesosaa", "ingredients")}`;
    if (!list.length && ings.length) $("count").replaceChildren(L.t("no_matches"));
    for (const [id, key] of [["fMissing", "missing"], ["fFresh", "fresh"], ["fPantry", "pantry"]]) $(id).setAttribute("aria-pressed", String(st[key]));
  }

  async function edit(g) {
    const r = await ingredientDialog(g);
    if (!r) return;
    if (r.deleted) { ings = ings.filter((x) => x.id !== r.deleted); toast(L.both("deleted")); }
    else {
      const i = ings.findIndex((x) => x.id === r.id);
      r.used = i >= 0 ? ings[i].used : 0;
      if (i >= 0) ings[i] = r; else ings.push(r);
      toast(L.both("saved"));
    }
    render();
  }

  async function load() {
    try { [V, { ingredients: ings, shops }] = await Promise.all([vocab(), api.get("/api/ingredients")]); }
    catch (e) { toast(e.message, true); return; }
    showOffline($("main"));
    render();
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("q").addEventListener("input", (e) => { st.q = e.target.value; render(); });
    for (const [id, key] of [["fMissing", "missing"], ["fFresh", "fresh"], ["fPantry", "pantry"]]) {
      $(id).onclick = () => { st[key] = !st[key]; render(); };
    }
    $("addBtn").onclick = () => {
      const q = st.q.trim();
      edit(q ? (L.main === "fi" ? { name_fi: q } : { name_en: q }) : {});
    };
    L.onChange(() => { if (V) render(); });
    load();
  });
})();

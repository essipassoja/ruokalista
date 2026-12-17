// Shared by every page: menu, service worker, talking to the server, messages, search in both
// languages, and the ingredient dialog (used on the recipe editor and the Ingredients page).
if ("serviceWorker" in navigator) {   // only on https:// or localhost; plain http on the LAN skips this
  // Pages open from the phone's own copy, so the first one after an update is still the old version.
  // Once the new files are in, it is reloaded, unless something has already been done on it (the
  // next page opened is then the new version).
  const hadCopy = !!navigator.serviceWorker.controller;
  let touched = false;
  for (const ev of ["pointerdown", "keydown"]) addEventListener(ev, () => { touched = true; }, { capture: true, once: true });
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (hadCopy && !touched) location.reload(); });
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

const $ = (id) => document.getElementById(id);
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    // a <textarea> shows its text, not a value attribute, so its value is set as a property
    else if (k in el && (typeof v !== "string" || (k === "value" && tag === "textarea"))) el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat().filter((c) => c != null && c !== false));
  return el;
}

// ---------------- menu ----------------
document.addEventListener("DOMContentLoaded", () => {
  const btn = $("menuBtn"), drawer = $("drawer"), scrim = $("scrim"), close = $("drawerClose");
  if (!btn || !drawer) return;
  const set = (open) => {
    drawer.hidden = scrim.hidden = !open;
    btn.setAttribute("aria-expanded", String(open));
    if (open) drawer.querySelector("a").focus(); else btn.focus();
  };
  btn.onclick = () => set(true);
  close.onclick = scrim.onclick = () => set(false);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !drawer.hidden) set(false); });
  for (const a of drawer.querySelectorAll("a")) {
    const here = location.pathname === a.getAttribute("href") ||
      (a.getAttribute("href") === "/recipes" && location.pathname.startsWith("/recipes"));
    if (here) a.setAttribute("aria-current", "page");
  }
});

// a device that hasn't chosen its main language gets the one from Settings
document.addEventListener("DOMContentLoaded", () => {
  if (L.chosen) return;
  fetch("/api/prefs").then((r) => (r.ok ? r.json() : null)).then((p) => { if (p) L.set(p.default_lang); }).catch(() => {});
});

// ---------------- server ----------------
const api = {
  async get(url) {
    const r = await fetch(url, { headers: { Accept: "application/json" } });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || "HTTP " + r.status);
    if (r.headers.get("X-From-Cache")) api.offline = true;
    return d;
  },
  async post(url, body) {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || "HTTP " + r.status);
    return d;
  },
  offline: false,
};

let vocabCache = null;
async function vocab() {
  if (!vocabCache) {
    vocabCache = await api.get("/api/vocab");
    vocabCache.by = {};
    for (const [name, list] of Object.entries(vocabCache)) {
      if (Array.isArray(list)) vocabCache.by[name] = Object.fromEntries(list.map((x) => [x.key, x]));
    }
  }
  return vocabCache;
}
// "Arkiruoka / Weekday" for a key of one of the vocab lists
const label = (V, list, key, opts) => { const x = V.by[list][key]; return x ? L.bi(x.fi, x.en, opts) : document.createTextNode(key); };
const unitText = (V, key) => { const u = V.by.units[key]; return u ? (L.main === "fi" ? u.fi : u.en) : key; };

// ---------------- messages ----------------
let toastTimer;
function toast(msg, error = false) {
  let el = $("toast");
  if (!el) el = h("div", { id: "toast", role: "status", "aria-live": "polite" });
  // an open window covers everything outside it: the message goes inside it so it can be seen
  const host = [...document.querySelectorAll("dialog[open]")].pop() || document.body;
  if (el.parentNode !== host) host.append(el);
  el.className = "toast" + (error ? " error" : "");
  el.replaceChildren(msg);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, error ? 6000 : 2500);
}
function showOffline(where) {
  if (!api.offline || !where || where.querySelector(".offline")) return;
  where.prepend(h("div", { class: "offline", "data-t": "offline" }, L.t("offline")));
}

// ---------------- search in both languages ----------------
// The same as fold() in app/store.py: lower case, no accents (ä → a, ö → o), single spaces.
// Folded one character at a time, so a match can be mapped back to the original text for highlighting.
function foldMap(s) {
  let out = "";
  const idx = [];   // idx[i] = position in s of folded character i
  [...s].forEach((ch, i) => {
    const f = ch.toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ");
    for (const c of f) { out += c; idx.push(i); }
  });
  return { out, idx, chars: [...s] };
}
const fold = (s) => foldMap(s || "").out.replace(/\s+/g, " ").trim();

/** How well a query matches some names: 3 = a name starts with it, 2 = a word starts with it,
 *  1 = anywhere inside (Finnish compound words: "maito" finds "kevytmaito"), 0 = no match.
 *  Every word of the query must match. */
function matchScore(query, names) {
  const words = fold(query).split(" ").filter(Boolean);
  if (!words.length) return 1;
  const hay = names.filter(Boolean).map(fold);
  let total = 0;
  for (const w of words) {
    let best = 0;
    for (const n of hay) {
      if (n.startsWith(w)) best = Math.max(best, 3);
      else if ((" " + n).includes(" " + w)) best = Math.max(best, 2);
      else if (n.includes(w)) best = Math.max(best, 1);
    }
    if (!best) return 0;
    total += best;
  }
  return total / words.length;
}

/** A function for L.bi's hl option: wraps the parts of a text that match the query in <mark>. */
function highlighter(query) {
  const words = fold(query).split(" ").filter(Boolean);
  return (s) => {
    const frag = document.createDocumentFragment();
    if (!words.length || !s) { frag.append(s || ""); return frag; }
    const { out, idx, chars } = foldMap(s);
    const on = new Array(chars.length).fill(false);
    for (const w of words) {
      let at = out.indexOf(w);
      while (at >= 0) {
        for (let i = at; i < at + w.length; i++) on[idx[i]] = true;
        at = out.indexOf(w, at + w.length);
      }
    }
    let i = 0;
    while (i < chars.length) {
      let j = i;
      while (j < chars.length && on[j] === on[i]) j++;
      const part = chars.slice(i, j).join("");
      frag.append(on[i] ? h("mark", {}, part) : part);
      i = j;
    }
    return frag;
  };
}

// ---------------- ingredient dialog ----------------
/** Opens the add/edit dialog for an ingredient. Resolves with the saved ingredient, or null.
 *  start: an existing ingredient, or {name_fi} / {name_en} with the text typed in a search box. */
// ---------------- shops and the family, for the shopping list ----------------
let shopInfoP = null;
/** {shops: [{id, name_fi, name_en, main}], members: [{id, name}]}, read once per page. */
function shopInfo() {
  shopInfoP = shopInfoP || api.get("/api/shops").catch((e) => { shopInfoP = null; throw e; });
  return shopInfoP;
}
const shopName = (s, opts) => s ? L.bi(s.name_fi, s.name_en, opts) : "";

/** Buttons for choosing family members (who an item is for); several can be on. */
function whoPicker(members, chosen, onChange) {
  const box = h("div", { class: "whos", role: "group", "aria-label": L.both("for_whom") });
  const draw = () => box.replaceChildren(...members.map((m) => {
    const on = chosen.includes(m.id);
    return h("button", { type: "button", class: "who" + (on ? " on" : ""), "aria-pressed": String(on), onclick: () => {
      const i = chosen.indexOf(m.id);
      if (i >= 0) chosen.splice(i, 1); else chosen.push(m.id);
      chosen.sort((a, b) => members.findIndex((x) => x.id === a) - members.findIndex((x) => x.id === b));
      draw();
      onChange?.(chosen);
    } }, m.name);
  }));
  draw();
  return box;
}

/** "Who is it for?" for an item that asks: resolves with member ids ([] for no one in particular), or null. */
async function forWhomDialog(name, preset = []) {
  const { members } = await shopInfo();
  if (!members.length) return [];
  return new Promise((resolve) => {
    const chosen = [...preset];
    let result = null;
    const dlg = h("dialog", {},
      h("form", { method: "dialog" },
        h("h2", {}, L.t("for_whom")),
        h("p", { class: "hint" }, name, " · ", L.t("for_whom_hint", { inline: true })),
        whoPicker(members, chosen),
        h("div", { class: "actions" },
          h("button", { type: "button", onclick: () => dlg.close() }, L.t("cancel", { inline: true })),
          h("button", { type: "submit", class: "primary" }, L.t("add_to_list", { inline: true })))));
    dlg.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); result = chosen; dlg.close(); });
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

async function ingredientDialog(start = {}) {
  const V = await vocab();
  const { shops } = await shopInfo().catch(() => ({ shops: [] }));
  const main = shops.find((s) => s.main) || shops[0];
  // a new item in a non-food section starts in the grocery store too; the clothes shop for clothes
  const shopIds = [...(start.shops || [])];
  if (!shopIds.length && main) shopIds.push(main.id);
  return new Promise((resolve) => {
    const opt = (list, sel) => list.map((x) => h("option", { value: x.key, selected: x.key === sel },
      x.key === "" && list === V.units ? "–" : (L.main === "fi" ? `${x.fi} / ${x.en}` : `${x.en} / ${x.fi}`)));
    const f = {
      fi: h("input", { type: "text", maxlength: 120, value: start.name_fi || "", lang: "fi", autocomplete: "off" }),
      en: h("input", { type: "text", maxlength: 120, value: start.name_en || "", lang: "en", autocomplete: "off" }),
      section: h("select", {}, opt(V.sections, start.section || "other")),
      unit: h("select", {}, opt(V.units, start.buy_unit ?? "kpl")),
      pack: h("input", { type: "text", inputmode: "decimal", value: start.pack_size != null ? L.num(start.pack_size) : "", placeholder: "–" }),
      perishable: h("input", { type: "checkbox", checked: !!start.perishable }),
      pantry: h("input", { type: "checkbox", checked: !!start.pantry }),
      perPerson: h("input", { type: "checkbox", checked: !!start.per_person }),
    };
    // where it can be bought: tap to add or remove a shop; the first one is where it goes on the list
    const shopBox = h("div", { class: "whos", role: "group", "aria-label": L.both("bought_in") });
    const drawShops = () => shopBox.replaceChildren(...shops.map((s) => {
      const i = shopIds.indexOf(s.id);
      return h("button", { type: "button", class: "who" + (i >= 0 ? " on" : ""), "aria-pressed": String(i >= 0),
        title: i === 0 ? L.both("usual_shop") : null, onclick: () => {
          if (i >= 0) { if (shopIds.length > 1) shopIds.splice(i, 1); } else shopIds.push(s.id);
          drawShops();
        } }, i === 0 && shopIds.length > 1 ? "★ " : "", L.text(s.name_fi, s.name_en));
    }));
    drawShops();
    const err = h("p", { class: "hint", style: "color:var(--bad)", hidden: true });
    const del = start.id ? h("button", { type: "button", class: "danger", style: "margin-right:auto" }, L.t("delete", { inline: true })) : null;
    const dlg = h("dialog", {},
      h("form", { method: "dialog" },
        h("h2", {}, L.t(start.id ? "edit_ingredient" : "new_ingredient")),
        h("div", { class: "two" },
          h("label", { class: "field" }, L.t("name_fi"), f.fi),
          h("label", { class: "field" }, L.t("name_en"), f.en)),
        h("div", { class: "two" },
          h("label", { class: "field" }, L.t("section"), f.section),
          h("label", { class: "field" }, L.t("buy_unit"), f.unit)),
        h("label", { class: "field" }, L.t("pack_size"), f.pack, h("small", {}, L.t("pack_size_hint"))),
        h("label", { class: "check" }, f.perishable, h("span", {}, L.t("perishable"), h("small", {}, L.t("perishable_hint")))),
        h("label", { class: "check" }, f.pantry, h("span", {}, L.t("pantry"), h("small", {}, L.t("pantry_hint")))),
        shops.length ? h("div", { class: "field" }, L.t("bought_in"), shopBox, h("small", {}, L.t("bought_in_hint"))) : null,
        h("label", { class: "check" }, f.perPerson, h("span", {}, L.t("per_person"), h("small", {}, L.t("per_person_hint")))),
        err,
        h("div", { class: "actions" }, del,
          h("button", { type: "button", value: "cancel", onclick: () => dlg.close() }, L.t("cancel", { inline: true })),
          h("button", { type: "submit", class: "primary" }, L.t("save", { inline: true })))));
    let result = null;
    dlg.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        result = await api.post("/api/ingredients/save", {
          id: start.id || null, name_fi: f.fi.value, name_en: f.en.value, section: f.section.value,
          buy_unit: f.unit.value, perishable: f.perishable.checked, pantry: f.pantry.checked,
          pack_size: f.pack.value.trim().replace(",", ".") || null, per_person: f.perPerson.checked,
          shops: shops.length ? shopIds : undefined,
        });
        dlg.close();
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    });
    del?.addEventListener("click", async () => {
      if (!confirm(L.both("delete_ingredient_q"))) return;
      try {
        await api.post("/api/ingredients/delete", { id: start.id });
        result = { deleted: start.id };
        dlg.close();
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    });
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
    document.body.append(dlg);
    dlg.showModal();
    (start.name_fi ? f.en : f.fi).focus();
  });
}

// ---------------- search for an item: dictionary first, then our own items ----------------
/** A search box with results under it, for the grocery list and regular items.
 *  sources(): {ingredients: [...], texts: [{fi, en}]}; onPick({ingredient_id} | {text_fi, text_en});
 *  the last row adds what was typed as a new item of our own. */
function itemSearch({ sources, onPick, placeholder = "search_items" }) {
  const input = h("input", { type: "search", placeholder: L.both(placeholder), autocomplete: "off", enterkeyhint: "go" });
  const box = h("div", { class: "isearch-results", role: "listbox", hidden: true });
  const wrap = h("div", { class: "isearch" }, input, box);
  let rows = [];
  function pick(x) {
    input.value = "";
    box.hidden = true;
    onPick(x);
  }
  function draw() {
    const q = input.value.trim();
    if (!q) { box.hidden = true; rows = []; return; }
    const { ingredients = [], texts = [] } = sources() || {};
    const found = [
      ...ingredients.map((g) => ({ g, kind: 0, score: matchScore(q, [g.name_fi, g.name_en]) })),
      ...texts.map((t) => ({ t, kind: 1, score: matchScore(q, [t.fi, t.en]) })),
    ].filter((x) => x.score > 0)
      .sort((a, b) => a.kind - b.kind || b.score - a.score)
      .slice(0, 12);
    const hl = highlighter(q);
    const exact = found.some((x) => [x.g?.name_fi, x.g?.name_en, x.t?.fi, x.t?.en].some((n) => n && fold(n) === fold(q)));
    rows = found.map((x) => x.g ? { ingredient_id: x.g.id, label: L.bi(x.g.name_fi, x.g.name_en, { hl, inline: true }) }
      : { text_fi: x.t.fi, text_en: x.t.en, label: L.bi(x.t.fi, x.t.en, { hl, inline: true }) });
    if (!exact) {
      const t = L.main === "fi" ? { text_fi: q, text_en: "" } : { text_fi: "", text_en: q };
      rows.push({ ...t, isNew: true, label: h("span", {}, "+ ", L.t("add_new_item", { inline: true }), ` “${q}”`) });
    }
    box.replaceChildren(...rows.map((r, i) => h("button", { type: "button", class: "isearch-row" + (r.isNew ? " new" : "") + (i === 0 ? " first" : ""),
      role: "option", onclick: () => pick(r) }, r.label)));
    box.hidden = false;
  }
  input.addEventListener("input", draw);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); if (rows.length) pick(rows[0]); }
    if (e.key === "Escape") { input.value = ""; box.hidden = true; }
  });
  return { el: wrap, input };
}

// ---------------- adding things to the grocery list ----------------
const EVERY = ["week", "2weeks", "month", "2months", "3months", "ask"];

/** "Which one to buy?": the week's recipes that give a choice (butter or margarine), one button per option.
 *  A tap saves it at once; onDone gets the grocery list as it is after the change. */
function choicesView(V, choices, planId, onDone) {
  const amount = (o) => o.amount != null ? `${L.num(o.amount)} ${unitText(V, o.unit)}`.trim() : "";
  return h("div", { class: "choices" }, choices.map((r) => h("div", { class: "choice" },
    h("div", { class: "cname" }, L.bi(r.fi, r.en, { inline: true })),
    r.groups.map((g) => h("div", { class: "seg", role: "radiogroup", "aria-label": L.text(r.fi, r.en) }, g.options.map((o, i) => {
      const on = o.ingredient_id === g.chosen;
      return h("button", { type: "button", role: "radio", "aria-checked": String(on), class: on ? "on" : "", onclick: async () => {
        if (on) return;
        try { onDone(await api.post("/api/groceries/choose", { plan: planId, recipe: r.recipe_id, ingredient: o.ingredient_id })); }
        catch (e) { toast(e.message, true); }
      } }, i ? h("span", { class: "or" }, L.tt("or"), " ") : null, L.bi(o.name_fi, o.name_en, { inline: true }),
      amount(o) ? h("small", {}, " ", amount(o)) : null);
    }))))));
}
/** The Add window: a search, regular items, what we usually buy about now, and everyday things by shop,
 *  with the amount, the shop and who each is for. One tap puts it all on the list. planId can also be
 *  the first day of an added week, which has no plan yet. Resolves with the new list, or null when skipped.
 *  afterConfirm: "What else?" when a week is confirmed. Then what's due is ticked beforehand; at other
 *  times nothing is, so adding one thing adds only that.
 *  editRegulars: opens the regular items for editing, resolves when done. */
async function moreDialog(planId, { afterConfirm = false, editRegulars = null } = {}) {
  const week = /^\d{4}-/.test(planId) ? planId : null;
  let data, ings, byId;
  const read = async () => {
    [data, ings] = await Promise.all([api.get("/api/groceries/more?plan=" + planId), api.get("/api/ingredients")]);
    byId = Object.fromEntries(ings.ingredients.map((g) => [g.id, g]));
  };
  try { await read(); } catch (e) { toast(e.message, true); return null; }
  const V = await vocab();
  const { shops, members } = data;
  const main = shops.find((s) => s.main) || shops[0];
  const nonFood = new Set(V.sections.filter((s) => !s.food).map((s) => s.key));
  // regular items of a week: those on its list stay ticked
  const anyAdded = data.regulars.some((x) => x.added);
  const regOn = new Set(data.regulars.filter((r) => r.added || (afterConfirm && r.due && !anyAdded && !r.on_list)).map((r) => r.id));
  // other chosen things: key → {ingredient_id | text, for, amount, unit, where, per_person}
  const picked = new Map();
  const keyOf = (x) => x.ingredient_id ? "i" + x.ingredient_id : "t" + fold(x.text_fi || x.text_en);
  const pickedFrom = (x) => ({ ingredient_id: x.ingredient_id || null, text_fi: x.text_fi || "", text_en: x.text_en || "",
    amount: x.amount ?? null, unit: x.unit || byId[x.ingredient_id]?.buy_unit || "kpl", where: x.where || "",
    per_person: !!x.per_person, for: [...(x.for || [])], note: x.note || "" });
  if (afterConfirm) for (const u of data.usual) if (u.due) picked.set(keyOf(u), pickedFrom(u));

  return new Promise((resolve) => {
    let result = null;
    const body = h("div", { class: "whatelse" });
    const amountText = (a, u) => a != null ? `${L.num(a)} ${unitText(V, u)}`.trim() : "";
    const whoRow = (x) => x.per_person && members.length ? whoPicker(members, x.for) : null;
    const openGroups = new Set();            // shop groups opened, kept open while choosing

    function toggle(x, on) {
      const k = keyOf(x);
      if (on) { if (!picked.has(k)) picked.set(k, pickedFrom(x)); } else picked.delete(k);
      draw();
    }

    /** Where it's bought: one of its shops, or the extra run. Only asked when there's a choice. */
    function whereSelect(x) {
      const ids = byId[x.ingredient_id]?.shops || shops.map((s) => s.id);
      const opts = shops.filter((s) => ids.includes(s.id)).map((s) => [String(s.id), L.text(s.name_fi, s.name_en)]);
      if (data.extra_run && ids.includes(main.id)) opts.push(["extra", L.tt("extra_run")]);
      if (!opts.some(([v]) => v === x.where)) x.where = String(x.ingredient_id ? ids[0] : main.id);
      return opts.length < 2 ? null : h("select", { class: "small", "aria-label": L.both("bought_in"), onchange: (e) => { x.where = e.target.value; } },
        opts.map(([v, label]) => h("option", { value: v, selected: v === x.where }, label)));
    }

    /** Our own text, saved in the ingredient list with the other language filled in. */
    async function toDictionary(x) {
      const g = await ingredientDialog({ name_fi: x.text_fi, name_en: x.text_en, section: "other" });
      if (!g?.id) return;
      try { await read(); } catch (e) { toast(e.message, true); return; }
      picked.delete(keyOf(x));
      Object.assign(x, { ingredient_id: g.id, text_fi: g.name_fi, text_en: g.name_en, per_person: g.per_person });
      picked.set(keyOf(x), x);
      draw();
    }

    const chosenRow = (x) => h("li", {},
      h("div", { class: "row" },
        h("span", { class: "cname" }, L.bi(x.text_fi, x.text_en, { inline: true })),
        h("button", { type: "button", class: "icon ghost small danger", "aria-label": L.both("remove"), onclick: () => toggle(x, false) }, "✕")),
      h("div", { class: "row how" },
        h("input", { type: "text", inputmode: "decimal", class: "amount", placeholder: L.tt("amount"), "aria-label": L.both("amount"),
          value: x.amount != null ? String(x.amount).replace(".", ",") : "",
          oninput: (e) => { x.amount = e.target.value.trim().replace(",", ".") || null; },
          onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); e.target.blur(); } } }),
        h("select", { class: "small", "aria-label": L.both("unit"), onchange: (e) => { x.unit = e.target.value; } },
          V.units.map((u) => h("option", { value: u.key, selected: u.key === x.unit }, u.key === "" ? "–" : unitText(V, u.key)))),
        whereSelect(x),
        x.ingredient_id ? null : h("button", { type: "button", class: "small ghost", onclick: () => toDictionary(x) }, L.t("to_dictionary", { inline: true }))),
      // what kind exactly: "AA" batteries
      h("input", { type: "text", class: "inote", maxlength: 120, placeholder: L.both("item_note"), "aria-label": L.both("item_note"),
        value: x.note || "", oninput: (e) => { x.note = e.target.value; },
        onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); e.target.blur(); } } }),
      whoRow(x));

    function chosenPart() {
      const chosen = [...picked.values()];
      return [
        afterConfirm ? h("h3", {}, L.t("also_on_list"), h("span", { class: "muted" }, ` ${chosen.length}`)) : null,
        search.el,
        chosen.length ? h("ul", { class: "chosen" }, chosen.map(chosenRow))
          : afterConfirm ? h("p", { class: "muted" }, L.t("nothing_else")) : null];
    }

    function regularsPart() {
      if (!data.regulars.length && !editRegulars) return [];
      return [
        h("div", { class: "row" }, h("h3", {}, L.t("regulars")), h("span", { class: "spacer" }),
          editRegulars ? h("button", { type: "button", class: "small", onclick: async () => {
            await editRegulars();
            try { await read(); } catch (e) { toast(e.message, true); return; }
            for (const id of regOn) if (!data.regulars.some((r) => r.id === id)) regOn.delete(id);     // deleted there
            draw();
          } }, "✎ ", L.t("edit", { inline: true })) : null),
        week ? h("p", { class: "hint" }, L.t("regulars_next_hint")) : null,
        data.regulars.length ? h("div", { class: "covers" }, data.regulars.map((r) => {
          const on = week ? picked.has(keyOf(r)) : regOn.has(r.id);
          return h("label", { class: "check" },
            h("input", { type: "checkbox", checked: on, onchange: (e) => {
              if (week) toggle(r, e.target.checked);
              else if (e.target.checked) regOn.add(r.id); else regOn.delete(r.id);
            } }),
            h("span", {}, L.bi(r.text_fi, r.text_en, { inline: true }),
              h("small", {}, [r.note, amountText(r.amount, r.unit), L.tt("every_" + r.every), r.due ? L.tt("due") : "",
                r.on_list && !r.added ? L.tt("already_on_list") : "",
                r.for?.length ? "→ " + r.for.map((id) => members.find((m) => m.id === id)?.name).filter(Boolean).join(", ") : ""]
                .filter(Boolean).join(" · "))));
        })) : h("p", { class: "muted" }, L.t("no_regulars"))];
    }

    function usualPart() {
      if (!data.usual.length) return [];
      return [h("h3", {}, L.t("usually_bought")), h("p", { class: "hint" }, L.t("usually_bought_hint")),
        h("div", { class: "covers" }, data.usual.map((u) => {
          const weeks = Math.max(1, Math.round(u.every_days / 7));
          return h("label", { class: "check" },
            h("input", { type: "checkbox", checked: picked.has(keyOf(u)), onchange: (e) => toggle(u, e.target.checked) }),
            h("span", {}, L.bi(u.text_fi, u.text_en, { inline: true }),
              h("small", {}, L.bi(`noin ${weeks} viikon välein · viimeksi ${Math.round(u.since_days / 7)} vk sitten`,
                `about every ${weeks} week${weeks > 1 ? "s" : ""} · last ${Math.round(u.since_days / 7)} wk ago`, { inline: true }),
                u.due ? [" · ", h("strong", {}, L.tt("due"))] : "")));
        }))];
    }

    /** Everyday things that aren't food, by the shop they're usually bought in. */
    function everydayPart() {
      const everyday = ings.ingredients.filter((g) => nonFood.has(g.section));
      if (!everyday.length) return [];
      return [h("h3", {}, L.t("everyday_things")), h("p", { class: "hint" }, L.t("everyday_hint")), ...shops.map((s) => {
        const here = everyday.filter((g) => (g.shops || [])[0] === s.id)
          .sort((a, b) => L.text(a.name_fi, a.name_en).localeCompare(L.text(b.name_fi, b.name_en), L.main));
        if (!here.length) return null;
        const n = here.filter((g) => picked.has("i" + g.id)).length;
        return h("details", { class: "shopgroup", open: n > 0 || openGroups.has(s.id), ontoggle: (e) => {
          if (e.target.open) openGroups.add(s.id); else openGroups.delete(s.id);
        } },
          h("summary", {}, shopName(s, { inline: true }), n ? h("span", { class: "badge" }, String(n)) : null),
          h("div", { class: "chips" }, here.map((g) => {
            const on = picked.has("i" + g.id);
            return h("button", { type: "button", class: "chip" + (on ? " on" : ""), "aria-pressed": String(on),
              onclick: () => toggle(fromDictionary(g), !on) }, on ? "✓ " : "+ ", L.text(g.name_fi, g.name_en));
          })));
      })];
    }
    const fromDictionary = (g) => ({ ingredient_id: g.id, text_fi: g.name_fi, text_en: g.name_en, per_person: g.per_person });

    /** Butter or margarine: the recipes' options, chosen first when the list is made. */
    function choicesPart() {
      if (!afterConfirm || !data.choices?.length) return [];
      return [h("h3", {}, L.t("choose_options")), h("p", { class: "hint" }, L.t("choose_options_hint")),
        choicesView(V, data.choices, planId, (v) => { data.choices = v.choices; draw(); })];
    }

    function draw() {
      const already = data.own.length ? h("p", { class: "hint" }, L.t("already_on_list", { inline: true }), ": ",
        data.own.map((x) => L.text(x.fi, x.en)).join(", ")) : null;
      const parts = afterConfirm ? [...choicesPart(), already, ...regularsPart(), ...usualPart(), ...chosenPart(), ...everydayPart()]
        : [...chosenPart(), already, ...regularsPart(), ...usualPart(), ...everydayPart()];
      body.replaceChildren(...parts.filter(Boolean));
    }
    const search = itemSearch({
      sources: () => ({ ingredients: ings.ingredients, texts: data.own_texts }),
      onPick: (x) => {
        const g = byId[x.ingredient_id];
        toggle(g ? fromDictionary(g) : { text_fi: x.text_fi, text_en: x.text_en, per_person: members.length > 0 }, true);
        search.input.focus();               // ready for the next one
      },
    });
    draw();
    const dlg = h("dialog", { class: "wide moredlg" },
      h("form", { method: "dialog" },
        h("h2", {}, L.t(afterConfirm ? "what_else" : "add"), week ? [" · ", L.day(week)] : null),
        afterConfirm ? h("p", { class: "hint" }, L.t("what_else_hint")) : null,
        body,
        h("div", { class: "actions" },
          h("button", { type: "button", onclick: () => dlg.close() }, L.t(afterConfirm ? "skip" : "cancel", { inline: true })),
          h("button", { type: "submit", class: "primary" }, L.t("add_to_list", { inline: true })))));
    dlg.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const items = [...picked.values()].map((x) => ({
        ingredient_id: x.ingredient_id, text_fi: x.text_fi, text_en: x.text_en,
        amount: x.amount, unit: x.amount != null ? x.unit : "", for: x.for, note: (x.note || "").trim(),
        list: x.where === "extra" ? "extra" : "main", shop: Number(x.where) || null }));
      const btn = dlg.querySelector(".actions .primary");
      btn.disabled = true;                  // a second tap would add everything twice
      try {
        result = week ? await api.post("/api/groceries/next/more", { week, items })
          : await api.post("/api/groceries/more", { plan: planId, regulars: [...regOn], items });
        dlg.close();
      } catch (ex) { toast(ex.message, true); btn.disabled = false; return; }
      if (afterConfirm) return;
      for (const x of result.suggest_regulars || []) {
        if (!confirm(`${L.text(x.text_fi, x.text_en)}: ${L.both("make_regular_q")}`)) continue;
        try { await api.post("/api/regulars/save", { ...x, every: "week" }); toast(L.both("regular_added")); }
        catch (ex) { toast(ex.message, true); }
      }
    });
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

// Shared by every page: menu, service worker, talking to the server, messages, search in both
// languages, and the ingredient dialog (used on the recipe editor and the Ingredients page).
if ("serviceWorker" in navigator) {   // only on https:// or localhost; plain http on the LAN skips this
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

const $ = (id) => document.getElementById(id);
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && typeof v !== "string") el[k] = v;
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
  if (!el) { el = h("div", { id: "toast", role: "status", "aria-live": "polite" }); document.body.append(el); }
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
async function ingredientDialog(start = {}) {
  const V = await vocab();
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
    };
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
          pack_size: f.pack.value.trim().replace(",", ".") || null,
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

// ---------------- "Add regular items?" when a week is confirmed ----------------
const EVERY = ["week", "2weeks", "month", "ask"];
/** Ticks the regular items that are due; one tap puts the ticked ones on the plan's list.
 *  Resolves with the new grocery list, or null when cancelled (or there are no regular items). */
async function regularsDialog(planId) {
  let data;
  try { data = await api.get("/api/groceries/regulars?plan=" + planId); } catch (e) { toast(e.message, true); return null; }
  if (!data.regulars.length) return null;
  const V = await vocab();
  return new Promise((resolve) => {
    const boxes = data.regulars.map((r) => {
      const cb = h("input", { type: "checkbox", checked: r.added || (r.due && !data.regulars.some((x) => x.added)) });
      cb.rid = r.id;
      const amount = r.amount != null ? `${L.num(r.amount)} ${unitText(V, r.unit)}` : "";
      return h("label", { class: "check" }, cb, h("span", {}, L.bi(r.text_fi, r.text_en, { inline: true }),
        h("small", {}, [amount, L.tt("every_" + r.every), r.due ? L.tt("due") : ""].filter(Boolean).join(" · "))));
    });
    let result = null;
    const dlg = h("dialog", {},
      h("form", { method: "dialog" },
        h("h2", {}, L.t("add_regulars_q")),
        h("p", { class: "hint" }, L.t("add_regulars_hint")),
        h("div", { class: "covers" }, boxes),
        h("div", { class: "actions" },
          h("button", { type: "button", onclick: () => dlg.close() }, L.t("skip", { inline: true })),
          h("button", { type: "submit", class: "primary" }, L.t("add_to_list", { inline: true })))));
    dlg.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const ids = boxes.map((b) => b.querySelector("input")).filter((cb) => cb.checked).map((cb) => cb.rid);
      try { result = await api.post("/api/groceries/regulars/set", { plan: planId, ids }); dlg.close(); }
      catch (ex) { toast(ex.message, true); }
    });
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

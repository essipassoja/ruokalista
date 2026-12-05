// Settings: family, portion sizes, season, shopping rules, holidays, calendar, store order, language.
// Everything is saved together with one Save button; the preview shows which coming days are weekend days.
(function () {
  const WD = { fi: ["ma", "ti", "ke", "to", "pe", "la", "su"], en: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] };
  const WD_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
  let D, V, S, members, periods;
  let dirty = false;

  function touch() { dirty = true; $("unsaved").hidden = false; }
  const both = (x) => (L.main === "fi" ? `${x.fi} / ${x.en}` : `${x.en} / ${x.fi}`);
  const fmtDate = (iso, opts = { day: "numeric", month: "numeric" }) =>
    new Intl.DateTimeFormat(L.main === "fi" ? "fi-FI" : "en-GB", L.main === "fi" ? opts : { day: "numeric", month: "short", ...(opts.year ? { year: "numeric" } : {}) })
      .format(new Date(iso + "T12:00:00"));

  function seg(id, options, key) {
    $(id).replaceChildren(...options.map((o) => h("button", { type: "button", role: "radio", "aria-checked": String(S[key] === o.key),
      class: S[key] === o.key ? "on" : "", onclick: () => { S[key] = o.key; touch(); render(); } }, o.icon || null, L.bi(o.fi, o.en, { inline: true }))));
  }

  // ---------------- family ----------------
  function groupOf(year) {
    const age = new Date(D.today).getFullYear() - year;
    return D.age_groups.find((g) => age >= g.from) || D.age_groups[D.age_groups.length - 1];
  }

  function drawMembers() {
    const box = $("members");
    if (!members.length) { box.replaceChildren(h("p", { class: "muted" }, L.t("no_members"))); return; }
    box.replaceChildren(...members.map((m, i) => {
      const year = Number(m.birth_year);
      const ok = Number.isInteger(year) && year > 1900 && year <= new Date(D.today).getFullYear();
      const g = ok ? groupOf(year) : null;
      const age = ok ? new Date(D.today).getFullYear() - year : null;
      const defWeight = g ? S.portion_weights[g.key] : null;
      const info = h("p", { class: "minfo" }, ok
        ? L.bi(`${age} v · ${g.fi} · annos ${L.num(m.weight ?? defWeight)}`, `${age} yrs · ${g.en} · portion ${L.num(m.weight ?? defWeight)}`, { inline: true })
        : "");
      const lunch = h("div", { class: "days7", role: "group", "aria-label": L.both("lunch_at_home") },
        WD.fi.map((_, d) => {
          const on = m.lunch_days[d] === "1";
          return h("button", { type: "button", class: "day" + (on ? " on" : ""), "aria-pressed": String(on),
            onclick: () => { m.lunch_days = m.lunch_days.slice(0, d) + (on ? "0" : "1") + m.lunch_days.slice(d + 1); touch(); drawMembers(); } },
          L.bi(WD.fi[d], WD.en[d]));
        }));
      return h("div", { class: "member" },
        h("div", { class: "mrow" },
          h("label", { class: "field" }, L.t("member_name"),
            h("input", { type: "text", maxlength: 60, value: m.name, oninput: (e) => { m.name = e.target.value; touch(); } })),
          h("label", { class: "field" }, L.t("birth_year"),
            h("input", { type: "number", min: 1900, max: 2100, step: 1, inputmode: "numeric", value: m.birth_year ?? "",
              onchange: (e) => { m.birth_year = e.target.value === "" ? null : Number(e.target.value); touch(); drawMembers(); } })),
          h("label", { class: "field" }, L.t("own_portion"),
            h("input", { type: "text", inputmode: "decimal", value: m.weight ?? "", placeholder: defWeight != null ? `${L.num(defWeight)} (${L.tt("from_age")})` : "",
              onchange: (e) => { const v = e.target.value.trim().replace(",", "."); m.weight = v === "" ? null : v; touch(); drawMembers(); } })),
          h("button", { type: "button", class: "icon ghost danger", "aria-label": L.both("remove"), title: L.both("remove"),
            onclick: () => { if (!m.name || confirm(L.both("remove_member_q"))) { members.splice(i, 1); touch(); drawMembers(); } } }, "✕")),
        info,
        h("div", { class: "field" }, L.t("lunch_at_home"), lunch));
    }));
  }

  // ---------------- portion sizes ----------------
  function drawWeights() {
    $("weights").replaceChildren(...D.age_groups.map((g) => h("label", { class: "field" }, L.bi(g.fi, g.en),
      h("input", { type: "text", inputmode: "decimal", value: S.portion_weights[g.key],
        onchange: (e) => { S.portion_weights[g.key] = e.target.value.trim().replace(",", "."); touch(); drawMembers(); } }))));
  }

  // ---------------- holidays ----------------
  function drawPublics() {
    const keys = Object.keys(D.holiday_names);
    $("publics").replaceChildren(...keys.map((k) => {
      const next = D.public_holidays.find((p) => p.key === k && p.date >= D.today);
      const box = h("input", { type: "checkbox", checked: !S.holidays_off.includes(k), onchange: (e) => {
        S.holidays_off = e.target.checked ? S.holidays_off.filter((x) => x !== k) : [...S.holidays_off, k];
        touch();
      } });
      return h("label", { class: "check" }, box,
        h("span", {}, L.bi(D.holiday_names[k][0], D.holiday_names[k][1], { inline: true }),
          next ? h("small", {}, fmtDate(next.date, { day: "numeric", month: "numeric", year: "numeric" })) : null));
    }));
  }

  function drawPeriods() {
    const box = $("periods");
    if (!periods.length) { box.replaceChildren(h("p", { class: "muted" }, L.t("no_periods"))); return; }
    box.replaceChildren(...periods.map((p, i) => {
      const inp = (key, attrs) => h("input", { ...attrs, value: p[key] || "", oninput: (e) => { p[key] = e.target.value; touch(); } });
      return h("div", { class: "period" },
        inp("name_fi", { type: "text", maxlength: 80, lang: "fi", placeholder: L.both("period_name_fi"), "aria-label": L.both("period_name_fi") }),
        inp("name_en", { type: "text", maxlength: 80, lang: "en", placeholder: L.both("period_name_en"), "aria-label": L.both("period_name_en") }),
        h("label", { class: "field" }, L.t("start"), inp("start", { type: "date" })),
        h("label", { class: "field" }, L.t("end"), inp("end", { type: "date" })),
        h("button", { type: "button", class: "icon ghost danger", "aria-label": L.both("remove"), title: L.both("remove"),
          onclick: () => { periods.splice(i, 1); touch(); drawPeriods(); } }, "✕"));
    }));
  }

  // ---------------- store order ----------------
  function drawSections() {
    const order = S.section_order;
    $("sections").replaceChildren(...order.map((k, i) => {
      const s = V.by.sections[k];
      const mv = (d) => { const j = i + d; [order[i], order[j]] = [order[j], order[i]]; touch(); drawSections();
        $("sections").children[j]?.querySelector(d < 0 ? ".up" : ".down")?.focus(); };
      return h("li", {}, L.bi(s.fi, s.en, { inline: true }),
        h("span", { class: "rowbtns" },
          h("button", { type: "button", class: "small icon ghost up", disabled: i === 0, "aria-label": L.both("move_up"), onclick: () => mv(-1) }, "↑"),
          h("button", { type: "button", class: "small icon ghost down", disabled: i === order.length - 1, "aria-label": L.both("move_down"), onclick: () => mv(1) }, "↓")));
    }));
  }

  // ---------------- preview: coming days ----------------
  async function drawDays() {
    let d;
    try { d = await api.get("/api/days?days=28"); } catch (e) { $("days").replaceChildren(h("li", { class: "muted" }, e.message)); return; }
    $("days").replaceChildren(...d.days.map((x) => {
      const dow = WD_KEYS.indexOf(x.weekday);
      return h("li", { class: "day-row " + x.type + (dow === 0 ? " week-start" : "") },
        h("span", { class: "dd" }, L.text(`${WD.fi[dow]} ${fmtDate(x.date)}`, `${WD.en[dow]} ${fmtDate(x.date)}`)),
        h("span", { class: "kind" }, L.t(x.type === "weekend" ? "weekend_day" : "weekday_day", { inline: true })),
        x.source && x.source !== "weekend" ? h("span", { class: "why" }, L.bi(x.fi, x.en, { inline: true })) : null);
    }));
    const st = $("calStatus");
    if (!S.calendar_urls) st.replaceChildren(L.t("calendar_none", { inline: true }));
    else st.replaceChildren(...d.calendars.map((c) => h("span", { class: c.error ? "bad" : "good" },
      c.error ? `✕ ${c.name}: ${c.error}` : [`✓ ${c.name} · `, L.t("calendar_ok", { inline: true }), ` · ${c.events} `, L.t("calendar_events", { inline: true })], h("br"))));
  }

  // ---------------- whole page ----------------
  function render() {
    drawMembers();
    drawWeights();
    seg("seasonSeg", V.seasons.filter((s) => s.key !== "any").map((s) => ({ ...s, icon: s.key === "summer" ? "☀" : "❄" })), "season_mode");
    seg("shopSeg", [{ key: "sat", fi: "Lauantai", en: "Saturday" }, { key: "fri", fi: "Perjantai", en: "Friday" }], "shop_day");
    $("shopHint").replaceChildren(L.t(S.shop_day === "sat" ? "shop_sat_hint" : "shop_fri_hint"));
    seg("extraSeg", [{ key: "wed", fi: "Keskiviikko", en: "Wednesday" }, { key: "thu", fi: "Torstai", en: "Thursday" },
      { key: "fri", fi: "Perjantai", en: "Friday" }], "extra_run_day");
    seg("langSeg", [{ key: "fi", fi: "Suomi", en: "Finnish" }, { key: "en", fi: "Englanti", en: "English" }], "default_lang");
    for (const k of ["perishable_days", "repeat_weeks", "kids_limit"]) $(k).value = S[k];
    $("piltti").checked = S.piltti;
    $("calendar_urls").value = S.calendar_urls;
    $("calendar_words").value = S.calendar_words;
    drawPublics();
    drawPeriods();
    drawSections();
  }

  function take(data) {
    D = data;
    S = structuredClone(D.settings);
    members = D.members.map((m) => ({ id: m.id, name: m.name, birth_year: m.birth_year, weight: m.weight, lunch_days: m.lunch_days }));
    periods = D.periods.map((p) => ({ ...p }));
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
    for (const k of ["perishable_days", "repeat_weeks", "kids_limit"]) S[k] = $(k).value === "" ? null : $(k).value;
    S.piltti = $("piltti").checked;
    S.calendar_urls = $("calendar_urls").value;
    S.calendar_words = $("calendar_words").value;
    $("save").disabled = true;
    try {
      take(await api.post("/api/settings/save", { settings: S, members, periods }));
      dirty = false;
      $("unsaved").hidden = true;
      render();
      toast(L.both("saved"));
      drawDays();
    } catch (ex) { showError(ex.message); }
    finally { $("save").disabled = false; }
  }

  async function load() {
    try { [V, D] = await Promise.all([vocab(), api.get("/api/settings")]); }
    catch (e) { showError(e.message); return; }
    take(D);
    render();
    drawDays();
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("form").addEventListener("submit", save);
    $("form").addEventListener("input", touch);
    $("form").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.tagName === "INPUT") e.preventDefault(); });
    $("addMember").onclick = () => {
      members.push({ id: null, name: "", birth_year: null, weight: null, lunch_days: "1111111" });
      touch(); drawMembers();
      $("members").lastChild?.querySelector("input")?.focus();
    };
    $("addPeriod").onclick = () => {
      periods.push({ id: null, name_fi: "", name_en: "", start: D.today, end: D.today });
      touch(); drawPeriods();
      $("periods").lastChild?.querySelector("input")?.focus();
    };
    window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
    L.onChange(() => { if (D) { render(); drawDays(); } });
    load();
  });
})();

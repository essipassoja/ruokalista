// Settings: family, portion sizes, season, shopping rules, holidays, calendar, store order, language.
// Everything is saved together with one Save button; the preview shows which coming days are weekend days.
(function () {
  const WD = { fi: ["ma", "ti", "ke", "to", "pe", "la", "su"], en: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] };
  const WD_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
  let D, V, S, members, periods, foods, shops;
  const MEALS = ["breakfast", "lunch", "dinner"];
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
      const week = (key, label) => h("div", { class: "days7", role: "group", "aria-label": L.both(label) },
        WD.fi.map((_, d) => {
          const days = m[key] || "1111111";
          const on = days[d] === "1";
          return h("button", { type: "button", class: "day" + (on ? " on" : ""), "aria-pressed": String(on),
            onclick: () => { m[key] = days.slice(0, d) + (on ? "0" : "1") + days.slice(d + 1); touch(); drawMembers(); } },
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
        h("div", { class: "field" }, L.t("lunch_at_home"), week("lunch_days", "lunch_at_home")),
        h("div", { class: "field" }, L.t("dinner_at_home"), week("dinner_days", "dinner_at_home")));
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

  // ---------------- holiday food ----------------
  // a holiday's days this or next year: built-in ones from the server, our own from what's typed
  function holDays(x) {
    let first, last;
    if (x.builtin) [first, last] = (D.food_holiday_dates[x.key] || "/").split("/");
    else [first, last] = [x.start, x.end];
    if (!first || !last || last < first) return [];
    const out = [];
    for (let d = new Date(first + "T12:00:00"); d <= new Date(last + "T12:00:00") && out.length < 31; d.setDate(d.getDate() + 1)) {
      out.push(d.toISOString().slice(0, 10));
    }
    return out;
  }

  function drawFoodHolidays() {
    $("foodHolidays").replaceChildren(...foods.map((x, i) => {
      const days = holDays(x);
      if (days.length) x.meals = x.meals.filter(([d]) => d < days.length);   // the holiday got shorter
      const meals = h("div", { class: "hol-meals" }, days.map((day, di) => h("div", { class: "hol-day" },
        h("span", { class: "dd" }, L.text(`${WD.fi[(new Date(day + "T12:00:00").getDay() + 6) % 7]} ${fmtDate(day)}`,
          `${WD.en[(new Date(day + "T12:00:00").getDay() + 6) % 7]} ${fmtDate(day)}`)),
        MEALS.map((m) => {
          const on = x.meals.some(([d, mm]) => d === di && mm === m);
          return h("button", { type: "button", class: "small" + (on ? " on" : ""), "aria-pressed": String(on), onclick: () => {
            x.meals = on ? x.meals.filter(([d, mm]) => !(d === di && mm === m)) : [...x.meals, [di, m]];
            touch(); drawFoodHolidays();
          } }, L.t("meal_" + m, { inline: true }));
        }))));
      const active = h("input", { type: "checkbox", checked: x.active, onchange: (e) => { x.active = e.target.checked; touch(); drawFoodHolidays(); } });
      let head;
      if (x.builtin) {
        head = h("label", { class: "check" }, active, h("span", {}, L.bi(x.fi, x.en, { inline: true })));
      } else {
        const inp = (key, attrs) => h("input", { ...attrs, value: x[key] || "", oninput: (e) => { x[key] = e.target.value; touch(); },
          onchange: () => drawFoodHolidays() });
        head = h("div", { class: "own-hol" },
          h("div", { class: "row" }, active,
            inp("fi", { type: "text", maxlength: 80, lang: "fi", placeholder: L.both("holiday_name_fi"), "aria-label": L.both("holiday_name_fi") }),
            inp("en", { type: "text", maxlength: 80, lang: "en", placeholder: L.both("holiday_name_en"), "aria-label": L.both("holiday_name_en") }),
            h("button", { type: "button", class: "icon ghost danger", "aria-label": L.both("remove"), title: L.both("remove"),
              onclick: () => { foods.splice(i, 1); touch(); drawFoodHolidays(); } }, "✕")),
          h("div", { class: "row" },
            h("label", { class: "field" }, L.t("start"), inp("start", { type: "date" })),
            h("label", { class: "field" }, L.t("end"), inp("end", { type: "date" })),
            h("label", { class: "check" }, h("input", { type: "checkbox", checked: x.yearly, onchange: (e) => { x.yearly = e.target.checked; touch(); } }),
              L.t("every_year", { inline: true }))));
      }
      return h("div", { class: "food-hol" + (x.active ? "" : " off") }, head, x.active ? meals : null);
    }));
  }

  // own holidays are stored as MM-DD when they repeat: shown with this or next year's date
  function ownForEditing(x) {
    if (x.builtin) return { ...x, meals: x.meals.map((m) => [...m]) };
    let start = x.start, end = x.end;
    if (x.yearly) {
      const span = D.food_holiday_dates[x.key];
      [start, end] = span ? span.split("/") : [`${D.today.slice(0, 4)}-${x.start}`, `${D.today.slice(0, 4)}-${x.end}`];
    }
    return { ...x, start, end, meals: x.meals.map((m) => [...m]) };
  }

  // ---------------- shops ----------------
  function drawShops() {
    $("shops").replaceChildren(...shops.map((s, i) => {
      const mv = (d) => { const j = i + d; [shops[i], shops[j]] = [shops[j], shops[i]]; touch(); drawShops(); };
      return h("div", { class: "shop-row" },
        h("input", { type: "text", maxlength: 60, value: s.name_fi, lang: "fi", "aria-label": L.both("name_fi"), placeholder: "Suomeksi",
          oninput: (e) => { s.name_fi = e.target.value; touch(); } }),
        h("input", { type: "text", maxlength: 60, value: s.name_en, lang: "en", "aria-label": L.both("name_en"), placeholder: "In English",
          oninput: (e) => { s.name_en = e.target.value; touch(); } }),
        h("span", { class: "rowbtns" },
          s.main ? h("span", { class: "badge", title: L.both("shops_hint") }, "🛒") : null,
          h("button", { type: "button", class: "small icon ghost", disabled: i === 0, "aria-label": L.both("move_up"), onclick: () => mv(-1) }, "↑"),
          h("button", { type: "button", class: "small icon ghost", disabled: i === shops.length - 1, "aria-label": L.both("move_down"), onclick: () => mv(1) }, "↓"),
          s.main ? null : h("button", { type: "button", class: "small icon ghost danger", "aria-label": L.both("remove"), title: L.both("remove"),
            onclick: () => { shops.splice(i, 1); touch(); drawShops(); } }, "✕")));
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

  // ---------------- timer notifications (ntfy) ----------------
  const ntfyValues = () => ({ ntfy_topic: $("ntfy_topic").value.trim(), ntfy_server: $("ntfy_server").value.trim() || "https://ntfy.sh" });

  /** Opened on the phone, the link subscribes the ntfy app to the topic. */
  function drawNtfyLink() {
    const { ntfy_topic: topic, ntfy_server: server } = ntfyValues();
    const ok = /^[A-Za-z0-9_-]{1,64}$/.test(topic);
    $("ntfySub").hidden = !ok;
    if (!ok) return;
    const a = $("ntfySubLink");
    a.href = `${server.replace(/\/$/, "")}/${topic}`;
    a.replaceChildren(L.t("ntfy_sub_link", { inline: true }), ` (${a.href})`);
  }

  async function ntfyTest() {
    const msg = $("ntfyMsg");
    msg.replaceChildren("…");
    $("ntfyTest").disabled = true;
    try { await api.post("/api/timers/test", ntfyValues()); msg.replaceChildren(L.t("ntfy_sent", { inline: true })); }
    catch (e) { msg.replaceChildren(h("span", { class: "bad" }, e.message)); }
    finally { $("ntfyTest").disabled = false; }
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
    // a random topic is suggested; it is kept once saved
    $("ntfy_topic").value = S.ntfy_topic || $("ntfy_topic").value || "ruokalista-" + Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, "0")).join("");
    $("ntfy_server").value = S.ntfy_server === "https://ntfy.sh" ? "" : S.ntfy_server;
    drawNtfyLink();
    drawPublics();
    drawPeriods();
    drawFoodHolidays();
    drawSections();
    drawShops();
  }

  function take(data) {
    D = data;
    S = structuredClone(D.settings);
    members = D.members.map((m) => ({ id: m.id, name: m.name, birth_year: m.birth_year, weight: m.weight,
      lunch_days: m.lunch_days, dinner_days: m.dinner_days }));
    shops = D.shops.map((s) => ({ ...s }));
    periods = D.periods.map((p) => ({ ...p }));
    foods = D.food_holidays.map(ownForEditing);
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
    Object.assign(S, ntfyValues());
    $("save").disabled = true;
    try {
      take(await api.post("/api/settings/save", { settings: S, members, periods, food_holidays: foods, shops }));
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
    for (const k of ["ntfy_topic", "ntfy_server"]) $(k).addEventListener("input", drawNtfyLink);
    $("ntfyTest").onclick = ntfyTest;
    $("form").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.tagName === "INPUT") e.preventDefault(); });
    $("addShop").onclick = () => {
      shops.push({ id: null, name_fi: "", name_en: "", main: false });
      touch(); drawShops();
      $("shops").lastChild?.querySelector("input")?.focus();
    };
    $("addMember").onclick = () => {
      members.push({ id: null, name: "", birth_year: null, weight: null, lunch_days: "1111111", dinner_days: "1111111" });
      touch(); drawMembers();
      $("members").lastChild?.querySelector("input")?.focus();
    };
    $("addHoliday").onclick = () => {
      foods.push({ key: null, builtin: false, fi: "", en: "", start: D.today, end: D.today, yearly: true, active: true, meals: [[0, "dinner"]] });
      touch(); drawFoodHolidays();
      $("foodHolidays").lastChild?.querySelector("input[type=text]")?.focus();
    };
    $("addPeriod").onclick = () => {
      periods.push({ id: null, name_fi: "", name_en: "", start: D.today, end: D.today });
      touch(); drawPeriods();
      $("periods").lastChild?.querySelector("input")?.focus();
    };
    // not a setting: choosing it doesn't leave anything to save
    $("exportPhotos").addEventListener("input", (e) => e.stopPropagation());
    $("exportPhotos").onchange = (e) => { $("exportShare").href = "/api/export?what=share" + (e.target.checked ? "" : "&photos=0"); };
    window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
    L.onChange(() => { if (D) { render(); drawDays(); } });
    load();
  });
})();

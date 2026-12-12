// Two languages everywhere: the main language in normal text, the other one smaller underneath.
// The main language is chosen per device (stored in the browser) with the FI/EN button in the header.
// Elements with data-t="key" get that text from T below; data-t-ph="key" sets a placeholder,
// data-t-label="key" an aria-label.
const T = {
  // menu and page titles
  recipes: ["Reseptit", "Recipes"],
  ingredients: ["Ainesosat", "Ingredients"],
  menu: ["Valikko", "Menu"],
  open_menu: ["Avaa valikko", "Open menu"],
  close: ["Sulje", "Close"],
  switch_lang: ["Vaihda pääkieli", "Switch main language"],
  // common actions
  save: ["Tallenna", "Save"],
  cancel: ["Peruuta", "Cancel"],
  delete: ["Poista", "Delete"],
  edit: ["Muokkaa", "Edit"],
  add: ["Lisää", "Add"],
  back: ["Takaisin", "Back"],
  search: ["Hae", "Search"],
  saved: ["Tallennettu", "Saved"],
  deleted: ["Poistettu", "Deleted"],
  all: ["Kaikki", "All"],
  yes: ["Kyllä", "Yes"],
  no: ["Ei", "No"],
  offline: ["Ei yhteyttä sovellukseen – näytetään viimeksi ladattu versio", "App not reachable – showing the last loaded copy"],
  unsaved: ["Tallentamattomia muutoksia. Poistutaanko silti?", "Unsaved changes. Leave anyway?"],
  missing_lang: ["käännös puuttuu", "translation missing"],
  // recipe list
  new_recipe: ["Uusi resepti", "New recipe"],
  search_recipes: ["Hae reseptejä tai ainesosia…", "Search recipes or ingredients…"],
  favourites: ["Suosikit", "Favourites"],
  no_recipes: ["Ei vielä reseptejä. Lisää ensimmäinen!", "No recipes yet. Add the first one!"],
  no_matches: ["Ei osumia", "No matches"],
  n_recipes: ["reseptiä", "recipes"],
  filters: ["Rajaa", "Filter"],
  perishable: ["Pilaantuu helposti", "Spoils easily"],
  not_for_kids: ["Ei lapsille", "Not for kids"],
  missing_translation: ["Käännös puuttuu", "Translation missing"],
  // recipe page
  portions: ["Annoksia", "Portions"],
  for_portions: ["annosta", "portions"],
  steps: ["Työvaiheet", "Steps"],
  start_cooking: ["Aloita kokkaus", "Start cooking"],
  stop_cooking: ["Lopeta", "Stop"],
  step: ["Vaihe", "Step"],
  prev: ["Edellinen", "Previous"],
  next: ["Seuraava", "Next"],
  done: ["Valmis!", "Done!"],
  all_steps: ["Kaikki vaiheet", "All steps"],
  screen_on: ["Näyttö pysyy päällä", "Screen stays on"],
  timer: ["Ajastin", "Timer"],
  timer_done: ["Aika loppui!", "Time's up!"],
  prep: ["Valmistelu", "Prep"],
  cooking_time: ["Kypsennys", "Cooking"],
  minutes: ["min", "min"],
  keeps: ["Säilyy", "Keeps"],
  reheats: ["Lämmitettäväksi", "Reheats well"],
  source: ["Lähde", "Source"],
  notes: ["Muistiinpanot", "Notes"],
  favourite: ["Suosikki", "Favourite"],
  reset_ticks: ["Tyhjennä rastit", "Clear ticks"],
  no_steps: ["Ei työvaiheita.", "No steps."],
  no_items: ["Ei ainesosia.", "No ingredients."],
  not_found: ["Reseptiä ei löytynyt.", "Recipe not found."],
  // edit page
  edit_recipe: ["Muokkaa reseptiä", "Edit recipe"],
  name: ["Nimi", "Name"],
  desc_fi: ["Kuvaus suomeksi", "Description in Finnish"],
  desc_en: ["Kuvaus englanniksi", "Description in English"],
  keeps_days: ["Säilyy (päivää)", "Keeps (days)"],
  category: ["Ryhmä", "Category"],
  day_type: ["Milloin", "When"],
  season: ["Vuodenaika", "Season"],
  main_ingredient: ["Pääraaka-aine", "Main ingredient"],
  portions_hint: ["Montako aikuisen annosta resepti tekee", "How many adult portions the recipe makes"],
  keeps_hint: ["Montako päivää tähteet säilyvät", "How many days leftovers keep"],
  reheats_hint: ["Käy seuraavan päivän lounaaksi", "Good as next day's lunch"],
  kids_hint: ["Esim. tulinen; taaperolle Piltti", "E.g. spicy; the toddler gets Piltti"],
  prep_min: ["Valmistelu (min)", "Prep (min)"],
  cook_min: ["Kypsennys (min)", "Cooking (min)"],
  source_url: ["Lähteen osoite", "Source address"],
  add_ingredient: ["Ainesosa", "Ingredient"],
  add_heading: ["Väliotsikko", "Heading"],
  heading_fi: ["Väliotsikko (suomeksi)", "Heading (Finnish)"],
  heading_en: ["Väliotsikko (englanniksi)", "Heading (English)"],
  amount: ["Määrä", "Amount"],
  unit: ["Yksikkö", "Unit"],
  note_fi: ["Lisätieto (suomeksi)", "Note (Finnish)"],
  note_en: ["Lisätieto (englanniksi)", "Note (English)"],
  choose_ingredient: ["Hae ainesosaa…", "Search ingredient…"],
  add_step: ["Vaihe", "Step"],
  step_fi: ["Suomeksi", "In Finnish"],
  step_en: ["Englanniksi", "In English"],
  move_up: ["Siirrä ylös", "Move up"],
  move_down: ["Siirrä alas", "Move down"],
  remove: ["Poista rivi", "Remove line"],
  delete_recipe_q: ["Poistetaanko resepti?", "Delete this recipe?"],
  basics: ["Mikä ruoka?", "What is it?"],
  draft_restored: ["Jatketaan siitä, mihin jäit – tallentamattomat muutokset palautettiin.",
    "Carrying on where you left off – unsaved changes were brought back."],
  draft_discard: ["Hylkää muutokset", "Discard changes"],
  main_guessed: ["Arvattu ainesosista – vaihda tarvittaessa.", "Guessed from the ingredients – change it if needed."],
  main_pick: ["Valitaan ainesosista, kun ne on lisätty – tai valitse itse.", "Chosen from the ingredients once they're added – or choose it yourself."],
  main_hint: ["Ruokalista välttää samaa pääraaka-ainetta peräkkäisinä päivinä.", "The menu avoids the same main ingredient on days in a row."],
  planning: ["Suunnittelua varten", "For planning"],
  more: ["Lisätiedot", "More"],
  // ingredient dictionary
  new_ingredient: ["Uusi ainesosa", "New ingredient"],
  edit_ingredient: ["Muokkaa ainesosaa", "Edit ingredient"],
  search_ingredients: ["Hae ainesosia…", "Search ingredients…"],
  name_fi: ["Nimi suomeksi", "Name in Finnish"],
  name_en: ["Nimi englanniksi", "Name in English"],
  section: ["Kaupan osasto", "Store section"],
  buy_unit: ["Ostetaan yksikössä", "Bought in"],
  perishable_hint: ["Ostetaan vasta lähellä kokkauspäivää", "Bought close to the cooking day"],
  pantry: ["Aina kotona", "Always at home"],
  pantry_hint: ["Esim. suola, öljy, jauhot – ei ostoslistalle", "E.g. salt, oil, flour – left off the grocery list"],
  used_in: ["Käytössä", "Used in"],
  unused: ["Ei käytössä", "Not used"],
  delete_ingredient_q: ["Poistetaanko ainesosa?", "Delete this ingredient?"],
  add_as_new: ["Lisää uutena", "Add as new"],
  n_ingredients: ["ainesosaa", "ingredients"],
  // settings
  settings: ["Asetukset", "Settings"],
  unsaved_changes: ["Tallentamattomia muutoksia", "Unsaved changes"],
  family: ["Perhe", "Family"],
  family_hint: ["Portion koko tulee iästä, ellei anna omaa. Lounaspäivät ovat tavallinen viikko; jokaisen viikon päivät kysytään suunnittelun alussa.",
    "Portion size comes from age unless you give one. Lunch days are a usual week; each week's days are asked when planning starts."],
  add_member: ["Lisää perheenjäsen", "Add family member"],
  member_name: ["Nimi", "Name"],
  birth_year: ["Syntymävuosi", "Birth year"],
  own_portion: ["Oma annoskoko", "Own portion size"],
  from_age: ["iän mukaan", "from age"],
  lunch_at_home: ["Lounaalla kotona", "Lunch at home"],
  dinner_at_home: ["Päivällisellä kotona", "Dinner at home"],
  remove_member_q: ["Poistetaanko perheenjäsen?", "Remove this family member?"],
  no_members: ["Ei vielä perheenjäseniä.", "No family members yet."],
  portion_sizes: ["Annoskoot iän mukaan", "Portion sizes by age"],
  portion_sizes_hint: ["Aikuisen annos = 1. Näillä lasketaan, kuinka paljon ruokaa tehdään.", "An adult portion = 1. Used to work out how much food to make."],
  season_mode: ["Vuodenaika", "Season"],
  season_hint: ["Vaihda käsin, esim. kun grillikausi alkaa. Suunnittelu ehdottaa vain tämän vuodenajan ruokia.",
    "Switch by hand, e.g. when BBQ season starts. The planner only suggests food for this season."],
  shopping: ["Kauppa ja suunnittelu", "Shopping and planning"],
  shop_day: ["Kauppapäivä", "Shopping day"],
  shop_sat_hint: ["Ostokset kattavat lauantain päivällisestä seuraavan lauantain lounaaseen.", "The shop covers Saturday dinner to the next Saturday lunch."],
  shop_fri_hint: ["Ostokset kattavat lauantain lounaasta seuraavaan perjantaihin.", "The shop covers Saturday lunch to the next Friday."],
  extra_run_day: ["Lisäkauppareissun päivä", "Extra grocery run day"],
  perishable_days: ["Pilaantuvat ruoat (päivää kaupasta)", "Perishable food (days after shopping)"],
  perishable_days_hint: ["Helposti pilaantuva ruoka kokataan viimeistään näin monen päivän päästä kaupasta.", "Food that spoils easily is cooked at most this many days after the shopping trip."],
  kids_limit: ["Ei lapsille -ruokia viikossa", "Not-for-kids meals a week"],
  piltti_hint: ["Piltti ostoslistalle ei lapsille -aterioille", "Piltti on the grocery list for not-for-kids meals"],
  repeat_weeks: ["Ei samaa ruokaa (viikkoon)", "Don't repeat within (weeks)"],
  repeat_weeks_hint: ["Ruokaa ei ehdoteta, jos se on syöty näin monen viikon sisällä.", "A recipe isn't suggested if it was eaten within this many weeks."],
  holidays: ["Pyhät ja lomat", "Holidays"],
  public_holidays: ["Arkipyhät", "Public holidays"],
  public_holidays_hint: ["Valitut pyhät ovat viikonloppupäiviä.", "The ticked holidays count as weekend days."],
  holiday_periods: ["Lomakaudet", "Holiday periods"],
  holiday_periods_hint: ["Kaikki lomakauden päivät ovat viikonloppupäiviä.", "Every day of a holiday period is a weekend day."],
  add_period: ["Lisää lomakausi", "Add holiday period"],
  period_name_fi: ["Nimi suomeksi, esim. Joululoma", "Name in Finnish, e.g. Joululoma"],
  period_name_en: ["Nimi englanniksi, esim. Christmas holiday", "Name in English, e.g. Christmas holiday"],
  start: ["Alkaa", "Starts"],
  end: ["Päättyy", "Ends"],
  no_periods: ["Ei lomakausia.", "No holiday periods."],
  calendar: ["Google-kalenteri", "Google Calendar"],
  calendar_hint: ["Google-kalenterissa: Asetukset → oma kalenteri → Integroi kalenteri → Salainen osoite iCal-muodossa. Yksi osoite riviä kohden. Osoite on kuin salasana: kuka tahansa voi lukea kalenterin sillä.",
    "In Google Calendar: Settings → your calendar → Integrate calendar → Secret address in iCal format. One address per line. The address works like a password: anyone who has it can read the calendar."],
  calendar_urls: ["Kalenterien osoitteet", "Calendar addresses"],
  calendar_words: ["Vapaapäivän sanat", "Words for a day off"],
  calendar_words_hint: ["Koko päivän tapahtumat, joiden nimessä on jokin näistä, tekevät päivistä viikonloppupäiviä. Pilkulla erotettuna.",
    "All-day events with one of these in the title make those days weekend days. Separated by commas."],
  calendar_none: ["Ei kalenteria.", "No calendar."],
  calendar_ok: ["Kalenteri luettu", "Calendar read"],
  calendar_events: ["tapahtumaa", "events"],
  store_order: ["Kaupan osastojen järjestys", "Order of store sections"],
  store_order_hint: ["Ostoslista näytetään tässä järjestyksessä. Järjestä kuten Prisma Kempeleessä kävellessä.", "The grocery list follows this order. Arrange it the way you walk through Prisma Kempele."],
  language: ["Kieli", "Language"],
  default_lang: ["Pääkieli uusilla laitteilla", "Main language on new devices"],
  default_lang_hint: ["Jokainen laite voi vaihtaa omansa FI/EN-napista.", "Each device can switch its own with the FI/EN button."],
  preview: ["Tulevat päivät", "Coming days"],
  preview_hint: ["Arki vai viikonloppu, ja miksi. Päivittyy tallennettaessa.", "Weekday or weekend, and why. Updates when you save."],
  // weekly planner
  plan: ["Viikon ruokalista", "Weekly menu"],
  prev_period: ["Edellinen viikko", "Previous week"],
  next_period: ["Seuraava viikko", "Next week"],
  shopping_on: ["Kauppa", "Shopping"],
  status_draft: ["Luonnos", "Draft"],
  status_confirmed: ["Vahvistettu", "Confirmed"],
  who_home: ["Kuka syö mitäkin ateriaa?", "Who is eating which meals?"],
  who_home_hint: ["Valmiiksi valittu asetusten tavallisten päivien mukaan; viikonloppuna kaikki ovat kotona. Napauta nimeä, jos tämä viikko on erilainen.",
    "Filled in from the usual days in settings; at the weekend everyone is home. Tap a name if this week is different."],
  step_people: ["Kuka syö", "Who eats"],
  step_specials: ["Erikoisruoat", "Special food"],
  step_menu: ["Ruokalista", "Menu"],
  special: ["Erikoisruoka", "Special food"],
  special_hint: ["Raaka-aineista, joita ei ole aina (esim. hirvi tai poro). Ei ehdoteta itsestään: valitaan viikon alussa, kun niitä on.",
    "Made from something we don't always have (e.g. moose or reindeer). Never suggested on its own: chosen at the start of a week when we have it."],
  specials_q: ["Onko tällä viikolla erikoisruokia?", "Any special food this week?"],
  specials_hint: ["Ruoat raaka-aineista, joita ei ole aina, kuten hirvestä tai porosta. Valitse ne, jotka teet tällä viikolla: muut ateriat ehdotetaan niiden ympärille.",
    "Food from things we don't always have, like moose or reindeer. Pick the ones you'll make this week: the other meals are suggested around them."],
  no_specials: ["Erikoisruokia ei vielä ole. Merkitse resepti erikoisruoaksi sen muokkaussivulla.",
    "No special food yet. Mark a recipe as special food on its edit page."],
  any_dinner: ["Mikä tahansa päivällinen", "Any dinner"],
  make_menu: ["Tee ruokalista", "Make the menu"],
  add_to_menu: ["Lisää ruokalistalle", "Add to the menu"],
  on_menu: ["Ruokalistalla", "On the menu"],
  change_meal: ["Vaihda ruoka", "Change the dish"],
  dish: ["Ruokalaji", "Kind of dish"],
  dish_hint: ["Lisuke (perunamuusi, pasta, riisi) valitaan ruokalistaan pääruoan pariksi, jos pääruoka tarvitsee lisukkeen; sitä ei ehdoteta yksinään.",
    "A side dish (mashed potatoes, pasta, rice) goes on the menu with a main dish that needs one; it's never suggested on its own."],
  no_side: ["Lisuke puuttuu", "No side dish"],
  pick_side: ["Valitse lisuke", "Choose a side dish"],
  keep: ["Pidä", "Keep"],
  later: ["Myöhemmin", "Later"],
  suggest_side: ["Ehdota lisuke", "Suggest a side"],
  swap_side: ["Toinen lisuke", "Another side dish"],
  change_side: ["Valitse lisuke itse", "Choose the side dish"],
  remove_side: ["Poista lisuke", "Remove the side dish"],
  others: ["Muut", "Others"],
  away_dinner: ["Poissa päivälliseltä", "Away for dinner"],
  away_dinner_hint: ["Rastita, jos joku syö päivällisen muualla.", "Tick if someone eats dinner somewhere else."],
  guests: ["Vieraat", "Guests"],
  guests_hint: ["Vieraat lasketaan määriin kuten perhe.", "Guests count in the amounts like the family."],
  add_guests: ["Lisää vieraita", "Add guests"],
  adults: ["Aikuisia", "Adults"],
  kids: ["Lapsia", "Kids"],
  suggest_menu: ["Seuraava: ehdota ruokalista", "Next: suggest the menu"],
  start_empty: ["Aloita tyhjästä", "Start empty"],
  no_family: ["Perhettä ei ole vielä lisätty: määrät lasketaan vasta, kun perheenjäsenet on lisätty asetuksiin.",
    "No family yet: amounts are worked out once family members are added in Settings."],
  suggest_again: ["Ehdota uudelleen", "Suggest again"],
  suggest_again_q: ["Ehdotetaanko uudelleen? Lukitut ja itse valitut ateriat pysyvät.", "Suggest again? Locked meals and ones you chose stay."],
  edit_people: ["Kuka syö", "Who eats"],
  save_people: ["Tallenna", "Save"],
  confirm_week: ["Vahvista viikko", "Confirm week"],
  unconfirm: ["Peru vahvistus", "Undo confirm"],
  delete_plan: ["Poista suunnitelma", "Delete plan"],
  delete_plan_q: ["Poistetaanko tämän viikon suunnitelma?", "Delete this week's plan?"],
  meal_breakfast: ["Aamiainen", "Breakfast"],
  meal_lunch: ["Lounas", "Lunch"],
  meal_dinner: ["Päivällinen", "Dinner"],
  leftovers: ["Tähteet", "Leftovers"],
  from_leftovers: ["Tähteistä", "From leftovers"],
  from_last_week: ["Edellisen viikon tähteet", "Last week's leftovers"],
  nothing_planned: ["Ei suunniteltu", "Nothing planned"],
  nobody_home: ["Kukaan ei syö kotona", "Nobody eats at home"],
  choose: ["Valitse", "Choose"],
  cook: ["tee", "cook"],
  people_short: ["hlö", "people"],
  portions_short: ["annosta", "portions"],
  guests_short: ["vierasta", "guests"],
  lock: ["Lukitse: pysyy, kun ehdotetaan uudelleen", "Lock: stays when suggesting again"],
  unlock: ["Avaa lukitus", "Unlock"],
  swap: ["Vaihda toiseen ehdotukseen", "Swap for another suggestion"],
  edit_meal: ["Muokkaa", "Edit"],
  edit_side: ["Muokkaa lisuketta", "Edit the side dish"],
  side_follows: ["Tehdään ja syödään pääruoan kanssa.", "Cooked and eaten with its main dish."],
  remove_meal: ["Poista", "Remove"],
  remove_leftovers: ["Poista tähteet tästä", "Remove the leftovers from here"],
  extra_run: ["Lisäkauppareissu", "Extra grocery run"],
  extra_run_hint: ["Nämä pilaantuvat helposti, joten ne ostetaan lisäreissulla:", "These spoil easily, so they're bought on the extra run:"],
  from_extra_run: ["lisäreissulta", "from the extra run"],
  also_this_week: ["Myös tällä viikolla", "Also this week"],
  also_hint: ["Leivonnaiset, juomat ja säilöntä lisätään itse; niitä ei ehdoteta.", "Baking, drinks and preserving are added by hand; they're never suggested."],
  add_breakfast: ["Aamiainen", "Breakfast"],
  add_baked: ["Leivonnainen", "Baking"],
  add_drink: ["Juoma", "Drink"],
  add_preserve: ["Säilöntä", "Preserving"],
  sometime: ["Joskus tällä viikolla", "Sometime this week"],
  switch_day: ["Vaihda arki / viikonloppu", "Switch weekday / weekend"],
  reset_day: ["Palauta", "Reset"],
  pick_recipe: ["Valitse resepti", "Choose a recipe"],
  only_fitting: ["Vain sopivat", "Only ones that fit"],
  cook_day: ["Tehdään", "Cooked on"],
  eaten_at: ["Syödään", "Eaten at"],
  amount: ["Määrä", "Amount"],
  amount_hint: ["Kerroin reseptin määriin. Tyhjä = lasketaan syöjistä.", "Multiplies the recipe. Empty = worked out from who eats."],
  change_recipe: ["Vaihda resepti", "Change recipe"],
  things_to_check: ["Huomioitavaa", "Things to check"],
  all_planned: ["Kaikki ateriat on suunniteltu.", "Every meal is planned."],
  not_for_kids_n: ["ei lapsille", "not for kids"],
  piltti_jars: ["Piltti", "Piltti"],
  menu_empty: ["Ei reseptejä tähän. Lisää reseptejä tai poista rajaus.", "No recipes for this. Add recipes or turn off the filter."],
  weekday_day: ["Arki", "Weekday"],
  weekend_day: ["Viikonloppu", "Weekend"],
  loading: ["Ladataan…", "Loading…"],
  grocery_list: ["Ostoslista", "Grocery list"],
  // grocery list
  groceries: ["Ostoslista", "Grocery list"],
  search_items: ["Lisää tuote: hae suomeksi tai englanniksi…", "Add an item: search in Finnish or English…"],
  add_new_item: ["Lisää uutena", "Add as new"],
  which_list: ["Mille listalle", "Which list"],
  main_shop: ["Ruokakauppa", "Grocery store"],
  hide_ticked: ["Piilota ostetut", "Hide ticked"],
  arrange: ["Järjestä osastot", "Arrange sections"],
  arrange_hint: ["Vedä osastot siihen järjestykseen, jossa ne tulevat kaupassa vastaan (tai käytä nuolia). Lihavoidut ovat tämän viikon listalla.",
    "Drag the sections into the order you meet them in the store (or use the arrows). Bold ones are on this week's list."],
  done_arranging: ["Valmis", "Done"],
  drag: ["Vedä", "Drag"],
  ticked: ["ostettu", "ticked"],
  list_empty: ["Lista on tyhjä.", "The list is empty."],
  all_ticked: ["Kaikki ostettu!", "Everything's ticked!"],
  check_pantry: ["Tarkista, että nämä löytyvät", "Check you have these"],
  check_pantry_hint: ["Perustarvikkeet, jotka ovat yleensä kotona. Rastita, jos ostat.", "Staples that are usually at home. Tick if you buy them."],
  more_needed: ["Tarvitaan enemmän", "More needed"],
  regular_item: ["Vakiotuote", "Regular item"],
  untick_all: ["Poista kaikki rastit", "Untick all"],
  untick_all_q: ["Poistetaanko kaikki rastit?", "Untick everything?"],
  no_list: ["Ei vielä ostoslistaa. Vahvista viikon ruokalista, niin ostoslista tehdään siitä.", "No grocery list yet. Confirm a week's menu and the list is made from it."],
  not_confirmed: ["Viikkoa ei ole vahvistettu: lista voi vielä muuttua.", "The week isn't confirmed: the list may still change."],
  save_to_dictionary_q: ["Tallennetaanko ainesosaluetteloon?", "Save it to the ingredient list?"],
  make_regular_q: ["Lisätty kolmena viikkona peräkkäin. Tehdäänkö siitä vakiotuote?", "Added three weeks in a row. Make it a regular item?"],
  regular_added: ["Lisätty vakiotuotteisiin", "Added to regular items"],
  regulars: ["Vakiotuotteet", "Regular items"],
  regulars_hint: ["Ostokset, jotka eivät tule resepteistä: maito, leipä, kahvi… Kun viikko vahvistetaan, erääntyneet tarjotaan listalle valmiiksi rastitettuina.",
    "Things we buy that don't come from recipes: milk, bread, coffee… When a week is confirmed, the ones that are due are offered already ticked."],
  add_regular: ["Lisää vakiotuote: hae…", "Add a regular item: search…"],
  no_regulars: ["Ei vielä vakiotuotteita.", "No regular items yet."],
  add_regulars_now: ["Lisää tämän viikon listalle…", "Add to this week's list…"],
  add_regulars_q: ["Lisätäänkö vakiotuotteet?", "Add regular items?"],
  add_regulars_hint: ["Erääntyneet on rastitettu valmiiksi.", "The ones that are due are already ticked."],
  add_to_list: ["Lisää listalle", "Add to the list"],
  skip: ["Ohita", "Skip"],
  due: ["erääntynyt", "due"],
  every_week: ["joka viikko", "every week"],
  "every_2weeks": ["joka toinen viikko", "every 2 weeks"],
  every_month: ["kerran kuussa", "every month"],
  every_2months: ["joka toinen kuukausi", "every two months"],
  every_3months: ["kolmen kuukauden välein", "every three months"],
  what_else: ["Mitä muuta?", "What else?"],
  what_else_hint: ["Ruokalista on valmis. Mitä muuta listalle tarvitaan? Ajankohtaiset on rastitettu valmiiksi.",
    "The menu is ready. What else goes on the list? The ones that are due are already ticked."],
  usually_bought: ["Yleensä ostettu näihin aikoihin", "Usually bought about now"],
  usually_bought_hint: ["Aiemmilta listoilta: kuinka usein näitä on ostettu.", "From earlier lists: how often we've bought these."],
  everyday_things: ["Arjen tarvikkeet", "Everyday things"],
  everyday_hint: ["Muuta kuin ruokaa, kaupoittain. Napauta lisätäksesi.", "Things that aren't food, by shop. Tap to add."],
  also_on_list: ["Lisäksi listalle", "Also on the list"],
  nothing_else: ["Ei muuta valittuna.", "Nothing else chosen."],
  for_whom: ["Kenelle?", "Who is it for?"],
  for_whom_hint: ["valitse yksi tai useampi, tai ei ketään", "choose one or more, or no one in particular"],
  bought_in: ["Mistä saa", "Where to buy"],
  bought_in_hint: ["Napauta kauppoja; ★ ensimmäinen on se, mihin tuote menee listalla.",
    "Tap the shops; ★ the first is where it goes on the list."],
  usual_shop: ["Tavallinen kauppa", "Usual shop"],
  move_to_shop: ["Siirrä toiseen kauppaan", "Move to another shop"],
  per_person: ["Kysy kenelle", "Ask who it's for"],
  per_person_hint: ["Esim. shampoo äidille ja isälle tai vaipat molemmille lapsille.",
    "E.g. shampoo for mum and dad, or diapers for both kids."],
  shops: ["Kaupat", "Shops"],
  shops_hint: ["Kauppatyypit, joista ostoksia tehdään. Ruokakauppa on pääkauppa: reseptien ainekset ja lisäkauppareissu ostetaan sieltä. Jokaiselle tuotteelle valitaan sanastossa, mistä kaupoista sitä saa.",
    "The kinds of shop we buy from. The grocery store is the main one: recipes' ingredients and the extra run are bought there. Each item in the dictionary says which shops sell it."],
  add_shop: ["Lisää kauppa", "Add a shop"],
  all_shops: ["Kaikki", "All"],
  every_ask: ["kysy joka kerta", "ask every time"],
  regulars_manage: ["Muokkaa vakiotuotteita ostoslistalla", "Edit regular items on the grocery list"],
  // holiday food
  holiday_food: ["Juhlaruoat", "Holiday food"],
  holiday_food_hint: ["Aina: lisätään juhla-aterialle itsestään. Joskus: tarjotaan valittavaksi. Juhlaruokia ehdotetaan vain juhlan aikana.",
    "Always: added to the holiday meal by itself. Sometimes: offered to choose. Holiday food is only suggested during the holiday."],
  holiday_meals_hint: ["Juhla-aterioille lisätään juhlan aina-ruoat. Juhla-aamiainen lisää aamiaisen itsestään.",
    "A holiday's always-dishes go on its holiday meals. A holiday breakfast adds the breakfast by itself."],
  cook_ahead: ["Tehdään etukäteen (päivää)", "Made ahead (days)"],
  cook_ahead_hint: ["Esim. laatikot 2, kinkku 1. Ostokset tehdään valmistuspäivän mukaan.", "E.g. casseroles 2, ham 1. Shopping follows the cooking day."],
  order_days: ["Tilaa tai osta (päivää ennen)", "Order or buy (days before)"],
  order_days_hint: ["Muistutus näkyy ruokalistalla näin monta päivää ennen juhlaa.", "The reminder shows on the menu this many days before the holiday."],
  order_fi: ["Muistutus suomeksi, esim. Tilaa kinkku", "Reminder in Finnish, e.g. Tilaa kinkku"],
  order_en: ["Muistutus englanniksi, esim. Order the ham", "Reminder in English, e.g. Order the ham"],
  hol_always: ["aina", "always"],
  hol_sometimes: ["joskus", "sometimes"],
  hol_not_here: ["juhla-ateria ei ole tällä jaksolla", "the holiday meal isn't in this period"],
  hol_meals: ["Juhla-ateriat", "Holiday meals"],
  hol_no_recipes: ["Ei vielä tämän juhlan reseptejä: merkitse ne reseptin muokkauksessa.", "No recipes for this holiday yet: mark them when editing a recipe."],
  hol_extras_q: ["Lisätäänkö juhlaleivonnaiset ja -juomat?", "Add holiday baking and drinks?"],
  made_on: ["tehdään", "made"],
  remember: ["Muista", "Remember"],
  by: ["viimeistään", "by"],
  if_making: ["jos teette", "if you make it"],
  days_before: ["pv ennen", "days before"],
  extra_run_moved: ["Siirretty, jotta tuoreet ruoat ehtivät", "Moved so the fresh food fits"],
  add_holiday: ["Oma juhla", "Own holiday"],
  holiday_name_fi: ["Nimi suomeksi, esim. Synttärit", "Name in Finnish, e.g. Synttärit"],
  holiday_name_en: ["Nimi englanniksi, esim. Birthday", "Name in English, e.g. Birthday"],
  every_year: ["Joka vuosi", "Every year"],
  // today
  today: ["Tänään", "Today"],
  cook_today: ["Tehdään tänään", "Cook today"],
  no_plan_day: ["Ei ruokalistaa", "No menu"],
  no_plan_yet: ["Tälle viikolle ei ole vielä ruokalistaa.", "There's no menu for this week yet."],
  from_menu: ["Ruokalistalta", "From the menu"],
  // history
  sort: ["Järjestys", "Order"],
  sort_name: ["Nimen mukaan", "By name"],
  sort_last: ["Viimeksi tehdyt", "Last cooked"],
  sort_most: ["Useimmin tehdyt", "Most cooked"],
  sort_longest: ["Pisimpään tekemättä", "Longest not cooked"],
  cooked_times: ["Montako kertaa tehty, viimeksi", "Times cooked, last"],
  // photos
  photos: ["Kuvat", "Photos"],
  take_photo: ["Ota kuva", "Take a photo"],
  choose_photo: ["Valitse kuva", "Choose a photo"],
  photo_saving: ["Tallennetaan kuvaa…", "Saving the photo…"],
  photo_saved: ["Kuva tallennettu", "Photo saved"],
  cover: ["Kansikuva", "Cover"],
  make_cover: ["Kansikuvaksi", "Make cover"],
  delete_photo_q: ["Poistetaanko kuva?", "Delete this photo?"],
  no_photos: ["Ei vielä kuvia. Ota kuva, kun ruoka on valmis!", "No photos yet. Take one when the food is ready!"],
  pack_size: ["Pakkauskoko", "Package size"],
  pack_size_hint: ["Ostoyksikössä, esim. 400 (g) tai 6 (kpl). Ostoslista pyöristää ylös kokonaisiin pakkauksiin.",
    "In the unit it's bought in, e.g. 400 (g) or 6 (pcs). The grocery list rounds up to whole packages."],
  // import from a web address
  import_url: ["Tuo verkko-osoitteesta", "Import from a web address"],
  import_hint: ["Lukee reseptin sivulta (esim. Valio, K-Ruoka, Kotikokki). Kuvia ei tuoda.", "Reads the recipe from the page (e.g. Valio, K-Ruoka, Kotikokki). No pictures are imported."],
  import_url_q: ["Reseptin verkko-osoite", "The recipe's web address"],
  import_done: ["Tuotu. Täydennä toinen kieli ja tarkista.", "Imported. Fill in the other language and check it."],
  import_check: ["Tuotu. Valitse ainesosat, joita ei löytynyt luettelosta, ja täydennä toinen kieli.", "Imported. Choose the ingredients that weren't found in the list, and fill in the other language."],
  open_list: ["Avaa ostoslista", "Open the grocery list"],
};

const L = (() => {
  const KEY = "ruokalista.lang";
  const chosen = !!localStorage.getItem(KEY);   // false until this device picks one (or gets the default)
  let main = localStorage.getItem(KEY) || ((navigator.language || "").toLowerCase().startsWith("fi") ? "fi" : "en");
  const listeners = [];

  const other = () => (main === "fi" ? "en" : "fi");
  // the text in the main language, or the other one when it is missing
  const text = (fi, en) => { const v = { fi, en }; return v[main] || v[other()] || ""; };

  /** Two-language element. hl: a function(text) -> Node for highlighting search matches.
   *  inline: both on one line ("Tallenna · Save"). */
  function bi(fi, en, { inline = false, tag = "span", hl = null, cls = "" } = {}) {
    const v = { fi: fi || "", en: en || "" };
    const el = document.createElement(tag);
    el.className = ("bi " + (inline ? "inline " : "") + cls).trim();
    const first = v[main] ? main : other();
    const second = first === main ? other() : main;
    const put = (span, s) => { if (hl) span.append(hl(s)); else span.textContent = s; };
    const m = document.createElement("span");
    m.className = "main";
    m.lang = first;
    put(m, v[first]);
    el.append(m);
    if (v[second] && v[second] !== v[first]) {
      const a = document.createElement("span");
      a.className = "alt";
      a.lang = second;
      put(a, v[second]);
      el.append(a);
    }
    return el;
  }

  const t = (key, opts) => bi(...(T[key] || [key, key]), opts);
  // plain string in the main language (for title attributes and the like)
  const tt = (key) => (T[key] || [key, key])[main === "fi" ? 0 : 1];
  // both languages in one string, main first (for placeholders and confirm())
  const both = (key) => { const [fi, en] = T[key] || [key, key]; return main === "fi" ? `${fi} / ${en}` : `${en} / ${fi}`; };

  function fill(root = document) {
    root.querySelectorAll("[data-t]").forEach((el) => {
      el.replaceChildren(t(el.dataset.t, { inline: "inline" in el.dataset }));
    });
    root.querySelectorAll("[data-t-ph]").forEach((el) => { el.placeholder = both(el.dataset.tPh); });
    root.querySelectorAll("[data-t-label]").forEach((el) => {
      el.setAttribute("aria-label", both(el.dataset.tLabel));
      el.title = both(el.dataset.tLabel);
    });
    const btn = document.getElementById("langBtn");
    if (btn) btn.innerHTML = main === "fi" ? 'FI <span class="off">/ EN</span>' : 'EN <span class="off">/ FI</span>';
    document.documentElement.lang = main;
  }

  function set(lang) {
    main = lang;
    localStorage.setItem(KEY, lang);
    fill();
    listeners.forEach((fn) => fn(main));
  }

  /** Number in the main language's style: 1,5 in Finnish, 1.5 in English. */
  const num = (x, digits = 2) => new Intl.NumberFormat(main === "fi" ? "fi-FI" : "en-GB", { maximumFractionDigits: digits }).format(x);

  /** A day as "ma 12.1." / "Mon 12 Jan"; both: an element with both languages. */
  const WD = { fi: ["su", "ma", "ti", "ke", "to", "pe", "la"], en: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] };
  function day(iso, both = false) {
    const d = new Date(iso + "T12:00:00");
    const fi = `${WD.fi[d.getDay()]} ${d.getDate()}.${d.getMonth() + 1}.`;
    const en = `${WD.en[d.getDay()]} ${d.getDate()} ${d.toLocaleString("en-GB", { month: "short" })}`;
    return both ? bi(fi, en, { inline: true }) : text(fi, en);
  }

  return {
    get main() { return main; }, chosen, other, text, bi, t, tt, both, fill, set, num, day,
    onChange: (fn) => listeners.push(fn),
    toggle: () => set(other()),
  };
})();

document.addEventListener("DOMContentLoaded", () => {
  L.fill();
  document.getElementById("langBtn")?.addEventListener("click", () => L.toggle());
});

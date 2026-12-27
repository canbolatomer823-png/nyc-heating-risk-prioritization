// Season explorer. Data: season.js (picks and outcomes), text.js (English and Turkish copy).
(() => {
  const $ = (id) => document.getElementById(id);
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const bytes = (b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const shorts = (b64) => new Uint16Array(bytes(b64).buffer);

  const DAYS = SEASON.days, PICKS = 50, GRID = 2047;
  const city = { x: shorts(SEASON.x), y: shorts(SEASON.y) };
  const lists = {};
  for (const name of ["model", "rule"]) {
    const raw = SEASON[name];
    lists[name] = {
      building: shorts(raw.building), probability: bytes(raw.probability), today: bytes(raw.today),
      week: bytes(raw.week), next: bytes(raw.next), borough: bytes(raw.borough), hits: raw.hits,
    };
  }
  const BOROUGHS = ["Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island"];

  let lang = "en", method = "model", day = SEASON.start, active = -1, timer = 0;

  // ---------- Text ----------
  const fmt = (value, digits = 0) =>
    value.toLocaleString(lang === "tr" ? "tr-TR" : "en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const degrees = (value) => `${fmt(value).replace("-", "−")} °C`;
  const fill = (text, extra = {}) =>
    text.replace(/\{(\w+)(?::(\d))?\}/g, (_, key, digits) => {
      const value = key in extra ? extra[key] : SEASON.numbers[key];
      return typeof value === "number" ? fmt(value, Number(digits || 0)) : value;
    });
  const t = (key, extra) => fill(TEXT[lang][key], extra);
  const dateOf = (offset) => new Date(Date.parse(SEASON.firstDay) + offset * 864e5);
  const longDate = (offset) =>
    dateOf(offset).toLocaleDateString(lang === "tr" ? "tr-TR" : "en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

  function setLanguage(next) {
    lang = next;
    document.documentElement.lang = lang;
    document.title = TEXT[lang].title;
    document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
    document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.lang === lang));
    drawMonths(); drawBands(); drawCompare(); drawMonthly(); setPlaying(false); showDay();
  }

  // ---------- Map ----------
  const map = $("map"), pen = map.getContext("2d"), base = document.createElement("canvas");
  let scale = 1, inset = 8, size = 0;
  const place = (building) => [inset + (city.x[building] / GRID) * size, inset + (city.y[building] / GRID) * size];

  function drawCity() {
    const box = map.getBoundingClientRect();
    if (!box.width) return;
    scale = Math.min(window.devicePixelRatio || 1, 3);
    size = box.width - 2 * inset;
    for (const c of [map, base]) { c.width = Math.round(box.width * scale); c.height = Math.round(box.height * scale); }
    const p = base.getContext("2d");
    p.setTransform(scale, 0, 0, scale, 0, 0);
    p.fillStyle = css("--dot");
    const s = Math.max(0.85, box.width / 520);
    for (let i = 0; i < city.x.length; i++) {
      if (city.x[i] === 65535) continue;
      const [x, y] = place(i);
      p.fillRect(x - s / 2, y - s / 2, s, s);
    }
  }

  function drawPicks() {
    if (!size) return;
    const list = lists[method], colour = css(method === "model" ? "--model" : "--ink"), paper = css("--bg");
    const r = Math.max(3.6, Math.min(5.2, size / 118));
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.clearRect(0, 0, map.width, map.height);
    pen.drawImage(base, 0, 0);
    pen.setTransform(scale, 0, 0, scale, 0, 0);
    const dot = (k, radius) => {
      const [x, y] = place(list.building[day * PICKS + k]);
      const hit = list.next[day * PICKS + k] > 0;
      pen.beginPath(); pen.arc(x, y, radius + 1.6, 0, 7); pen.fillStyle = paper; pen.fill();
      pen.beginPath(); pen.arc(x, y, hit ? radius : radius - 1, 0, 7);
      if (hit) { pen.fillStyle = colour; pen.fill(); } else { pen.lineWidth = 2; pen.strokeStyle = colour; pen.stroke(); }
    };
    for (let k = PICKS - 1; k >= 0; k--) if (!list.next[day * PICKS + k]) dot(k, r);
    for (let k = PICKS - 1; k >= 0; k--) if (list.next[day * PICKS + k]) dot(k, r);
    if (active >= 0) {
      const [x, y] = place(list.building[day * PICKS + active]);
      dot(active, r + 1.5);
      pen.beginPath(); pen.arc(x, y, r + 6, 0, 7); pen.lineWidth = 2.5; pen.strokeStyle = css("--ink"); pen.stroke();
    }
  }

  // ---------- One evening ----------
  function describe(k) {
    const list = lists[method], i = day * PICKS + k;
    const parts = [`<strong>${t("rank", { k: k + 1 })} · ${BOROUGHS[list.borough[i]]}</strong>`];
    if (method === "model") parts.push(t("chance", { p: list.probability[i] }));
    parts.push(t("before", { a: list.today[i], b: list.week[i] }));
    parts.push(list.next[i] ? t(list.next[i] === 1 ? "after1" : "after", { n: list.next[i] }) : t("after0"));
    return parts.join("<br>");
  }

  function showDay() {
    const list = lists[method], positives = SEASON.positives[day];
    document.documentElement.style.setProperty("--pick", method === "model" ? "var(--model)" : "var(--ink)");
    $("date").textContent = longDate(day);
    $("weather").textContent = t("weather", { c: degrees(Math.round(SEASON.celsius[day])) });
    $("model-hits").textContent = lists.model.hits[day];
    $("rule-hits").textContent = lists.rule.hits[day];
    document.querySelectorAll("[data-method]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.method === method));
    const chance = (PICKS * positives) / SEASON.buildings;
    $("cells-note").textContent = t(method === "model" ? "cellsModel" : "cellsRule");
    $("day-note").textContent = t("dayNote", { s: positives, z: chance < 1 ? t("lessThanOne") : t("about", { n: Math.round(chance) }) });
    const cells = $("cells").children;
    for (let k = 0; k < PICKS; k++) {
      cells[k].classList.toggle("on", list.next[day * PICKS + k] > 0);
      cells[k].classList.toggle("active", k === active);
    }
    $("cursor").style.left = `${((day + 0.5) / DAYS) * 100}%`;
    $("day").value = day;
    $("day").setAttribute("aria-valuetext", `${longDate(day)}: ${t("model")} ${lists.model.hits[day]}, ${t("rule")} ${lists.rule.hits[day]}`);
    drawPicks();
    if (document.querySelector("details.table").open) drawTable();
  }

  function drawTable() {
    const list = lists[method], head = ["tRank", "tBorough", "tToday", "tWeek", "tNext"];
    if (method === "model") head.splice(2, 0, "tChance");
    let html = `<thead><tr>${head.map((h) => `<th scope="col">${t(h)}</th>`).join("")}</tr></thead><tbody>`;
    for (let k = 0; k < PICKS; k++) {
      const i = day * PICKS + k;
      html += `<tr><td>${k + 1}</td><td>${BOROUGHS[list.borough[i]]}</td>${method === "model" ? `<td>${t("percent", { p: list.probability[i] })}</td>` : ""}` +
        `<td>${list.today[i]}</td><td>${list.week[i]}</td><td${list.next[i] ? "" : ' class="none"'}>${list.next[i] || t("none")}</td></tr>`;
    }
    $("day-table").innerHTML = `${html}</tbody>`;
  }

  // ---------- Season chart, also the date slider ----------
  function drawBars() {
    const H = 100, y = (v) => H - (v / PICKS) * H, m = lists.model.hits, r = lists.rule.hits;
    let bars = "", ticks = "";
    for (let d = 0; d < DAYS; d++) {
      bars += `M${d + 0.12} ${H}V${y(m[d])}h.76V${H}z`;
      ticks += `M${d} ${y(r[d])}h1`;
    }
    $("bars").setAttribute("viewBox", `0 0 ${DAYS} ${H}`);
    $("bars").innerHTML = `<rect width="${DAYS}" height="${H}" fill="${css("--track")}"/><path d="${bars}" fill="${css("--model")}"/>` +
      `<path d="${ticks}" fill="none" stroke="${css("--bg")}" stroke-width="4.5" vector-effect="non-scaling-stroke"/>` +
      `<path d="${ticks}" fill="none" stroke="${css("--ink")}" stroke-width="2.5" vector-effect="non-scaling-stroke"/>`;
  }

  function drawMonths() {
    const narrow = $("months").clientWidth < 560;
    let html = "";
    for (let d = 0; d < DAYS; d++) {
      const date = dateOf(d);
      if (date.getUTCDate() !== 1) continue;
      const year = !narrow && (d === 0 || date.getUTCMonth() === 0);
      const label = date.toLocaleDateString(lang === "tr" ? "tr-TR" : "en-GB", { month: "short", ...(year ? { year: "numeric" } : {}), timeZone: "UTC" });
      html += `<span style="left:${(d / DAYS) * 100}%">${label}</span>`;
    }
    $("months").innerHTML = html;
  }

  function moveTo(next) {
    next = Math.max(0, Math.min(DAYS - 1, next));
    if (next === day) return;
    day = next; active = -1; hideTip(); showDay();
  }

  const chart = $("chart");
  const dayAt = (event) => {
    const box = chart.getBoundingClientRect();
    return Math.floor(((event.clientX - box.left) / box.width) * DAYS);
  };
  const follow = (event) => { setPlaying(false); moveTo(dayAt(event)); };
  let startX = null, following = false;
  chart.addEventListener("pointerdown", (e) => {
    startX = e.clientX; following = e.pointerType === "mouse"; // a finger may only be scrolling the page
    chart.setPointerCapture(e.pointerId);
    if (following) follow(e);
  });
  chart.addEventListener("pointermove", (e) => {
    if (startX === null) return;
    following = following || Math.abs(e.clientX - startX) > 6;
    if (following) follow(e);
  });
  chart.addEventListener("pointerup", (e) => { if (startX !== null) follow(e); startX = null; });
  chart.addEventListener("pointercancel", () => { startX = null; });
  $("day").max = DAYS - 1;
  $("day").addEventListener("input", (e) => { setPlaying(false); moveTo(Number(e.target.value)); });

  function setPlaying(on) {
    clearInterval(timer);
    timer = 0;
    if (on) {
      if (day === DAYS - 1) moveTo(0);
      timer = setInterval(() => { if (day >= DAYS - 1) setPlaying(false); else moveTo(day + 1); }, 95);
    }
    $("play-icon").setAttribute("d", on ? "M7 5h4v14H7zM13 5h4v14h-4z" : "M8 5v14l11-7z");
    $("play-label").textContent = t(on ? "pause" : "play");
  }
  $("play").addEventListener("click", () => setPlaying(!timer));

  // ---------- Pointing at a building ----------
  const tip = $("tip");
  function hideTip() { tip.hidden = true; }
  function point(k, x, y) {
    if (k !== active) { active = k; showDay(); }
    if (k < 0) return hideTip();
    tip.innerHTML = describe(k);
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight, room = document.documentElement.clientWidth;
    tip.style.left = `${Math.max(8, Math.min(room - w - 8, x - w / 2))}px`;
    tip.style.top = `${y - h - 16 < window.scrollY + 4 ? y + 18 : y - h - 16}px`;
  }
  function nearest(event) {
    const box = map.getBoundingClientRect(), mx = event.clientX - box.left, my = event.clientY - box.top;
    let best = -1, reach = event.pointerType === "mouse" ? 11 : 20;
    for (let k = 0; k < PICKS; k++) {
      const [x, y] = place(lists[method].building[day * PICKS + k]), d = Math.hypot(x - mx, y - my);
      if (d < reach) { reach = d; best = k; }
    }
    return best;
  }
  const pointMap = (event) => {
    const k = nearest(event);
    if (k < 0) return point(-1);
    const box = map.getBoundingClientRect(), [x, y] = place(lists[method].building[day * PICKS + k]);
    point(k, box.left + window.scrollX + x, box.top + window.scrollY + y);
  };
  map.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" && !timer) pointMap(e); });
  map.addEventListener("click", (e) => { setPlaying(false); pointMap(e); });
  map.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") point(-1); });

  $("cells").innerHTML = "<i></i>".repeat(PICKS);
  const pointCell = (event) => {
    const k = [...$("cells").children].indexOf(event.target);
    if (k < 0) return;
    const box = event.target.getBoundingClientRect();
    point(k, box.left + window.scrollX + box.width / 2, box.top + window.scrollY);
  };
  $("cells").addEventListener("pointerover", (e) => { if (e.pointerType === "mouse" && !timer) pointCell(e); });
  $("cells").addEventListener("click", (e) => { setPlaying(false); pointCell(e); });
  $("cells").addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") point(-1); });

  document.addEventListener("pointerdown", (e) => { if (active >= 0 && !e.target.closest("#map, #cells")) point(-1); });

  document.querySelectorAll("[data-method]").forEach((b) => b.addEventListener("click", () => { method = b.dataset.method; active = -1; hideTip(); showDay(); }));
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => setLanguage(b.dataset.lang)));
  document.querySelector("details.table").addEventListener("toggle", (e) => { if (e.target.open) drawTable(); });

  // ---------- Charts below the explorer ----------
  function drawBands() {
    const rows = SEASON.bands.map((b, i) => {
      const gap = b.model - b.rule;
      return `<tr><th scope="row">${t(`band${i}`)}<small>${t("evenings", { n: b.days })}</small></th>` +
        `<td class="plot"><div class="rail" role="img" aria-label="${t("model")} ${fmt(b.model, 1)}, ${t("rule")} ${fmt(b.rule, 1)}"><i style="width:${b.model * 2}%"></i><b style="left:${b.rule * 2}%"></b></div></td>` +
        `<td class="gap">${gap > 0 ? "+" : "−"}${fmt(Math.abs(gap), 1)}</td></tr>`;
    });
    $("bands").innerHTML = `<thead><tr><th scope="col"></th><th scope="col" style="text-align:left"><span class="key" style="margin:0"><span><i class="bar"></i>${t("model")}</span><span><i class="line" style="width:4px;height:16px"></i>${t("rule")}</span></span></th><th scope="col">${t("gap")}</th></tr></thead><tbody>${rows.join("")}</tbody>`;
  }

  function drawCompare() {
    const best = (key) => Math.max(...SEASON.compare.map((r) => r[key]));
    const cell = (row, key) => `<td${row[key] === best(key) ? ' class="best"' : ""}>${fmt(row[key], 1)}</td>`;
    $("compare").innerHTML = `<thead><tr><th scope="col"></th><th scope="col">${t("nextSeason")}<small>${t("evenings", { n: DAYS })}</small></th><th scope="col">${t("spring")}<small>${t("evenings", { n: 49 })}</small></th></tr></thead><tbody>` +
      SEASON.compare.map((r) => `<tr><th scope="row">${t(r.name)}</th>${cell(r, "season")}${cell(r, "spring")}</tr>`).join("") + "</tbody>";
  }

  function drawMonthly() {
    const svg = $("monthly"), W = Math.max(300, svg.clientWidth || 600), H = 270, L = 34, R = 40, T = 16, B = H - 34;
    const rows = SEASON.months, lo = 20, hi = 50, x = (i) => L + 14 + (i * (W - L - R - 14)) / (rows.length - 1), y = (v) => B - ((v - lo) / (hi - lo)) * (B - T);
    const line = (key, colour, width) => `<path d="${rows.map((r, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(r[key]).toFixed(1)}`).join("")}" fill="none" stroke="${colour}" stroke-width="${width}" stroke-linejoin="round"/>` +
      rows.map((r, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(r[key]).toFixed(1)}" r="4.5" fill="${colour}" stroke="${css("--bg")}" stroke-width="2"/>`).join("") +
      `<text x="${W - R + 12}" y="${(y(rows[rows.length - 1][key]) + 5).toFixed(1)}" class="end">${fmt(rows[rows.length - 1][key])}</text>`;
    let grid = "";
    for (let v = lo; v <= hi; v += 10) grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${css("--rule-line")}"/><text x="${L - 8}" y="${y(v) + 5}" text-anchor="end">${v}</text>`;
    const month = (key) => new Date(`${key}-01T00:00:00Z`).toLocaleDateString(lang === "tr" ? "tr-TR" : "en-GB", { month: "short", timeZone: "UTC" });
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("aria-label", rows.map((r) => `${month(r.month)}: ${t("published")} ${fmt(r.published)}, ${t("adjusted")} ${fmt(r.adjusted)}, ${t("happened")} ${fmt(r.happened)}`).join(". "));
    svg.innerHTML = grid + rows.map((r, i) => `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${month(r.month)}</text>`).join("") +
      line("published", css("--pale"), 3) + line("adjusted", css("--model"), 3) + line("happened", css("--ink"), 3);
  }

  // ---------- Start ----------
  const redraw = () => { drawCity(); drawMonths(); drawMonthly(); drawPicks(); };
  let wait = 0;
  window.addEventListener("resize", () => { clearTimeout(wait); wait = setTimeout(redraw, 120); });
  drawBars();
  drawCity();
  const asked = new URLSearchParams(location.search).get("lang") || navigator.language || "en";
  setLanguage(asked.toLowerCase().startsWith("tr") ? "tr" : "en");
})();

(function () {
  "use strict";
  var form = document.getElementById("budget-form");
  var input = document.getElementById("budget");
  var pinInput = document.getElementById("pin-input");
  var pinResults = document.getElementById("pin-results");
  var pinNote = document.getElementById("pin-note");
  var pinnedBar = document.getElementById("pinned");
  var totals = document.getElementById("totals");
  var summary = document.getElementById("summary");
  var grid = document.getElementById("grid");
  var empty = document.getElementById("empty");
  var footnote = document.getElementById("footnote");
  var stats = document.getElementById("solve-stats");

  var allGames = [];
  var byId = {};
  var pinned = []; // appids, in the order they were pinned; not saved between visits
  var cheapestCents = null;
  var loaded = false;
  var requestSeq = 0;
  var SKELETON_COUNT = 8;
  var TYPING_DELAY_MS = 500;
  var MAX_RESULTS = 8;
  var typingTimer = null;

  function money(cents) {
    var d = cents / 100;
    return "$" + d.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function compact(n) {
    n = Number(n) || 0;
    if (n >= 1e6) return trim(n / 1e6) + "M";
    if (n >= 1e3) return trim(n / 1e3) + "K";
    return String(n);
  }
  function trim(x) {
    var s = x >= 100 ? Math.round(x).toString() : (Math.round(x * 10) / 10).toFixed(1);
    return s.replace(/\.0$/, "");
  }
  function byScore(a, b) {
    return (b.score || 0) - (a.score || 0) || (b.review_count || 0) - (a.review_count || 0) ||
      String(a.name).localeCompare(String(b.name));
  }
  function isPinned(appid) { return pinned.indexOf(appid) !== -1; }
  function pinnedFirst(a, b) {
    return (isPinned(b.appid) ? 1 : 0) - (isPinned(a.appid) ? 1 : 0) || byScore(a, b);
  }
  function setSummary(text, isError) {
    summary.textContent = text;
    summary.classList.toggle("error", !!isError);
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function pinIcon(filled) {
    var ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", filled ? "currentColor" : "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    var line = document.createElementNS(ns, "path");
    line.setAttribute("d", "M12 17v5");
    var head = document.createElementNS(ns, "path");
    head.setAttribute("d", "M5 17h14v-1.8a2 2 0 0 0-1.1-1.8l-1.8-.9A2 2 0 0 1 15 10.8V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1v4.8a2 2 0 0 1-1.1 1.8l-1.8.9A2 2 0 0 0 5 15.2Z");
    svg.appendChild(line);
    svg.appendChild(head);
    return svg;
  }

  // ------------------------------------------------------------------ cards

  function card(g) {
    var c = el("article", "card");
    if (isPinned(g.appid)) c.classList.add("pinned");
    var link;
    if (g.appid) {
      link = el("a", "card-link");
      link.href = "https://store.steampowered.com/app/" + encodeURIComponent(g.appid) + "/";
      link.target = "_blank";
      link.rel = "noopener noreferrer";
    } else {
      link = el("div", "card-link");
    }
    var cover = el("div", "cover");
    if (g.header_image) {
      var img = document.createElement("img");
      img.alt = "";
      img.loading = "lazy";
      img.decoding = "async";
      img.addEventListener("error", function () { img.classList.add("broken"); });
      img.src = g.header_image;
      cover.appendChild(img);
    }
    if (g.discount_pct) cover.appendChild(el("span", "ribbon", g.discount_pct + "% OFF"));
    cover.appendChild(hoverInfo(g));
    link.appendChild(cover);

    var body = el("div", "card-body");
    body.appendChild(el("h2", "name", g.name));
    var row = el("div", "price-row");
    var now = el("span", "now");
    now.appendChild(el("span", "price-label", "Now"));
    now.appendChild(el("span", "sale", money(g.price_cents)));
    row.appendChild(now);
    if (g.original_cents && g.original_cents > g.price_cents) {
      var was = el("span", "was");
      was.appendChild(el("span", "price-label", "Was"));
      was.appendChild(el("s", null, money(g.original_cents)));
      row.appendChild(was);
    }
    body.appendChild(row);

    var foot = el("div", "card-foot");
    if (g.review_label) foot.appendChild(el("span", "label", g.review_label));
    var rest = [];
    if (g.review_pct != null) rest.push(g.review_pct + "%");
    rest.push(compact(g.review_count) + " reviews");
    foot.appendChild(document.createTextNode((g.review_label ? " · " : "") + rest.join(" · ")));
    body.appendChild(foot);
    link.appendChild(body);
    c.appendChild(link);
    if (g.appid) c.appendChild(pinButton(g));
    return c;
  }

  function pinButton(g) {
    var on = isPinned(g.appid);
    var b = el("button", "pin-btn");
    b.type = "button";
    b.setAttribute("aria-pressed", on ? "true" : "false");
    b.setAttribute("aria-label", (on ? "Unpin " : "Pin ") + g.name);
    b.title = on ? "Pinned: always in your set. Click to unpin." : "Pin: always include this game";
    b.appendChild(pinIcon(on));
    b.addEventListener("click", function () { togglePin(g.appid); });
    return b;
  }

  // Shown over the cover on hover or keyboard focus (always shown on touch screens).
  function hoverInfo(g) {
    var info = el("div", "hover-info");
    function stat(label, value) {
      var s = el("span", "hover-stat");
      s.appendChild(el("span", "hover-label", label));
      s.appendChild(el("span", "hover-value", value));
      info.appendChild(s);
    }
    stat("Playing now", g.players_now != null ? compact(g.players_now) : "–");
    stat("Score", (g.score != null ? g.score : "–") + " / 1000");
    return info;
  }

  function skeleton() {
    var c = el("div", "card skeleton");
    c.setAttribute("aria-hidden", "true");
    c.appendChild(el("div", "cover"));
    var body = el("div", "card-body");
    body.appendChild(el("div", "sk-line title"));
    body.appendChild(el("div", "sk-line short"));
    body.appendChild(el("div", "sk-line"));
    c.appendChild(body);
    return c;
  }

  function render(games) {
    grid.replaceChildren.apply(grid, games.map(card));
    grid.hidden = games.length === 0;
    grid.removeAttribute("aria-busy");
  }
  function showSkeletons() {
    var items = [];
    for (var i = 0; i < SKELETON_COUNT; i++) items.push(skeleton());
    grid.replaceChildren.apply(grid, items);
    grid.hidden = false;
    grid.setAttribute("aria-busy", "true");
  }
  function setTotals(r) {
    if (!r) { totals.hidden = true; return; }
    var chosen = r.chosen || [];
    document.getElementById("t-games").textContent = String(chosen.length);
    document.getElementById("t-spent").textContent = money(r.spent_cents || 0);
    document.getElementById("t-left").textContent = money(r.budget_cents - (r.spent_cents || 0));
    document.getElementById("t-score").textContent =
      r.total_score != null ? Number(r.total_score).toLocaleString("en-US") : "–";
    totals.hidden = false;
  }
  function setBusy(busy) {
    form.setAttribute("aria-busy", busy ? "true" : "false");
  }
  function showEmpty(text) {
    if (text) { empty.textContent = text; empty.hidden = false; }
    else { empty.hidden = true; }
  }

  function showAll() {
    syncPresets();
    requestSeq++;
    setBusy(false);
    setTotals(null);
    stats.textContent = "";
    showEmpty(null);
    render(allGames.slice().sort(pinnedFirst));
    if (loaded) {
      setSummary("Showing all " + allGames.length + " games on sale" +
        (pinned.length ? ", pinned games first" : "") + ". Type a budget to see the best mix.");
    }
  }

  // ------------------------------------------------------------------ pinning

  function pinnedCents() {
    return pinned.reduce(function (s, id) { return s + (byId[id] ? byId[id].price_cents : 0); }, 0);
  }
  function budgetCents() {
    var cleaned = hasBudget();
    return cleaned ? Math.round(parseFloat(cleaned) * 100) : null;
  }
  function setPinNote(text) { pinNote.textContent = text || ""; }

  function togglePin(appid) {
    var g = byId[appid];
    if (!g) return;
    if (isPinned(appid)) {
      pinned.splice(pinned.indexOf(appid), 1);
      setPinNote("");
    } else {
      var budget = budgetCents();
      var total = pinnedCents() + g.price_cents;
      if (budget != null && total > budget) {
        setPinNote("Can't pin " + g.name + ": your pinned games would cost " + money(total) +
          ", more than your " + money(budget) + " budget.");
        return;
      }
      pinned.push(appid);
      setPinNote("");
    }
    renderPinned();
    if (!pinResults.hidden) renderResults(false);
    refresh();
  }

  function renderPinned() {
    var chips = pinned.map(function (id) {
      var g = byId[id];
      var chip = el("span", "chip");
      chip.appendChild(el("span", null, g.name));
      var x = el("button", null, "×");
      x.type = "button";
      x.setAttribute("aria-label", "Unpin " + g.name);
      x.addEventListener("click", function () { togglePin(id); });
      chip.appendChild(x);
      return chip;
    });
    if (chips.length) {
      var label = el("span", "pinned-label", "Pinned (" + money(pinnedCents()) + "):");
      chips.unshift(label);
    }
    pinnedBar.replaceChildren.apply(pinnedBar, chips);
    pinnedBar.hidden = chips.length === 0;
  }

  function norm(s) {
    return String(s || "").toLowerCase().replace(/[™®©:'’\-]/g, "").replace(/\s+/g, " ").trim();
  }

  var resultIds = [];   // appids currently listed
  var activeIndex = -1; // highlighted option, moved with the arrow keys

  function matchGames(q) {
    // Match at the start of any word, so "rim" finds RimWorld but not Crime Scene Cleaner.
    var matches = allGames.filter(function (g) { return (" " + norm(g.name)).indexOf(" " + q) !== -1; });
    return matches.sort(function (a, b) {
      return (norm(a.name).indexOf(q) === 0 ? 0 : 1) - (norm(b.name).indexOf(q) === 0 ? 0 : 1) || byScore(a, b);
    }).slice(0, MAX_RESULTS);
  }

  function resultRow(g, i) {
    var on = isPinned(g.appid);
    var li = el("li", on ? "is-pinned" : null);
    li.id = "pin-opt-" + i;
    li.setAttribute("role", "option");
    li.setAttribute("aria-selected", i === activeIndex ? "true" : "false");
    li.setAttribute("aria-label", g.name + ", " + money(g.price_cents) + (on ? ", pinned" : ""));
    if (i === activeIndex) li.classList.add("active");
    var thumb = el("img", "pr-thumb");
    thumb.alt = "";
    thumb.loading = "lazy";
    if (g.header_image) thumb.src = g.header_image;
    li.appendChild(thumb);
    var text = el("span", "pr-text");
    text.appendChild(el("span", "pr-name", g.name));
    var sub = el("span", "pr-sub", money(g.price_cents));
    if (g.review_label) {
      sub.appendChild(document.createTextNode(" · "));
      sub.appendChild(el("span", "label", g.review_label));
    }
    text.appendChild(sub);
    li.appendChild(text);
    li.appendChild(el("span", "pr-action", on ? "Pinned ✓" : "Pin"));
    li.addEventListener("mousedown", function (e) { e.preventDefault(); }); // keep focus in the box
    li.addEventListener("click", function () { activeIndex = i; togglePin(g.appid); });
    return li;
  }

  function renderResults(resetActive) {
    var q = norm(pinInput.value);
    if (!q || !loaded) { closeResults(); return; }
    var matches = matchGames(q);
    resultIds = matches.map(function (g) { return g.appid; });
    if (resetActive || activeIndex >= matches.length) activeIndex = matches.length ? 0 : -1;
    var items = matches.map(resultRow);
    if (!items.length) items = [el("li", "pr-none", "No game on sale matches \u201c" + pinInput.value.trim() + "\u201d.")];
    pinResults.replaceChildren.apply(pinResults, items);
    pinResults.hidden = false;
    pinInput.setAttribute("aria-expanded", "true");
    if (activeIndex >= 0) pinInput.setAttribute("aria-activedescendant", "pin-opt-" + activeIndex);
    else pinInput.removeAttribute("aria-activedescendant");
  }
  function closeResults() {
    pinResults.hidden = true;
    activeIndex = -1;
    pinInput.setAttribute("aria-expanded", "false");
    pinInput.removeAttribute("aria-activedescendant");
  }
  function moveActive(step) {
    if (!resultIds.length || pinResults.hidden) return;
    activeIndex = (activeIndex + step + resultIds.length) % resultIds.length;
    renderResults(false);
    var row = document.getElementById("pin-opt-" + activeIndex);
    if (row) row.scrollIntoView({ block: "nearest" });
  }

  pinInput.addEventListener("input", function () { renderResults(true); });
  pinInput.addEventListener("focus", function () { renderResults(true); });
  pinInput.addEventListener("keydown", function (e) {
    if (e.key === "ArrowDown") { e.preventDefault(); moveActive(1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); moveActive(-1); }
    else if (e.key === "Escape") { pinInput.value = ""; closeResults(); }
    else if (e.key === "Enter") {
      e.preventDefault();
      if (activeIndex >= 0 && resultIds[activeIndex] != null) togglePin(resultIds[activeIndex]);
    }
  });
  document.addEventListener("click", function (e) {
    if (!document.getElementById("pin-search").contains(e.target)) closeResults();
  });

  // Quick budget buttons fill the box and solve straight away.
  var presets = Array.prototype.slice.call(document.querySelectorAll(".preset"));
  function syncPresets() {
    var cleaned = hasBudget();
    presets.forEach(function (b) {
      b.setAttribute("aria-pressed", cleaned != null && parseFloat(cleaned) === Number(b.dataset.amount) ? "true" : "false");
    });
  }
  presets.forEach(function (b) {
    b.addEventListener("click", function () {
      input.value = b.dataset.amount;
      onSubmit();
    });
  });

  // ------------------------------------------------------------------ solving

  function parseBudget(raw) {
    var cleaned = raw.replace(/[^0-9.]/g, "");
    var firstDot = cleaned.indexOf(".");
    if (firstDot !== -1) cleaned = cleaned.slice(0, firstDot + 1) + cleaned.slice(firstDot + 1).replace(/\./g, "");
    return cleaned;
  }

  function describeStats(r) {
    var parts = ["Solved over " + r.solver_pool + " games in " + Math.round(r.elapsed_ms) + " ms"];
    if (r.pinned && r.pinned.length) {
      parts.push(r.pinned.length + " pinned (" + money(r.pinned_cents) + ") bought first; solvers filled the other " +
        money(r.budget_cents - r.pinned_cents));
    }
    if (r.ops && r.ops.dp != null) parts.push("1a ops " + Number(r.ops.dp).toLocaleString("en-US"));
    return parts.join(" · ");
  }

  function solve(cleaned) {
    syncPresets();
    var seq = ++requestSeq;
    var budget = Math.round(parseFloat(cleaned) * 100);
    var pinnedTotal = pinnedCents();
    if (pinnedTotal > budget) {
      // Budget lowered below what's already pinned: show the pins and say so.
      setBusy(false);
      setTotals(null);
      stats.textContent = "";
      showEmpty(null);
      render(pinned.map(function (id) { return byId[id]; }));
      setSummary("Your pinned games cost " + money(pinnedTotal) + ", more than " + money(budget) +
        ". Unpin a game or raise the budget.", true);
      return;
    }
    setSummary("Finding the best set for $" + cleaned + "…");
    setTotals(null);
    showEmpty(null);
    stats.textContent = "";
    showSkeletons();
    setBusy(true);
    var url = "/api/solve?budget=" + encodeURIComponent(cleaned);
    if (pinned.length) url += "&pin=" + pinned.join(",");
    fetch(url)
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (!res.ok) throw new Error(data.error || ("Server error " + res.status));
          return data;
        });
      })
      .then(function (r) {
        if (seq !== requestSeq) return;
        setBusy(false);
        var chosen = (r.chosen || []).slice().sort(pinnedFirst);
        render(chosen);
        setTotals(r);
        stats.textContent = describeStats(r);
        var budget = r.budget_cents;
        if (chosen.length === 0) {
              var cheap = r.cheapest_cents != null ? r.cheapest_cents : cheapestCents;
          showEmpty("Nothing on sale fits under " + money(budget) + "." +
            (cheap != null ? " The cheapest game here is " + money(cheap) + "." : ""));
          setSummary("No games fit a budget of " + money(budget) + ".");
          return;
        }
        showEmpty(null);
        var n = (r.pinned || []).length;
        setSummary("Best picks for " + money(budget) +
          (n ? " with your " + n + " pinned game" + (n === 1 ? "" : "s") : "") +
          ". Click a game to open it on Steam.");
      })
      .catch(function (err) {
        if (seq !== requestSeq) return;
        setBusy(false);
          render([]);
        setSummary(err.message || "Something went wrong. Try again.", true);
      });
  }

  function hasBudget() {
    var cleaned = parseBudget(input.value);
    return cleaned && /[0-9]/.test(cleaned) ? cleaned : null;
  }
  function refresh() {
    clearTimeout(typingTimer);
    if (!loaded) return;
    var cleaned = hasBudget();
    if (cleaned) solve(cleaned); else showAll();
  }
  function onSubmit(e) {
    if (e) e.preventDefault();
    clearTimeout(typingTimer);
    if (!loaded) return;
    var cleaned = hasBudget();
    if (!cleaned) {
      showAll();
      if (input.value.trim()) setSummary("Enter a budget in dollars, like 60.", true);
      return;
    }
    setPinNote("");
    solve(cleaned);
  }
  form.addEventListener("submit", onSubmit);
  // Solve once typing pauses; Enter solves right away; an empty box shows every game.
  input.addEventListener("input", function () {
    clearTimeout(typingTimer);
    if (!loaded) return;
    syncPresets();
    if (!input.value.trim()) { showAll(); return; }
    typingTimer = setTimeout(onSubmit, TYPING_DELAY_MS);
  });

  fetch("/api/games")
    .then(function (res) {
      if (!res.ok) throw new Error("Couldn't load games (" + res.status + ").");
      return res.json();
    })
    .then(function (data) {
      allGames = (data.games || []).slice().sort(byScore);
      allGames.forEach(function (g) { byId[g.appid] = g; });
      cheapestCents = data.cheapest_cents != null ? data.cheapest_cents :
        allGames.reduce(function (m, g) { return m == null || g.price_cents < m ? g.price_cents : m; }, null);
      footnote.textContent = "Prices are Steam's US sale prices as of " + (data.date || "the snapshot date") +
        ". Picks come from the project's dynamic-programming solver. Pinned games are always included.";
      loaded = true;
      var fromUrl = new URLSearchParams(window.location.search).get("budget");
      if (fromUrl && !input.value) input.value = fromUrl;
      if (hasBudget()) onSubmit(); else showAll();
    })
    .catch(function (err) { setSummary(err.message, true); });
})();

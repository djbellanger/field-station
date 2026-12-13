/* Today screen (Android only). MainActivity loads this after settings.js.
   NOW and NEXT from FieldNotes/settings/today.md, same logic as the Pi's TODAY screen.
   Adds a Today tab next to Capture. */
(() => {
  if (!window.FSSettings || document.getElementById("v-today")) return;
  const $ = s => document.querySelector(s);
  const S = window.FSSettings;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const todayName = () => S.DAYS[(new Date().getDay() + 6) % 7];

  const css = document.createElement("style");
  css.textContent = `#v-today .now{font-family:var(--head);font-size:34px;line-height:1.05;margin:2px 0 10px}
#v-today .next{color:var(--amber);font-size:18px;margin:0 0 14px}
#v-today .blk{display:flex;gap:14px;padding:9px 10px;border-radius:8px;font-size:18px}
#v-today .blk b{font-weight:600;min-width:58px}
#v-today .blk.past{color:var(--dim)}
#v-today .blk.cur{background:var(--bg);border:2px solid var(--line)}
#v-today .lbl{font-size:13px;color:var(--dim);letter-spacing:.08em}
nav .in{gap:4px}nav .in button{font-size:12.5px;padding:6px 2px;min-width:0}`;
  document.head.appendChild(css);

  const sec = document.createElement("section");
  sec.className = "view"; sec.id = "v-today";
  sec.innerHTML = `<div class="card">
    <div style="display:flex;justify-content:space-between;align-items:baseline">
      <h2 style="font-size:32px;margin:0">Today</h2><span class="hint" id="td-clock" style="margin:0"></span></div>
    <div id="td-body"></div><div id="td-foot"></div></div>`;
  $("#v-setup").parentNode.insertBefore(sec, $("#v-setup"));

  const cap = $('nav [data-go="capture"]');
  const tab = document.createElement("button");
  tab.id = "tab-today"; tab.textContent = "Today";
  cap.parentNode.insertBefore(tab, cap.nextSibling);

  // Same as the Pi: NOW is the last block that has started; NEXT is the one after it.
  function nowNext(blocks, mins) {
    let cur = null;
    blocks.forEach((b, i) => { if (b.min <= mins) cur = i });
    let nxt = cur === null ? 0 : cur + 1;
    if (nxt >= blocks.length) nxt = null;
    return {cur, nxt};
  }
  const left = m => m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m} min`;
  window.FSToday = {nowNext, left, todayName};

  function render() {
    const d = new Date(), mins = d.getHours() * 60 + d.getMinutes();
    $("#td-clock").textContent = todayName() + " " + String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    const blocks = S.todayBlocks();
    if (!blocks.length) {
      $("#td-body").innerHTML = `<p class="hint">Nothing scheduled today. Add blocks like <b>08:00 Work</b> to today.md on the Setup tab.</p>`;
      return;
    }
    const {cur, nxt} = nowNext(blocks, mins);
    $("#td-body").innerHTML = `<div class="lbl" style="margin-top:10px">NOW</div>
      <div class="now">${cur === null ? "Before your day starts" : esc(blocks[cur].what)}</div>
      <div class="next">${nxt === null ? "That's the last block. Finish line."
        : `Next in ${left(blocks[nxt].min - mins)}: ${esc(blocks[nxt].what)}`}</div>
      ${blocks.map((b, i) => `<div class="blk ${i === cur ? "cur" : cur !== null && i < cur ? "past" : ""}">
        <b>${b.time}</b><span>${esc(b.what)}</span></div>`).join("")}`;
  }

  // index.html's tab switching only knows its own views, so Today shows and hides itself.
  function show() {
    document.querySelectorAll(".view").forEach(x => x.classList.toggle("show", x === sec));
    document.querySelectorAll("nav button").forEach(b => b.classList.toggle("on", b === tab));
    if (location.hash !== "#today") history.replaceState(null, "", "#today");
    window.scrollTo(0, 0);
    render();
  }
  tab.onclick = show;
  // Any other tab (or link) that switches views hides Today first.
  document.addEventListener("click", e => {
    if (e.target.closest("[data-go]")) { sec.classList.remove("show"); tab.classList.remove("on") }
  }, true);
  window.FSToday.render = render;
  window.FSToday.section = sec;
  const baseBack = window.nativeBack;
  window.nativeBack = () => {
    if (window.FSToday.back && window.FSToday.back()) return true;
    if (sec.classList.contains("show")) { sec.classList.remove("show"); tab.classList.remove("on"); go("capture"); return true }
    return baseBack ? baseBack() : false;
  };
  setInterval(() => { if (!document.hidden && $("#v-today").classList.contains("show")) render() }, 30e3);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && $("#v-today").classList.contains("show")) render() });
  // Widget taps arrive as nativeOpen("today")
  const baseOpen = window.nativeOpen;
  window.nativeOpen = w => { if (w === "today") { show(); return } if (baseOpen) baseOpen(w) };
  if (location.hash === "#today") show();
})();

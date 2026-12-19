/* Calendar widget settings (Android only). MainActivity loads this after index.html.
   Adds a Calendar widget card to the Setup tab: every calendar on the phone, grouped by account,
   each with an on/off switch for the widget. The widget's menu button opens this card. */
(() => {
  if (!window.FS || !FS.calendars || document.getElementById("calcard")) return;
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

  const css = document.createElement("style");
  css.textContent = `#calcard .acct{margin:14px 0 4px;font-size:13px;color:var(--dim);overflow-wrap:anywhere}
#calcard .cal{display:flex;align-items:center;gap:10px;width:100%;text-align:left;margin:4px 0;padding:10px 12px}
#calcard .cal i{flex:none;width:16px;height:16px;border-radius:4px}
#calcard .cal span{flex:1;overflow-wrap:anywhere}
#calcard .cal b{flex:none;font-size:12px}
#calcard .cal.off{opacity:.55}#calcard .cal.off i{opacity:.4}`;
  document.head.appendChild(css);

  const card = document.createElement("div");
  card.className = "card"; card.id = "calcard"; card.style.marginBottom = "14px";
  card.innerHTML = `<h2 style="font-size:32px">Calendar widget</h2>
    <p class="hint" style="margin:6px 0">Pick which calendars show on the Calendar widget. Tap one to turn it on or off.</p>
    <div id="callist"></div>`;
  // Sits right below the Notes folder card
  const setup = $("#v-setup");
  const folder = $("#foldername") && $("#foldername").closest(".card");
  if (folder) folder.after(card); else setup.appendChild(card);

  function render() {
    const box = $("#callist");
    if (!FS.calendarAllowed()) {
      box.innerHTML = `<button id="b-calallow" class="save" style="width:100%">Allow calendar access</button>`;
      return;
    }
    let list = [];
    try { list = JSON.parse(FS.calendars() || "[]") } catch (e) {}
    if (!list.length) { box.innerHTML = `<p class="hint">No calendars found on this phone.</p>`; return }
    let html = "", acct = null;
    for (const c of list) {
      if (c.account !== acct) { acct = c.account; html += `<div class="acct">${esc(acct || "On this phone")}</div>` }
      html += `<button class="cal${c.on ? "" : " off"}" data-cal="${c.id}" data-on="${c.on ? 1 : 0}">
        <i style="background:${esc(c.color)}"></i><span>${esc(c.name)}</span><b>${c.on ? "ON" : "OFF"}</b></button>`;
    }
    box.innerHTML = html;
  }

  card.addEventListener("click", e => {
    if (e.target.closest("#b-calallow")) { FS.askCalendar(); return }
    const b = e.target.closest("[data-cal]");
    if (!b) return;
    const on = b.dataset.on !== "1";
    FS.setCalendarShown(b.dataset.cal, on);
    b.dataset.on = on ? "1" : "0"; b.classList.toggle("off", !on); b.querySelector("b").textContent = on ? "ON" : "OFF";
  });
  window.onCalendarAllowed = render;

  // The widget's menu button opens Setup at this card
  const open = window.nativeOpen;
  window.nativeOpen = w => {
    if (w !== "calendars") return open && open(w);
    go("setup"); render();
    setTimeout(() => card.scrollIntoView({behavior: "smooth", block: "start"}), 100);
  };
  // Fresh list each time Setup opens (calendars can be added in the phone's settings)
  $('nav [data-go="setup"]')?.addEventListener("click", render);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && card.offsetParent) render() });
  render();
})();

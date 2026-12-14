/* Schedule editor (Android only). MainActivity loads this after today.js.
   Edits the blocks in FieldNotes/settings/today.md with buttons instead of typing the file.
   Lines are written as "HH:MM thing" or "HH:MM [Mon Thu] thing" (decided in #23); every other line is kept.
   A reminder is a marker at the end: "!now" (at start) or "!10" (minutes before) (#34). */
(() => {
  if (!window.FSToday || !window.FSToday.section || document.getElementById("sch")) return;
  const $ = s => document.querySelector(s);
  const S = window.FSSettings, T = window.FSToday, FILE = "today.md";
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const LINE = /^\s*(\d{1,2}):(\d{2})\s+(.+)$/;
  // Toggles read S M T W T F S (Sunday first); the file lists days Monday first.
  const TOGGLES = [["Sun", "S"], ["Mon", "M"], ["Tue", "T"], ["Wed", "W"], ["Thu", "T"], ["Fri", "F"], ["Sat", "S"]];
  const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"], WEEKEND = ["Sat", "Sun"];
  const LEADS = [[null, "Off"], [0, "Start"], [5, "5 min"], [10, "10 min"], [15, "15 min"]];
  const pingText = r => r === 0 ? "ping at start" : "ping " + r + "m before";

  const css = document.createElement("style");
  css.textContent = `#sch .days{display:flex;gap:6px;margin:8px 0}#sch .days button{flex:1;min-width:0;padding:8px 0}
#sch .eb{display:flex;gap:12px;align-items:baseline;padding:10px;border:2px solid var(--line);border-radius:8px;margin:6px 0;cursor:pointer}
#sch .eb b{min-width:52px}#sch .eb span{flex:1}#sch .eb small{color:var(--dim);font-size:12px}
#sch .eb em{display:block;font-style:normal;font-size:12px;color:var(--warn,var(--dim))}
#sch .days.leads button{font-size:13px}
#sch input{width:100%;background:var(--bg);border:2px solid var(--line);border-radius:10px;padding:10px;font-size:18px}
#sch label{display:block;font-size:13px;color:var(--dim);margin:12px 0 4px}
#sch .err{color:var(--red);font-size:14px;margin:8px 0 0}`;
  document.head.appendChild(css);

  const sec = T.section;
  const box = document.createElement("div");
  box.id = "sch"; box.style.display = "none";
  sec.querySelector(".card").appendChild(box);
  const openBtn = document.createElement("button");
  openBtn.textContent = "Edit schedule"; openBtn.style.cssText = "width:100%;margin-top:14px";
  $("#td-foot").appendChild(openBtn);

  // ----- file helpers: every block line in the file, with its raw text so edits target that exact line
  function blocks() {
    return S.read(FILE).split(/\r?\n/).map(raw => ({raw, m: raw.match(LINE)})).filter(x => x.m).map(({raw, m}) => {
      const r = S.remindOf(m[3].trim());
      const {days, what} = S.blockDays(r.what);
      return {raw, min: +m[1] * 60 + +m[2], time: String(+m[1]).padStart(2, "0") + ":" + m[2], days, what, remind: r.remind};
    }).filter(b => b.what).sort((a, b) => a.min - b.min || (a.what < b.what ? -1 : a.what > b.what ? 1 : 0));
  }
  const toLine = (time, days, what, remind) =>
    time + " " + (days.length === 7 ? "" : "[" + S.DAYS.filter(d => days.includes(d)).join(" ") + "] ") + what +
    (remind === null || remind === undefined ? "" : remind === 0 ? " !now" : " !" + remind);

  // Re-reads the file, removes `oldRaw` (if given), adds `newLine` (if given), and writes the block lines
  // back sorted by time at the spot where the first block was. Header and comment lines stay put.
  function change(oldRaw, newLine) {
    const lines = S.read(FILE).replace(/\n$/, "").split(/\r?\n/);
    if (oldRaw !== null) {
      const i = lines.indexOf(oldRaw);
      if (i < 0) return "That block changed on another device. Close and try again.";
      lines.splice(i, 1);
    }
    if (newLine !== null) lines.push(newLine);
    const isBlock = l => LINE.test(l);
    const first = lines.findIndex(isBlock);
    const keyOf = l => { const m = l.match(LINE); return +m[1] * 60 + +m[2] };
    const blk = lines.filter(isBlock).sort((a, b) => keyOf(a) - keyOf(b));
    const rest = lines.filter(l => !isBlock(l));
    const at = first < 0 ? rest.length : lines.slice(0, first).filter(l => !isBlock(l)).length;
    rest.splice(at, 0, ...blk);
    return S.write(FILE, rest.join("\n") + "\n") ? "" : "Could not save. Is the FieldNotes folder picked?";
  }

  // ----- screens: list (with day preview) and form
  let preview = "All", editing = null, mode = null;

  function show(m) {
    mode = m;
    $("#td-body").style.display = m ? "none" : "";
    $("#td-foot").style.display = m ? "none" : "";
    box.style.display = m ? "" : "none";
    if (!m) T.render(); else if (m === "list") list(); else form();
    window.scrollTo(0, 0);
  }

  function list(msg) {
    const all = blocks();
    const shown = preview === "All" ? all : all.filter(b => b.days.includes(preview));
    box.innerHTML = `<div class="lbl" style="margin-top:10px">SCHEDULE</div>
      <div class="days" id="sch-prev"><button data-d="All" style="flex:1.6">All</button>${TOGGLES.map(([d, l]) =>
        `<button data-d="${d}">${l}</button>`).join("")}</div>
      <p class="hint" style="margin:0 0 6px">${preview === "All" ? "Every block. Tap a day to preview it." : "Preview: " + preview}</p>
      ${shown.length ? shown.map(b => `<div class="eb" data-raw="${esc(b.raw)}"><b>${b.time}</b><span>${esc(b.what)}${
        b.remind === null ? "" : `<em>${pingText(b.remind)}</em>`}</span>
        <small>${b.days.length === 7 ? "Every day" : sameDays(b.days, WEEKDAYS) ? "Weekdays" : sameDays(b.days, WEEKEND) ? "Weekend" : b.days.join(" ")}</small></div>`).join("")
        : `<p class="hint">Nothing here yet.</p>`}
      ${msg ? `<p class="hint">${esc(msg)}</p>` : ""}
      ${all.some(b => b.remind !== null) ? `<button id="sch-quiet" style="width:100%;margin-top:10px">${quiet()
        ? "Reminders: QUIET" : "Reminders: ON"}</button>` : ""}
      <div class="row"><button id="sch-done">Done</button><button id="sch-add" class="save">+ Add block</button></div>`;
    box.querySelectorAll("#sch-prev button").forEach(b => {
      b.classList.toggle("on", b.dataset.d === preview);
      b.onclick = () => { preview = b.dataset.d; list() };
    });
    box.querySelectorAll(".eb").forEach(el => el.onclick = () => {
      editing = all.find(b => b.raw === el.dataset.raw) || null; show("form");
    });
    $("#sch-add").onclick = () => { editing = null; show("form") };
    const q = $("#sch-quiet");
    if (q) { q.classList.toggle("on", quiet()); q.onclick = () => { setQuiet(!quiet()); list() } }
    $("#sch-done").onclick = () => show(null);
  }
  const sameDays = (a, b) => a.length === b.length && b.every(d => a.includes(d));
  // quiet mode lives on the phone only; the browser preview keeps it for the session
  let quietLocal = false;
  const quiet = () => window.FS && FS.remindQuiet ? FS.remindQuiet() : quietLocal;
  const setQuiet = v => { if (window.FS && FS.setRemindQuiet) FS.setRemindQuiet(v); else quietLocal = v };

  function form() {
    const b = editing;
    let days = b ? b.days.slice() : S.DAYS.slice();
    let remind = b ? b.remind : null;
    box.innerHTML = `<div class="lbl" style="margin-top:10px">${b ? "EDIT BLOCK" : "NEW BLOCK"}</div>
      <label for="sch-time">Time</label><input id="sch-time" type="time" value="${b ? b.time : ""}">
      <label for="sch-what">What</label><input id="sch-what" type="text" maxlength="80" value="${b ? esc(b.what) : ""}" placeholder="Work, Gym, Trash out...">
      <label>Days</label><div class="days" id="sch-days">${TOGGLES.map(([d, l]) => `<button data-d="${d}">${l}</button>`).join("")}</div>
      <div class="days"><button data-q="all">Every day</button><button data-q="wk">Weekdays</button><button data-q="we">Weekend</button></div>
      <label>Remind me</label><div class="days leads" id="sch-lead">${LEADS.map(([v, l], i) => `<button data-i="${i}">${l}</button>`).join("")}</div>
      <p class="hint" id="sch-lead-hint" style="margin:4px 0 0"></p>
      <p class="err" id="sch-err"></p>
      <div class="row"><button id="sch-cancel">Cancel</button>${b ? `<button id="sch-del">Delete</button>` : ""}<button id="sch-save" class="save">Save</button></div>`;
    const paint = () => box.querySelectorAll("#sch-days button").forEach(x => x.classList.toggle("on", days.includes(x.dataset.d)));
    box.querySelectorAll("#sch-days button").forEach(x => x.onclick = () => {
      days = days.includes(x.dataset.d) ? days.filter(d => d !== x.dataset.d) : days.concat(x.dataset.d); paint();
    });
    box.querySelectorAll("[data-q]").forEach(x => x.onclick = () => {
      days = x.dataset.q === "all" ? S.DAYS.slice() : x.dataset.q === "wk" ? WEEKDAYS.slice() : WEEKEND.slice(); paint();
    });
    paint();
    const paintLead = () => {
      box.querySelectorAll("#sch-lead button").forEach(x => x.classList.toggle("on", LEADS[+x.dataset.i][0] === remind));
      $("#sch-lead-hint").textContent = remind === null ? "" : remind === 0 ? "Your phone pings when this block starts."
        : "Your phone pings " + remind + " minutes before.";
    };
    box.querySelectorAll("#sch-lead button").forEach(x => x.onclick = () => {
      remind = LEADS[+x.dataset.i][0];
      if (remind !== null && window.FS && FS.askNotify) FS.askNotify();
      paintLead();
    });
    paintLead();
    const err = t => { $("#sch-err").textContent = t };
    $("#sch-cancel").onclick = () => show("list");
    $("#sch-save").onclick = () => {
      const time = $("#sch-time").value, what = $("#sch-what").value.replace(/\s+/g, " ").trim();
      if (!/^\d{2}:\d{2}$/.test(time)) return err("Pick a time.");
      if (!what) return err("Type what the block is.");
      if (what.startsWith("[")) return err("Start the text with a word, not [.");
      if (!days.length) return err("Pick at least one day.");
      const e = change(b ? b.raw : null, toLine(time, days, S.remindOf(what).what, remind));
      if (e) return err(e);
      show("list");
    };
    // Two taps to delete (in-app confirm; WebView pop-ups aren't reliable)
    let armed = false;
    if (b) $("#sch-del").onclick = () => {
      const del = $("#sch-del");
      if (!armed) { armed = true; del.textContent = "Tap again to delete"; del.style.cssText = "background:var(--red);border-color:var(--red);color:var(--bg)"; return }
      const e = change(b.raw, null);
      if (e) return err(e);
      show("list");
    };
  }

  openBtn.onclick = () => show("list");
  // Back button: form -> list -> Today
  T.back = () => {
    if (!sec.classList.contains("show") || !mode) return false;
    show(mode === "form" ? "list" : null);
    return true;
  };
  // Leaving the tab closes the editor
  document.addEventListener("click", e => { if (mode && e.target.closest("nav button") && !e.target.closest("#tab-today")) show(null) }, true);
  window.FSSchedule = {toLine, change, blocks};
})();

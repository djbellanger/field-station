/* Spin (Android only). MainActivity loads this after today.js.
   One small thing to do, with a 10 minute timer. Same as the Pi's SPIN:
   picks from settings/microtasks.md plus open loops ("Close: ..."), DONE on a loop fills its "Fix done:" line. */
(() => {
  if (!window.FSSettings || !window.FSToday || document.getElementById("v-spin")) return;
  const $ = s => document.querySelector(s);
  const S = window.FSSettings, SECS = 10 * 60, KEY = "fs_spin";
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const store = {get() { try { return JSON.parse(localStorage.getItem(KEY)) } catch (e) { return null } },
                 set(v) { try { localStorage.setItem(KEY, JSON.stringify(v)) } catch (e) {} }};

  // ----- same rules as pi/run.py note_files(), open_loops(), mark_done()
  function notes() { try { return JSON.parse(FS.list()) } catch (e) { return [] } }
  function openLoops() {
    return notes().filter(n => /^\d{4}/.test(n.name) && n.name.endsWith(".md")).filter(n => {
      const m = n.text.match(/^Fix done:[ \t]*(.*)$/m);
      return m && !m[1].trim();
    }).map(n => ({file: n.name, title: n.text.split("\n", 1)[0].replace(/^[# ]+/, "").trim() || n.name.slice(0, -3)}));
  }
  function markFixed(file) {
    const n = notes().find(x => x.name === file);
    if (!n) return false;
    const d = new Date(), p = v => String(v).padStart(2, "0");
    const stamp = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
    const out = n.text.replace(/^Fix done:[ \t]*$/m, "Fix done: done " + stamp);
    return out !== n.text && FS.writeNote(file, out);
  }
  function pool() {
    return S.microTasks().map(t => ({text: t, file: null}))
      .concat(openLoops().map(l => ({text: "Close: " + l.title, file: l.file})));
  }

  let spin = store.get();   // {text, file, t0}
  function respin() {
    const all = pool(), cur = spin && spin.text;
    const choices = all.filter(x => x.text !== cur);
    const from = choices.length ? choices : all;
    spin = from.length ? Object.assign({}, from[Math.floor(Math.random() * from.length)], {t0: null}) : null;
    store.set(spin);
  }

  const css = document.createElement("style");
  css.textContent = `#v-spin .task{font-family:var(--head);font-size:32px;line-height:1.1;text-align:center;padding:26px 12px;
border:2px solid var(--line);border-radius:12px;background:var(--bg);margin:10px 0 16px;overflow-wrap:anywhere}
#v-spin .clock{text-align:center;font-size:44px;font-weight:600;margin:4px 0}
#v-spin .clock.up{font-size:20px;color:var(--amber)}
#v-spin .sp-bar{height:10px;background:var(--line);border-radius:5px;overflow:hidden;margin:10px 0 16px}
#v-spin .sp-bar i{display:block;height:100%;background:var(--ink);transition:none}#v-spin .sp-bar.up i{background:var(--amber)}`;
  document.head.appendChild(css);

  const T = window.FSToday, tab = document.getElementById("tab-today");
  const sec = document.createElement("section");
  sec.className = "view"; sec.id = "v-spin";
  sec.innerHTML = `<div class="card">
    <div style="display:flex;justify-content:space-between;align-items:baseline">
      <h2 style="font-size:32px;margin:0">Spin</h2><span class="hint" style="margin:0">one thing. that's it.</span></div>
    <div id="sp-body"></div></div>`;
  T.section.parentNode.insertBefore(sec, T.section.nextSibling);

  const spinBtn = document.createElement("button");
  spinBtn.textContent = "Spin: one small thing"; spinBtn.className = "save"; spinBtn.style.cssText = "width:100%;margin-top:10px";
  $("#td-foot").appendChild(spinBtn);

  function render() {
    const b = $("#sp-body");
    if (!spin) {
      b.innerHTML = `<p class="hint">No tasks yet. Add lines like <b>- Drink a glass of water</b> to Micro tasks on the Setup tab.</p>
        <div class="row"><button id="sp-back">Back</button></div>`;
      $("#sp-back").onclick = close;
      return;
    }
    const left = spin.t0 ? Math.max(0, SECS - Math.floor((Date.now() - spin.t0) / 1000)) : null;
    b.innerHTML = `<div class="task">${esc(spin.text)}</div>
      ${left === null ? `<p class="hint" style="text-align:center">10 minutes. Start the clock when you start.</p>`
        : `<div class="clock ${left ? "" : "up"}">${left ? Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0") : "TIME'S UP. Done is better than perfect."}</div>
           <div class="sp-bar ${left ? "" : "up"}"><i style="width:${(1 - left / SECS) * 100}%"></i></div>`}
      <div class="row"><button id="sp-skip">Skip</button><button id="sp-start">${spin.t0 ? "Restart" : "Start"}</button>
        <button id="sp-done" class="save">Done</button></div>
      <div class="row"><button id="sp-back">Back to Today</button></div>`;
    $("#sp-skip").onclick = () => { stopAlarm(); respin(); render() };
    $("#sp-start").onclick = () => {
      spin.t0 = Date.now(); store.set(spin);
      if (FS.spinStart) FS.spinStart(spin.t0 + SECS * 1000, spin.text);
      render();
    };
    $("#sp-done").onclick = () => {
      if (spin.file && !markFixed(spin.file)) { FS.toast && FS.toast("Could not mark that loop fixed."); return }
      stopAlarm();
      FS.toast && FS.toast("Done. That counts.");
      respin(); render();
    };
    $("#sp-back").onclick = close;
  }
  const stopAlarm = () => { if (FS.spinCancel) FS.spinCancel() };

  function show() {
    if (!spin) respin();
    document.querySelectorAll(".view").forEach(x => x.classList.toggle("show", x === sec));
    document.querySelectorAll("nav button").forEach(b => b.classList.toggle("on", b === tab));
    window.scrollTo(0, 0);
    render();
  }
  function close() { tab.click() }
  spinBtn.onclick = show;

  // Other tabs hide Spin; Back goes to Today
  document.addEventListener("click", e => { if (e.target.closest("nav button")) sec.classList.remove("show") }, true);
  const baseBack = window.nativeBack;
  window.nativeBack = () => { if (sec.classList.contains("show")) { close(); return true } return baseBack ? baseBack() : false };
  const baseOpen = window.nativeOpen;
  window.nativeOpen = w => { if (w === "spin") { show(); return } if (baseOpen) baseOpen(w) };

  setInterval(() => { if (!document.hidden && sec.classList.contains("show") && spin && spin.t0) render() }, 1000);
  window.FSSpin = {openLoops, markFixed, pool};
})();

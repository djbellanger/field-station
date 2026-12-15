/* Theme sync and custom colors (Android only). MainActivity loads this after index.html.
   Reads and writes the Pi's FieldNotes/.state.json (decided in #26), so theme, dark mode, outline,
   per-theme colors and scanlines match on both devices. Only the keys theme, dark, outline,
   overrides and scan are touched; every other key in the file is kept as it is. */
(() => {
  if (!window.FS || !FS.readState || !window.getLook || document.getElementById("colcard")) return;
  const $ = s => document.querySelector(s);
  const SLOTS = ["BG", "PANEL", "TEXT", "ACCENT", "DIM", "WARN", "ALERT"];   // same names and order as the Pi
  const SCAN = [["AUTO", null], ["OFF", 0], ["SOFT", .12], ["MEDIUM", .22], ["STRONG", .35]];
  const hex = a => "#" + a.map(v => Math.round(v).toString(16).padStart(2, "0")).join("");
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const tid = look => look.theme + ":" + (look.dark ? "dark" : "light");
  const parse = t => { try { const o = JSON.parse(t); return o && typeof o === "object" && !Array.isArray(o) ? o : null } catch (e) { return null } };
  const isRgb = a => Array.isArray(a) && a.length >= 3 && a.slice(0, 3).every(v => typeof v === "number" && v >= 0 && v <= 255);

  let lastText = null, state = {}, user = false;
  function read() {
    const t = FS.readState() || "";
    if (t === lastText) return false;
    lastText = t;
    state = parse(t) || {};   // missing or broken file: defaults, no crash
    return true;
  }
  // Re-read, change only theme keys, write back.
  function update(fn) {
    const fresh = parse(FS.readState() || "") || {};
    fn(fresh);
    const t = JSON.stringify(fresh);
    if (FS.writeState(t)) { lastText = t; state = fresh }
  }
  function lookFromState() {
    const L = window.getLook();
    if (typeof state.theme === "string") L.theme = state.theme;
    if (typeof state.dark === "boolean") L.dark = state.dark;
    if ("outline" in state) L.outline = isRgb(state.outline) ? hex(state.outline) : null;
    return L;
  }

  window.FSTheme = {
    overrides(look) {
      const o = ((state.overrides || {})[tid(look)]) || {}, out = {};
      for (const k in o) if (isRgb(o[k])) out[k] = o[k].slice(0, 3);
      return out;
    },
    scanAlpha(t, look) {
      const lvl = SCAN.find(s => s[0] === state.scan);
      return !lvl || lvl[1] === null ? (t[5] && look.dark ? .25 : 0) : lvl[1];
    },
    // Called by applyLook after every change. Writes the Pi file only for changes made on the Style tab.
    changed(look, p) {
      pal = p.slice();
      const colors = p.slice(); if (look.outline) colors[4] = look.outline;
      if (FS.setWidgetColors) FS.setWidgetColors(colors.join(","));
      if (!user) return;
      user = false;
      const out = look.outline ? rgb(look.outline) : null;
      if (state.theme === look.theme && state.dark === look.dark && JSON.stringify(state.outline || null) === JSON.stringify(out)) return;
      update(s => { s.theme = look.theme; s.dark = !!look.dark; s.outline = out });
    },
    renderStyle,
  };

  // Changes made by tapping the Style tab count as the user's; anything else (load, sync) doesn't.
  document.addEventListener("click", e => { if (e.target.closest("#v-style")) user = true }, true);

  // ----- Colors card on the Style tab
  const css = document.createElement("style");
  css.textContent = `#colcard .sw{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:8px 0}
#colcard .sw button{padding:6px 2px 8px;font-size:12px;display:flex;flex-direction:column;align-items:center;gap:5px}
#colcard .sw i{display:block;width:34px;height:34px;border-radius:8px;border:2px solid var(--line)}
#colcard .sw button.mod{border-color:var(--amber)}
#colcard .scan{display:flex;gap:6px;flex-wrap:wrap}#colcard .scan button{flex:1;padding:8px 2px;font-size:12px;min-width:0}
#cwbox{position:fixed;inset:0;background:#000a;z-index:9;display:none;align-items:center;justify-content:center;padding:16px}
#cwbox.show{display:flex}#cwbox .card{width:100%;max-width:380px}
#cw{position:relative;width:240px;height:240px;margin:8px auto;border-radius:50%;touch-action:none;
background:radial-gradient(circle,#fff 0,#fff0 70%),conic-gradient(from 90deg,red,#f0f,blue,cyan,lime,yellow,red)}
#cw .dim{position:absolute;inset:0;border-radius:50%;background:#000;pointer-events:none}
#cw .knob{position:absolute;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;border:3px solid #fff;box-shadow:0 0 0 2px #000;pointer-events:none}
#cwbox input[type=range]{width:100%}
#cwbox .pv{display:flex;gap:8px;margin:8px 0}#cwbox .pv div{flex:1;height:44px;border-radius:8px;border:2px solid var(--line);display:flex;align-items:center;justify-content:center;font-size:12px}`;
  document.head.appendChild(css);

  const card = document.createElement("div");
  card.className = "block"; card.id = "colcard";
  card.innerHTML = `<h2>Colors</h2><p class="hint" style="margin:0">Tap a color to change it for this theme. Dark and light are saved separately. Synced with the Pi.</p>
    <div class="sw" id="colsw"></div><button id="b-rescol" style="width:100%">Reset colors</button>
    <h2 style="margin-top:16px">Scanlines</h2><div class="scan" id="colscan"></div>`;
  const style = $("#v-style");
  style.insertBefore(card, style.querySelector(".hint:last-of-type") || null);

  const box = document.createElement("div");
  box.id = "cwbox";
  box.innerHTML = `<div class="card"><h2 id="cwtitle" style="margin:0"></h2>
    <div id="cw"><div class="dim"></div><div class="knob"></div></div>
    <label class="hint" for="cwv">Brightness</label><input id="cwv" type="range" min="0" max="100">
    <div class="pv"><div id="cwbefore">Before</div><div id="cwafter">After</div></div>
    <div class="row"><button id="cw-cancel">Cancel</button><button id="cw-auto" style="display:none">Auto</button><button id="cw-save" class="save">Save</button></div></div>`;
  document.body.appendChild(box);

  let pal = [];   // the 7 slot colors applyLook just used (overrides included, outline not)
  function renderStyle(look) {
    const ov = FSTheme.overrides(look);
    $("#colsw").innerHTML = `<button data-slot="outline" class="${look.outline ? "mod" : ""}"><i style="background:${look.outline || pal[4]}"></i>OUTLINE${look.outline ? "" : " (auto)"}</button>` +
      SLOTS.map((n, i) => `<button data-slot="${i}" class="${ov[i] ? "mod" : ""}"><i style="background:${pal[i]}"></i>${n}</button>`).join("");
    $("#colscan").innerHTML = SCAN.map(([n]) => `<button data-scan="${n}" class="${(state.scan || "AUTO") === n ? "on" : ""}">${n}</button>`).join("");
  }

  // ----- color wheel: hue = angle, saturation = distance from center, value = brightness slider
  let edit = null;   // {slot, before, h, s, v}
  function toHsv([r, g, b]) {
    r /= 255; g /= 255; b /= 255;
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
    let h = 0;
    if (d) h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return [(h * 60 + 360) % 360, mx ? d / mx : 0, mx];
  }
  function toRgb(h, s, v) {
    const f = n => { const k = (n + h / 60) % 6; return v - v * s * Math.max(0, Math.min(k, 4 - k, 1)) };
    return [f(5), f(3), f(1)].map(x => Math.round(x * 255));
  }
  function paintWheel() {
    const c = hex(toRgb(edit.h, edit.s, edit.v));
    const a = (edit.h) * Math.PI / 180, r = edit.s * 120;
    const k = box.querySelector(".knob");
    k.style.left = (120 + r * Math.cos(a)) + "px"; k.style.top = (120 - r * Math.sin(a)) + "px"; k.style.background = c;
    box.querySelector(".dim").style.opacity = 1 - edit.v;
    $("#cwv").value = Math.round(edit.v * 100);
    $("#cwafter").style.background = c; $("#cwafter").style.color = edit.v > .6 ? "#000" : "#fff";
  }
  function openWheel(slot) {
    const look = window.getLook();
    const before = slot === "outline" ? (look.outline || pal[4]) : pal[slot];
    const [h, s, v] = toHsv(rgb(before));
    edit = {slot, before, h, s, v};
    $("#cwtitle").textContent = slot === "outline" ? "OUTLINE" : SLOTS[slot];
    $("#cwbefore").style.background = before; $("#cwbefore").style.color = v > .6 ? "#000" : "#fff";
    $("#cw-auto").style.display = slot === "outline" ? "" : "none";
    box.classList.add("show");
    paintWheel();
  }
  function pick(e) {
    const r = $("#cw").getBoundingClientRect();
    const x = e.clientX - r.left - 120, y = 120 - (e.clientY - r.top);
    edit.h = (Math.atan2(y, x) * 180 / Math.PI + 360) % 360;
    edit.s = Math.min(1, Math.hypot(x, y) / 120);
    if (edit.v < .15) edit.v = 1;
    paintWheel();
  }
  $("#cw").addEventListener("pointerdown", e => { $("#cw").setPointerCapture(e.pointerId); pick(e) });
  $("#cw").addEventListener("pointermove", e => { if (e.buttons) pick(e) });
  $("#cwv").oninput = () => { edit.v = $("#cwv").value / 100; paintWheel() };
  const closeWheel = () => { box.classList.remove("show"); edit = null };
  $("#cw-cancel").onclick = closeWheel;
  box.onclick = e => { if (e.target === box) closeWheel() };
  $("#cw-auto").onclick = () => {
    update(s => { s.outline = null });
    const L = window.getLook(); L.outline = null; closeWheel(); window.putLook(L);
  };
  $("#cw-save").onclick = () => {
    const col = toRgb(edit.h, edit.s, edit.v), L = window.getLook(), slot = edit.slot;
    if (slot === "outline") { update(s => { s.outline = col }); L.outline = hex(col) }
    else update(s => {
      const o = s.overrides && typeof s.overrides === "object" ? s.overrides : (s.overrides = {});
      (o[tid(L)] = o[tid(L)] && typeof o[tid(L)] === "object" ? o[tid(L)] : {})[String(slot)] = col;
    });
    closeWheel(); window.putLook(L);
  };

  card.addEventListener("click", e => {
    const sw = e.target.closest("[data-slot]");
    if (sw) { openWheel(sw.dataset.slot === "outline" ? "outline" : +sw.dataset.slot); return }
    const sc = e.target.closest("[data-scan]");
    if (sc) { update(s => { s.scan = sc.dataset.scan }); window.putLook(window.getLook()); return }
    if (e.target.id === "b-rescol") {
      // Same as the Pi's RESET COLORS: this theme+mode's colors and the outline go back to the theme's own
      const L = window.getLook();
      update(s => { if (s.overrides && typeof s.overrides === "object") delete s.overrides[tid(L)]; s.outline = null });
      L.outline = null; window.putLook(L);
    }
  });

  // ----- sync: read the Pi file now, when the app comes back, and every 15 s while open
  // Themes made on the Pi with NEW THEME ("custom_themes" in .state.json) join the theme list here.
  function syncCustom() {
    if (!window.getThemes) return;
    const THEMES = window.getThemes();
    for (let i = THEMES.length - 1; i >= 0; i--) if (THEMES[i][8] === "custom") THEMES.splice(i, 1);
    const list = Array.isArray(state.custom_themes) ? state.custom_themes : [];
    for (const t of list) {
      if (!t || typeof t.key !== "string" || !Array.isArray(t.dark) || !Array.isArray(t.light)) continue;
      if (t.dark.length < 7 || t.light.length < 7 || ![...t.dark, ...t.light].slice(0, 14).every(isRgb)) continue;
      if (THEMES.some(x => x[0] === t.key)) continue;
      THEMES.push([t.key, String(t.name || "My theme").slice(0, 16), "Made on the Pi",
        t.dark.slice(0, 7).map(c => c.slice(0, 3)), t.light.slice(0, 7).map(c => c.slice(0, 3)),
        0, "'IBM Plex Mono',monospace", 0, "custom"]);
    }
  }
  function sync() {
    if (read()) { syncCustom(); window.putLook(lookFromState()); }
  }
  sync();
  if (lastText === "") window.putLook(window.getLook());   // no file yet: still apply scan defaults
  document.addEventListener("visibilitychange", () => { if (!document.hidden) sync() });
  setInterval(() => { if (!document.hidden) sync() }, 15e3);
})();

/* Status (Android only). MainActivity loads this after settings.js.
   Up/down lights for the hosts in FieldNotes/settings/status.txt, same as the Pi's STATUS screen.
   A card on the Setup tab; checks every 15 s while Setup is open. */
(() => {
  if (!window.FSSettings || !FS.probe || document.getElementById("statcard")) return;
  const $ = s => document.querySelector(s);
  const S = window.FSSettings, EVERY = 15e3;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  let checks = [], res = {}, last = 0;

  const css = document.createElement("style");
  css.textContent = `#statcard .st{display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid var(--line)}
#statcard .st:last-of-type{border-bottom:0}
#statcard .dot{width:14px;height:14px;border-radius:50%;background:var(--dim);flex:none}
#statcard .st.up .dot{background:var(--ink);box-shadow:var(--glow)}#statcard .st.down .dot{background:var(--red)}
#statcard .nm{flex:1;font-size:17px;overflow-wrap:anywhere}#statcard .rs{font-size:15px;white-space:nowrap}
#statcard .st.down .rs{color:var(--red)}#statcard .hp{display:block;font-size:12px;color:var(--dim)}`;
  document.head.appendChild(css);

  const card = document.createElement("div");
  card.className = "card"; card.id = "statcard"; card.style.marginBottom = "14px";
  card.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:baseline">
      <h2 style="font-size:32px;margin:0">Status</h2><span class="hint" style="margin:0">checks every 15s</span></div>
    <div id="statlist" style="margin-top:8px"></div>
    <button id="b-statnow" style="width:100%;margin-top:10px">Check now</button>
    <p class="hint">Hosts come from <b>status.txt</b> (Settings card below).</p>`;
  const setup = $("#v-setup"), app = document.getElementById("watchcard") || document.getElementById("appcard");   // below App and Watch
  setup.insertBefore(card, app ? app.nextSibling : setup.firstChild);

  function render() {
    $("#statlist").innerHTML = checks.length ? checks.map((c, i) => {
      const r = res[i];
      const cls = !r ? "" : r.ok ? "up" : "down";
      return `<div class="st ${cls}"><span class="dot"></span>
        <span class="nm">${esc(c.name)}<span class="hp">${esc(c.host)}:${c.port}</span></span>
        <span class="rs">${!r ? "checking" : r.ok ? "UP " + r.ms + " ms" : "DOWN"}</span></div>`;
    }).join("") : `<p class="hint">Add lines like <b>Grove host 7777</b> to status.txt.</p>`;
  }
  function check() {
    last = Date.now();
    checks = S.statusChecks().slice(0, 8);
    // Keep old results while new ones come in, unless the list changed
    const sig = checks.map(c => c.name + c.host + c.port).join("|");
    if (sig !== check.sig) { res = {}; check.sig = sig }
    render();
    checks.forEach((c, i) => FS.probe(sig + "#" + i, c.host, c.port));
  }
  window.onStatus = (id, ok, ms) => {
    const k = id.lastIndexOf("#"), sig = id.slice(0, k), i = +id.slice(k + 1);
    if (sig !== check.sig) return;
    res[i] = {ok, ms};
    render();
  };
  $("#b-statnow").onclick = check;

  const visible = () => !document.hidden && setup.classList.contains("show");
  setInterval(() => { if (visible() && Date.now() - last >= EVERY) check() }, 1000);
  window.FSStatus = {check};
})();

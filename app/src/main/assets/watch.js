/* The watch app (#38). MainActivity loads this after update.js.
   Adds a Watch card to the Setup tab: the watch's version, a check for watch-v* releases, and Send to watch.
   The phone downloads the watch APK and streams it to the watch; you tap Install on the watch.
   Uses the same Test builds switch as the App card.
   Auto-update (on by default): every 6 hours the phone checks and sends a newer watch build when the watch is near. */
(() => {
  if (!window.FS || !FS.watchCheck || document.getElementById("watchcard")) return;
  const $ = s => document.querySelector(s);
  const testBuilds = () => { try { return JSON.parse(localStorage.getItem("fs_testbuilds")) ?? true } catch (e) { return true } };
  let st = null, upd = null, busy = false, sentAt = 0, before = 0, timer = null;

  const card = document.createElement("div");
  card.className = "card"; card.id = "watchcard"; card.style.marginBottom = "14px";
  card.innerHTML = `<h2 style="font-size:32px">Watch</h2>
    <p style="margin:6px 0">Field Station watch <b id="watchver" style="color:var(--amber)"></b></p>
    <p class="hint" id="watchconn" style="margin:0 0 6px"></p>
    <p class="hint" id="watchstatus" style="margin:0 0 10px">Tap to check GitHub for a newer watch app.</p>
    <div class="upbar" id="watchbar"><i></i></div>
    <button id="b-watch" class="save" style="width:100%">Check for watch update</button>
    <p class="hint" id="watchnotes" style="white-space:pre-wrap;overflow-wrap:anywhere"></p>
    <div class="toggle" style="margin:12px 0 0"><button id="b-watchauto" style="flex:1"></button></div>
    <p class="hint">Auto-update: the phone sends new watch builds by itself when the watch is near. The watch installs them, or asks for one tap.</p>
    ${FS.watchJasper ? `<button id="b-jasper" style="width:100%;margin-top:12px">Install JASPER on the watch</button>
    <p class="hint">Puts the JASPER watch app on the watch, no computer needed: tap Install on the watch when it asks. After that, the JASPER phone app keeps it updated (menu, Update watch).</p>` : ""}`;
  const setup = $("#v-setup");
  const app = $("#appcard");
  setup.insertBefore(card, app ? app.nextSibling : setup.firstChild);   // right under App (Status and Settings go below)

  function render(msg) {
    $("#watchver").textContent = st && st.seen ? "v" + st.current : "";
    $("#watchconn").textContent = !st ? "" : st.error ? st.error
      : !st.seen ? "Not seen yet. Open Field Station on the watch once."
      : st.connected ? `Connected: ${st.watch}${st.nearby ? " (Bluetooth)" : " (through the cloud)"}` : "Watch not connected right now.";
    const b = $("#b-watch");
    b.disabled = busy;
    if ($("#b-jasper")) $("#b-jasper").disabled = busy;
    b.textContent = upd && upd.available ? "Send " + upd.version + " to watch" : "Check for watch update";
    if (msg !== undefined) $("#watchstatus").textContent = msg;
    $("#watchnotes").textContent = upd && upd.available && upd.notes ? upd.notes : "";
    const a = $("#b-watchauto"), on = FS.watchAuto();
    a.textContent = "Auto-update: " + (on ? "on" : "off"); a.classList.toggle("on", on);
  }
  const sync = () => FS.setWatchAuto(FS.watchAuto(), testBuilds());
  const bar = p => { $("#watchbar").classList.toggle("show", p !== null); if (p !== null) $("#watchbar i").style.width = p + "%" };

  // While an update is on its way, ask the watch where it is every few seconds (Data Layer only, no internet)
  function follow() {
    clearInterval(timer);
    timer = setInterval(() => {
      if (Date.now() - sentAt > 5 * 60e3) { clearInterval(timer); timer = null; return }
      FS.watchState();
    }, 4000);
  }

  window.onWatchState = s => {
    st = s;
    if (timer && s.seen && s.code > before) {
      clearInterval(timer); timer = null; upd = null;
      render(`Watch updated to v${s.current}.`); return;
    }
    if (timer && s.state && s.at >= sentAt) {
      if (s.state === "error") { clearInterval(timer); timer = null }
      render(s.msg); return;
    }
    render();
  };
  window.onWatchInfo = i => {
    busy = false;
    if (i.error) { upd = null; render(i.error); return }
    upd = i;
    render(i.available ? `${i.test ? "Test build" : "New version"} for the watch: ${i.version}`
                       : `The watch is up to date${i.current ? " (" + i.current + ")" : ""}.`);
  };
  window.onWatchProgress = (phase, p) => {
    bar(phase === "download" ? p / 2 : 50 + p / 2);
    render(phase === "download" ? `Downloading... ${p}%` : `Sending to the watch... ${p}%`);
  };
  let jasper = false;
  window.onWatchSent = () => {
    busy = false; bar(null); upd = null;
    render(jasper ? "Sent. On the watch, tap Install to add JASPER." : "Sent. On the watch, tap the update notification, then Install.");
    jasper = false;
    follow();
  };
  window.onWatchError = m => { busy = false; jasper = false; bar(null); render(m) };

  card.addEventListener("click", e => {
    if (e.target.id === "b-watchauto") { FS.setWatchAuto(!FS.watchAuto(), testBuilds()); render(); return }
    if (e.target.id === "b-jasper" && !busy) {
      busy = jasper = true; sentAt = Date.now(); before = st && st.seen ? st.code : 0;
      render("Getting JASPER for the watch..."); FS.watchJasper(); return;
    }
    if (e.target.id !== "b-watch" || busy) return;
    busy = true;
    if (upd && upd.available) {
      sentAt = Date.now(); before = st && st.seen ? st.code : 0;
      render("Starting download..."); FS.watchSend(upd.url);
    } else {
      render("Checking GitHub..."); FS.watchCheck(testBuilds());
    }
  });

  const resume = window.nativeResume;
  window.nativeResume = () => { if (resume) resume(); FS.watchState() };
  // the Test builds switch lives on the App card: pass it on after update.js has saved it
  document.addEventListener("click", e => { if (e.target.id === "b-testbuilds") setTimeout(sync, 0) });
  render();
  sync();
  FS.watchState();
})();

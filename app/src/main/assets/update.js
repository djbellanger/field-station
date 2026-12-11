/* App updates (Android only). MainActivity loads this after index.html.
   Adds an App card to the Setup tab: version, check/download/install, test builds switch,
   plus a quiet check at most once a day and a dot on the Setup tab when an update is waiting. */
(() => {
  if (!window.FS || !FS.checkUpdate || document.getElementById("appcard")) return;
  const $ = s => document.querySelector(s);
  const ls = {get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d } catch (e) { return d } },
              set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)) } catch (e) {} }};
  const DAY = 20 * 3600e3;
  const testBuilds = () => ls.get("fs_testbuilds", true);
  let upd = null, busy = false;

  const css = document.createElement("style");
  css.textContent = `.upbar{height:10px;background:var(--line);border-radius:5px;overflow:hidden;display:none;margin:0 0 10px}.upbar.show{display:block}
.upbar i{display:block;height:100%;width:0;background:var(--ink);transition:width .2s}
#appcard button:disabled{opacity:.55;cursor:default}
nav button.badge::after{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--amber);margin-left:5px;vertical-align:middle}`;
  document.head.appendChild(css);

  const card = document.createElement("div");
  card.className = "card"; card.id = "appcard"; card.style.marginBottom = "14px";
  card.innerHTML = `<h2 style="font-size:32px">App</h2>
    <p style="margin:6px 0">Field Station <b id="appver" style="color:var(--amber)"></b></p>
    <p class="hint" id="updstatus" style="margin:0 0 10px">Tap to check GitHub for a newer version.</p>
    <div class="upbar" id="upbar"><i></i></div>
    <button id="b-update" class="save" style="width:100%">Check for updates</button>
    <p class="hint" id="updnotes" style="white-space:pre-wrap;overflow-wrap:anywhere"></p>
    <div class="toggle" style="margin:12px 0 0"><button id="b-testbuilds" style="flex:1"></button></div>
    <p class="hint">Test builds are the newest work in progress. Turn them off to only get finished releases.</p>`;
  const setup = $("#v-setup");
  setup.insertBefore(card, setup.firstChild);
  const tab = $('nav [data-go="setup"]');
  if (tab) tab.textContent = "Setup";

  function render(msg) {
    $("#appver").textContent = "v" + FS.version();
    const t = $("#b-testbuilds");
    t.textContent = "Test builds: " + (testBuilds() ? "on" : "off"); t.classList.toggle("on", testBuilds());
    const b = $("#b-update");
    b.disabled = busy;
    b.textContent = upd && upd.available ? "Update to " + upd.version : "Check for updates";
    if (msg !== undefined) $("#updstatus").textContent = msg;
    $("#updnotes").textContent = upd && upd.available && upd.notes ? upd.notes : "";
    if (tab) tab.classList.toggle("badge", !!(upd && upd.available));
  }
  function check(quiet) {
    if (busy) return;
    if (!quiet) { busy = true; render("Checking GitHub...") }
    ls.set("fs_updcheck", Date.now());
    FS.checkUpdate(testBuilds());
  }
  const daily = () => { if (Date.now() - ls.get("fs_updcheck", 0) > DAY) check(true) };
  const done = () => { busy = false; $("#upbar").classList.remove("show") };

  window.onUpdateInfo = i => {
    busy = false;
    if (i.error) { upd = null; render(i.error); return }
    upd = i;
    render(i.available ? `${i.test ? "Test build" : "New version"} ready: ${i.version}`
                       : `You're up to date${i.current ? " (" + i.current + ")" : ""}.`);
  };
  window.onUpdateProgress = p => { $("#upbar").classList.add("show"); $("#upbar i").style.width = p + "%"; render(`Downloading... ${p}%`) };
  window.onUpdateReady = () => { done(); render("Tap Update on Android's screen to finish. Your notes stay put.") };
  window.onUpdateError = m => { done(); render(m) };

  card.addEventListener("click", e => {
    if (e.target.id === "b-update") {
      if (upd && upd.available) { busy = true; render("Starting download..."); FS.downloadUpdate(upd.url) }
      else check(false);
    } else if (e.target.id === "b-testbuilds") {
      ls.set("fs_testbuilds", !testBuilds()); upd = null; render(""); check(false);
    }
  });
  const resume = window.nativeResume;
  window.nativeResume = () => { if (resume) resume(); daily() };

  render();
  daily();
})();

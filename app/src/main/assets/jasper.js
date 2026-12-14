/* JASPER screen (Android only). MainActivity loads this last.
   Type or talk to JASPER; the answer shows here and is spoken out loud.
   The engine runs inside the app (FS.jasperAsk), the same one the Pi uses. Adds a JASPER tab after Today. */
(() => {
  if (!window.FS || !FS.jasperAsk || document.getElementById("v-jasper")) return;
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const toast = m => FS.toast ? FS.toast(m) : null;
  const store = {
    get: (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v) } catch (e) { return d } },
    set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch (e) {} },
  };

  let chat = store.get("fs_jasper_chat", []);
  let speak = store.get("fs_jasper_speak", true);
  let busy = false, listening = false, ready = null;   // ready: null = starting, "" = not in this build, else version

  const css = document.createElement("style");
  css.textContent = `#jp-log{display:flex;flex-direction:column;gap:8px;margin:10px 0;max-height:46vh;overflow-y:auto}
#jp-log .b{padding:9px 12px;border-radius:12px;font-size:18px;line-height:1.3;max-width:88%;overflow-wrap:anywhere}
#jp-log .me{align-self:flex-end;background:var(--bg);border:2px solid var(--line)}
#jp-log .j{align-self:flex-start;background:var(--line);color:var(--ink)}
#jp-log .j.bad{border:2px solid var(--amber)}
#jp-log .j small{display:block;color:var(--dim);font-size:13px;margin-top:3px}
#jp-in{flex:1 1 auto;width:auto;min-width:0;font-size:20px;padding:12px;border-radius:10px}
#jp-chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
#jp-chips button{flex:1 1 30%;font-size:15px;padding:8px 4px}
#jp-talk{font-size:22px}`;
  document.head.appendChild(css);

  const sec = document.createElement("section");
  sec.className = "view"; sec.id = "v-jasper";
  sec.innerHTML = `<div class="card">
    <div style="display:flex;justify-content:space-between;align-items:baseline">
      <h2 style="font-size:32px;margin:0">JASPER</h2><span class="hint" id="jp-ver" style="margin:0">starting...</span></div>
    <div id="jp-log" aria-live="polite"></div>
    <div class="row"><button id="jp-talk" class="mic" style="flex:1 1 100%">Talk to JASPER</button></div>
    <div class="row"><input id="jp-in" type="text" placeholder="Or type here" enterkeyhint="send" autocomplete="off">
      <button id="jp-send" class="save" style="flex:0 0 auto">Ask</button></div>
    <div id="jp-chips">
      <button data-ask="what's next">What's next</button><button data-ask="read my loops">Open loops</button>
      <button data-ask="spin">Spin</button><button data-ask="start timer 10 minutes">Timer 10 min</button>
      <button data-ask="help">Help</button></div>
    <div class="row"><button id="jp-speak"></button><button id="jp-clear">Clear chat</button></div>
    <div id="jp-assist"></div>
    <p class="hint">Anything that isn't a command is saved as a quick note, so nothing you say is lost.</p></div>`;
  $("#v-setup").parentNode.insertBefore(sec, $("#v-setup"));

  const after = $("#tab-today") || $('nav [data-go="capture"]');
  const tab = document.createElement("button");
  tab.id = "tab-jasper"; tab.textContent = "JASPER";
  after.parentNode.insertBefore(tab, after.nextSibling);

  // Phone assistant setup: once JASPER is the phone's assistant, long-press power opens it over any app
  function renderAssist() {
    const el = $("#jp-assist");
    if (!FS.jasperIsAssistant) { el.innerHTML = ""; return }
    let on = false;
    try { on = FS.jasperIsAssistant() } catch (e) {}
    el.innerHTML = on
      ? `<p class="hint">JASPER is your phone's assistant. Long-press power (or swipe up from a bottom corner) to talk from anywhere.</p>`
      : `<div class="row"><button id="jp-make" class="save" style="flex:1 1 100%">Make JASPER your phone's assistant</button></div>
         <p class="hint">Then long-press power to talk to JASPER from any app. Pick <b>JASPER</b> under <b>Digital assistant app</b>. You can switch back any time in the same place.</p>`;
  }

  function render() {
    renderAssist();
    $("#jp-ver").textContent = ready === null ? "starting..." : ready ? "v" + ready : "not in this build";
    $("#jp-speak").textContent = "Speak replies: " + (speak ? "ON" : "OFF");
    $("#jp-speak").classList.toggle("on", speak);
    const log = $("#jp-log");
    log.innerHTML = chat.length || busy ? chat.map(m => m.who === "me"
        ? `<div class="b me">${esc(m.text)}</div>`
        : `<div class="b j${m.ok === false ? " bad" : ""}">${esc(m.text)}${m.note ? `<small>${esc(m.note)}</small>` : ""}</div>`).join("")
        + (busy ? `<div class="b j">...</div>` : "")
      : `<p class="hint">Ask "what's next", or tap Talk and say anything.</p>`;
    log.scrollTop = log.scrollHeight;
    $("#jp-talk").textContent = listening ? "Listening..." : "Talk to JASPER";
    $("#jp-send").disabled = busy;
  }

  function add(m) { chat.push(m); chat = chat.slice(-30); store.set("fs_jasper_chat", chat) }

  function ask(text) {
    text = String(text || "").trim();
    if (!text) return;
    if (busy) { toast("One sec, still thinking"); return }
    if (ready === "") { toast("JASPER isn't in this build. Tap UPDATE on the Folder tab."); return }
    add({who: "me", text}); busy = true; render();
    FS.jasperAsk(text);
  }

  // What the app does with an answer, beyond showing and saying it
  function act(r) {
    const d = r.data || {};
    if (!r.ok) return "";
    if (r.action === "start_timer" && d.minutes && FS.spinStart) {
      FS.spinStart(Date.now() + d.minutes * 60000, "Timer: " + d.minutes + " min");
      return "Alarm set. It shares the Spin alarm.";
    }
    if (["quick_note", "new_problem", "close_loop"].includes(r.action)) {
      if (window.nativeResume) window.nativeResume();   // reload notes everywhere
      return d.file ? "File: " + d.file : "";
    }
    return "";
  }

  window.onJasper = json => {
    busy = false;
    let r;
    try { r = JSON.parse(json) } catch (e) { r = {reply: "Something went wrong.", ok: false} }
    if (r.version) ready = r.version;
    add({who: "j", text: r.reply || "...", ok: r.ok, note: act(r)});
    if (speak && r.reply && FS.say) FS.say(r.reply);
    render();
  };
  window.onJasperReady = v => { ready = v || ""; render() };

  // Voice: the Talk button routes the next heard text here instead of into the Capture note
  const baseVoice = window.onVoice;
  window.onVoice = text => {
    if (!listening) return baseVoice ? baseVoice(text) : undefined;
    listening = false; render();
    if (!text) { toast("Didn't catch that"); return }
    ask(text);
  };
  function talk() {
    if (FS.hush) FS.hush();
    listening = true; render();
    (FS.listen ? FS.listen("Talk to JASPER") : FS.startVoice());
  }

  function show() {
    document.querySelectorAll(".view").forEach(x => x.classList.toggle("show", x === sec));
    document.querySelectorAll("nav button").forEach(b => b.classList.toggle("on", b === tab));
    if (location.hash !== "#jasper") history.replaceState(null, "", "#jasper");
    window.scrollTo(0, 0);
    render();
  }

  tab.onclick = show;
  $("#jp-talk").onclick = talk;
  $("#jp-send").onclick = () => { ask($("#jp-in").value); $("#jp-in").value = "" };
  $("#jp-in").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); $("#jp-send").click() } });
  $("#jp-chips").onclick = e => { const b = e.target.closest("[data-ask]"); if (b) ask(b.dataset.ask) };
  $("#jp-speak").onclick = () => {
    speak = !speak; store.set("fs_jasper_speak", speak);
    if (FS.setJasperSpeak) FS.setJasperSpeak(speak);
    if (!speak && FS.hush) FS.hush();
    render();
  };
  sec.addEventListener("click", e => { if (e.target.id === "jp-make" && FS.jasperMakeAssistant) FS.jasperMakeAssistant() });
  if (FS.setJasperSpeak) FS.setJasperSpeak(speak);
  // Coming back from Settings: show whether it worked
  const baseResume = window.nativeResume;
  window.nativeResume = () => { if (baseResume) baseResume(); if (sec.classList.contains("show")) renderAssist() };
  $("#jp-clear").onclick = () => { chat = []; store.set("fs_jasper_chat", chat); render() };

  // Other tabs hide this screen; Back goes to Capture
  document.addEventListener("click", e => {
    const b = e.target.closest("nav button");
    if (b && b !== tab) { sec.classList.remove("show"); tab.classList.remove("on") }
  }, true);
  const baseBack = window.nativeBack;
  window.nativeBack = () => {
    if (sec.classList.contains("show")) { sec.classList.remove("show"); tab.classList.remove("on"); go("capture"); return true }
    return baseBack ? baseBack() : false;
  };
  // Widget taps: nativeOpen("jasper") opens it, "jasper-talk" opens it and starts listening
  const baseOpen = window.nativeOpen;
  window.nativeOpen = w => {
    if (w === "jasper" || w === "jasper-talk") { show(); if (w === "jasper-talk") setTimeout(talk, 250); return }
    if (baseOpen) baseOpen(w);
  };

  window.FSJasper = {ask, show};
  render();
  FS.jasperStart();
  if (location.hash === "#jasper") show();
})();

/* Capture Pad (Android only). MainActivity loads this after index.html.
   Six buttons at the top of Capture; each jumps straight to one prompt of a problem note,
   same as the Pi's CAPTURE PAD. Saves as a normal problem note through the usual Capture flow. */
(() => {
  if (document.getElementById("pad") || typeof move !== "function" || typeof syncTxt !== "function") return;
  const $ = s => document.querySelector(s);
  // Same buttons and prompts as the Pi (pi/run.py draw_pad). Numbers are positions in PROMPTS.
  const PADS = [["WHO", 1], ["WHAT", 2], ["WHEN", 3], ["WHERE", 4], ["WHY", 5], ["HOW", 6]];

  const css = document.createElement("style");
  css.textContent = `#pad{margin-bottom:12px}#pad .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:6px}
#pad .grid button{padding:14px 0;font-family:var(--head);font-size:22px;letter-spacing:.04em}
#pad .lbl{font-size:13px;color:var(--dim);letter-spacing:.08em}`;
  document.head.appendChild(css);

  const pad = document.createElement("div");
  pad.id = "pad";
  pad.innerHTML = `<div class="lbl">CAPTURE PAD · tap one, fill one</div>
    <div class="grid">${PADS.map(([l, i]) => `<button data-step="${i}">${l}</button>`).join("")}</div>`;
  const modes = $("#v-capture .modes");
  modes.parentNode.insertBefore(pad, modes);

  function jump(target) {
    syncTxt();
    const quick = $("#m-quick").classList.contains("on");
    if (quick) {
      if (hasContent(draft())) { toast("Save or discard the quick note first"); return }
      $("#m-problem").click();   // switches to a fresh problem note
    }
    // A problem note already in progress keeps its answers; we only move to the prompt.
    move(-99);
    move(target);
  }
  // The page keeps its draft in a block-scoped variable; read it through syncTxt's saved copy.
  function draft() {
    try { return (JSON.parse(localStorage.getItem("fs_draft")) || {}).draft || {fields: {}, body: ""} } catch (e) { return {fields: {}, body: ""} }
  }
  pad.querySelectorAll("button").forEach(b => b.onclick = () => jump(+b.dataset.step));

  // Widget or shortcut: nativeOpen("pad:3") opens Capture at WHEN, etc.
  const baseOpen = window.nativeOpen;
  window.nativeOpen = w => {
    const m = /^pad:(\d)$/.exec(w || "");
    if (m) { go("capture"); jump(+m[1]); return }
    if (baseOpen) baseOpen(w);
  };
})();

/* Shared settings (Android only). MainActivity loads this after index.html.
   Reads FieldNotes/settings/ today.md, microtasks.md, status.txt with the same rules as pi/run.py,
   and adds a Settings card to the Setup tab with a plain text editor for each file.
   Other screens (Today, Spin, Status) use window.FSSettings. */
(() => {
  if (!window.FS || !FS.readSetting || document.getElementById("setcard")) return;
  const $ = s => document.querySelector(s);

  // Same rules as pi/run.py micro_tasks(), today_blocks(), status_checks()
  const read = name => FS.readSetting(name) || "";
  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  // "[Mon Thu] Gym" -> {days: ["Mon","Thu"], what: "Gym"}. No tag, or no real days in it, means every day.
  function blockDays(what) {
    const m = what.match(/^\[([^\]]*)\]\s*(.*)$/);
    if (!m) return {days: DAYS.slice(), what};
    const want = new Set(m[1].split(/[\s,]+/).filter(Boolean)
      .map(t => t.slice(0, 3).charAt(0).toUpperCase() + t.slice(1, 3).toLowerCase()));
    const days = DAYS.filter(d => want.has(d));
    return {days: days.length ? days : DAYS.slice(), what: m[2].trim()};
  }
  // "Work !10" -> {what: "Work", remind: 10}; "!now" is 0; no marker is null (#34, same as SharedSettings.java)
  function remindOf(what) {
    const m = what.match(/\s*!(now|\d{1,3})$/);
    return m ? {what: what.slice(0, m.index).trim(), remind: m[1] === "now" ? 0 : +m[1]} : {what, remind: null};
  }
  window.FSSettings = {
    read,
    write: (name, text) => FS.writeSetting(name, text),
    microTasks: () => read("microtasks.md").split(/\r?\n/)
      .filter(l => l.startsWith("- ") && l.slice(2).trim()).map(l => l.slice(2).trim()),
    DAYS,
    blockDays,
    remindOf,
    // Blocks for one day (3-letter name, default today), sorted by time. Same as pi/run.py today_blocks(day).
    todayBlocks: day => {
      day = day || DAYS[(new Date().getDay() + 6) % 7];
      return read("today.md").split(/\r?\n/).map(l => l.match(/^\s*(\d{1,2}):(\d{2})\s+(.+)$/)).filter(Boolean)
        .map(m => ({m, ...blockDays(remindOf(m[3].trim()).what)})).filter(b => b.days.includes(day) && b.what)
        .map(({m, what}) => ({min: +m[1] * 60 + +m[2], time: String(+m[1]).padStart(2, "0") + ":" + m[2], what}))
        .sort((a, b) => a.min - b.min || (a.what < b.what ? -1 : a.what > b.what ? 1 : 0));
    },
    statusChecks: () => read("status.txt").split(/\r?\n/).map(l => ({l, p: l.trim().split(/\s+/)}))
      .filter(({l, p}) => p.length >= 3 && !l.trimStart().startsWith("#") && /^\d+$/.test(p[p.length - 1]))
      .map(({p}) => ({name: p.slice(0, -2).join(" "), host: p[p.length - 2], port: +p[p.length - 1]})),
  };

  const FILES = [
    ["today.md", "Today", "One line per block: HH:MM then what it is (24 hour time)."],
    ["microtasks.md", "Micro tasks", "One small thing per line, starting with \"- \". Spin picks from these."],
    ["status.txt", "Status checks", "Name host port, one per line. Lines starting with # are ignored."],
  ];
  let cur = FILES[0][0];

  const card = document.createElement("div");
  card.className = "card"; card.id = "setcard"; card.style.marginBottom = "14px";
  card.innerHTML = `<h2 style="font-size:32px">Settings</h2>
    <p class="hint" style="margin:0 0 10px">Shared with the Pi through Syncthing. Edit on either device.</p>
    <div class="toggle" id="setfiles" style="margin:0 0 10px;flex-wrap:wrap">${FILES.map(([f, label]) =>
      `<button data-file="${f}" style="flex:1">${label}</button>`).join("")}</div>
    <textarea id="settext" spellcheck="false" style="min-height:220px;font-family:monospace"></textarea>
    <p class="hint" id="sethint"></p>
    <div class="toggle" style="margin:10px 0 0">
      <button id="b-setreload" style="flex:1">Reload</button>
      <button id="b-setsave" class="save" style="flex:1">Save</button>
    </div>
    <p class="hint" id="setstatus"></p>`;
  const setup = $("#v-setup");
  const app = document.getElementById("watchcard") || document.getElementById("appcard");   // below App and Watch
  setup.insertBefore(card, app ? app.nextSibling : setup.firstChild);

  function load(file, msg) {
    cur = file;
    card.querySelectorAll("#setfiles button").forEach(b => b.classList.toggle("on", b.dataset.file === file));
    $("#settext").value = read(file);
    $("#sethint").textContent = FILES.find(f => f[0] === file)[2];
    $("#setstatus").textContent = msg || "";
  }
  card.querySelectorAll("#setfiles button").forEach(b => b.onclick = () => load(b.dataset.file));
  $("#b-setreload").onclick = () => load(cur, "Reloaded.");
  $("#b-setsave").onclick = () => {
    let text = $("#settext").value;
    if (text && !text.endsWith("\n")) text += "\n";
    $("#setstatus").textContent = FS.writeSetting(cur, text) ? "Saved. Syncthing will copy it to the Pi."
                                                              : "Could not save. Is the FieldNotes folder picked?";
  };
  load(cur);
})();

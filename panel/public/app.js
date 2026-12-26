"use strict";
const $ = (id) => document.getElementById(id);
const modal = $("modal"),
  form = $("settings-form");
const profiles = ["Off", "Resistance", "Reactive", "Click"];
const hints = [
  "No added resistance.",
  "Adds steady resistance when pressed.",
  "Trigger resistance follows the intensity of in-game rumble.",
  "Adds a short tactile click.",
];
const defaults = {
  ...relayControls.initial,
  DS_TRIGGER_MODE: 2,
  DS_TRIGGER_FORCE: 2,
  DS_RUMBLE: 85,
  DS_MOTION: 1,
  DS_CONFIRM: 1,
  DS_DEADZONE: 8,
  DS_IDLE_MINUTES: 10,
};
let state,
  submitted,
  polling,
  saving,
  toastId,
  dirty = false,
  rendered = "",
  jobView = "";
const icon = (name) =>
  '<i><svg aria-hidden="true"><use href="/icons.svg#' + name + '"></use></svg></i>';
document.querySelectorAll("[data-i]").forEach((el) => (el.outerHTML = icon(el.dataset.i)));
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
function route() {
  const pages = ["overview", "map", "devices", "settings"];
  const page = pages.includes(location.hash.slice(1)) ? location.hash.slice(1) : pages[0];
  for (const name of pages) $(name).hidden = page !== name;
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
route();
function text(id, value) {
  $(id).textContent = value;
}
function tag(id, up, title) {
  $(id).classList.toggle("on", up);
  $(id).innerHTML = '<b class="dot"></b>' + title;
}
function toast(msg) {
  clearTimeout(toastId);
  text("toast", msg);
  $("toast").hidden = false;
  toastId = setTimeout(() => ($("toast").hidden = true), 4800);
}
function graph(data) {
  const show = data.length > 0;
  tag("live", show, show ? "Live" : "Idle");
  const recent = data.slice(-4);
  const average = recent.reduce((a, b) => a + b, 0) / recent.length;
  text("ms", show ? average.toFixed(1) : "–");
  text("rate", show ? Math.round(1000 / average) + " Hz" : "");
  text("empty", show ? "" : state.padUp ? "Collecting samples…" : "Waiting for controller");
  const hi = Math.max(12, Math.ceil(Math.max(...data) + 1));
  const lo = Math.max(0, Math.min(5, Math.floor(Math.min(...data) - 1)));
  const points = data.map((v, i) => [
    (400 * i) / Math.max(1, data.length - 1),
    (95 * (hi - v)) / (hi - lo),
  ]);
  const line = show ? "M" + points.map((p) => p.join(",")).join(" L") : "";
  $("trace").setAttribute("d", line);
  $("area").setAttribute("d", data.length > 1 ? line + " V95 H0 Z" : "");
  text("seconds", show ? "−" + Math.max(1, Math.round(data.length / 4)) + " s" : "");
  text("scale", show ? lo + " – " + hi + " ms" : "");
}
function button(action, title, value = "", style = "") {
  return (
    '<button type="button" class="' +
    style +
    '" data-do="' +
    action +
    '" data-value="' +
    esc(value) +
    '">' +
    title +
    "</button>"
  );
}
function device(name, mac, actions) {
  return (
    '<div class="row device"><div class="grow"><strong>' +
    name +
    "</strong><small>" +
    esc(mac) +
    "</small></div>" +
    actions +
    "</div>"
  );
}
function devices(s) {
  const key = JSON.stringify([
    s.pads,
    s.pad,
    s.console,
    s.consoles,
    s.clients,
    s.padUp,
    s.consoleUp,
    s.paused,
    s.active,
  ]);
  if (rendered === key) return;
  rendered = key;
  $("pads").innerHTML =
    s.pads
      .map((mac) =>
        device(
          "DualSense" + (mac === s.pad ? (s.padUp ? " · Connected" : " · Selected") : ""),
          mac,
          (mac !== s.pad ? button("select", "Select", mac) : "") +
            button("forgetPad", "Forget", mac, "danger"),
        ),
      )
      .join("") || "<p>Add a DualSense to get started.</p>";
  $("console").innerHTML =
    s.consoles
      .map((mac) =>
        device(
          "Switch 2" + (mac === s.console ? (s.consoleUp ? " · Connected" : " · Selected") : ""),
          mac,
          (mac !== s.console ? button("selectConsole", "Select", mac) : "") +
            button("forgetConsole", "Forget", mac, "danger"),
        ),
      )
      .join("") || "<p>Pair a console using the Controllers menu.</p>";
  $("access").hidden = !s.clients;
  $("clients").innerHTML = (s.clients || [])
    .map((ip) => device("Allowed device", ip, button("deny", "Remove", ip, "danger")))
    .join("");
  text("toggle", s.paused || !s.active ? "Enable" : "Pause");
  $("toggle").disabled = !s.pad || !s.console;
  document.querySelector('[data-do="restart"]').disabled = !s.active;
  text(
    "guide",
    s.paused
      ? "Connections will stay paused after a reboot."
      : !s.pad || !s.console
        ? "Select a controller and pair a console to get started."
        : "Wake the console, then press PS. Hold the mute button for two seconds to disconnect.",
  );
}
function fill(values) {
  for (const [key, value] of Object.entries({ ...relayControls.initial, ...values })) {
    const input = form.elements[key];
    if (input.type === "checkbox") input.checked = !!value;
    else input.value = value;
  }
  refreshForm();
}
function refreshForm() {
  for (const el of form.querySelectorAll("[type=range]")) {
    el.parentElement.querySelector("output").value =
      el.value +
      ({ DS_RUMBLE: " %", DS_TRIGGER_FORCE: " / 8", DS_IDLE_MINUTES: " min" }[el.name] || "");
  }
  relayControls.refresh();
  text("modeHint", hints[form.elements.DS_TRIGGER_MODE.value]);
}
function render(s) {
  state = s;
  $("error").hidden = true;
  $("host").classList.add("on");
  tag("padStatus", s.padUp, s.padUp ? "Connected" : s.pad ? "Disconnected" : "Unpaired");
  tag(
    "consoleStatus",
    s.consoleUp,
    s.consoleUp ? "Connected" : s.console ? "Disconnected" : "Unpaired",
  );
  text("consoleHint", s.console ? "Pro Controller" : "Pair console");
  text(
    "radio",
    s.padUp
      ? "Bluetooth Classic"
      : s.paused
        ? "Paused"
        : s.pad && s.active
          ? "Press PS"
          : "Bluetooth",
  );
  const status = s.paused
    ? "Paused"
    : !s.active
      ? s.pad && s.console
        ? "Stopped"
        : "Pairing required"
      : s.padUp && s.consoleUp
        ? "Connected"
        : s.padUp
          ? "Waiting for console"
          : "Standby";
  text("state", status);
  text("service", status);
  const b = s.battery;
  $("battery").innerHTML =
    b === null
      ? ""
      : (s.charging ? "Charging · " : "") +
        b +
        ' % <span class="cell ' +
        (b <= 20 ? "low" : "") +
        '"><b></b></span>';
  if (b !== null) $("battery").querySelector("b").style.width = b + "%";
  graph(s.gaps);
  text("rumble", s.settings.DS_RUMBLE + " %");
  text("trigger", profiles[s.profile ?? s.settings.DS_TRIGGER_MODE]);
  text("motion", s.settings.DS_MOTION ? "On" : "Off");
  relayControls.render(s);
  livePanel.render(s);
  devices(s);
  if (!dirty && !livePanel.pending && (document.activeElement?.form !== form || document.activeElement.name === "DS_RUMBLE")) fill(s.settings);
  job(s.job);
}
function dialog(title, description, buttons = "", busy = false) {
  modal.innerHTML =
    '<h2 id="modalTitle">' +
    esc(title) +
    "</h2><p>" +
    esc(description) +
    '</p><div class="choices"></div><div class="actions">' +
    (busy ? "" : button("close", buttons ? "Cancel" : "Close")) +
    buttons +
    "</div>";
  if (!modal.open) modal.showModal();
}
const actions = {
  scan: [
    "Add a DualSense",
    "Turn the controller off. Hold Create and PS until the light flashes blue rapidly, then start scanning.",
    "Scan",
  ],
  console: [
    "Pair a Switch 2",
    "Open Controllers → Change Grip/Order. The Pi will be visible to nearby Bluetooth devices for up to 90 seconds. Pairing selects the new console.",
    "Start pairing",
  ],
  select: ["Select controller", "Press PS on the selected controller after switching.", "Select"],
  selectConsole: [
    "Select console",
    "Wake the selected console and press PS after switching.",
    "Select",
  ],
  forgetPad: [
    "Forget DualSense",
    "This removes the bond on the Pi. Pair again to use this controller.",
    "Forget",
  ],
  forgetConsole: [
    "Forget Switch 2",
    "This deletes the console key on the Pi. The Switch may remember the controller.",
    "Forget",
  ],
  pause: [
    "Pause connections",
    "The bridge will stop listening. Resume it here. Bluetooth stays in controller mode.",
    "Pause",
  ],
  resume: ["Enable connections", "Press PS after enabling the bridge.", "Enable"],
  restart: ["Reconnect", "The bridge will restart. Press PS afterwards.", "Restart"],
  save: ["Save settings", "Changes take effect when the controller reconnects.", "Save"],
  allow: [
    "Allow access",
    "This Tailscale device will be able to control the bridge and forget devices.",
    "Allow",
  ],
  deny: ["Revoke access", "This device will lose access to the panel.", "Remove"],
};
let pending;
function confirmAction(action, value) {
  let [title, desc, submit] = actions[action];
  const access = ["allow", "deny"].includes(action);
  pending = { action };
  if (action === "save") pending.settings = value;
  else if (value) {
    desc += "\n\n" + value;
    pending[access ? "ip" : "mac"] = value;
  }
  if (!access && (state.padUp || state.consoleUp))
    desc += "\n\nThis interrupts the current connection.";
  dialog(
    title,
    desc,
    button("submit", submit, "", action.startsWith("forget") ? "danger" : "primary"),
  );
}
function job(current) {
  if (!current.step || current.step === "done") {
    if (submitted || jobView) {
      const canceled = submitted === "cancel";
      submitted = jobView = "";
      modal.close();
      if (current.error) dialog("Could not finish", current.error);
      else {
        if (current.action === "save") {
          dirty = false;
          fill(state.settings);
        }
        toast(
          canceled
            ? "Pairing cancelled."
            : state.paused
              ? "Connections paused."
              : state.active
                ? "Done. Press PS to connect."
                : "Done.",
        );
      }
    }
    return;
  }
  const key = JSON.stringify(current);
  if (jobView === key) return;
  jobView = key;
  const cancel = button("cancel", "Cancel pairing");
  if (current.step === "choose") {
    dialog(
      "Scanning for DualSense",
      "Hold Create and PS until the light flashes rapidly. Pick your controller below.",
      cancel,
      true,
    );
    modal.querySelector(".choices").innerHTML = current.found
      .map((mac) => device("DualSense", mac, button("choose", "Pair", mac, "primary")))
      .join("");
  } else if (current.step === "wait") {
    dialog(
      "Waiting for Switch 2",
      "Keep Controllers → Change Grip/Order open. Verify the console address when prompted.",
      cancel,
      true,
    );
  } else if (current.step === "confirm") {
    dialog(
      "Is this your console?",
      "Confirm only if Pro Controller appears on your Switch.\n\n" + current.peer,
      cancel + button("choose", "Confirm", current.peer, "primary"),
      true,
    );
  } else
    dialog(
      "Please wait…",
      current.step === "pair" ? "Pairing controller." : "Preparing Bluetooth on the Pi.",
      "",
      true,
    );
}
async function request(req) {
  const res = await fetch("/api", {
    method: "POST",
    headers: { "X-Relay": "1", "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal: AbortSignal.timeout(10000),
  });
  if (res.status === 403) throw Error("Access denied. Check your Tailscale address.");
  const data = await res.json();
  if (!res.ok || data.error) throw Error(data.error || "Pi unavailable.");
  return data;
}
async function poll() {
  if (saving || polling || document.hidden) return;
  polling = true;
  try {
    const revision = livePanel.revision;
    const data = await request({ action: "status" });
    if (!saving && revision === livePanel.revision) render(data);
  } catch (e) {
    $("host").classList.remove("on");
    $("error").hidden = false;
    text("error", e.message + " Reconnecting…");
    if (state) {
      tag("live", false, "Offline");
      tag("padStatus", false, "Offline");
      tag("consoleStatus", false, "Offline");
      text("state", "Pi unavailable");
    }
  } finally {
    polling = false;
  }
}
async function perform(req) {
  if (saving) return;
  saving = true;
  try {
    await request(req);
    if (["allow", "deny"].includes(req.action)) {
      modal.close();
      $("ip").value = "";
      toast("Access updated.");
    } else {
      submitted = req.action;
      if (req.action !== "choose" && req.action !== "cancel")
        dialog("Please wait…", "Waiting for the Pi.", "", true);
    }
  } catch (e) {
    jobView = submitted = "";
    dialog("Operation failed", e.message);
  } finally {
    saving = false;
    poll();
  }
}
modal.addEventListener("cancel", (e) => {
  if (jobView || submitted || saving) e.preventDefault();
});
document.addEventListener("click", (e) => {
  const focus = e.target.closest("[data-focus]");
  if (focus) setTimeout(() => form.elements[focus.dataset.focus].focus(), 80);
  const target = e.target.closest("[data-do]");
  if (!target) return;
  let { do: action, value } = target.dataset;
  if (action === "close") return modal.close();
  if (action === "explain")
    return dialog(
      "Input interval",
      "Mean time between DualSense reports at the Pi over the last second. Each point covers about 250 ms. The plot displays up to 20 seconds.\n\nGame, console and display latency are outside this measurement.",
    );
  if (action === "help")
    return dialog(
      "How to play",
      "1. Wake the Switch 2 and press PS on the selected DualSense.\n\n2. Tap mute to cycle profiles. Blue means off, green adds resistance, cyan reacts to rumble and purple adds a click.\n\n3. Hold mute for two seconds to disconnect. Press PS to reconnect. You can close the panel.",
    );
  if (!state || !$("error").hidden) return toast("Wait for the Pi to connect.");
  if (action === "defaults") {
    dirty = true;
    return fill(defaults);
  }
  if (action === "submit") return perform(pending);
  if (["choose", "cancel"].includes(action)) return perform({ action, mac: value });
  if (action === "power") {
    if (!state.pad || !state.console) {
      location.hash = "devices";
      return toast("Select a controller and pair a console first.");
    }
    action = state.paused || !state.active ? "resume" : "pause";
  }
  confirmAction(action, value);
});
form.oninput = (e) => {
  if (e.target.name === "DS_RUMBLE") livePanel.preview();
  else dirty = true;
  refreshForm();
};
form.onsubmit = (e) => {
  e.preventDefault();
  if (!state) return;
  const values = {};
  for (const name in defaults) {
    const el = form.elements[name];
    values[name] = Number(el.type === "checkbox" ? el.checked : el.value);
  }
  if (livePanel.pending) return;
  if (Object.keys(values).every((key)=>values[key]===state.settings[key])) {
    dirty = false;
    return toast("All changes are saved.");
  }
  confirmAction("save", values);
};
$("allow").onsubmit = (e) => {
  e.preventDefault();
  confirmAction("allow", $("ip").value.trim());
};
setInterval(poll, 1200);
document.addEventListener("visibilitychange", poll);
poll();

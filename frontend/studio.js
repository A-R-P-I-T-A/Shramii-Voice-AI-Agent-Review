"use strict";
const $ = (s) => document.querySelector(s),
  root = $("#app"),
  modal = $("#modal");
const paths = {
  pin: "M20 10q0 5-8 12Q4 15 4 10a8 8 0 1 1 16 0M12 7a3 3 0 1 0 0 6 3 3 0 1 0 0-6",
  search: "M10 3a7 7 0 1 0 0 14 7 7 0 1 0 0-14M15 15l6 6",
  person: "M12 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8M4 21a8 7 0 0 1 16 0",
  home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  cal: "M4 5h16v16H4z M8 3v4m8-4v4M4 10h16M8 15h3",
  call: "M5 3h4l2 5-3 2q2 4 6 6l2-3 5 2v4q0 3-5 2Q5 18 3 7q-1-4 2-4Z",
  team: "M15 21v-3a6 5 0 0 0-12 0v3M9 3a4 4 0 1 1 0 8 4 4 0 1 1 0-8M16 4q6 3 0 7m1 3q5 1 4 7",
  time: "M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20M12 6v6l4 2",
  ok: "M3 12l6 6L21 5",
  help: "M3 16V11a9 9 0 0 1 18 0v5M3 12h4v6H3zM21 12h-4v6h4q0 4-8 4",
  bolt: "M14 2 4 14h7l-1 8 10-12h-7Z",
  chart: "M4 20V9m8 11V3m8 17v-7",
  book: "M3 4q4-2 9 1 5-3 9-1v16q-4-2-9 1-5-3-9-1ZM12 5v16",
  lab: "M8 3h8M10 3v7L3 21h18l-7-11V3M8 14h8",
  washer:
    "M4 2h16v20H4ZM4 7h16M7 5h1M12 10a4.5 4.5 0 1 1 0 9 4.5 4.5 0 1 1 0-9",
  AC: "M2 4h20v10H2ZM5 10h14M7 17l-2 3m7-3v4m5-4 2 3",
  fridge: "M5 2h14v20H5ZM5 10h14M8 6v2m0 5v3",
  TV: "M2 4h20v14H2ZM12 18v3m-5 0h10",
  microwave: "M2 5h20v14H2ZM5 8h10v8H5ZM18 9h1m-1 4h1",
  purifier: "M12 2C10 6 4 11 4 15a8 7 0 0 0 16 0c0-4-6-9-8-13Z M8 15q0 3 3 3",
  mic: "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 11a7 7 0 0 0 14 0M12 18v4",
};
const ic = (k) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
const esc = (v) =>
  String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
const list = (a, fn) =>
  a.map(fn).join("") || '<div class="empty">Nothing here yet</div>';
const label = (k) =>
  ({
    washer: "Washing machine",
    AC: "Air conditioner",
    fridge: "Refrigerator",
    microwave: "Microwave",
    purifier: "Water purifier",
    TV: "Television",
  })[k] || esc(k);
const hour = (h) =>
    `${Number(h) % 12 || 12}:00 ${Number(h) < 12 ? "AM" : "PM"}`,
  ref = (n) => "SH-" + String(n).padStart(4, "0");
const btn = (a, t, c = "", id = "") =>
  `<button type="button" data-act="${esc(a)}" data-id="${esc(id)}" class="${esc(c)}">${t}</button>`;
const link = (a, t, c = "btn") => `<a class="${esc(c)}" href="#${esc(a)}">${t}</a>`;
const pill = (t, c = "blue") => `<span class="pill ${c}">${esc(t)}</span>`;
const options = (a, val, f = esc) =>
  a
    .map(
      (k) =>
        `<option value="${esc(k)}" ${k == val ? "selected" : ""}>${f(k)}</option>`,
    )
    .join("");
const nav = {
  overview: ["home", "Overview"],
  schedule: ["cal", "Schedule"],
  assistant: ["call", "AI calls"],
  customers: ["team", "Customers"],
  waiting: ["time", "Waiting list"],
  support: ["help", "Support desk"],
  team: ["team", "Technicians"],
  analytics: ["chart", "Analytics"],
  knowledge: ["book", "Knowledge base"],
  tests: ["lab", "Test lab"],
};
let D,
  page,
  id,
  busy = false,
  filter = "All",
  timer,
  caseData = {},
  language = "en-IN",
  speak = false;
const admin = location.pathname === "/admin";
const active = () =>
  D.jobs.filter(
    (j) =>
      ["pending", "confirmed"].includes(j.status) && j.phase !== "Completed",
  );
const ready = (j) =>
  j.status === "confirmed" &&
  !j.blocked &&
  !j.hold &&
  (!admin || D.team.some((t) => t.id === j.tech && t.available));
const status = (j) =>
  j.phase === "Completed"
    ? pill("Completed", "green")
    : j.status === "cancelled"
      ? pill("Cancelled", "red")
      : j.blocked || j.hold
        ? pill("On hold", "red")
        : ready(j)
          ? pill(j.phase === "Assigned" ? "Confirmed" : j.phase, "green")
          : pill("Pending", "amber");
const job = (n) => D.jobs.find((j) => j.customer == n);
const avatar = (name) =>
  `<span class="avatar">${esc(
    name
      .split(" ")
      .map((x) => x[0])
      .join("")
      .slice(0, 2),
  )}</span>`;
const title = (h, p, a = "") =>
  `<div class="between"><div><h1>${h}</h1><p>${p}</p></div><div class="actions">${a}</div></div>`;
function toast(t) {
  clearTimeout(timer);
  $("#toast").textContent = t;
  $("#toast").hidden = false;
  timer = setTimeout(() => ($("#toast").hidden = true), 4500);
}
async function api(path = "/api", data) {
  const res = await fetch(
    admin ? "/admin" + path : path,
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }
      : {},
  );
  const value = await res.json();
  if (res.status === 401 && !data) return { locked: true };
  if (!res.ok) throw Error(value.error || "Request failed");
  return value;
}
function shell() {
  [page, id] = location.hash.slice(1).split("/");
  const brand = `<a href="#${admin ? "overview" : "customer"}" class="brand"><i>${ic("bolt")}</i>Shramii</a>`;
  document.title = admin
    ? "Shramii · Operations"
    : "Shramii · Appliance repair";
  if (admin && D.locked) {
    root.innerHTML = `<main class="gate"><section><form id="login">${brand.replace("#overview", "/")}
    <h1>Admin sign in</h1><p>Manage calls, appointments and technician routes.</p>
    <label>Email<input name="email" type="email" required placeholder="Your registered email" autocomplete="username"></label>
    <label>Password<input name="password" type="password" required placeholder="Enter your password" autocomplete="current-password"></label>
    <button class="primary">Sign in</button><a href="/">← Back to services</a></form>
    <div class="portrait" role="img" aria-label="Shramii appliance technician"></div></section></main>`;
    return;
  }
  if (!admin) {
    if (!["book", "visits", "track"].includes(page)) page = "customer";
    const view =
      page === "book"
        ? book()
        : page === "visits"
          ? visits()
          : page === "track"
            ? conversation(true)
            : customer();
    root.innerHTML = `<main class="public"><div class="topline"><div class="mast">${brand}
    ${
      page === "customer"
        ? `<div class="tools"><label>${ic("pin")}<select id="region" aria-label="State or union territory">${options(D.areas, region())}</select></label>
    <form id="search">${ic("search")}<input name="query" aria-label="Search services" type="search" autocomplete="off" placeholder="Search for a service"><div id="results" hidden></div></form></div>`
        : ""
    }
    <nav>${link("visits", ic("cal") + "My visits", "myvisits")}${D.public_demo ? "" : `<a class="signin" href="/admin">${ic("person")} Admin login</a>`}</nav></div></div>
    <div class="wrap">${view}</div></main>`;
    const chat = $(".chat");
    if (chat) chat.scrollTop = chat.scrollHeight;
    return;
  }
  if (![...Object.keys(nav), "book", "field"].includes(page)) page = "overview";
  const tabs = `<div class="row">${link("field", "Technician route")}${btn("logout", "Sign out")}</div>`;
  const side = true;
  const date = new Date(
    (D.day || D.jobs[0].day) + "T12:00:00",
  ).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const views = {
    overview,
    schedule,
    assistant: () => conversation(false),
    customers: () =>
      title("Customers", "Select a visit to open its conversation.") +
      table(D.jobs),
    waiting,
    support,
    team,
    analytics,
    knowledge,
    tests,
    book,
    field,
  };
  root.innerHTML = `${
    side
      ? `<aside>${brand}${Object.entries(nav)
          .map(
            ([k, [i, t]], n) =>
              (n === 0
                ? "<small>Workspace</small>"
                : n === 7
                  ? "<small>Insights</small>"
                  : "") +
              link(
                k,
                ic(i) +
                  t +
                  (k === "support" && openCases().length
                    ? " · " + openCases().length
                    : ""),
                page === k ? "on" : "",
              ),
          )
          .join(
            "",
          )}<div class="bottom"><b>● Local workspace</b><br><span class="size">${D.model ? "Gemini configured" : "Offline assistant"}</span></div></aside>`
      : ""
  }<main class="${side ? "" : "public"}"><header>${side ? `<div class="row">${ic("cal")}<b>${date}</b>${pill("IST")}</div>` : brand}${tabs}<div class="chip"><span class="dot"></span>${D.voice ? "Test calls enabled" : "Mock service day"}</div></header><div class="wrap">${(views[page] || overview)()}</div></main>`;
  const chat = $(".chat");
  if (chat) chat.scrollTop = chat.scrollHeight;
}
function openCases() {
  return D.cases.filter((t) => !t.resolution);
}
function summary() {
  const a = active(),
    r = a.filter(ready),
    held = a.filter((j) => j.blocked || j.hold);
  return `<div class="stats">${[
    ["cal", "Booked visits", a.length, 15 - a.length + " open blocks"],
    [
      "ok",
      "Confirmed",
      r.length,
      Math.round((r.length / Math.max(1, a.length)) * 100) +
        "% of visits cleared",
    ],
    [
      "time",
      "Awaiting reply",
      a.filter((j) => j.status === "pending" && !j.blocked && !j.hold).length,
      "Held off dispatch",
    ],
    [
      "help",
      "Open tickets",
      openCases().length,
      held.length + " visits on hold",
    ],
  ]
    .map(
      ([i, k, v, n]) =>
        `<div class="stat"><div class="row">${k}<span class="icon">${ic(i)}</span></div><strong>${v}</strong><small>${n}</small></div>`,
    )
    .join("")}</div>`;
}
function table(rows) {
  return `<div class="panel mt"><div class="between"><h2>Visit register</h2><span class="muted">${rows.length} records</span></div><div class="scroll"><table><thead><tr><th>Customer</th><th>Time</th><th>Service</th><th>Technician</th><th>Status</th><th></th></tr></thead><tbody>${rows.map((j) => `<tr><td><b>${esc(j.name)}</b><small>${ref(j.customer)}</small></td><td>${hour(j.hour)}</td><td>${label(j.appliance)}</td><td>${esc(j.technician)}</td><td>${status(j)}</td><td>${link("assistant/" + j.customer, "Open →", "link")}</td></tr>`).join("")}</tbody></table></div></div>`;
}
function events() {
  return `<div class="panel mt"><h2>Recent activity</h2>${list(D.events.slice(0, 9), (e) => `<div class="timeline"><div><b>${esc(job(e.customer)?.name)} · ${e.stamp.slice(11, 16)}</b><p>${esc(e.message)}</p></div></div>`)}</div>`;
}
function analytics() {
  const history = Object.values(D.history),
    total = history.length || 1;
  const metrics = [
    ["Visits confirmed", active().filter(ready).length, D.jobs.length],
    [
      "Cancellations",
      D.jobs.filter((j) => j.status === "cancelled").length,
      D.jobs.length,
    ],
    ["Human escalations", history.filter((t) => t.human).length, total],
    [
      "Standby bookings",
      D.queue.filter((q) => q.status === "booked").length,
      D.queue.length,
    ],
    [
      "Completed repairs",
      D.jobs.filter((j) => j.phase === "Completed").length,
      D.jobs.length,
    ],
  ];
  return (
    title(
      "Service analytics",
      "Current service day · calculated from the shared schedule",
    ) +
    summary() +
    '<div class="split"><div class="panel"><h2>Workflow outcomes</h2>' +
    metrics
      .map(
        ([name, count, den]) =>
          '<div class="mt between"><b>' +
          name +
          "</b><small>" +
          count +
          " / " +
          den +
          '</small></div><progress class="mt" value="' +
          count +
          '" max="' +
          den +
          '"></progress>',
      )
      .join("") +
    '</div><div class="panel"><h2>Assistant monitoring</h2><p>' +
    esc(D.provider) +
    "</p><p>" +
    history.length +
    " conversations · latest turn per visit</p>" +
    list(
      history.slice(-8),
      (t) =>
        '<div class="timeline"><div>' +
        ref(t.customer) +
        " · " +
        esc(t.status) +
        "<p>" +
        t.metrics.model_calls +
        " model calls · " +
        t.metrics.graph_to_audit_ms +
        " ms</p></div></div>",
    ) +
    "</div></div>" +
    events()
  );
}
function overview() {
  return (
    title(
      "Dispatch overview",
      "Tomorrow’s repair visits and confirmation progress.",
      btn("campaign", ic("call") + " Run mock campaign") +
        link("book", "＋ New booking", "btn primary"),
    ) +
    summary() +
    `<div class="split"><div><div class="panel"><div class="between"><h2>Technician capacity</h2>${link("schedule", "View schedule →", "link")}</div>${capacity()}</div>${table(active())}</div><div><div class="panel"><div class="between"><h2>Needs attention</h2>${pill(openCases().length, "red")}</div>${openCases().length ? list(openCases().slice(0, 4), (t) => `<div class="timeline">${link("support", esc(job(t.customer).name) + " · " + esc(t.priority), "link")}</div>`) : `<p class="mt">No open tickets. Pending visits stay off the dispatch list until confirmed.</p>`}<div class="mt">${link("assistant", "Open call desk →", "link")}</div></div>${events()}</div></div>`
  );
}
function capacity() {
  return (
    D.team
      .map((t) => {
        const jobs = active().filter((j) => j.tech === t.id);
        return `<div class="timeline">${avatar(t.name)}<div class="grow"><div class="between"><b>${t.name}</b><small>${t.available ? jobs.length + " / 5 booked" : "On leave"}</small></div><div class="blocks">${[
          9, 11, 13, 15, 17,
        ]
          .map((h) => {
            const j = jobs.find((a) => a.hour === h);
            return `<a href="#${j ? "assistant/" + j.customer : "book"}" class="${!t.available ? "red" : !j ? "" : ready(j) ? "green" : j.blocked ? "red" : "amber"}">${hour(h)}</a>`;
          })
          .join("")}</div></div></div>`;
      })
      .join("") +
    `<div class="row mt">${pill("Confirmed", "green")}${pill("Pending", "amber")}${pill("Blocked", "red")}<small>Grey · Open</small></div>`
  );
}
function schedule() {
  return (
    title(
      "Service schedule",
      "Each block includes 90 minutes of work and 30 minutes of travel.",
      link("book", "＋ New booking", "btn primary"),
    ) +
    `<div class="panel mt">${capacity()}</div><div class="actions mt">${["All", "Dispatch ready", "Pending", "Blocked"].map((k) => btn("filter", k, filter === k ? "primary" : "", k)).join("")}</div>` +
    table(
      active().filter(
        (j) =>
          filter === "All" ||
          (filter === "Dispatch ready"
            ? ready(j) && j.phase !== "Completed"
            : filter === "Blocked"
              ? j.blocked || j.hold
              : j.status === "pending"),
      ),
    )
  );
}
function waiting() {
  return (
    title(
      "Waiting list",
      "Eligible customers are offered released slots in request order. Replies are simulated.",
    ) +
    `<div class="split"><div class="panel">${list(D.queue, (c) => `<div class="timeline">${avatar(c.name)}<div class="grow"><b>${esc(c.name)}</b><p>${label(c.appliance)} · ${esc(c.area)}</p></div>${pill(c.status)}</div>`)}</div><div class="panel"><h2>Standby offers</h2>${list(D.standby, (e) => `<p>${ref(e.customer)} · ${hour(e.hour)} · ${esc(e.event)}</p>`)}</div></div>`
  );
}
function team() {
  return (
    title(
      "Technicians",
      "Leave triggers reassignment or a support ticket for open work.",
    ) +
    `<div class="cards">${list(D.team, (t) => `<div class="panel stack">${avatar(t.name)}<h2>${t.name}</h2><p>${t.skills.map(label).join(" · ")}</p><div>${pill(t.available ? "Available" : "On leave", t.available ? "green" : "amber")}</div>${link("field/" + t.id, "View jobs")} ${btn("leave", t.available ? "Mark leave" : "Return", "", t.id)}</div>`)}</div>`
  );
}
function support() {
  return (
    title(
      "Support desk",
      "Review the transcript before recording a resolution.",
    ) +
    `<div class="stack mt">${list(D.cases, (t) => `<div class="panel stack"><div class="between"><h2>${esc(job(t.customer).name)} · ${ref(t.customer)}</h2>${pill(t.resolution ? "Resolved" : t.priority, t.resolution ? "green" : "red")}</div><p>${esc(t.reason)}</p>${link("assistant/" + t.customer, "Read conversation →", "link")}${t.resolution ? `<p>${esc(t.resolution)}</p>` : btn("resolve", "Resolve ticket", "primary", t.id)}</div>`)}</div>`
  );
}
function knowledge() {
  return (
    title("Knowledge base", "Exact source facts available to the assistant.") +
    `<div class="cards">${list(D.faq, ([tags, fact]) => `<div class="panel"><h2>${esc(fact)}</h2><p>${esc(tags)}</p></div>`)}</div>`
  );
}
function tests() {
  return (
    title("Test lab", "Each case runs on a separate database fixture.") +
    `<div class="cards">${["Invalid key", "No answer", "Contradiction", "Vague time", "Full slot", "Burning smell", "Unknown price", "Opt out"].map((t, i) => `<div class="panel stack"><h2>0${i + 1} · ${t}</h2>${btn("test", "Run case", "", i + 1)}${caseData[i + 1] ? `<p>${pill(caseData[i + 1].passed ? "Passed" : "Failed", caseData[i + 1].passed ? "green" : "red")} ${esc(caseData[i + 1].actual)}</p><details><summary>Inspect evidence</summary><pre>${esc(JSON.stringify(caseData[i + 1], null, 2))}</pre></details>` : ""}</div>`).join("")}</div>`
  );
}

function region() {
  const saved = sessionStorage.getItem("serviceArea");
  return D.areas.includes(saved) ? saved : "Assam";
}
function matches(query) {
  const aliases = {
    washer: "laundry washing",
    AC: "cooling air conditioning",
    fridge: "refrigerator",
    TV: "television",
    purifier: "ro water",
    microwave: "oven",
  };
  return D.services.filter((k) =>
    query
      .trim()
      .toLowerCase()
      .split(/\s+/)
      .every((word) =>
        (k + " " + label(k) + " " + aliases[k] + " repair service")
          .toLowerCase()
          .includes(word),
      ),
  );
}
document.addEventListener("input", (e) => {
  if (e.target.name !== "query") return;
  const results = $("#results"),
    items = matches(e.target.value);
  results.hidden = !e.target.value.trim();
  results.innerHTML = items.length
    ? items.map((k) => link("book/" + k, ic(k) + label(k), "result")).join("")
    : "<p>No matching appliance</p>";
});
document.addEventListener("click", (e) => {
  if ($("#results") && !e.target.closest("#search"))
    $("#results").hidden = true;
});
function visits() {
  return (
    title(
      "My visits",
      "Bookings made in this browser",
      link("customer", "All services"),
    ) +
    (D.jobs.length
      ? `<div class="stack mt">${D.jobs.map((j) => link("track/" + j.customer, `<div class="row">${ic(j.appliance)}<div><h2>${label(j.appliance)} · ${ref(j.customer)}</h2><p>${j.day} · ${hour(j.hour)} IST · ${esc(j.technician)}</p></div></div><div class="row">${status(j)} →</div>`, "panel between visit")).join("")}</div>`
      : `<div class="panel empty mt">No visits saved here yet. ${link("book", "Choose a time →", "link")}</div>`)
  );
}
function customer() {
  const latest = active()
    .filter((j) => j.phase !== "Completed")
    .sort((a, b) => b.customer - a.customer)[0];
  return `${latest ? link("track/" + latest.customer, `<span>${label(latest.appliance)} · ${hour(latest.hour)} · ${esc(latest.technician)}</span><b>Track visit →</b>`, "between livevisit") : ""}
  <section class="storefront"><div><h1>Appliance repair<br>at your doorstep</h1>
  <div class="catalog"><h2>What needs fixing?</h2>
  <div class="appliances">${D.services.map((k) => link("book/" + k, `<span>${ic(k)}</span>${label(k)}`, "appliance")).join("")}</div></div>
  <div class="terms"><div>${ic("ok")}<span><b>₹249 inspection</b>No advance payment</span></div><div>${ic("time")}<span><b>90-minute visit</b>Choose a time tomorrow</span></div></div></div>
  <div class="mosaic">${["AC", "fridge", "washer", "purifier"].map((k) => `<a href="#book/${k}" aria-label="Book ${label(k)} repair"></a>`).join("")}</div></section>
  <section class="guide"><h2>How your repair works</h2><div>
  <article>${ic("cal")}<h3>Book a visit</h3><p>Choose your appliance, describe the problem and pick an available time.</p></article>
  <article>${ic("call")}<h3>Confirm the details</h3><p>Confirm or reschedule in English, Hindi or Hinglish with our assistant.</p></article>
  <article>${ic("team")}<h3>Follow your technician</h3><p>Open ${link("visits", "My visits", "link")} to see who is coming and follow the repair through completion.</p></article>
  </div></section>`;
}
function progress(j) {
  if (j.status === "cancelled") return "<p>This visit has been cancelled.</p>";
  if (j.hold || j.blocked)
    return "<p>Our support team needs to review this visit.</p>";
  return `<h2>Technician progress</h2><ol class="steps">${D.phases.map((phase, i) => `<li class="${i <= D.phases.indexOf(j.phase) ? "done" : ""}">${phase}</li>`).join("")}</ol>`;
}
function book() {
  const service = D.services.includes(id) ? id : "washer";
  return (
    title(
      "Book a repair",
      `Tomorrow · ${D.day || D.jobs[0].day} · IST`,
      admin
        ? link("overview", "Back to overview")
        : link("customer", "Back to services"),
    ) +
    `<div class="split"><div class="panel"><h2>Visit details</h2><form class="form" id="booking">
 <label>Who should we call?<input required maxlength="80" name="name" autocomplete="off" pattern=".*\\S.*" placeholder="Name of the person answering"></label>
 <label>Appliance<select name="appliance">${options(D.services, service, label)}</select></label>
 <label class="wide">What’s wrong?<input required name="problem" maxlength="140" placeholder="For example, water leaking from the drum"></label>
 <label>State / Union territory<select name="area" autocomplete="address-level1" required>${options(D.areas, region())}</select></label>
 <label>Preferred time (IST)<select name="hour" required></select></label>
 <label>Address<input required name="address" maxlength="140" placeholder="Mock street and house number"></label>
 <label>Landmark<input required name="landmark" maxlength="100" placeholder="Nearest landmark"></label>
 <label class="wide">${D.voice ? "Confirmation phone (optional)" : "Phone preview (simulation only)"}<input name="phone" type="tel" autocomplete="off" maxlength="24" placeholder="10-digit mobile or +country code"></label>${D.voice ? '<label class="wide"><input type="checkbox" name="consent"> The owner of this number agrees to an automated confirmation call.</label>' : ""}
 <button class="wide primary">Review booking →</button></form></div><div class="panel stack">${pill("Tomorrow only")}<h2>₹249 inspection</h2><p>90-minute visit · No advance payment.</p><p>${D.voice ? "Enter the number to call for this visit. Indian mobiles default to +91. Trial numbers must be verified in Twilio. Leave blank for simulation." : "Simulation only. Preview a phone number at checkout. It will not be saved or dialed."}</p><p>Use fictional customer information only.</p></div></div>`
  );
}
function availability() {
  const f = $("#booking");
  if (!f) return;
  const slots = !admin
    ? D.slots[f.elements.appliance.value][f.elements.area.value]
    : [9, 11, 13, 15, 17].filter((h) =>
        D.team.some(
          (t) =>
            t.available &&
            t.skills.includes(f.elements.appliance.value) &&
            t.areas.includes(f.elements.area.value) &&
            !active().some((j) => j.hour === h && j.tech === t.id),
        ),
      );
  f.elements.hour.innerHTML =
    options(slots, f.elements.hour.value, hour) ||
    "<option>No availability</option>";
  f.querySelector("button").disabled = !slots.length;
}
function conversation(publicView) {
  const j = job(id) || (publicView ? null : active()[0] || D.jobs[0]);
  if (!j) return visits();
  const n = j.customer,
    last = D.history[n],
    closed =
      j.status === "cancelled" ||
      j.phase === "Completed" ||
      j.phase !== "Assigned" ||
      j.hold ||
      j.blocked ||
      j.opted_out;
  const picking = publicView
    ? link("visits", "My visits")
    : `<select aria-label="Choose customer" id="pick">${options(
        D.jobs.map((x) => x.customer),
        n,
        (k) => ref(k) + " · " + esc(job(k).name),
      )}</select>`;
  return (
    title(
      publicView ? "Your repair" : "AI call desk",
      ref(n) + " · " + esc(j.name),
      picking,
    ) +
    `<div class="split"><div class="panel"><div class="between"><h2>${ic("call")} Confirmation assistant</h2>${pill(j.channel)}</div><div class="chat">${(last?.transcript || [{ agent: D.menu }]).map((m) => (m.customer !== undefined ? `<div class="bubble me">${esc(m.customer) || "No answer"}</div>` : "") + `<div class="bubble">${esc(String(m.agent ?? "").replace(/\b([01]?\d|2[0-3]):00\b(?!\s*[ap]m)/gi, (_, h) => hour(h)))}</div>`).join("")}</div>
 ${
   closed
     ? "<p>Conversation closed. Check visit status or contact the support desk.</p>"
     : `<div class="actions">${btn("reply", "1 · Confirm", "", "1")}${btn("cancel", "2 · Cancel", "danger")}${btn("reply", "3 · Reschedule", "", "3")}${publicView ? "" : btn("reply", "No answer")}</div>
 <form class="row mt" id="message"><input name="text" maxlength="500" required class="grow" placeholder="Reply in English, Hindi or Hinglish" aria-label="Customer reply">${btn("mic", ic("mic") + " Speak & send")}<button class="primary">Send</button></form>
 <div class="row mt"><select id="lang" aria-label="Speech language">${options(["en-IN", "hi-IN"], language)}</select><label><input type="checkbox" id="audio" ${speak ? "checked" : ""}> Read replies aloud</label>${btn("reply", "Request support", "link", "support")}</div>`
 }</div>
 <div class="stack"><div class="panel stack"><div class="between"><h2>${label(j.appliance)}</h2>${status(j)}</div><h2>${hour(j.hour)} · ${j.day}</h2><p>${esc(j.address)} · ${esc(j.area)}</p><p>${esc(j.details.problem)} ${j.details.landmark ? " · " + esc(j.details.landmark) : ""}</p><div class="row">${avatar(j.technician)}<b>${j.technician}</b>${pill(j.phase)}</div><p>${esc(j.note)}</p></div>
 ${publicView ? `<div class="panel">${progress(j)}</div>` : `<div class="panel"><h2>Agent decision</h2><p>${esc(last?.decision_reason || "Waiting for a reply")}</p><pre>${esc(JSON.stringify(last?.details || j.details, null, 2))}</pre><p>${esc(last?.route?.join(" → "))}</p><small>${last?.metrics?.model_calls || 0} model calls · ${last?.metrics?.graph_to_audit_ms || 0} ms</small></div>`}</div></div>`
  );
}
function field() {
  const t = D.team.find((x) => x.id == id) || D.team[0],
    jobs = active().filter((j) => j.tech === t.id && ready(j));
  return (
    title(
      "My service route",
      t.name +
        " · " +
        (D.day || D.jobs[0].day) +
        " · " +
        jobs.length +
        " cleared visits",
      `<select id="tech" aria-label="Technician">${options(
        D.team.map((x) => x.id),
        t.id,
        (i) => D.team.find((x) => x.id === i).name,
      )}</select>`,
    ) +
    `<div class="stack mt">${jobs.length ? list(jobs, (j) => `<section class="panel task"><div class="between"><h2>${hour(j.hour)} · ${label(j.appliance)}</h2>${status(j)}</div><h3 class="mt">${esc(j.name)} · ${ref(j.customer)}</h3><p>${esc(j.address)}, ${esc(j.area)} · ${esc(j.details.landmark)}</p><p>${esc(j.details.problem || "Inspection requested")}</p><p>${esc(j.note)}</p>${j.phase === "Completed" ? "" : `<div class="actions">${btn("next", "Mark " + D.phases[D.phases.indexOf(j.phase) + 1] + " →", "primary", j.customer)}${btn("issue", "Report problem", "", j.customer)}</div>`}</section>`) : '<div class="panel empty">No confirmed visits ready for dispatch. Check back after customer confirmation.</div>'}</div>`
  );
}
let pending;
function ask(h, body, callback, notes = false) {
  pending = callback;
  modal.innerHTML = `<form id="decision" class="stack"><h2>${h}</h2><div>${body}</div>${notes ? '<textarea name="note" required maxlength="150" placeholder="Add a note"></textarea>' : ""}<div class="actions">${btn("close", "Back")}<button class="primary">Continue</button></div></form>`;
  modal.showModal();
}
async function refresh() {
  const d = await api();
  D = d;
  shell();
  availability();
}
async function send(payload, path = "/api") {
  if (busy) return;
  busy = true;
  document.body.classList.add("busy");
  try {
    const res = await api(path, payload);
    if (payload.case) caseData[payload.case] = res;
    if (payload.op === "create")
      location.hash = (admin ? "assistant/" : "track/") + res.customer;
    await refresh();
    if (payload.op === "reply" && speak && window.speechSynthesis) {
      const msg = new SpeechSynthesisUtterance(
        D.history[payload.customer].reason,
      );
      msg.lang = /[\u0900-\u097f]/.test(msg.text) ? "hi-IN" : "en-IN";
      speechSynthesis.speak(msg);
    }
    toast(
      payload.op === "create"
        ? "Booked · " + ref(res.customer)
        : "Updated successfully",
    );
  } catch (err) {
    toast(err.message);
  } finally {
    busy = false;
    document.body.classList.remove("busy");
  }
}
const current = () => job(id) || active()[0];
const reply = (text) =>
  send({ op: "reply", customer: current().customer, text });
document.addEventListener("submit", (e) => {
  e.preventDefault();
  const p = Object.fromEntries(new FormData(e.target));
  if (e.target.id === "search") {
    const first = matches(p.query)[0];
    if (first && p.query.trim()) location.hash = "book/" + first;
    else toast("Search for an appliance, such as AC or fridge.");
    return;
  }
  if (e.target.id === "login") return send(p, "/login");
  if (e.target.id === "decision") {
    modal.close();
    pending(p.note);
    return;
  }
  if (e.target.id === "message") reply(p.text);
  if (e.target.id === "lookup") {
    const n = Number(p.ref.trim().replace(/^sh-/i, ""));
    if (job(n)) location.hash = "track/" + n;
    else toast("Booking not found");
  }
  if (e.target.id === "booking") {
    p.phone = p.phone.replace(/[\s()\-]/g, "");
    if (/^0?[6-9]\d{9}$/.test(p.phone)) p.phone = "+91" + p.phone.slice(-10);
    if (/^91[6-9]\d{9}$/.test(p.phone)) p.phone = "+" + p.phone;
    if (
      p.phone &&
      (!/^\+[1-9]\d{7,14}$/.test(p.phone) ||
        (p.phone.startsWith("+91") && !/^\+91[6-9]\d{9}$/.test(p.phone)))
    )
      return toast(
        "Enter a 10-digit Indian mobile or include the country code with +.",
      );
    if (D.voice && !!p.phone !== !!p.consent)
      return toast(
        "Enter the recipient number and confirm permission, or clear both.",
      );
    p.request_id=crypto.randomUUID();
    ask(
      "Review tomorrow’s visit",
      `<h3>${label(p.appliance)} · ${hour(p.hour)} IST</h3><p>${esc(p.name)} · ${esc(p.address)}, ${esc(p.area)} · ${esc(p.landmark)}</p><p>${esc(p.problem)}</p><p>₹249 inspection fee · ${p.consent ? `Aisha will ask for <strong>${esc(p.name.trim())}</strong> on <strong>${esc(p.phone)}</strong>` : p.phone ? `Preview for <strong>${esc(p.phone)}</strong> · No call will be placed.` : "Simulated call only."}</p>`,
      () =>
        send({
          ...p,
          phone: D.voice ? p.phone : "",
          consent: D.voice && !!p.consent,
          op: "create",
          request_id: p.request_id,
        }),
    );
  }
});
document.addEventListener("change", (e) => {
  const k = e.target.id,
    v = e.target.value;
  if (k === "region" || e.target.name === "area")
    sessionStorage.setItem("serviceArea", v);
  if (k === "pick") location.hash = "assistant/" + v;
  if (k === "tech") location.hash = "field/" + v;
  if (k === "lang") language = v;
  if (k === "audio") speak = e.target.checked;
  if (["appliance", "area"].includes(e.target.name)) availability();
});
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-act]");
  if (!el || busy) return;
  const { act: a, id: n } = el.dataset,
    j = job(n);
  if (a === "logout") return send({}, "/logout");
  if (a === "close") modal.close();
  if (a === "reply") reply(n);
  if (a === "cancel")
    ask(
      "Cancel this visit?",
      "The released time will be offered to eligible standby customers.",
      () => reply("2"),
    );
  if (a === "campaign")
    ask(
      "Run the mock campaign?",
      "This processes untouched sample bookings only, including a cancellation, no answer and safety escalation. No phone calls.",
      () => send({ op: a }),
    );
  if (a === "test") send({ case: +n }, "/test");
  if (a === "filter") {
    filter = n;
    shell();
  }
  if (a === "leave")
    ask(
      "Update technician availability?",
      "Open visits may be reassigned or paused for review.",
      () => send({ op: a, tech: +n }),
    );
  if (a === "resolve")
    ask(
      "Record resolution",
      "Confirm the issue has been handled before releasing this hold.",
      (note) => send({ op: a, id: +n, note }),
      true,
    );
  if (a === "next" || a === "issue") {
    const apply = (note) =>
      send({
        op: a,
        customer: +n,
        phase: j.phase,
        tech: j.tech,
        note: note || "",
      });
    if (a === "issue" || j.phase === "Repairing")
      ask(
        a === "issue" ? "Request support" : "Complete repair",
        esc(j.name),
        apply,
        true,
      );
    else apply();
  }
  if (a === "mic") {
    const R = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!R)
      return toast("Speech recognition unavailable. Please type your reply.");
    const r = new R();
    r.lang = language;
    const customer = current().customer;
    window.speechSynthesis?.cancel();
    r.onresult = (x) => {
      const text = x.results[0][0].transcript.trim();
      if ($("#message") && customer === current().customer && text && !busy) {
        speak = true;
        send({ op: "reply", customer, text, spoken: true });
      }
    };
    r.onerror = () => toast("Speech unavailable. Please type instead.");
    r.start();
    toast("Listening for a mock reply…");
  }
});
window.addEventListener("hashchange", () => {
  modal.close();
  shell();
  availability();
  window.scrollTo(0, 0);
});
refresh().catch((e) => toast(e.message));
setInterval(async () => {
  if (
    busy ||
    D?.locked ||
    modal.open ||
    document.hidden ||
    document.querySelector("input:focus,textarea:focus,select:focus") ||
    $("#message")?.elements.text.value
  )
    return;
  try {
    const d = await api();
    if (page === "book" && !busy && !modal.open && !d.locked) {
      const f = $("#booking");
      const previous = f?.elements.hour.value;
      D = d;
      availability();
      if (
        f &&
        previous &&
        previous !== f.elements.hour.value &&
        previous !== "No availability"
      ) {
        toast("Availability changed. Please check your preferred time.");
      }
      return;
    }
    if (
      !busy &&
      !modal.open &&
      JSON.stringify(d) !== JSON.stringify(D) &&
      !$("#message")?.elements.text.value
    ) {
      D = d;
      shell();
    }
  } catch {
    toast("Connection lost. Retrying…");
  }
}, 5000);

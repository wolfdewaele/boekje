/* Boekje parent page: log in, see what to repay, mark it paid or ask a question. */
(function () {
  const cfg = window.BOEKJE_PORTAL || {};
  const T = {
    nl: {
      eyebrow: "Boekje · terugbetalen",
      signOut: "Afmelden",
      setupTitle: "Nog niet ingesteld",
      setupBody: "Vul eerst docs/config.js in (zie PARENTS.md).",
      loginTitle: "Aanmelden",
      email: "E-mail",
      password: "Wachtwoord",
      signIn: "Aanmelden",
      forgot: "Wachtwoord vergeten?",
      newPasswordTitle: "Kies een nieuw wachtwoord",
      save: "Opslaan",
      openTotal: "Nog te betalen",
      payTo: "Overschrijven naar",
      copy: "Kopiëren",
      openTitle: "Open vragen",
      nothingOpen: "Alles is betaald. 🎉",
      paidTitle: "Al betaald",
      noteLabel: "Bericht (mag leeg blijven)",
      cancel: "Annuleren",
      confirm: "Bevestigen",
      title: (n) => `${n}'s boekje`,
      requests: (n) => (n === 1 ? "1 open vraag" : `${n} open vragen`),
      period: "Periode",
      sent: "verstuurd op",
      date: "Datum",
      what: "Wat",
      shop: "Winkel",
      amount: "Bedrag",
      total: "Totaal",
      markPaid: "Betaald",
      ask: "Vraag stellen",
      askItem: "Vraag",
      paidOn: "betaald op",
      question: "Vraag gesteld",
      reopen: "Toch nog niet betaald",
      confirmPaid: (total) => `${total} markeren als betaald?`,
      confirmAsk: "Wat wil je vragen?",
      itemQuestion: (what) => `Vraag over “${what}”`,
      copied: "Gekopieerd",
      resetSent: "Je krijgt een e-mail om je wachtwoord te wijzigen.",
      enterEmail: "Vul eerst je e-mailadres in.",
      notMember: "Dit account hoort niet bij de familie. Vraag om toegang.",
      saved: "Opgeslagen",
      note: "Bericht",
      everyone: "Iedereen",
      approve: "Goedkeuren",
      reject: "Afkeuren",
      rejected: "afgekeurd",
      approvedOf: (a, b) => `${a} van ${b} goedgekeurd`,
      payApproved: (total) => `Betaald · ${total}`,
      paidAmount: (total) => `${total} betaald`,
      from: (name) => `van ${name}`,
      undecided: (n) => (n === 1 ? "1 lijn nog niet bekeken" : `${n} lijnen nog niet bekeken`),
    },
    en: {
      eyebrow: "Boekje · repayments",
      signOut: "Sign out",
      setupTitle: "Not set up yet",
      setupBody: "Fill in docs/config.js first (see PARENTS.md).",
      loginTitle: "Sign in",
      email: "Email",
      password: "Password",
      signIn: "Sign in",
      forgot: "Forgot password?",
      newPasswordTitle: "Choose a new password",
      save: "Save",
      openTotal: "Still to pay",
      payTo: "Transfer to",
      copy: "Copy",
      openTitle: "Open requests",
      nothingOpen: "Everything is paid. 🎉",
      paidTitle: "Already paid",
      noteLabel: "Message (optional)",
      cancel: "Cancel",
      confirm: "Confirm",
      title: (n) => `${n}'s boekje`,
      requests: (n) => (n === 1 ? "1 open request" : `${n} open requests`),
      period: "Period",
      sent: "sent on",
      date: "Date",
      what: "What",
      shop: "Shop",
      amount: "Amount",
      total: "Total",
      markPaid: "Paid",
      ask: "Ask a question",
      askItem: "Ask",
      paidOn: "paid on",
      question: "Question asked",
      reopen: "Not paid after all",
      confirmPaid: (total) => `Mark ${total} as paid?`,
      confirmAsk: "What would you like to ask?",
      itemQuestion: (what) => `Question about “${what}”`,
      copied: "Copied",
      resetSent: "Check your email for a link to change your password.",
      enterEmail: "Fill in your email address first.",
      notMember: "This account is not part of the family. Ask for access.",
      saved: "Saved",
      note: "Message",
      everyone: "Everyone",
      approve: "Approve",
      reject: "Reject",
      rejected: "rejected",
      approvedOf: (a, b) => `${a} of ${b} approved`,
      payApproved: (total) => `Paid · ${total}`,
      paidAmount: (total) => `${total} paid`,
      from: (name) => `from ${name}`,
      undecided: (n) => (n === 1 ? "1 line not looked at yet" : `${n} lines not looked at yet`),
    },
  };

  let lang = localStorage.getItem("boekje-lang") || cfg.language || "nl";
  const t = (key, ...args) => {
    const value = (T[lang] || T.nl)[key];
    return typeof value === "function" ? value(...args) : value;
  };
  const $ = (id) => document.getElementById(id);
  const euro = () => new Intl.NumberFormat(lang === "nl" ? "nl-BE" : "en-GB", { style: "currency", currency: "EUR" });
  const day = (iso) =>
    new Intl.DateTimeFormat(lang === "nl" ? "nl-BE" : "en-GB", { day: "numeric", month: "short" }).format(new Date(`${String(iso).slice(0, 10)}T00:00:00`));
  const esc = (v) =>
    String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  let db = null;
  let user = null;
  let requests = [];
  let pending = null; // {kind: "paid"|"question"|"item", id}
  let role = null;
  let child = "all";

  function translate() {
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-t]").forEach((el) => {
      el.textContent = t(el.dataset.t);
    });
    $("lang").textContent = lang === "nl" ? "EN" : "NL";
    const heading = cfg.childName ? t("title", cfg.childName) : "Boekje";
    $("title").textContent = heading;
    document.title = `${heading} · ${lang === "nl" ? "terugbetalen" : "repay"}`;
    if (user) render();
  }

  function banner(message, ok = false) {
    $("banner").hidden = !message;
    $("banner").textContent = message || "";
    $("banner").classList.toggle("ok", ok);
  }

  function show(view) {
    $("login").hidden = view !== "login";
    $("new-password").hidden = view !== "new-password";
    $("app").hidden = view !== "app";
    $("setup-missing").hidden = view !== "setup";
    $("sign-out").hidden = view !== "app";
  }

  const childName = (request) => request.members?.display_name || "";
  const approvedTotal = (request) =>
    (request.request_items || []).filter((i) => i.approved !== false).reduce((sum, i) => sum + Number(i.amount), 0);

  function itemRows(request) {
    const items = [...(request.request_items || [])].sort((a, b) => String(a.date).localeCompare(String(b.date)));
    const canDecide = role === "parent" && request.status !== "paid";
    return items
      .map(
        (item) => `
        <tr class="${item.approved === false ? "rejected" : item.approved ? "approved" : ""}">
          <td class="d">${esc(day(item.date))}</td>
          <td>
            <div class="what">${esc(item.what)}${item.approved === false ? ` <span class="tag">${esc(t("rejected"))}</span>` : ""}</div>
            ${item.shop && item.shop !== item.what ? `<div class="shop">${esc(item.shop)}</div>` : ""}
            ${item.question ? `<div class="q">❓ ${esc(item.question)}</div>` : ""}
          </td>
          <td class="a">${esc(euro().format(Number(item.amount)))}</td>
          <td class="act">${
            canDecide
              ? `<div class="decide">
                   <button type="button" class="tick ${item.approved === true ? "on" : ""}" data-approve="${esc(item.id)}" title="${esc(t("approve"))}" aria-label="${esc(t("approve"))}">✓</button>
                   <button type="button" class="cross ${item.approved === false ? "on" : ""}" data-reject="${esc(item.id)}" title="${esc(t("reject"))}" aria-label="${esc(t("reject"))}">✕</button>
                 </div>`
              : item.approved === true
              ? `<span class="ok">✓</span>`
              : ""
          }</td>
        </tr>`
      )
      .join("");
  }

  function card(request) {
    const items = request.request_items || [];
    const total = euro().format(Number(request.total));
    const approved = approvedTotal(request);
    const decided = items.filter((i) => i.approved !== null && i.approved !== undefined).length;
    const undecided = items.length - decided;
    const statusLine =
      request.status === "paid"
        ? `<span class="pill paid">✓ ${esc(t("paidAmount", euro().format(Number(request.paid_amount ?? request.total))))} · ${esc(day(request.status_at || request.created_at))}</span>`
        : request.status === "question"
        ? `<span class="pill question">❓ ${esc(t("question"))}</span>`
        : "";
    let actions = "";
    if (role === "parent") {
      actions =
        request.status === "paid"
          ? `<button type="button" class="ghost small" data-reopen="${esc(request.id)}">${esc(t("reopen"))}</button>`
          : `${undecided ? `<span class="muted grow">${esc(t("undecided", undecided))}</span>` : `<span class="grow"></span>`}
             <button type="button" class="ghost" data-ask="${esc(request.id)}">${esc(t("ask"))}</button>
             <button type="button" class="primary" data-paid="${esc(request.id)}">✓ ${esc(t("payApproved", euro().format(approved)))}</button>`;
    }
    const name = childName(request);
    return `
      <article class="card request ${esc(request.status)}">
        <header>
          <div>
            <p class="label">${name ? `<strong class="who">${esc(name)}</strong> · ` : ""}${esc(day(request.period_start))} – ${esc(day(request.period_end))} · ${esc(t("sent"))} ${esc(day(request.created_at))}</p>
            <p class="req-total">${esc(euro().format(approved))}${approved !== Number(request.total) ? ` <s>${esc(total)}</s>` : ""}</p>
            ${decided ? `<p class="muted small-text">${esc(t("approvedOf", items.filter((i) => i.approved !== false).length, items.length))}</p>` : ""}
          </div>
          ${statusLine}
        </header>
        ${request.note ? `<p class="note">“${esc(request.note)}”</p>` : ""}
        ${request.status_note ? `<p class="note reply">${esc(t("note"))}: ${esc(request.status_note)}</p>` : ""}
        <table>
          <thead><tr><th>${esc(t("date"))}</th><th>${esc(t("what"))}</th><th class="a">${esc(t("amount"))}</th><th></th></tr></thead>
          <tbody>${itemRows(request)}</tbody>
          <tfoot><tr><td></td><td>${esc(t("total"))}</td><td class="a">${esc(euro().format(approved))}</td><td></td></tr></tfoot>
        </table>
        ${actions ? `<div class="actions">${actions}</div>` : ""}
      </article>`;
  }

  function renderTabs() {
    const names = [...new Set(requests.map(childName).filter(Boolean))].sort();
    const tabs = $("child-tabs");
    tabs.hidden = role !== "parent" || names.length < 2;
    const openFor = (name) =>
      requests
        .filter((r) => r.status !== "paid" && (name === "all" || childName(r) === name))
        .reduce((sum, r) => sum + approvedTotal(r), 0);
    tabs.innerHTML = ["all", ...names]
      .map(
        (name) => `<button type="button" class="${child === name ? "active" : ""}" data-child="${esc(name)}">
          ${esc(name === "all" ? t("everyone") : name)} <span>${esc(euro().format(openFor(name)))}</span></button>`
      )
      .join("");
  }

  function render() {
    renderTabs();
    const shown = requests.filter((r) => child === "all" || childName(r) === child);
    const open = shown.filter((r) => r.status !== "paid");
    const paid = shown.filter((r) => r.status === "paid");
    const openTotal = open.reduce((sum, r) => sum + approvedTotal(r), 0);
    $("open-total").textContent = euro().format(openTotal);
    $("open-count").textContent = t("requests", open.length);
    $("open-list").innerHTML = open.map(card).join("");
    $("open-empty").hidden = open.length > 0;
    $("paid-list").innerHTML = paid.map(card).join("");
    const pay = cfg.payTo || {};
    $("pay").hidden = !(pay.iban && open.length && role === "child");
    $("pay-name").textContent = pay.name || "";
    $("pay-iban").textContent = pay.iban || "";
  }

  async function load() {
    const { data: member, error: memberError } = await db.from("members").select("role, display_name").eq("user_id", user.id).maybeSingle();
    if (memberError) {
      banner(memberError.message);
      return;
    }
    role = member?.role || null;
    // On the family website children use the full app; this page is for parents.
    if (role === "child" && cfg.appUrl) {
      location.href = cfg.appUrl;
      return;
    }
    if (member?.display_name) $("title").textContent = role === "parent" ? `Boekje · ${member.display_name}` : t("title", member.display_name);
    if (!member) {
      banner(t("notMember"));
      requests = [];
      render();
      return;
    }
    const { data, error } = await db
      .from("requests")
      .select("*, request_items(*), members(display_name)")
      .order("created_at", { ascending: false })
      .limit(100);
    if (error) {
      banner(error.message);
      return;
    }
    requests = data || [];
    render();
  }

  async function setStatus(id, status, note) {
    const change = { status, status_note: note || "", status_by: user.id, status_at: new Date().toISOString() };
    if (status === "paid") {
      // Lines nobody rejected count as approved.
      const { error: itemsError } = await db.from("request_items").update({ approved: true }).eq("request_id", id).is("approved", null);
      if (itemsError) throw itemsError;
      const request = requests.find((r) => r.id === id);
      change.paid_amount = Math.round(approvedTotal(request || {}) * 100) / 100;
    }
    if (status === "open") change.paid_amount = null;
    const { error } = await db.from("requests").update(change).eq("id", id);
    if (error) throw error;
  }

  async function decide(itemId, value) {
    const request = requests.find((r) => (r.request_items || []).some((i) => String(i.id) === String(itemId)));
    const item = request?.request_items.find((i) => String(i.id) === String(itemId));
    const next = item && item.approved === value ? null : value; // clicking again undoes
    const { error } = await db.from("request_items").update({ approved: next }).eq("id", itemId);
    if (error) throw error;
    if (item) item.approved = next;
    render();
  }

  function openDialog(kind, id, title) {
    pending = { kind, id };
    $("status-title").textContent = title;
    $("status-note").value = "";
    $("status-dialog").showModal();
    $("status-note").focus();
  }

  async function confirmDialog(event) {
    event.preventDefault();
    if (!pending) return;
    const note = $("status-note").value.trim();
    try {
      if (pending.kind === "paid") await setStatus(pending.id, "paid", note);
      if (pending.kind === "question") await setStatus(pending.id, "question", note);
      if (pending.kind === "item") {
        const { error } = await db.from("request_items").update({ question: note }).eq("id", pending.id);
        if (error) throw error;
        const request = requests.find((r) => (r.request_items || []).some((i) => String(i.id) === String(pending.id)));
        if (request && request.status === "open" && note) await setStatus(request.id, "question", request.status_note);
      }
      $("status-dialog").close();
      pending = null;
      banner(t("saved"), true);
      await load();
    } catch (err) {
      banner(err.message || String(err));
    }
  }

  async function start() {
    translate();
    if (!window.supabase || !cfg.supabaseUrl || cfg.supabaseUrl.includes("YOUR-PROJECT")) {
      show("setup");
      return;
    }
    db = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseAnonKey);
    db.auth.onAuthStateChange((event, session) => {
      if (event === "PASSWORD_RECOVERY") {
        show("new-password");
        return;
      }
      user = session?.user || null;
      if (event === "SIGNED_OUT") show("login");
    });
    const { data } = await db.auth.getSession();
    user = data.session?.user || null;
    if (user && !location.hash.includes("type=recovery")) {
      show("app");
      await load();
    } else if (!location.hash.includes("type=recovery")) {
      show("login");
    }
  }

  $("lang").addEventListener("click", () => {
    lang = lang === "nl" ? "en" : "nl";
    localStorage.setItem("boekje-lang", lang);
    translate();
  });

  $("login").addEventListener("submit", async (event) => {
    event.preventDefault();
    banner("");
    const { data, error } = await db.auth.signInWithPassword({ email: $("email").value.trim(), password: $("password").value });
    if (error) {
      banner(error.message);
      return;
    }
    user = data.user;
    $("password").value = "";
    show("app");
    await load();
  });

  $("forgot").addEventListener("click", async () => {
    const email = $("email").value.trim();
    if (!email) {
      banner(t("enterEmail"));
      return;
    }
    const { error } = await db.auth.resetPasswordForEmail(email, { redirectTo: location.href.split("#")[0] });
    banner(error ? error.message : t("resetSent"), !error);
  });

  $("new-password").addEventListener("submit", async (event) => {
    event.preventDefault();
    const { data, error } = await db.auth.updateUser({ password: $("new-password-input").value });
    if (error) {
      banner(error.message);
      return;
    }
    user = data.user;
    history.replaceState(null, "", location.pathname);
    banner(t("saved"), true);
    show("app");
    await load();
  });

  $("sign-out").addEventListener("click", async () => {
    await db.auth.signOut();
    user = null;
    requests = [];
    show("login");
  });

  $("copy-iban").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText((cfg.payTo?.iban || "").replace(/\s/g, ""));
      banner(t("copied"), true);
    } catch {
      /* clipboard blocked: the IBAN is visible anyway */
    }
  });

  document.addEventListener("click", (event) => {
    const tab = event.target.closest("button[data-child]");
    if (tab) {
      child = tab.dataset.child;
      render();
      return;
    }
    const el = event.target.closest("button[data-paid], button[data-ask], button[data-item], button[data-reopen], button[data-approve], button[data-reject]");
    if (!el) return;
    if (el.dataset.approve || el.dataset.reject) {
      decide(el.dataset.approve || el.dataset.reject, Boolean(el.dataset.approve)).catch((err) => banner(err.message));
      return;
    }
    if (el.dataset.paid) {
      const request = requests.find((r) => r.id === el.dataset.paid);
      openDialog("paid", el.dataset.paid, t("confirmPaid", euro().format(approvedTotal(request || {}))));
    } else if (el.dataset.ask) {
      openDialog("question", el.dataset.ask, t("confirmAsk"));
    } else if (el.dataset.item) {
      openDialog("item", el.dataset.item, t("itemQuestion", el.dataset.what || ""));
    } else if (el.dataset.reopen) {
      setStatus(el.dataset.reopen, "open", "").then(load).catch((err) => banner(err.message));
    }
  });

  $("status-form").addEventListener("submit", confirmDialog);
  $("status-cancel").addEventListener("click", () => {
    pending = null;
    $("status-dialog").close();
  });

  start().catch((err) => banner(err.message || String(err)));
})();

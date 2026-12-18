const euro = new Intl.NumberFormat("nl-BE", { style: "currency", currency: "EUR" });
const dateFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const shortDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

const $ = (id) => document.getElementById(id);
const els = {
  dropzone: $("dropzone"),
  fileInput: $("file-input"),
  fileTitle: $("file-title"),
  fileMeta: $("file-meta"),
  start: $("start"),
  end: $("end"),
  useAi: $("use-ai"),
  build: $("build"),
  banner: $("banner"),
  empty: $("empty"),
  workspace: $("workspace"),
  rows: $("rows"),
  total: $("stat-total"),
  selected: $("stat-selected"),
  count: $("stat-count"),
  review: $("stat-review"),
  auto: $("stat-auto"),
  incoming: $("stat-incoming"),
  countReview: $("count-review"),
  reviewBar: $("review-bar"),
  reviewTitle: $("review-title"),
  reviewSub: $("review-sub"),
  acceptAll: $("accept-all"),
  lookupAll: $("lookup-all"),
  lookupAllLabel: $("lookup-all-label"),
  search: $("search"),
  actionBar: $("action-bar"),
  barTotal: $("bar-total"),
  outputPath: $("output-path"),
  openFile: $("open-file"),
  openFolder: $("open-folder"),
  download: $("download"),
  copyTotal: $("copy-total"),
  sendParents: $("send-parents"),
  appTitle: $("app-title"),
  openSettings: $("open-settings"),
  closeSettings: $("close-settings"),
  settings: $("settings"),
  settingsForm: $("settings-form"),
  settingName: $("setting-name"),
  titlePreview: $("title-preview"),
  colorAccent: $("color-accent"),
  colorPaper: $("color-paper"),
  colorInk: $("color-ink"),
  colorSheet: $("color-sheet"),
  keyStatus: $("key-status"),
  apiKey: $("api-key"),
  saveKey: $("save-key"),
  removeKey: $("remove-key"),
  portalUrl: $("portal-url"),
  portalKey: $("portal-key"),
  portalPage: $("portal-page"),
  savePortal: $("save-portal"),
  portalStatus: $("portal-status"),
  portalLoginFields: $("portal-login-fields"),
  portalEmail: $("portal-email"),
  portalPassword: $("portal-password"),
  portalLogin: $("portal-login"),
  portalLogout: $("portal-logout"),
  accountStatus: $("account-status"),
  accountSignOut: $("account-sign-out"),
  historyStatus: $("history-status"),
  placeDialog: $("place-dialog"),
  placeForm: $("place-form"),
  placeTitle: $("place-dialog-title"),
  placeMerchant: $("place-merchant"),
  placeCategory: $("place-category"),
  placeWhat: $("place-what"),
  placeRepay: $("place-repay"),
  placeForget: $("place-forget"),
  placeCancel: $("place-cancel"),
  splitDialog: $("split-dialog"),
  splitForm: $("split-form"),
  splitOriginal: $("split-original"),
  splitWhatA: $("split-what-a"),
  splitAmountA: $("split-amount-a"),
  splitRepayA: $("split-repay-a"),
  splitWhatB: $("split-what-b"),
  splitAmountB: $("split-amount-b"),
  splitRepayB: $("split-repay-b"),
  splitSum: $("split-sum"),
  splitCancel: $("split-cancel"),
  sendDialog: $("send-dialog"),
  sendForm: $("send-form"),
  sendSummary: $("send-summary"),
  sendWarning: $("send-warning"),
  sendNote: $("send-note"),
  sendCancel: $("send-cancel"),
  sendConfirm: $("send-confirm"),
  sentSection: $("sent-section"),
  sentList: $("sent-list"),
  refreshSent: $("refresh-sent"),
  sortRepay: $("sort-repay"),
  amountHead: $("amount-head"),
};

let csvFile = null;
let report = null;
let filter = "all";
let query = "";
let sortRepayByAmount = true;
let settings = {
  name: "Wolf",
  title: "Wolf's boekje",
  colors: { accent: "#215c45", paper: "#f3eee4", ink: "#1c241c", sheet: "#fffcf7" },
};
let presets = {};
let claude = { has_key: false };
let auth = { hosted: false };
let portal = { configured: false, signed_in: false };
let saveTimer = null;
let placeIndex = null;
let splitIndex = null;
let splitTotalCents = 0;
let lookingUp = false;

const STATUS_LABEL = {
  grocery: "Groceries",
  cash: "Cash withdrawal",
  unknown: "Needs you",
  leftover: "Shop code",
  transfer: "Transfer",
  direct_debit: "Direct debit",
  card: "Card",
  other: "Other",
  custom: "Saved rule",
  incoming: "Money in",
  split: "Split",
  ai: "✦ Suggestion",
  history: "From last time",
  recurring: "↻ Monthly · auto",
  typed: "Typed",
};

/* ------------------------------------------------------------------ helpers */

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function parseError(response) {
  try {
    const data = await response.json();
    return typeof data.detail === "string" ? data.detail : response.statusText;
  } catch {
    return response.statusText;
  }
}

async function api(path, body, method = "POST") {
  const options = { method };
  if (body instanceof FormData) {
    options.body = body;
  } else if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  if (!response.ok) throw new Error(await parseError(response));
  return response;
}

const apiJson = async (path, body, method) => (await api(path, body, method)).json();

function showBanner(message, ok = false) {
  els.banner.hidden = !message;
  els.banner.textContent = message || "";
  els.banner.classList.toggle("ok", ok);
}

function fail(err) {
  showBanner(err?.message || String(err));
}

function boekjeTitle(name) {
  const cleaned = String(name || "Wolf").trim().replace(/['’]s$/i, "").trim() || "Wolf";
  return `${cleaned}'s boekje`;
}

function showDialog(dialog) {
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.hidden = false;
}

function hideDialog(dialog) {
  if (typeof dialog.close === "function" && dialog.open) dialog.close();
  else dialog.hidden = true;
}

const isRaw = (row) => {
  const what = (row.what || "").trim().toUpperCase().replace(/\s+/g, " ");
  return !what || what === (row.merchant || "").trim().toUpperCase().replace(/\s+/g, " ");
};

/* ------------------------------------------------------------------ settings */

function applyTheme(next) {
  settings = next;
  const colors = next.colors || {};
  const root = document.documentElement;
  root.style.setProperty("--stamp", colors.accent || "#215c45");
  root.style.setProperty("--paper", colors.paper || "#f3eee4");
  root.style.setProperty("--ink", colors.ink || "#1c241c");
  root.style.setProperty("--sheet", colors.sheet || "#fffcf7");
  const title = next.title || boekjeTitle(next.name);
  els.appTitle.textContent = title;
  document.title = title;
  if (document.activeElement !== els.settingName) els.settingName.value = next.name || "Wolf";
  els.titlePreview.textContent = title;
  els.colorAccent.value = colors.accent || "#215c45";
  els.colorPaper.value = colors.paper || "#f3eee4";
  els.colorInk.value = colors.ink || "#1c241c";
  els.colorSheet.value = colors.sheet || "#fffcf7";
  document.querySelectorAll("#presets button").forEach((button) => {
    const preset = presets[button.dataset.preset];
    button.classList.toggle(
      "active",
      Boolean(preset) &&
        ["accent", "paper", "ink", "sheet"].every((key) => String(preset[key]).toLowerCase() === String(colors[key]).toLowerCase())
    );
  });
}

function currentSettingsPayload() {
  return {
    name: els.settingName.value,
    colors: {
      accent: els.colorAccent.value,
      paper: els.colorPaper.value,
      ink: els.colorInk.value,
      sheet: els.colorSheet.value,
    },
  };
}

function scheduleSaveSettings() {
  const payload = currentSettingsPayload();
  applyTheme({ name: payload.name, title: boekjeTitle(payload.name), colors: payload.colors });
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveSettings().catch(fail), 250);
}

async function saveSettings() {
  const data = await apiJson("/api/settings", currentSettingsPayload());
  applyTheme(data.settings);
}

const aiName = () => claude.provider || "Claude";

function renderClaude() {
  if (claude.has_key) {
    els.keyStatus.textContent =
      claude.source === "env"
        ? `Using the key from your .env file (${claude.hint}). Model: ${claude.model}.`
        : `Key saved (${claude.hint}). Model: ${claude.model}.`;
  } else {
    els.keyStatus.textContent = "No key yet. Without a key, Boekje still fills in everything it remembers.";
  }
  els.removeKey.hidden = !(claude.has_key && claude.source === "app");
  els.useAi.disabled = !claude.has_key;
  $("auto-ai-wrap").classList.toggle("disabled", !claude.has_key);
  $("auto-ai-wrap").title = claude.has_key ? "" : "Add a Claude API key in Settings first";
}

function renderPortal() {
  els.portalUrl.value = els.portalUrl.value || portal.url || "";
  els.portalPage.value = els.portalPage.value || portal.page_url || "";
  els.portalKey.placeholder = portal.anon_key_set ? "Saved · paste to replace" : "eyJ…";
  if (!portal.configured) {
    els.portalStatus.textContent = "Not connected yet. Fill in the two Supabase fields and save.";
  } else if (portal.signed_in) {
    els.portalStatus.textContent = `Signed in as ${portal.email}.`;
  } else {
    els.portalStatus.textContent = "Connected. Sign in with your own Boekje account.";
  }
  els.portalLoginFields.hidden = !portal.configured || portal.signed_in;
  els.portalLogout.hidden = !portal.signed_in;
  els.sendParents.hidden = false;
  els.sendParents.title = portal.signed_in ? "" : "Set up the parent page under Settings → Parents";
}

function renderHistory(history) {
  if (!history || !history.places) {
    els.historyStatus.textContent =
      "Boekje learns from every spreadsheet you open or send: next month those shops are filled in for you.";
    return;
  }
  els.historyStatus.textContent = `Boekje remembers ${history.decisions} choice(s) for ${history.places} shop(s) and people${
    history.since ? ` since ${dateFmt.format(new Date(`${history.since}T00:00:00`))}` : ""
  }.`;
}

async function refreshStatus() {
  const info = await apiJson("/api/status", undefined, "GET");
  if (info.presets) presets = info.presets;
  if (info.settings) applyTheme(info.settings);
  claude = info.claude || claude;
  portal = info.portal || portal;
  renderClaude();
  renderPortal();
  renderHistory(info.history);
  return info;
}

/* ------------------------------------------------------------------ report state */

function totals() {
  const outgoing = report.rows.filter((row) => !row.incoming);
  const selected = outgoing.filter((row) => row.include);
  const repay = selected.reduce((sum, row) => sum + Number(row.amount), 0);
  const review = outgoing.filter((row) => row.needs_review).length;
  const suggestions = outgoing.filter((row) => row.suggested).length;
  const auto = outgoing.filter((row) => ["ai", "history", "recurring"].includes(row.status) || row.what_source === "custom").length;
  const incomingTotal = report.rows.filter((row) => row.incoming).reduce((sum, row) => sum + Number(row.amount), 0);
  const pending = new Set(outgoing.filter((row) => row.can_lookup).map((row) => row.place_key)).size;
  return { selected: selected.length, repay, review, suggestions, auto, count: outgoing.length, incomingTotal, pending };
}

function matchesQuery(row) {
  if (!query) return true;
  const hay = `${row.what} ${row.merchant} ${row.company} ${row.description} ${row.category}`.toLowerCase();
  return hay.includes(query);
}

function visibleRows() {
  const rows = report.rows.filter((row) => {
    if (!matchesQuery(row)) return false;
    if (filter === "yes") return row.include && !row.incoming;
    if (filter === "no") return !row.include && !row.incoming;
    if (filter === "review") return row.needs_review && !row.incoming;
    if (filter === "incoming") return row.incoming;
    return true;
  });
  if (filter === "yes" && sortRepayByAmount) {
    return [...rows].sort((a, b) => Number(b.amount) - Number(a.amount) || String(a.date).localeCompare(String(b.date)));
  }
  return rows;
}

function reportFilename() {
  return `boekje-${report.start}_${report.end}.xlsx`;
}

function payload() {
  return { start: report.start, end: report.end, rows: report.rows.filter((row) => !row.incoming) };
}

/* ------------------------------------------------------------------ rendering */

function updateSortControl() {
  const onRepay = filter === "yes";
  els.sortRepay.hidden = !onRepay;
  els.sortRepay.classList.toggle("active", onRepay && sortRepayByAmount);
  els.sortRepay.setAttribute("aria-pressed", onRepay && sortRepayByAmount ? "true" : "false");
  els.sortRepay.textContent = sortRepayByAmount ? "Highest first" : "By date";
  els.amountHead.textContent = onRepay && sortRepayByAmount ? "Amount ↓" : "Amount";
}

function renderGlance() {
  const t = totals();
  els.total.textContent = euro.format(t.repay);
  els.barTotal.textContent = euro.format(t.repay);
  els.selected.textContent = String(t.selected);
  els.count.textContent = `of ${t.count}`;
  els.review.textContent = String(t.review);
  els.auto.textContent = String(t.auto);
  els.incoming.textContent = euro.format(t.incomingTotal);
  els.countReview.textContent = t.review ? String(t.review) : "";

  const showLookup = claude.has_key && t.pending > 0;
  els.lookupAll.hidden = !showLookup && !lookingUp;
  els.lookupAll.disabled = lookingUp;
  els.lookupAll.classList.toggle("busy", lookingUp);
  els.lookupAllLabel.textContent = lookingUp
    ? `${aiName()} is looking up…`
    : `Ask ${aiName()} about ${t.pending} shop${t.pending === 1 ? "" : "s"}`;
  els.acceptAll.hidden = t.suggestions === 0;
  els.acceptAll.textContent = `Accept ${t.suggestions} suggestion${t.suggestions === 1 ? "" : "s"}`;
  els.reviewBar.hidden = t.review === 0 && !showLookup && !lookingUp;
  const unknown = t.review - t.suggestions;
  els.reviewTitle.textContent = t.review
    ? `${t.review} row${t.review === 1 ? "" : "s"} to check`
    : "Unknown shops left";
  const bits = [];
  if (t.suggestions) bits.push(`${t.suggestions} suggestion${t.suggestions === 1 ? "" : "s"} (dotted underline)`);
  if (unknown > 0) bits.push(`${unknown} still need you (grey text)`);
  if (showLookup && !claude.has_key) bits.push((auth.hosted ? "no lookup key is set for the website yet" : "add a Claude key in Settings to get suggestions"));
  els.reviewSub.textContent = bits.length ? `${bits.join(" · ")}.` : `${aiName()} can name the shops and guess what you bought.`;
}

function chipFor(row) {
  if (row.what_source === "split") return `<span class="chip split">Split</span>`;
  const label = row.status === "custom" ? row.saved_category || STATUS_LABEL.custom : STATUS_LABEL[row.status] || row.status;
  let chip = `<span class="chip ${escapeHtml(row.status)}">${escapeHtml(label)}</span>`;
  if (row.status === "ai" && row.confidence && row.confidence !== "high") {
    chip += `<span class="chip conf-${escapeHtml(row.confidence)}">${row.confidence === "low" ? "unsure" : "likely"}</span>`;
  }
  if (row.recurring && row.status !== "recurring") chip += `<span class="chip recurring-soft">↻ recurring</span>`;
  if (row.sent) {
    const kind = { paid: ["paid", "✓ Paid"], rejected: ["unknown", "✕ Rejected"], question: ["unknown", "❓ Question"] }[row.sent.status] || [
      "sent",
      "Sent",
    ];
    chip += `<span class="chip ${kind[0]}">${kind[1]} ${escapeHtml(
      row.sent.sent_on ? shortDate.format(new Date(`${row.sent.sent_on}T00:00:00`)) : ""
    )}</span>`;
  }
  return chip;
}

function shopLine(row) {
  const shop = row.company || row.merchant || "";
  const parts = [];
  if (shop && !isRaw({ what: row.what, merchant: shop }) && shop.toUpperCase() !== (row.what || "").toUpperCase()) parts.push(shop);
  if (row.category && row.category.toLowerCase() !== (row.what || "").toLowerCase()) parts.push(row.category);
  return parts.length ? `<div class="shop">${escapeHtml(parts.join(" · "))}</div>` : "";
}

function rowActions(row, idx) {
  if (row.incoming) return "";
  const out = [];
  if (row.suggested) {
    out.push(`<button type="button" class="icon-btn accept-btn" data-index="${idx}" title="Accept this suggestion" aria-label="Accept suggestion">✓</button>`);
  }
  if (claude.has_key && (row.can_lookup || row.status === "ai") && row.merchant) {
    out.push(
      `<button type="button" class="icon-btn lookup-btn" data-index="${idx}" title="${
        row.status === "ai" ? `Ask ${aiName()} again` : `Ask ${aiName()} who this is`
      }" aria-label="Ask ${aiName()}" ${lookingUp ? "disabled" : ""}>✦</button>`
    );
  }
  out.push(`<button type="button" class="icon-btn split-btn" data-index="${idx}" title="Split this expense" aria-label="Split" ${lookingUp ? "disabled" : ""}>⑂</button>`);
  if (row.merchant) {
    out.push(
      `<button type="button" class="place-btn${row.remembered ? " saved" : ""}" data-index="${idx}" title="${
        row.remembered ? "Edit the saved rule for this place" : "Always fill this in for this place"
      }">${row.remembered ? "Edit" : "Save"}</button>`
    );
  }
  return out.join("");
}

function renderTable() {
  const rows = visibleRows();
  if (!rows.length) {
    els.rows.innerHTML = `<tr class="no-rows"><td colspan="5">${
      filter === "review" ? "Nothing left to check. 🎉" : "No rows here."
    }</td></tr>`;
    return;
  }
  els.rows.innerHTML = rows
    .map((row) => {
      const idx = report.rows.indexOf(row);
      const amountText = row.incoming ? `+${euro.format(row.amount)}` : euro.format(row.amount);
      const whatClass = ["what-input", row.needs_what ? "placeholder" : "", row.suggested ? "suggested" : ""].join(" ");
      const classes = [row.incoming ? "incoming" : "", row.include ? "included" : "", row.needs_review ? "to-check" : "", row.sent ? "was-sent" : ""]
        .filter(Boolean)
        .join(" ");
      return `
        <tr data-index="${idx}" class="${classes}">
          <td class="repay">${
            row.incoming
              ? `<span class="repay-skip" aria-hidden="true">+</span>`
              : `<input type="checkbox" data-index="${idx}" ${row.include ? "checked" : ""} aria-label="Repay">`
          }</td>
          <td class="date-cell">
            <div class="date">${dateFmt.format(new Date(`${row.date}T00:00:00`))}</div>
            <div class="chips">${chipFor(row)}</div>
          </td>
          <td class="what-cell">
            <input class="${whatClass}" data-index="${idx}" value="${escapeHtml(row.what)}" aria-label="What" ${row.incoming ? "readonly" : ""}>
            <div class="meta">${shopLine(row)}<button type="button" class="raw-toggle" data-index="${idx}" aria-expanded="false">Bank text</button></div>
            <div class="raw">${escapeHtml(row.description)}</div>
          </td>
          <td class="amount${row.incoming ? " incoming" : ""}"><span class="amount-value">${amountText}</span></td>
          <td class="place-cell"><div class="row-actions">${rowActions(row, idx)}</div></td>
        </tr>`;
    })
    .join("");
}

function render() {
  if (!report) return;
  els.empty.hidden = true;
  els.workspace.hidden = false;
  els.actionBar.hidden = false;
  document.body.classList.add("has-bar");
  renderGlance();
  updateSortControl();
  renderTable();
}

function rerenderKeepingFocus() {
  const active = document.activeElement;
  const index = active?.dataset?.index;
  const isWhat = active?.classList?.contains("what-input");
  const caret = isWhat ? active.selectionStart : null;
  render();
  if (isWhat && index !== undefined) {
    const el = els.rows.querySelector(`.what-input[data-index="${index}"]`);
    if (el) {
      el.focus();
      if (caret !== null) el.setSelectionRange(caret, caret);
    }
  }
}

/* ------------------------------------------------------------------ file & build */

function setFile(file) {
  csvFile = file;
  els.fileTitle.textContent = file.name;
  els.build.disabled = true;
}

async function inspectFile(file) {
  const body = new FormData();
  body.append("file", file);
  const info = await apiJson("/api/inspect", body);
  if (info.start) els.start.value = info.start;
  if (info.end) els.end.value = info.end;
  const range =
    info.start && info.end
      ? `${dateFmt.format(new Date(`${info.start}T00:00:00`))} – ${dateFmt.format(new Date(`${info.end}T00:00:00`))}`
      : "no dates found";
  const incomingBit = info.incoming > 0 ? ` · ${info.incoming} money in` : "";
  els.fileMeta.textContent = `${info.outgoing} expenses${incomingBit} · ${range}`;
  els.build.disabled = false;
}

async function takeFile(file) {
  if (!file) return;
  if (!/\.csv$/i.test(file.name)) {
    showBanner("That is not a CSV file. In KBC, export “Alle uitgaven” as CSV (not PDF).");
    return;
  }
  setFile(file);
  try {
    await inspectFile(file);
    showBanner("");
  } catch (err) {
    els.fileMeta.textContent = "This file could not be read.";
    fail(err);
  }
}

async function buildReport() {
  if (!csvFile) return;
  if (!els.start.value || !els.end.value) {
    showBanner("Pick a start and end date.");
    return;
  }
  if (els.start.value > els.end.value) {
    showBanner("The start date is after the end date.");
    return;
  }
  els.build.disabled = true;
  els.build.textContent = "Building…";
  showBanner("");
  try {
    const body = new FormData();
    body.append("file", csvFile);
    body.append("start", els.start.value);
    body.append("end", els.end.value);
    body.append("skip_ai", "true");
    report = await apiJson("/api/preview", body);
    els.outputPath.textContent = "";
    render();
    const t = totals();
    const pieces = [`${t.count} expenses`];
    if (t.auto) pieces.push(`${t.auto} filled in from earlier`);
    if (report.incoming_count) pieces.push(`${report.incoming_count} money in`);
    if (report.dropped_internal) pieces.push(`${report.dropped_internal} savings transfers hidden`);
    const sentCount = report.rows.filter((row) => row.sent).length;
    if (sentCount) pieces.push(`${sentCount} already sent to your parents (unticked)`);
    showBanner(`Ready: ${pieces.join(" · ")}.`, true);
    if (els.useAi.checked && claude.has_key && t.pending > 0) lookupRows(null);
  } catch (err) {
    fail(err);
  } finally {
    els.build.disabled = !csvFile;
    els.build.textContent = "Build report";
  }
}

/* ------------------------------------------------------------------ Claude */

// Ask Claude a few shops per call, so a long month never hits the website's time limit.
const LOOKUP_CHUNK = 8;

function lookupChunks(indices) {
  if (indices) return [indices];
  const byPlace = new Map();
  report.rows.forEach((row, i) => {
    if (!row.can_lookup) return;
    const key = row.place_key || row.merchant;
    if (!byPlace.has(key)) byPlace.set(key, []);
    byPlace.get(key).push(i);
  });
  const groups = [...byPlace.values()];
  const chunks = [];
  for (let i = 0; i < groups.length; i += LOOKUP_CHUNK) chunks.push(groups.slice(i, i + LOOKUP_CHUNK).flat());
  return chunks.length ? chunks : [null];
}

async function lookupRows(indices, force = false) {
  if (!report || lookingUp) return;
  const chunks = lookupChunks(indices);
  lookingUp = true;
  const total = { found: 0, from_cache: 0, error: null };
  rerenderKeepingFocus();
  if (indices) {
    indices.forEach((i) => els.rows.querySelector(`tr[data-index="${i}"]`)?.classList.add("busy"));
  }
  try {
    for (const [step, chunk] of chunks.entries()) {
      if (chunks.length > 1) showBanner(`${aiName()} is looking up shops… ${step + 1} of ${chunks.length}`, true);
      const snapshot = report.rows.map((row) => `${row.what}|${row.include}`);
      const data = await apiJson("/api/lookup", { rows: report.rows, indices: chunk, force });
      // Keep anything you changed while Claude was working.
      data.rows.forEach((row, i) => {
        if (i < report.rows.length && `${report.rows[i].what}|${report.rows[i].include}` === snapshot[i]) {
          report.rows[i] = row;
        }
      });
      rerenderKeepingFocus();
      const stats = data.stats || {};
      total.found += stats.found || 0;
      total.from_cache += stats.from_cache || 0;
      if (stats.error) {
        total.error = stats.error;
        break;
      }
    }
    if (total.error) {
      showBanner(`${total.error}${total.found ? ` (${total.found} found before that.)` : ""}`);
    } else {
      const found = total.found + total.from_cache;
      showBanner(
        found
          ? `${aiName()} filled in ${found} shop${found === 1 ? "" : "s"}. Check the dotted suggestions, then accept them.`
          : `${aiName()} had nothing new to add.`,
        true
      );
    }
  } catch (err) {
    fail(err);
  } finally {
    lookingUp = false;
    rerenderKeepingFocus();
  }
}

/* ------------------------------------------------------------------ review */

function acceptRow(row) {
  row.suggested = false;
  row.needs_review = Boolean(row.needs_what) || ["cash", "unknown", "leftover"].includes(row.status);
}

function acceptAll() {
  let accepted = 0;
  report.rows.forEach((row) => {
    if (row.incoming || !row.suggested) return;
    acceptRow(row);
    accepted += 1;
  });
  const left = report.rows.filter((row) => !row.incoming && row.needs_review).length;
  render();
  showBanner(
    `Accepted ${accepted} suggestion${accepted === 1 ? "" : "s"}.${left ? ` ${left} row${left === 1 ? "" : "s"} still need you.` : " All checked."}`,
    true
  );
}

/* ------------------------------------------------------------------ output */

async function openSpreadsheet() {
  showBanner("");
  try {
    const info = await apiJson("/api/open", payload());
    els.outputPath.textContent = info.path;
    showBanner(`Opened ${info.filename}. Boekje remembered your choices for next time.`, true);
    refreshStatus().catch(() => {});
  } catch (err) {
    fail(err);
  }
}

async function showFolder() {
  showBanner("");
  try {
    const info = await apiJson("/api/open-folder", payload());
    showBanner(`Opened folder ${info.folder}`, true);
  } catch (err) {
    fail(err);
  }
}

async function downloadFile() {
  showBanner("");
  try {
    const blob = await (await api("/api/export", payload())).blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = reportFilename();
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    els.outputPath.textContent = "Saved to your Downloads folder.";
    showBanner("Download started. Boekje remembered your choices for next time.", true);
    refreshStatus().catch(() => {});
  } catch (err) {
    fail(err);
  }
}

async function copyTotal() {
  const text = euro.format(totals().repay);
  try {
    await navigator.clipboard.writeText(text);
    showBanner(`Copied ${text}`, true);
  } catch {
    showBanner(`Total is ${text}`, true);
  }
}

/* ------------------------------------------------------------------ parents */

function openSendDialog() {
  if (!report) return;
  if (!portal.signed_in) {
    showBanner("Set up the parent page first: Settings → Parents (see PARENTS.md).");
    showDialog(els.settings);
    return;
  }
  const picked = report.rows.filter((row) => !row.incoming && row.include);
  if (!picked.length) {
    showBanner("Tick at least one expense to send.");
    return;
  }
  const total = picked.reduce((sum, row) => sum + Number(row.amount), 0);
  els.sendSummary.innerHTML = `<strong>${picked.length}</strong> expense${picked.length === 1 ? "" : "s"} · <strong>${euro.format(
    total
  )}</strong><br><span>${escapeHtml(dateFmt.format(new Date(`${report.start}T00:00:00`)))} – ${escapeHtml(
    dateFmt.format(new Date(`${report.end}T00:00:00`))
  )}</span>`;
  const unchecked = picked.filter((row) => row.needs_review).length;
  els.sendWarning.hidden = !unchecked;
  els.sendWarning.textContent = unchecked
    ? `${unchecked} ticked row${unchecked === 1 ? " is" : "s are"} not checked yet. Their What text is sent as it is now.`
    : "";
  els.sendNote.value = "";
  showDialog(els.sendDialog);
  els.sendNote.focus();
}

async function sendToParents(event) {
  event.preventDefault();
  els.sendConfirm.disabled = true;
  els.sendConfirm.textContent = "Sending…";
  try {
    const result = await apiJson("/api/portal/send", { ...payload(), note: els.sendNote.value });
    const today = new Date().toISOString().slice(0, 10);
    report.rows.forEach((row) => {
      if (!row.incoming && row.include) {
        row.sent = { request_id: result.id, sent_on: today, status: "open" };
        acceptRow(row);
      }
    });
    hideDialog(els.sendDialog);
    render();
    showBanner(
      `Sent ${result.count} expense${result.count === 1 ? "" : "s"} (${euro.format(result.total)}) to your parents.${
        auth.hosted ? " They see it when they sign in." : portal.page_url ? ` They can log in at ${portal.page_url}` : ""
      }`,
      true
    );
    loadSent();
    refreshStatus().catch(() => {});
  } catch (err) {
    hideDialog(els.sendDialog);
    fail(err);
  } finally {
    els.sendConfirm.disabled = false;
    els.sendConfirm.textContent = "Send";
  }
}

function renderSent(requests) {
  els.sentSection.hidden = !requests.length;
  els.sentList.innerHTML = requests
    .map((request) => {
      const items = request.request_items || [];
      const questions = items.filter((item) => item.question);
      const rejected = items.filter((item) => item.approved === false);
      const shownTotal = request.status === "paid" && request.paid_amount !== null && request.paid_amount !== undefined ? request.paid_amount : request.total;
      const status =
        request.status === "paid"
          ? `<span class="chip paid">✓ ${escapeHtml(euro.format(Number(shownTotal)))} paid ${escapeHtml(
              request.status_at ? shortDate.format(new Date(request.status_at)) : ""
            )}</span>`
          : request.status === "question"
          ? `<span class="chip unknown">Question</span>`
          : `<span class="chip sent">Waiting</span>`;
      return `
        <article class="sent-card ${escapeHtml(request.status)}">
          <div>
            <strong>${euro.format(Number(request.total))}</strong>
            <span class="muted">${items.length} item${items.length === 1 ? "" : "s"} · ${escapeHtml(
        shortDate.format(new Date(`${request.period_start}T00:00:00`))
      )} – ${escapeHtml(shortDate.format(new Date(`${request.period_end}T00:00:00`)))} · sent ${escapeHtml(
        shortDate.format(new Date(request.created_at))
      )}</span>
            ${request.status_note ? `<p class="sent-note">“${escapeHtml(request.status_note)}”</p>` : ""}
            ${rejected
              .map((item) => `<p class="sent-note rejected">✕ Not repaid: ${escapeHtml(item.what)} (${euro.format(Number(item.amount))})</p>`)
              .join("")}
            ${questions
              .map((item) => `<p class="sent-note">❓ ${escapeHtml(item.what)}: ${escapeHtml(item.question)}</p>`)
              .join("")}
          </div>
          <div class="sent-side">
            ${status}
            ${
              request.status === "open"
                ? `<button type="button" class="ghost small" data-withdraw="${escapeHtml(request.id)}">Withdraw</button>`
                : ""
            }
          </div>
        </article>`;
    })
    .join("");
}

async function loadSent() {
  if (!portal.signed_in) {
    els.sentSection.hidden = true;
    return;
  }
  try {
    const data = await apiJson("/api/portal/requests", undefined, "GET");
    renderSent(data.requests || []);
  } catch (err) {
    els.sentSection.hidden = false;
    els.sentList.innerHTML = `<p class="muted">${escapeHtml(err.message)}</p>`;
  }
}

/* ------------------------------------------------------------------ places */

function samePlace(row, merchant) {
  const key = (merchant || "").trim().replace(/\s+/g, " ").toUpperCase();
  if (!key) return false;
  const rowKey = (row.place_key || row.merchant || "").trim().replace(/\s+/g, " ").toUpperCase();
  return rowKey === key || (key.length >= 8 && rowKey.length >= 8 && (rowKey.startsWith(key) || key.startsWith(rowKey)));
}

function applyCategoryToReport(merchant, what, include, category) {
  report.rows.forEach((row) => {
    if (row.incoming || row.sent || !samePlace(row, merchant)) return;
    if (row.what_source === "memo" || row.what_source === "split") return;
    Object.assign(row, {
      what,
      include,
      needs_what: false,
      needs_review: false,
      suggested: false,
      remembered: true,
      what_source: "custom",
      status: "custom",
      needs_ai: false,
      can_lookup: false,
      saved_category: category || what,
    });
  });
}

function forgetCategoryOnReport(merchant) {
  report.rows.forEach((row) => {
    if (row.incoming || !samePlace(row, merchant)) return;
    row.remembered = false;
    row.saved_category = "";
    if (row.what_source !== "custom") return;
    Object.assign(row, {
      what: row.merchant || row.what,
      what_source: "place",
      needs_what: true,
      needs_review: true,
      can_lookup: Boolean(row.merchant),
      status: row.kind || "other",
    });
  });
}

function openPlaceDialog(index) {
  const row = report.rows[index];
  if (!row || !row.merchant || row.incoming) return;
  placeIndex = index;
  els.placeTitle.textContent = row.remembered ? "Edit this place" : "Save this place";
  els.placeMerchant.textContent = row.company ? `${row.company} · ${row.merchant}` : row.merchant;
  els.placeCategory.value = row.saved_category || row.category || "";
  els.placeWhat.value = row.needs_what ? "" : row.what;
  els.placeRepay.checked = Boolean(row.include);
  els.placeForget.hidden = !row.remembered;
  showDialog(els.placeDialog);
  (els.placeWhat.value ? els.placeCategory : els.placeWhat).focus();
}

function closePlaceDialog() {
  placeIndex = null;
  hideDialog(els.placeDialog);
}

async function savePlaceFromDialog(event) {
  event.preventDefault();
  if (placeIndex === null) return;
  const row = report.rows[placeIndex];
  const category = els.placeCategory.value.trim();
  const what = els.placeWhat.value.trim();
  const include = els.placeRepay.checked;
  try {
    await apiJson("/api/categories", { merchant: row.merchant, category, what, include });
    applyCategoryToReport(row.merchant, what, include, category);
    closePlaceDialog();
    render();
    showBanner(`Saved “${category || what}” for ${row.company || row.merchant}.`, true);
  } catch (err) {
    fail(err);
  }
}

async function forgetPlaceFromDialog() {
  if (placeIndex === null) return;
  const row = report.rows[placeIndex];
  try {
    await apiJson("/api/categories/forget", { merchant: row.merchant });
    forgetCategoryOnReport(row.merchant);
    closePlaceDialog();
    render();
    showBanner(`Forgot everything saved for ${row.company || row.merchant}.`, true);
  } catch (err) {
    fail(err);
  }
}

/* ------------------------------------------------------------------ split */

const cents = (amount) => Math.round(Number(amount) * 100);
const fromCents = (value) => value / 100;

function parseEuroInput(value) {
  const text = String(value || "").trim().replace(/\s/g, "").replace("€", "").replace(",", ".");
  if (!text) return null;
  const number = Number(text);
  if (!Number.isFinite(number)) return null;
  return Math.round(number * 100) / 100;
}

const formatEuroInput = (amount) => Number(amount).toFixed(2).replace(".", ",");

function updateSplitRemainder(source) {
  if (splitIndex === null) return;
  const field = source === "a" ? els.splitAmountA : els.splitAmountB;
  const other = source === "a" ? els.splitAmountB : els.splitAmountA;
  const parsed = parseEuroInput(field.value);
  if (parsed === null) {
    other.value = formatEuroInput(fromCents(splitTotalCents));
    els.splitSum.textContent = "Type one amount. The rest goes to the other part.";
    return;
  }
  const partCents = cents(parsed);
  const restCents = splitTotalCents - partCents;
  if (partCents <= 0 || restCents <= 0) {
    other.value = "";
    els.splitSum.textContent = "Each part must be more than 0 and less than the full amount.";
    return;
  }
  other.value = formatEuroInput(fromCents(restCents));
  els.splitSum.textContent = `${euro.format(fromCents(partCents))} + ${euro.format(fromCents(restCents))} = ${euro.format(
    fromCents(splitTotalCents)
  )}`;
}

function openSplitDialog(index) {
  const row = report.rows[index];
  if (!row || row.incoming) return;
  const totalCents = cents(row.amount);
  if (totalCents < 2) {
    showBanner("This amount is too small to split.");
    return;
  }
  splitIndex = index;
  splitTotalCents = totalCents;
  const shop = row.company || row.merchant;
  els.splitOriginal.textContent = `${dateFmt.format(new Date(`${row.date}T00:00:00`))} · ${euro.format(row.amount)}${shop ? ` · ${shop}` : ""}`;
  els.splitWhatA.value = row.needs_what ? "" : row.what;
  els.splitWhatB.value = "";
  els.splitAmountA.value = "";
  els.splitAmountB.value = formatEuroInput(row.amount);
  els.splitRepayA.checked = true;
  els.splitRepayB.checked = false;
  els.splitSum.textContent = "Type one amount. The rest goes to the other part.";
  showDialog(els.splitDialog);
  els.splitWhatA.focus();
}

function closeSplitDialog() {
  splitIndex = null;
  hideDialog(els.splitDialog);
}

function splitPartFromRow(row, what, amount, include) {
  return {
    ...row,
    what,
    amount,
    include,
    needs_what: false,
    needs_review: false,
    suggested: false,
    needs_ai: false,
    can_lookup: false,
    what_source: "split",
    status: "split",
    remembered: false,
  };
}

function saveSplitFromDialog(event) {
  event.preventDefault();
  if (splitIndex === null) return;
  const row = report.rows[splitIndex];
  const whatA = els.splitWhatA.value.trim();
  const whatB = els.splitWhatB.value.trim();
  const amountA = parseEuroInput(els.splitAmountA.value);
  const amountB = parseEuroInput(els.splitAmountB.value);
  if (!whatA || !whatB) {
    els.splitSum.textContent = "Name both parts before splitting.";
    return;
  }
  if (amountA === null || amountB === null) {
    els.splitSum.textContent = "Fill in both amounts.";
    return;
  }
  const firstCents = cents(amountA);
  const secondCents = cents(amountB);
  if (firstCents <= 0 || secondCents <= 0 || firstCents + secondCents !== splitTotalCents) {
    els.splitSum.textContent = "The two amounts must add up to the original, and each must be more than 0.";
    return;
  }
  const first = splitPartFromRow(row, whatA, fromCents(firstCents), els.splitRepayA.checked);
  const second = splitPartFromRow(row, whatB, fromCents(secondCents), els.splitRepayB.checked);
  report.rows.splice(splitIndex, 1, first, second);
  closeSplitDialog();
  render();
  showBanner(`Split into “${whatA}” and “${whatB}”.`, true);
}

/* ------------------------------------------------------------------ events */

// A file dropped anywhere on the page should not navigate the browser away.
["dragover", "drop"].forEach((type) =>
  window.addEventListener(type, (event) => {
    if (event.dataTransfer?.types?.includes("Files")) event.preventDefault();
  })
);
els.dropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  els.dropzone.classList.add("dragover");
});
els.dropzone.addEventListener("dragleave", () => els.dropzone.classList.remove("dragover"));
els.dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  els.dropzone.classList.remove("dragover");
  takeFile(event.dataTransfer.files[0]);
});
els.fileInput.addEventListener("change", (event) => {
  takeFile(event.target.files[0]);
  event.target.value = ""; // choosing the same file again still works
});

els.build.addEventListener("click", buildReport);
els.openFile.addEventListener("click", openSpreadsheet);
els.openFolder.addEventListener("click", showFolder);
els.download.addEventListener("click", downloadFile);
els.copyTotal.addEventListener("click", copyTotal);
els.sendParents.addEventListener("click", openSendDialog);
els.sendForm.addEventListener("submit", sendToParents);
els.sendCancel.addEventListener("click", () => hideDialog(els.sendDialog));
els.refreshSent.addEventListener("click", loadSent);
els.sentList.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-withdraw]");
  if (!button) return;
  try {
    await apiJson("/api/portal/withdraw", { id: button.dataset.withdraw });
    if (report) {
      report.rows.forEach((row) => {
        if (row.sent && row.sent.request_id === button.dataset.withdraw) row.sent = null;
      });
      render();
    }
    showBanner("Withdrawn. Those expenses can be sent again.", true);
    loadSent();
  } catch (err) {
    fail(err);
  }
});
els.acceptAll.addEventListener("click", acceptAll);
els.lookupAll.addEventListener("click", () => lookupRows(null));

els.openSettings.addEventListener("click", () => showDialog(els.settings));
els.closeSettings.addEventListener("click", () => hideDialog(els.settings));
els.settingsForm.addEventListener("submit", (event) => {
  event.preventDefault();
  hideDialog(els.settings);
  saveSettings().catch(fail);
});
els.settingName.addEventListener("input", scheduleSaveSettings);
["colorAccent", "colorPaper", "colorInk", "colorSheet"].forEach((key) => els[key].addEventListener("input", scheduleSaveSettings));
$("presets").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-preset]");
  const preset = button && presets[button.dataset.preset];
  if (!preset) return;
  els.colorAccent.value = preset.accent;
  els.colorPaper.value = preset.paper;
  els.colorInk.value = preset.ink;
  els.colorSheet.value = preset.sheet;
  scheduleSaveSettings();
});

async function saveKey(value) {
  try {
    const data = await apiJson("/api/api-key", { key: value });
    claude = data.claude;
    els.apiKey.value = "";
    renderClaude();
    if (report) render();
    showBanner(value ? "Claude key saved on this computer." : "Claude key removed.", true);
  } catch (err) {
    els.keyStatus.textContent = err.message;
  }
}
els.saveKey.addEventListener("click", () => saveKey(els.apiKey.value.trim()));
els.removeKey.addEventListener("click", () => saveKey(""));

els.savePortal.addEventListener("click", async () => {
  try {
    portal = await apiJson("/api/portal", {
      url: els.portalUrl.value.trim(),
      anon_key: els.portalKey.value.trim() || (portal.anon_key_set ? "__keep__" : ""),
      page_url: els.portalPage.value.trim(),
    });
    els.portalKey.value = "";
    renderPortal();
  } catch (err) {
    els.portalStatus.textContent = err.message;
  }
});
els.portalLogin.addEventListener("click", async () => {
  try {
    portal = await apiJson("/api/portal/sign-in", { email: els.portalEmail.value, password: els.portalPassword.value });
    els.portalPassword.value = "";
    renderPortal();
    loadSent();
  } catch (err) {
    els.portalStatus.textContent = err.message;
  }
});
els.portalLogout.addEventListener("click", async () => {
  portal = await apiJson("/api/portal/sign-out", {});
  renderPortal();
  els.sentSection.hidden = true;
});

document.querySelectorAll(".filters button").forEach((button) => {
  button.addEventListener("click", () => {
    filter = button.dataset.filter;
    document.querySelectorAll(".filters button").forEach((item) => item.classList.toggle("active", item === button));
    if (filter === "yes") sortRepayByAmount = true;
    if (report) {
      updateSortControl();
      renderTable();
    }
  });
});
els.sortRepay.addEventListener("click", () => {
  sortRepayByAmount = !sortRepayByAmount;
  if (report) {
    updateSortControl();
    renderTable();
  }
});
els.search.addEventListener("input", () => {
  query = els.search.value.trim().toLowerCase();
  if (report) renderTable();
});

els.rows.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const index = Number(button.dataset.index);
  const row = report.rows[index];
  if (button.classList.contains("place-btn")) openPlaceDialog(index);
  else if (button.classList.contains("split-btn")) openSplitDialog(index);
  else if (button.classList.contains("lookup-btn")) lookupRows([index], row?.status === "ai");
  else if (button.classList.contains("accept-btn") && row) {
    acceptRow(row);
    rerenderKeepingFocus();
  } else if (button.classList.contains("raw-toggle")) {
    const tr = button.closest("tr");
    tr.classList.toggle("open");
    button.setAttribute("aria-expanded", tr.classList.contains("open") ? "true" : "false");
  }
});

els.rows.addEventListener("input", (event) => {
  if (!event.target.classList.contains("what-input")) return;
  const row = report.rows[Number(event.target.dataset.index)];
  if (!row || row.incoming) return;
  row.what = event.target.value;
  row.needs_what = isRaw(row);
  if (!["memo", "split", "custom"].includes(row.what_source)) row.what_source = row.needs_what ? "place" : "typed";
  row.can_lookup = row.needs_what && Boolean(row.merchant);
  row.suggested = false;
  row.needs_review = row.needs_what || row.status === "cash";
  event.target.classList.toggle("placeholder", row.needs_what);
  event.target.classList.remove("suggested");
  event.target.closest("tr").classList.toggle("to-check", row.needs_review);
  renderGlance();
});

// Enter jumps to the next What field: fast typing down the list.
els.rows.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || !event.target.classList.contains("what-input")) return;
  event.preventDefault();
  const inputs = [...els.rows.querySelectorAll(".what-input:not([readonly])")];
  const next = inputs[inputs.indexOf(event.target) + (event.shiftKey ? -1 : 1)];
  if (next) {
    next.focus();
    next.select();
  }
});

els.rows.addEventListener("change", (event) => {
  if (event.target.type !== "checkbox") return;
  const row = report.rows[Number(event.target.dataset.index)];
  if (!row || row.incoming) return;
  row.include = event.target.checked;
  if (row.suggested) acceptRow(row);
  event.target.closest("tr").classList.toggle("included", row.include);
  rerenderKeepingFocus();
});

els.placeForm.addEventListener("submit", savePlaceFromDialog);
els.placeCancel.addEventListener("click", closePlaceDialog);
els.placeForget.addEventListener("click", forgetPlaceFromDialog);
els.placeDialog.addEventListener("cancel", () => (placeIndex = null));
els.splitForm.addEventListener("submit", saveSplitFromDialog);
els.splitCancel.addEventListener("click", closeSplitDialog);
els.splitDialog.addEventListener("cancel", () => (splitIndex = null));
els.splitAmountA.addEventListener("input", () => updateSplitRemainder("a"));
els.splitAmountB.addEventListener("input", () => updateSplitRemainder("b"));

window.addEventListener("beforeunload", (event) => {
  if (report && report.rows.some((row) => row.what_source === "typed")) {
    event.preventDefault();
  }
});

els.accountSignOut.addEventListener("click", () => auth.signOut?.());

window.boekjeAuth
  .then((info) => {
    auth = info || auth;
    if (auth.hosted) els.accountStatus.textContent = `Signed in as ${auth.name || auth.email} (${auth.email}).`;
    return refreshStatus();
  })
  .then(() => {
    els.useAi.checked = Boolean(claude.has_key);
    loadSent();
  })
  .catch(() => {});

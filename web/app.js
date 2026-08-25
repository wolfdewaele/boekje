const euro = new Intl.NumberFormat("nl-BE", { style: "currency", currency: "EUR" });
const dateFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

const els = {
  dropzone: document.getElementById("dropzone"),
  fileInput: document.getElementById("file-input"),
  fileTitle: document.getElementById("file-title"),
  fileMeta: document.getElementById("file-meta"),
  start: document.getElementById("start"),
  end: document.getElementById("end"),
  useAi: document.getElementById("use-ai"),
  build: document.getElementById("build"),
  banner: document.getElementById("banner"),
  empty: document.getElementById("empty"),
  workspace: document.getElementById("workspace"),
  rows: document.getElementById("rows"),
  total: document.getElementById("stat-total"),
  selected: document.getElementById("stat-selected"),
  count: document.getElementById("stat-count"),
  review: document.getElementById("stat-review"),
  incoming: document.getElementById("stat-incoming"),
  outputName: document.getElementById("output-name"),
  outputPath: document.getElementById("output-path"),
  openFile: document.getElementById("open-file"),
  openFolder: document.getElementById("open-folder"),
  download: document.getElementById("download"),
  copyTotal: document.getElementById("copy-total"),
  appTitle: document.getElementById("app-title"),
  openSettings: document.getElementById("open-settings"),
  closeSettings: document.getElementById("close-settings"),
  settings: document.getElementById("settings"),
  settingName: document.getElementById("setting-name"),
  titlePreview: document.getElementById("title-preview"),
  colorAccent: document.getElementById("color-accent"),
  colorPaper: document.getElementById("color-paper"),
  colorInk: document.getElementById("color-ink"),
  colorSheet: document.getElementById("color-sheet"),
  placeDialog: document.getElementById("place-dialog"),
  placeForm: document.getElementById("place-form"),
  placeTitle: document.getElementById("place-dialog-title"),
  placeMerchant: document.getElementById("place-merchant"),
  placeCategory: document.getElementById("place-category"),
  placeWhat: document.getElementById("place-what"),
  placeRepay: document.getElementById("place-repay"),
  placeForget: document.getElementById("place-forget"),
  placeCancel: document.getElementById("place-cancel"),
  splitDialog: document.getElementById("split-dialog"),
  splitForm: document.getElementById("split-form"),
  splitOriginal: document.getElementById("split-original"),
  splitWhatA: document.getElementById("split-what-a"),
  splitAmountA: document.getElementById("split-amount-a"),
  splitRepayA: document.getElementById("split-repay-a"),
  splitWhatB: document.getElementById("split-what-b"),
  splitAmountB: document.getElementById("split-amount-b"),
  splitRepayB: document.getElementById("split-repay-b"),
  splitSum: document.getElementById("split-sum"),
  splitCancel: document.getElementById("split-cancel"),
  sortRepay: document.getElementById("sort-repay"),
  amountHead: document.getElementById("amount-head"),
};

let csvFile = null;
let report = null;
let filter = "all";
let sortRepayByAmount = true;
let lastSaved = null;
let settings = {
  name: "Wolf",
  title: "Wolf's boekje",
  colors: { accent: "#215c45", paper: "#f3eee4", ink: "#1c241c", sheet: "#fffcf7" },
};
let presets = {};
let saveTimer = null;
let placeIndex = null;
let splitIndex = null;
let splitTotalCents = 0;

const STATUS_LABEL = {
  grocery: "Groceries",
  cash: "Cash withdrawal",
  unknown: "Needs you",
  leftover: "Merchant code",
  transfer: "Transfer",
  direct_debit: "Direct debit",
  card: "Card",
  other: "Other",
  custom: "Saved for this place",
  incoming: "Money in",
  split: "Split",
};

function boekjeTitle(name) {
  const cleaned = String(name || "Wolf")
    .trim()
    .replace(/['’]s$/i, "")
    .trim() || "Wolf";
  return `${cleaned}'s boekje`;
}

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
  if (document.activeElement !== els.settingName) {
    els.settingName.value = next.name || "Wolf";
  }
  els.titlePreview.textContent = title;
  els.colorAccent.value = colors.accent || "#215c45";
  els.colorPaper.value = colors.paper || "#f3eee4";
  els.colorInk.value = colors.ink || "#1c241c";
  els.colorSheet.value = colors.sheet || "#fffcf7";
  document.querySelectorAll("#presets button").forEach((button) => {
    const preset = presets[button.dataset.preset];
    button.classList.toggle(
      "active",
      preset &&
        preset.accent === colors.accent &&
        preset.paper === colors.paper &&
        preset.ink === colors.ink &&
        preset.sheet === colors.sheet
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

function previewLocalSettings() {
  const payload = currentSettingsPayload();
  applyTheme({
    name: payload.name,
    title: boekjeTitle(payload.name),
    colors: payload.colors,
  });
}

function scheduleSaveSettings() {
  previewLocalSettings();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    saveSettings().catch((err) => showBanner(err.message || String(err)));
  }, 250);
}

async function saveSettings() {
  const response = await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(currentSettingsPayload()),
  });
  if (!response.ok) throw new Error(await parseError(response));
  const data = await response.json();
  applyTheme(data.settings);
}

function showBanner(message, ok = false) {
  els.banner.hidden = !message;
  els.banner.textContent = message || "";
  els.banner.classList.toggle("ok", ok);
}

function payload() {
  return {
    start: report.start,
    end: report.end,
    rows: report.rows.filter((row) => !row.incoming),
  };
}

function visibleRows() {
  const rows = report.rows.filter((row) => {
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

function updateSortControl() {
  const onRepay = filter === "yes";
  els.sortRepay.hidden = !onRepay;
  els.sortRepay.classList.toggle("active", onRepay && sortRepayByAmount);
  els.sortRepay.setAttribute("aria-pressed", onRepay && sortRepayByAmount ? "true" : "false");
  els.sortRepay.textContent = sortRepayByAmount ? "Highest first" : "By date";
  els.amountHead.textContent = onRepay && sortRepayByAmount ? "Amount ↓" : "Amount";
  els.amountHead.classList.toggle("sorted", onRepay && sortRepayByAmount);
}

function totals() {
  const outgoing = report.rows.filter((row) => !row.incoming);
  const selected = outgoing.filter((row) => row.include);
  const repay = selected.reduce((sum, row) => sum + Number(row.amount), 0);
  const review = outgoing.filter((row) => row.needs_review).length;
  const incoming = report.rows.filter((row) => row.incoming);
  const incomingTotal = incoming.reduce((sum, row) => sum + Number(row.amount), 0);
  return {
    selected: selected.length,
    repay,
    review,
    count: outgoing.length,
    incoming: incoming.length,
    incomingTotal,
  };
}

function renderGlance() {
  const { selected, repay, review, count, incomingTotal } = totals();
  els.total.textContent = euro.format(repay);
  els.selected.textContent = String(selected);
  els.count.textContent = `of ${count}`;
  els.review.textContent = String(review);
  els.incoming.textContent = euro.format(incomingTotal);
}

function renderOutputMeta(pathInfo) {
  const name = `boekje-${report.start}_${report.end}.xlsx`;
  els.outputName.textContent = pathInfo?.filename || name;
  if (pathInfo?.path) {
    els.outputPath.textContent = pathInfo.path;
    lastSaved = pathInfo;
  } else {
    els.outputPath.textContent = "Not saved to disk yet — open or download to write the file.";
  }
}

function renderTable() {
  const rows = visibleRows();
  els.rows.innerHTML = rows
    .map((row) => {
      const idx = report.rows.indexOf(row);
      const label =
        row.what_source === "split"
          ? STATUS_LABEL.split
          : row.saved_category || STATUS_LABEL[row.status] || row.status;
      const placeLabel = row.remembered ? "Edit" : "Save";
      const amountText = row.incoming ? `+${euro.format(row.amount)}` : euro.format(row.amount);
      return `
        <tr data-index="${idx}" class="${row.incoming ? "incoming" : row.include ? "included" : ""}">
          <td>
            <div class="date">${dateFmt.format(new Date(`${row.date}T00:00:00`))}</div>
            <span class="chip ${row.status}">${escapeHtml(label)}</span>
          </td>
          <td>
            <input class="what-input${row.needs_what ? " placeholder" : ""}" data-index="${idx}" value="${escapeAttr(row.what)}" aria-label="What">
            <div class="raw">${escapeHtml(row.description)}</div>
          </td>
          <td class="amount${row.incoming ? " incoming" : ""}">
            <div class="amount-value">${amountText}</div>
            ${
              row.incoming
                ? ""
                : `<button type="button" class="split-btn" data-index="${idx}">Split</button>`
            }
          </td>
          <td class="repay">
            ${
              row.incoming
                ? `<span class="repay-skip">—</span>`
                : `<input type="checkbox" data-index="${idx}" ${row.include ? "checked" : ""} aria-label="Include for repay">`
            }
          </td>
          <td class="place-cell">
            ${
              row.merchant && !row.incoming
                ? `<button type="button" class="place-btn${row.remembered ? " saved" : ""}" data-index="${idx}">${placeLabel}</button>`
                : ""
            }
          </td>
        </tr>`;
    })
    .join("");
}

function render() {
  if (!report) return;
  els.empty.hidden = true;
  els.workspace.hidden = false;
  renderGlance();
  renderOutputMeta(lastSaved);
  updateSortControl();
  renderTable();
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function escapeAttr(value) {
  return escapeHtml(value).replaceAll('"', "&quot;");
}

async function parseError(response) {
  try {
    const data = await response.json();
    return data.detail || response.statusText;
  } catch {
    return response.statusText;
  }
}

function setFile(file) {
  csvFile = file;
  lastSaved = null;
  els.fileTitle.textContent = file.name;
  els.build.disabled = false;
}

async function inspectFile(file) {
  const body = new FormData();
  body.append("file", file);
  const response = await fetch("/api/inspect", { method: "POST", body });
  if (!response.ok) throw new Error(await parseError(response));
  const info = await response.json();
  if (info.start) els.start.value = info.start;
  if (info.end) els.end.value = info.end;
  const range =
    info.start && info.end
      ? `${dateFmt.format(new Date(`${info.start}T00:00:00`))} – ${dateFmt.format(new Date(`${info.end}T00:00:00`))}`
      : "no dates found";
  const incomingBit =
    info.incoming > 0 ? ` · ${info.incoming} incoming` : "";
  els.fileMeta.textContent = `${info.outgoing} outgoing${incomingBit} · ${range}`;
}

async function buildReport() {
  if (!csvFile) return;
  if (!els.start.value || !els.end.value) {
    showBanner("Pick a start and end date.");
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
    body.append("skip_ai", els.useAi.checked ? "false" : "true");
    const response = await fetch("/api/preview", { method: "POST", body });
    if (!response.ok) throw new Error(await parseError(response));
    report = await response.json();
    lastSaved = null;
    render();
    const extra = report.leftover_codes?.length
      ? ` ${report.leftover_codes.length} merchant code(s) still need a human or Claude.`
      : "";
    const incomingBit =
      report.incoming_count > 0 ? ` ${report.incoming_count} money in.` : "";
    showBanner(
      `Ready: ${report.rows.filter((row) => !row.incoming).length} expenses.${incomingBit} ${report.dropped_internal} own-account transfers hidden.${extra}`,
      true
    );
  } catch (err) {
    showBanner(err.message || String(err));
  } finally {
    els.build.disabled = !csvFile;
    els.build.textContent = "Build report";
  }
}

async function exportBlob() {
  const response = await fetch("/api/export", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload()),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return response.blob();
}

async function openSpreadsheet() {
  showBanner("");
  try {
    const response = await fetch("/api/open", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload()),
    });
    if (!response.ok) throw new Error(await parseError(response));
    const info = await response.json();
    renderOutputMeta(info);
    showBanner(`Opened ${info.filename}`, true);
  } catch (err) {
    showBanner(err.message || String(err));
  }
}

async function showFolder() {
  showBanner("");
  try {
    const response = await fetch("/api/open-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload()),
    });
    if (!response.ok) throw new Error(await parseError(response));
    const info = await response.json();
    showBanner(`Opened folder ${info.folder}`, true);
  } catch (err) {
    showBanner(err.message || String(err));
  }
}

async function downloadFile() {
  showBanner("");
  try {
    const blob = await exportBlob();
    const name = `boekje-${report.start}_${report.end}.xlsx`;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    URL.revokeObjectURL(url);
    els.outputName.textContent = name;
    els.outputPath.textContent = "Downloaded to your browser’s download folder.";
    showBanner("Download started.", true);
  } catch (err) {
    showBanner(err.message || String(err));
  }
}

function samePlace(row, merchant) {
  const key = (merchant || "").trim().replace(/\s+/g, " ").toUpperCase();
  if (!key) return false;
  const rowKey = (row.place_key || row.merchant || "").trim().replace(/\s+/g, " ").toUpperCase();
  return rowKey === key || (key.length >= 8 && (rowKey.startsWith(key) || key.startsWith(rowKey)));
}

function applyCategoryToReport(merchant, what, include, category) {
  report.rows.forEach((row) => {
    if (row.incoming) return;
    if (!samePlace(row, merchant)) return;
    if (row.what_source === "memo" || row.what_source === "split") return;
    row.what = what;
    row.include = include;
    row.needs_what = false;
    row.needs_review = false;
    row.remembered = true;
    row.what_source = "custom";
    row.status = "custom";
    row.needs_ai = false;
    row.saved_category = category || what;
  });
}

function forgetCategoryOnReport(merchant) {
  report.rows.forEach((row) => {
    if (row.incoming) return;
    if (!samePlace(row, merchant)) return;
    row.remembered = false;
    row.saved_category = "";
    if (row.what_source !== "custom") return;
    row.what = row.merchant || row.what;
    row.what_source = "place";
    row.needs_what = true;
    row.needs_review = true;
    row.status = row.kind || "other";
  });
}

function openPlaceDialog(index) {
  const row = report.rows[index];
  if (!row || !row.merchant || row.incoming) return;
  placeIndex = index;
  els.placeTitle.textContent = row.remembered ? "Edit this place" : "Save this place";
  els.placeMerchant.textContent = row.merchant;
  els.placeCategory.value = row.saved_category || "";
  els.placeWhat.value = row.needs_what ? "" : row.what;
  els.placeRepay.checked = Boolean(row.include);
  els.placeForget.hidden = !row.remembered;
  if (typeof els.placeDialog.showModal === "function") {
    els.placeDialog.showModal();
  } else {
    els.placeDialog.hidden = false;
  }
  els.placeCategory.focus();
}

function closePlaceDialog() {
  placeIndex = null;
  if (typeof els.placeDialog.close === "function" && els.placeDialog.open) {
    els.placeDialog.close();
  } else {
    els.placeDialog.hidden = true;
  }
}

async function savePlaceFromDialog(event) {
  event.preventDefault();
  if (placeIndex === null) return;
  const row = report.rows[placeIndex];
  const category = els.placeCategory.value.trim();
  const what = els.placeWhat.value.trim();
  const include = els.placeRepay.checked;
  showBanner("");
  try {
    const response = await fetch("/api/categories", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        merchant: row.merchant,
        category,
        what,
        include,
      }),
    });
    if (!response.ok) throw new Error(await parseError(response));
    applyCategoryToReport(row.merchant, what, include, category);
    lastSaved = null;
    closePlaceDialog();
    render();
    showBanner(`Saved “${category || what}” for ${row.merchant}.`, true);
  } catch (err) {
    showBanner(err.message || String(err));
  }
}

async function forgetPlaceFromDialog() {
  if (placeIndex === null) return;
  const row = report.rows[placeIndex];
  showBanner("");
  try {
    const response = await fetch("/api/categories/forget", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ merchant: row.merchant }),
    });
    if (!response.ok) throw new Error(await parseError(response));
    forgetCategoryOnReport(row.merchant);
    lastSaved = null;
    closePlaceDialog();
    render();
    showBanner(`Forgot the saved category for ${row.merchant}.`, true);
  } catch (err) {
    showBanner(err.message || String(err));
  }
}

function cents(amount) {
  return Math.round(Number(amount) * 100);
}

function fromCents(value) {
  return value / 100;
}

function parseEuroInput(value) {
  const text = String(value || "")
    .trim()
    .replace(/\s/g, "")
    .replace(",", ".");
  if (!text) return null;
  const number = Number(text);
  if (!Number.isFinite(number)) return null;
  return Math.round(number * 100) / 100;
}

function formatEuroInput(amount) {
  return Number(amount).toFixed(2).replace(".", ",");
}

function showDialog(dialog) {
  if (typeof dialog.showModal === "function") {
    dialog.showModal();
  } else {
    dialog.hidden = false;
  }
}

function hideDialog(dialog) {
  if (typeof dialog.close === "function" && dialog.open) {
    dialog.close();
  } else {
    dialog.hidden = true;
  }
}

function updateSplitRemainder(source) {
  if (splitIndex === null) return;
  const field = source === "a" ? els.splitAmountA : els.splitAmountB;
  const other = source === "a" ? els.splitAmountB : els.splitAmountA;
  const parsed = parseEuroInput(field.value);
  if (parsed === null) {
    other.value = formatEuroInput(fromCents(splitTotalCents));
    els.splitSum.textContent = "Type the first amount. The rest goes to the other part.";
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
  els.splitSum.textContent = `${euro.format(fromCents(partCents))} + ${euro.format(fromCents(restCents))} = ${euro.format(fromCents(splitTotalCents))}`;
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
  const shop = row.merchant ? ` · ${row.merchant}` : "";
  els.splitOriginal.textContent = `${dateFmt.format(new Date(`${row.date}T00:00:00`))} · ${euro.format(row.amount)}${shop}`;
  els.splitWhatA.value = row.needs_what ? "" : row.what;
  els.splitWhatB.value = "";
  els.splitAmountA.value = "";
  els.splitAmountB.value = formatEuroInput(row.amount);
  els.splitRepayA.checked = true;
  els.splitRepayB.checked = false;
  els.splitSum.textContent = "Type the first amount. The rest goes to the other part.";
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
    needs_ai: false,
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
    showBanner("Name both parts before splitting.");
    return;
  }
  if (amountA === null || amountB === null) {
    showBanner("Fill in both amounts.");
    return;
  }
  const firstCents = cents(amountA);
  const secondCents = cents(amountB);
  if (firstCents <= 0 || secondCents <= 0 || firstCents + secondCents !== splitTotalCents) {
    showBanner("The two amounts must add up to the original, and each must be more than 0.");
    return;
  }
  const first = splitPartFromRow(row, whatA, fromCents(firstCents), els.splitRepayA.checked);
  const second = splitPartFromRow(row, whatB, fromCents(secondCents), els.splitRepayB.checked);
  report.rows.splice(splitIndex, 1, first, second);
  lastSaved = null;
  closeSplitDialog();
  render();
  showBanner(`Split into “${whatA}” and “${whatB}”.`, true);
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

els.dropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  els.dropzone.classList.add("dragover");
});
els.dropzone.addEventListener("dragleave", () => els.dropzone.classList.remove("dragover"));
els.dropzone.addEventListener("drop", async (event) => {
  event.preventDefault();
  els.dropzone.classList.remove("dragover");
  const file = event.dataTransfer.files[0];
  if (!file) return;
  setFile(file);
  try {
    await inspectFile(file);
    showBanner("");
  } catch (err) {
    showBanner(err.message || String(err));
  }
});
els.fileInput.addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  setFile(file);
  try {
    await inspectFile(file);
    showBanner("");
  } catch (err) {
    showBanner(err.message || String(err));
  }
});

els.build.addEventListener("click", buildReport);
els.openFile.addEventListener("click", openSpreadsheet);
els.openFolder.addEventListener("click", showFolder);
els.download.addEventListener("click", downloadFile);
els.copyTotal.addEventListener("click", copyTotal);
els.openSettings.addEventListener("click", () => {
  els.settings.hidden = !els.settings.hidden;
});
els.closeSettings.addEventListener("click", () => {
  els.settings.hidden = true;
  saveSettings().catch((err) => showBanner(err.message || String(err)));
});
els.settingName.addEventListener("input", scheduleSaveSettings);
["colorAccent", "colorPaper", "colorInk", "colorSheet"].forEach((key) => {
  els[key].addEventListener("input", scheduleSaveSettings);
});
document.getElementById("presets").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-preset]");
  if (!button) return;
  const preset = presets[button.dataset.preset];
  if (!preset) return;
  els.colorAccent.value = preset.accent;
  els.colorPaper.value = preset.paper;
  els.colorInk.value = preset.ink;
  els.colorSheet.value = preset.sheet;
  scheduleSaveSettings();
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

els.rows.addEventListener("click", (event) => {
  const placeBtn = event.target.closest("button.place-btn");
  if (placeBtn) {
    event.preventDefault();
    openPlaceDialog(Number(placeBtn.dataset.index));
    return;
  }
  const splitBtn = event.target.closest("button.split-btn");
  if (splitBtn) {
    event.preventDefault();
    openSplitDialog(Number(splitBtn.dataset.index));
    return;
  }
  const row = event.target.closest("tr");
  if (!row || event.target.closest("input, button")) return;
  row.classList.toggle("open");
});

els.placeForm.addEventListener("submit", savePlaceFromDialog);
els.placeCancel.addEventListener("click", closePlaceDialog);
els.placeForget.addEventListener("click", forgetPlaceFromDialog);
els.placeDialog.addEventListener("cancel", () => {
  placeIndex = null;
});
els.splitForm.addEventListener("submit", saveSplitFromDialog);
els.splitCancel.addEventListener("click", closeSplitDialog);
els.splitDialog.addEventListener("cancel", () => {
  splitIndex = null;
});
els.splitAmountA.addEventListener("input", () => updateSplitRemainder("a"));
els.splitAmountB.addEventListener("input", () => updateSplitRemainder("b"));

els.rows.addEventListener("input", (event) => {
  const index = event.target.dataset.index;
  if (index === undefined || !event.target.classList.contains("what-input")) return;
  const row = report.rows[Number(index)];
  row.what = event.target.value;
  const typed = event.target.value.trim();
  const place = (row.merchant || "").trim();
  row.needs_what = typed === "" || typed.toUpperCase() === place.toUpperCase();
  event.target.classList.toggle("placeholder", row.needs_what);
});

els.rows.addEventListener("change", (event) => {
  if (event.target.type !== "checkbox") return;
  const index = Number(event.target.dataset.index);
  const row = report.rows[index];
  if (!row || row.incoming) return;
  row.include = event.target.checked;
  lastSaved = null;
  renderGlance();
  event.target.closest("tr").classList.toggle("included", event.target.checked);
});

fetch("/api/status")
  .then((response) => response.json())
  .then((info) => {
    els.useAi.checked = Boolean(info.has_api_key);
    if (info.presets) presets = info.presets;
    if (info.settings) applyTheme(info.settings);
  })
  .catch(() => {});

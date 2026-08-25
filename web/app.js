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
  internal: document.getElementById("stat-internal"),
  outputName: document.getElementById("output-name"),
  outputPath: document.getElementById("output-path"),
  openFile: document.getElementById("open-file"),
  openFolder: document.getElementById("open-folder"),
  download: document.getElementById("download"),
  copyTotal: document.getElementById("copy-total"),
};

let csvFile = null;
let report = null;
let filter = "all";
let lastSaved = null;

const STATUS_LABEL = {
  grocery: "Groceries",
  cash: "Cash withdrawal",
  unknown: "Needs you",
  leftover: "Merchant code",
  transfer: "Transfer",
  direct_debit: "Direct debit",
  card: "Card",
  other: "Other",
};

function showBanner(message, ok = false) {
  els.banner.hidden = !message;
  els.banner.textContent = message || "";
  els.banner.classList.toggle("ok", ok);
}

function payload() {
  return {
    start: report.start,
    end: report.end,
    rows: report.rows,
  };
}

function visibleRows() {
  return report.rows.filter((row) => {
    if (filter === "yes") return row.include;
    if (filter === "no") return !row.include;
    if (filter === "review") return row.needs_review;
    return true;
  });
}

function totals() {
  const selected = report.rows.filter((row) => row.include);
  const repay = selected.reduce((sum, row) => sum + Number(row.amount), 0);
  const review = report.rows.filter((row) => row.needs_review).length;
  return { selected: selected.length, repay, review, count: report.rows.length };
}

function renderGlance() {
  const { selected, repay, review, count } = totals();
  els.total.textContent = euro.format(repay);
  els.selected.textContent = String(selected);
  els.count.textContent = `of ${count}`;
  els.review.textContent = String(review);
  els.internal.textContent = String(report.dropped_internal);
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
      const label = STATUS_LABEL[row.status] || row.status;
      return `
        <tr data-index="${idx}" class="${row.include ? "included" : ""}">
          <td>
            <div class="date">${dateFmt.format(new Date(`${row.date}T00:00:00`))}</div>
            <span class="chip ${row.status}">${label}</span>
          </td>
          <td>
            <input class="what-input" data-index="${idx}" value="${escapeAttr(row.what)}" aria-label="What">
            <div class="raw">${escapeHtml(row.description)}</div>
          </td>
          <td class="amount">${euro.format(row.amount)}</td>
          <td class="repay">
            <input type="checkbox" data-index="${idx}" ${row.include ? "checked" : ""} aria-label="Include for repay">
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
      : "no outgoing dates found";
  els.fileMeta.textContent = `${info.outgoing} outgoing payments · ${range}`;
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
    showBanner(
      `Ready: ${report.count} rows. ${report.dropped_internal} own-account transfers hidden.${extra}`,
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

document.querySelectorAll(".filters button").forEach((button) => {
  button.addEventListener("click", () => {
    filter = button.dataset.filter;
    document.querySelectorAll(".filters button").forEach((item) => item.classList.toggle("active", item === button));
    if (report) renderTable();
  });
});

els.rows.addEventListener("click", (event) => {
  const row = event.target.closest("tr");
  if (!row || event.target.closest("input")) return;
  row.classList.toggle("open");
});

els.rows.addEventListener("input", (event) => {
  const index = event.target.dataset.index;
  if (index === undefined || !event.target.classList.contains("what-input")) return;
  report.rows[Number(index)].what = event.target.value;
});

els.rows.addEventListener("change", (event) => {
  if (event.target.type !== "checkbox") return;
  const index = Number(event.target.dataset.index);
  report.rows[index].include = event.target.checked;
  lastSaved = null;
  renderGlance();
  event.target.closest("tr").classList.toggle("included", event.target.checked);
});

fetch("/api/status")
  .then((response) => response.json())
  .then((info) => {
    els.useAi.checked = Boolean(info.has_api_key);
  })
  .catch(() => {});

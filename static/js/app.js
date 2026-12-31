import { api, ApiError } from "./api.js";
import { newSession, store, uid } from "./store.js";
import {
  documentItemHTML,
  emptyChatHTML,
  escapeHtml,
  formatBytes,
  formatRelativeTime,
  historyItemHTML,
  hydrateIcons,
  icon,
  messageHTML,
  truncate,
} from "./components.js";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

const DEFAULT_MODEL_LABEL = "Qwen 3.5 4B";
const DEFAULT_TOP_K = 6;
const MAX_UPLOAD_BYTES = 40 * 1024 * 1024;
const MAX_SELECTED = 12;
const ZOOM_MIN = 0.5;
const ZOOM_MAX = 2.5;
const ZOOM_STEP = 0.15;

const el = {
  sidebar: $("#sidebar"),
  sidebarScrim: $("#sidebarScrim"),
  sidebarResizer: $("#sidebarResizer"),
  menuBtn: $("#menuBtn"),
  newChatBtn: $("#newChatBtn"),
  navDocuments: $("#navDocuments"),
  navHistory: $("#navHistory"),
  navSettings: $("#navSettings"),
  uploadBtn: $("#uploadBtn"),
  pdfEmptyUploadBtn: $("#pdfEmptyUploadBtn"),
  docList: $("#docList"),
  docCount: $("#docCount"),
  sidebarModelCard: $("#sidebarModelCard"),
  sidebarModelName: $("#sidebarModelName"),
  sidebarModelDot: $("#sidebarModelDot"),

  headerDocName: $("#headerDocName"),
  headerDocStatus: $("#headerDocStatus"),
  headerAiStatus: $("#headerAiStatus"),
  headerAiText: $("#headerAiText"),
  headerAiDot: $("#headerAiDot"),
  settingsBtn: $("#settingsBtn"),

  pdfPanel: $("#pdfPanel"),
  pdfScrim: $("#pdfScrim"),
  closePdfBtn: $("#closePdfBtn"),
  pdfDocSwitcher: $("#pdfDocSwitcher"),
  pdfFilename: $("#pdfFilename"),
  pdfMeta: $("#pdfMeta"),
  fullscreenBtn: $("#fullscreenBtn"),
  prevPageBtn: $("#prevPageBtn"),
  nextPageBtn: $("#nextPageBtn"),
  pageInput: $("#pageInput"),
  pageTotal: $("#pageTotal"),
  zoomOutBtn: $("#zoomOutBtn"),
  zoomInBtn: $("#zoomInBtn"),
  zoomLabel: $("#zoomLabel"),
  fitBtn: $("#fitBtn"),
  pdfSearchInput: $("#pdfSearchInput"),
  searchCount: $("#searchCount"),
  prevMatchBtn: $("#prevMatchBtn"),
  nextMatchBtn: $("#nextMatchBtn"),
  pdfScroll: $("#pdfScroll"),
  pdfEmpty: $("#pdfEmpty"),
  pdfPageWrap: $("#pdfPageWrap"),
  pdfLoading: $("#pdfLoading"),
  pdfError: $("#pdfError"),
  pdfErrorText: $("#pdfErrorText"),
  pdfPageImage: $("#pdfPageImage"),
  pdfPageBadge: $("#pdfPageBadge"),

  chatPanel: $("#chatPanel"),
  chatMessages: $("#chatMessages"),
  clearChatBtn: $("#clearChatBtn"),
  viewDocBtn: $("#viewDocBtn"),
  chatInput: $("#chatInput"),
  sendBtn: $("#sendBtn"),
  composerShell: $("#composerShell"),
  composerHint: $("#composerHint"),
  chatContext: $("#chatContext"),
  chatModelLabel: $("#chatModelLabel"),
  chatModelDot: $("#chatModelDot"),

  modalRoot: $("#modalRoot"),
  toastRoot: $("#toastRoot"),
};

const state = {
  docs: [],
  selectedDocIds: [],
  activeDocId: null,
  drawerOpen: false,
  sessionId: null,
  messages: [],
  chatBusy: false,
  health: null,
  healthBusy: false,
  healthChecked: false,
  prefs: store.loadPrefs(),
  modal: null,
  pdf: {
    page: 1,
    total: 0,
    zoom: 1,
    query: "",
    matches: [],
    matchIndex: -1,
    searchBusy: false,
    searchTruncated: false,
    searchToken: 0,
    requestId: 0,
    pageWidth: 595,
    pageHeight: 842,
    didAutoFit: false,
  },
  searchTimer: null,
};

/* --------------------------------------------------------------------------
   Helpers
   -------------------------------------------------------------------------- */

function docById(id) {
  return state.docs.find((doc) => doc.id === id) || null;
}

function selectedDocs() {
  return state.selectedDocIds.map(docById).filter(Boolean);
}

function selectionKey(ids = state.selectedDocIds) {
  return [...ids].sort().join("|");
}

function sameSelection(session) {
  if (!session) return false;
  const ids = Array.isArray(session.documentIds)
    ? session.documentIds
    : session.documentId
      ? [session.documentId]
      : [];
  return selectionKey() === selectionKey(ids);
}

function modelLabel() {
  return state.health?.model_label || DEFAULT_MODEL_LABEL;
}

function savePrefs() {
  store.savePrefs({
    ...state.prefs,
    selectedDocIds: [...state.selectedDocIds],
    activeDocId: state.activeDocId,
  });
}

function toast(message, type = "info", timeout = 4200) {
  if (!el.toastRoot) return;
  while (el.toastRoot.children.length >= 3) {
    el.toastRoot.firstElementChild?.remove();
  }
  const node = document.createElement("div");
  node.className = `toast is-${type}`;
  const iconName = type === "success" ? "check" : type === "error" ? "alert" : "sparkles";
  node.innerHTML = `${icon(iconName)}<span>${escapeHtml(message)}</span>`;
  el.toastRoot.appendChild(node);
  window.setTimeout(() => {
    node.classList.add("is-leaving");
    window.setTimeout(() => node.remove(), 200);
  }, timeout);
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const copied = document.execCommand("copy");
      area.remove();
      return copied;
    } catch {
      return false;
    }
  }
}

function setStatusChip(chip, text, variant) {
  if (!chip) return;
  chip.textContent = text;
  chip.className = `status-chip ${variant || "is-idle"}`;
}

function setDot(dot, variant = "") {
  if (!dot) return;
  dot.className = `status-dot ${variant}`.trim();
}

function updateRangeFill(input) {
  if (!input) return;
  const min = Number(input.min) || 0;
  const max = Number(input.max) || 100;
  const value = Number(input.value) || 0;
  const percent = ((value - min) / Math.max(1, max - min)) * 100;
  input.style.background = `linear-gradient(90deg, var(--purple) ${percent}%, rgba(148, 163, 184, 0.15) ${percent}%)`;
}

/* --------------------------------------------------------------------------
   Sessions (one per selection of documents)
   -------------------------------------------------------------------------- */

function sanitizeMessages(messages) {
  return (Array.isArray(messages) ? messages : []).map((message) => {
    const next = { ...message, id: message.id || uid() };
    if (next.status === "thinking") {
      return {
        ...next,
        status: "done",
        error: true,
        sources: null,
        content: "The response was interrupted. Try asking again.",
      };
    }
    return next;
  });
}

function loadSessionForSelection() {
  const key = selectionKey();
  const sessionId = key ? state.prefs.activeSessionByDoc?.[key] : null;
  const session = sessionId ? store.getSession(sessionId) : null;
  if (session && sameSelection(session)) {
    state.sessionId = session.id;
    state.messages = sanitizeMessages(session.messages);
    session.messages = state.messages;
    store.saveSession(session);
  } else {
    state.sessionId = null;
    state.messages = [];
  }
}

function ensureSession() {
  if (state.sessionId) {
    const existing = store.getSession(state.sessionId);
    if (existing && sameSelection(existing)) return existing;
  }
  const session = newSession(state.selectedDocIds[0] || "workspace");
  session.documentIds = [...state.selectedDocIds];
  session.documentId = state.selectedDocIds[0] || null;
  state.sessionId = session.id;
  state.messages = [];
  const key = selectionKey();
  if (key) state.prefs.activeSessionByDoc[key] = session.id;
  savePrefs();
  store.saveSession(session);
  return session;
}

function persistSession() {
  if (!state.sessionId) return;
  const now = new Date().toISOString();
  const existing = store.getSession(state.sessionId) || {
    id: state.sessionId,
    title: "",
    messages: [],
    createdAt: now,
  };
  existing.documentIds = [...state.selectedDocIds];
  existing.documentId = state.selectedDocIds[0] || null;
  existing.messages = state.messages;
  existing.updatedAt = now;
  if (!existing.title) {
    const firstQuestion = state.messages.find(
      (message) => message.role === "user" && message.content
    );
    if (firstQuestion) existing.title = truncate(firstQuestion.content, 58);
  }
  store.saveSession(existing);
}

function forgetCurrentSession() {
  if (!state.sessionId) return;
  const key = selectionKey();
  if (key) delete state.prefs.activeSessionByDoc[key];
  state.sessionId = null;
  state.messages = [];
  savePrefs();
}

function lastAssistantIndex() {
  for (let index = state.messages.length - 1; index >= 0; index -= 1) {
    const message = state.messages[index];
    if (message.role === "assistant" && message.status !== "thinking") return index;
  }
  return -1;
}

function previousUserQuestion(messageIndex) {
  for (let index = messageIndex - 1; index >= 0; index -= 1) {
    if (state.messages[index].role === "user") return state.messages[index].content;
  }
  return null;
}

/* --------------------------------------------------------------------------
   Layout & sidebar
   -------------------------------------------------------------------------- */

function applyLayout() {
  if (window.innerWidth <= 860) {
    document.documentElement.style.removeProperty("--sidebar-width");
    return;
  }
  const sidebar = Number(state.prefs.layout?.sidebar);
  if (Number.isFinite(sidebar) && sidebar > 0) {
    document.documentElement.style.setProperty(
      "--sidebar-width",
      `${clamp(sidebar, 220, 390)}px`
    );
  }
}

function setupSidebarResizer() {
  const handle = el.sidebarResizer;
  if (!handle) return;
  handle.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const current = el.sidebar.getBoundingClientRect().width;
    const width = clamp(current + (event.key === "ArrowRight" ? 16 : -16), 220, 390);
    document.documentElement.style.setProperty("--sidebar-width", `${width}px`);
    handle.setAttribute("aria-valuenow", String(Math.round(width)));
    state.prefs.layout = { sidebar: Math.round(width) };
    savePrefs();
  });
  handle.addEventListener("pointerdown", (event) => {
    if (window.innerWidth <= 860) return;
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = el.sidebar.getBoundingClientRect().width;
    handle.setPointerCapture(event.pointerId);
    handle.classList.add("is-dragging");
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    function onMove(moveEvent) {
      const width = clamp(startWidth + moveEvent.clientX - startX, 220, 390);
      document.documentElement.style.setProperty("--sidebar-width", `${width}px`);
    }
    function finish() {
      handle.removeEventListener("pointermove", onMove);
      handle.removeEventListener("pointerup", finish);
      handle.removeEventListener("pointercancel", finish);
      handle.classList.remove("is-dragging");
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      state.prefs.layout = { sidebar: Math.round(el.sidebar.getBoundingClientRect().width) };
      savePrefs();
    }
    handle.addEventListener("pointermove", onMove);
    handle.addEventListener("pointerup", finish);
    handle.addEventListener("pointercancel", finish);
  });
}

function openSidebar() {
  el.sidebar.classList.add("is-open");
  el.sidebarScrim.hidden = false;
}

function closeSidebar() {
  el.sidebar.classList.remove("is-open");
  el.sidebarScrim.hidden = true;
}

/* --------------------------------------------------------------------------
   AI status
   -------------------------------------------------------------------------- */

function updateAIStatus() {
  const health = state.health;
  const ollama = health?.ollama;
  const label = modelLabel();
  const checking = !state.healthChecked;
  let variant = "is-offline";
  let text = "AI status unavailable";
  let pillClass = "is-offline";

  if (checking && !health) {
    variant = "is-checking";
    text = "Checking local AI…";
    pillClass = "is-checking";
  } else if (health && ollama?.reachable && ollama?.model_available) {
    variant = "is-online";
    pillClass = "is-online";
    text = `${label} online`;
  } else if (health && ollama?.reachable) {
    variant = "is-warning";
    pillClass = "is-warning";
    text = `${label} not installed`;
  } else if (health && !ollama?.reachable) {
    text = "Ollama offline";
  }

  el.sidebarModelName.textContent = label;
  el.chatModelLabel.textContent = label;
  el.headerAiText.textContent = text;
  el.headerAiStatus.className = `ai-pill ${pillClass}`;
  el.headerAiStatus.title =
    checking && !health
      ? "Checking whether Ollama is running…"
      : health
        ? `Ollama: ${health.ollama_url} · model: ${health.model}`
        : "Local AI status unavailable";

  setDot(el.sidebarModelDot, variant);
  setDot(el.headerAiDot, variant);
  setDot(el.chatModelDot, variant);

  const connectionDot = $("#settingsConnDot");
  const connectionText = $("#settingsConnText");
  if (connectionDot && connectionText) {
    setDot(connectionDot, variant);
    connectionText.innerHTML = health
      ? `<strong>${escapeHtml(text)}</strong> · ${escapeHtml(health.ollama_url || "")}`
      : checking
        ? "<strong>Checking local AI…</strong>"
        : "<strong>AI status unavailable</strong>";
  }
}

async function refreshHealth({ silent = true } = {}) {
  if (state.healthBusy) return;
  state.healthBusy = true;
  try {
    state.health = await api.health();
  } catch {
    state.health = null;
    if (!silent) throw new Error("Could not reach the DocuMind server.");
  } finally {
    state.healthBusy = false;
    state.healthChecked = true;
    updateAIStatus();
  }
}

/* --------------------------------------------------------------------------
   Document selection & UI
   -------------------------------------------------------------------------- */

function renderDocList() {
  el.docCount.textContent = String(state.docs.length);
  if (!state.docs.length) {
    el.docList.innerHTML = `<div class="document-list-empty">${icon("file")}<p>No documents yet</p></div>`;
    return;
  }
  el.docList.innerHTML = state.docs
    .map((doc) =>
      documentItemHTML(
        doc,
        state.selectedDocIds.includes(doc.id),
        state.activeDocId === doc.id && state.drawerOpen
      )
    )
    .join("");
  hydrateIcons(el.docList);
}

function renderPdfDocSwitcher() {
  if (!el.pdfDocSwitcher) return;
  const docs = selectedDocs();
  el.pdfDocSwitcher.innerHTML = docs
    .map(
      (doc) =>
        `<button type="button" class="pdf-doc-chip${
          doc.id === state.activeDocId ? " is-active" : ""
        }" data-view-doc-id="${escapeHtml(doc.id)}" title="${escapeHtml(doc.filename)}">
          ${icon("pdf")}<span>${escapeHtml(doc.filename)}</span>
        </button>`
    )
    .join("");
}

function updateDocumentUI() {
  const docs = selectedDocs();
  const count = docs.length;
  const viewerDoc = docById(state.activeDocId);
  const hasViewerDoc = Boolean(viewerDoc);
  const indexed = docs.length > 0 && docs.every((doc) => doc.status === "indexed");

  el.headerDocName.textContent = count
    ? `${count} document${count === 1 ? "" : "s"} selected`
    : "No documents selected";
  el.headerDocName.title = docs.map((doc) => doc.filename).join("\n");
  if (!count) setStatusChip(el.headerDocStatus, "Idle", "is-idle");
  else if (indexed) setStatusChip(el.headerDocStatus, `${count} ready`, "is-indexed");
  else setStatusChip(el.headerDocStatus, "Needs indexing", "is-warning");

  el.pdfFilename.textContent = viewerDoc?.filename || "No document selected";
  el.pdfMeta.textContent = viewerDoc
    ? `${viewerDoc.pages || 0} ${viewerDoc.pages === 1 ? "page" : "pages"} · ${
        viewerDoc.chunks || 0
      } chunks · ${formatBytes(viewerDoc.size)}${
        viewerDoc.pdf_available === false ? " · preview unavailable" : ""
      }`
    : "Select a document and choose View document";

  el.pdfEmpty.hidden = hasViewerDoc;
  el.pdfPageWrap.hidden = !hasViewerDoc;
  el.chatContext.textContent = count
    ? count === 1
      ? truncate(docs[0].filename, 44)
      : `${count} documents selected`
    : "No documents selected";
  el.viewDocBtn.disabled = !hasViewerDoc;
  el.viewDocBtn.title = hasViewerDoc
    ? `View ${viewerDoc.filename}`
    : "Select a document first";

  const disabled = !hasViewerDoc;
  [el.prevPageBtn, el.nextPageBtn, el.zoomOutBtn, el.zoomInBtn, el.fitBtn].forEach(
    (button) => {
      button.disabled = disabled;
    }
  );
  el.pageInput.disabled = disabled;
  el.pdfSearchInput.disabled = disabled || viewerDoc?.pdf_available === false;
  el.fullscreenBtn.disabled = disabled;
  el.pdfSearchInput.placeholder = disabled ? "Open a document to search" : "Search document";

  if (!disabled) {
    el.pageTotal.textContent = String(state.pdf.total || viewerDoc.pages || 0);
    el.pageInput.max = String(state.pdf.total || viewerDoc.pages || 1);
  } else {
    el.pageTotal.textContent = "0";
    el.pageInput.value = "1";
  }

  updatePageControls();
  updateSearchUI();
  renderDocList();
  renderPdfDocSwitcher();
  updateComposer();
}

function updatePageControls() {
  const doc = docById(state.activeDocId);
  const total = state.pdf.total || doc?.pages || 0;
  el.pageInput.value = String(state.pdf.page || 1);
  el.pageInput.max = String(Math.max(1, total));
  el.pageTotal.textContent = String(total || 0);
  el.prevPageBtn.disabled = !doc || state.pdf.page <= 1;
  el.nextPageBtn.disabled = !doc || !total || state.pdf.page >= total;
  el.zoomOutBtn.disabled = !doc || state.pdf.zoom <= ZOOM_MIN + 0.001;
  el.zoomInBtn.disabled = !doc || state.pdf.zoom >= ZOOM_MAX - 0.001;
  el.fitBtn.disabled = !doc;
  el.zoomLabel.textContent = `${Math.round(state.pdf.zoom * 100)}%`;
}

function applySelection(ids, { sessionId = null, keepDrawer = true } = {}) {
  const valid = [...new Set(ids)].filter((id) => docById(id)).slice(0, MAX_SELECTED);
  const changed = selectionKey(valid) !== selectionKey();
  if (changed) persistSession();
  state.selectedDocIds = valid;

  if (!valid.includes(state.activeDocId)) {
    state.activeDocId = valid[0] || null;
  }

  if (sessionId) {
    const session = store.getSession(sessionId);
    if (session && sameSelection(session)) {
      state.sessionId = session.id;
      state.messages = sanitizeMessages(session.messages);
      state.prefs.activeSessionByDoc[selectionKey()] = session.id;
      session.messages = state.messages;
      store.saveSession(session);
    }
  } else if (changed || !state.sessionId) {
    loadSessionForSelection();
  }

  if (!keepDrawer && state.drawerOpen && !state.activeDocId) closePdfDrawer();
  savePrefs();
  resetPdfState();
  updateDocumentUI();
  renderChat();
  updateComposer();
  if (state.drawerOpen && state.activeDocId) loadPdfPage(1);
}

function toggleDocumentSelection(documentId) {
  if (!docById(documentId)) return;
  const selected = state.selectedDocIds.includes(documentId);
  if (!selected && state.selectedDocIds.length >= MAX_SELECTED) {
    toast(`You can select up to ${MAX_SELECTED} documents.`, "error");
    return;
  }
  const ids = selected
    ? state.selectedDocIds.filter((id) => id !== documentId)
    : [...state.selectedDocIds, documentId];
  if (!ids.length) {
    toast("Keep at least one document selected for chat.", "info");
    return;
  }
  applySelection(ids, { keepDrawer: true });
}

async function refreshDocuments({ selectId = null } = {}) {
  const payload = await api.documents();
  state.docs = Array.isArray(payload.documents) ? payload.documents : [];

  let ids = (state.prefs.selectedDocIds || []).filter((id) => docById(id));
  if (selectId && docById(selectId) && !ids.includes(selectId)) ids.push(selectId);
  if (!ids.length && state.docs.length) ids = state.docs.map((doc) => doc.id);
  ids = ids.slice(0, MAX_SELECTED);

  const preferred = selectId || state.prefs.activeDocId;
  state.activeDocId =
    docById(preferred) && ids.includes(preferred)
      ? preferred
      : docById(state.activeDocId) && ids.includes(state.activeDocId)
        ? state.activeDocId
        : ids[0] || null;

  applySelection(ids);
  if (selectId && docById(selectId)) {
    // Keep the viewer on the document the user just added, but do not open it.
    state.activeDocId = selectId;
    savePrefs();
    updateDocumentUI();
  }
}

/* --------------------------------------------------------------------------
   PDF drawer & viewer
   -------------------------------------------------------------------------- */

function openPdfDrawer(documentId = null, page = 1) {
  const id = documentId || state.activeDocId || state.selectedDocIds[0];
  const doc = docById(id);
  if (!doc) {
    toast("Select a document first.", "info");
    return;
  }
  if (doc.pdf_available === false) {
    state.activeDocId = id;
    state.drawerOpen = true;
    document.body.classList.add("pdf-drawer-open");
    el.pdfScrim.hidden = false;
    updateDocumentUI();
    showPdfUnavailable();
    return;
  }
  if (!state.selectedDocIds.includes(id)) {
    applySelection([...state.selectedDocIds, id], { keepDrawer: true });
  }
  state.activeDocId = id;
  state.drawerOpen = true;
  document.body.classList.add("pdf-drawer-open");
  el.pdfScrim.hidden = false;
  savePrefs();
  updateDocumentUI();
  loadPdfPage(page);
}

function closePdfDrawer() {
  state.drawerOpen = false;
  document.body.classList.remove("pdf-drawer-open");
  el.pdfScrim.hidden = true;
  renderDocList();
}

function resetPdfState() {
  state.pdf.page = 1;
  state.pdf.total = 0;
  state.pdf.query = "";
  state.pdf.matches = [];
  state.pdf.matchIndex = -1;
  state.pdf.searchBusy = false;
  state.pdf.searchTruncated = false;
  state.pdf.didAutoFit = false;
  state.pdf.requestId += 1;
  if (el.pdfSearchInput) el.pdfSearchInput.value = "";
  updateSearchUI();
  updatePageControls();
}

function setPdfLoading(loading) {
  el.pdfLoading.hidden = !loading;
  if (loading) {
    el.pdfError.hidden = true;
    el.pdfPageImage.hidden = true;
  }
}

function showPdfError(message) {
  state.pdf.requestId += 1;
  setPdfLoading(false);
  el.pdfPageImage.hidden = true;
  el.pdfError.hidden = false;
  el.pdfErrorText.textContent = message;
  el.pdfPageBadge.textContent = "Preview unavailable";
}

function showPdfUnavailable() {
  el.pdfEmpty.hidden = true;
  el.pdfPageWrap.hidden = false;
  showPdfError(
    "The original PDF file for this document is not available, but its text index can still be used in chat."
  );
}

function currentHitForPage(pageNumber) {
  if (!state.pdf.query || state.pdf.matchIndex < 0) return 0;
  const match = state.pdf.matches[state.pdf.matchIndex];
  return match && Number(match.page) === Number(pageNumber) ? Number(match.hit) || 0 : 0;
}

async function loadPdfPage(pageNumber) {
  const doc = docById(state.activeDocId);
  if (!doc) return;
  if (doc.pdf_available === false) {
    showPdfUnavailable();
    return;
  }
  const total = state.pdf.total || doc.pages || 1;
  const target = clamp(Number(pageNumber) || 1, 1, Math.max(1, total));
  const requestId = ++state.pdf.requestId;
  setPdfLoading(true);
  el.pdfError.hidden = true;

  try {
    const data = await api.page(doc.id, target, {
      zoom: state.pdf.zoom,
      query: state.pdf.query,
      hit: currentHitForPage(target),
    });
    if (requestId !== state.pdf.requestId) return;

    state.pdf.page = data.page;
    state.pdf.total = data.page_count;
    state.pdf.pageWidth = data.width;
    state.pdf.pageHeight = data.height;

    const image = el.pdfPageImage;
    image.onload = () => {
      if (requestId !== state.pdf.requestId) return;
      setPdfLoading(false);
      image.hidden = false;
      el.pdfError.hidden = true;
    };
    image.onerror = () => {
      if (requestId !== state.pdf.requestId) return;
      showPdfError("The rendered page image could not be displayed.");
    };
    image.style.width = `${Math.round(data.width * state.pdf.zoom)}px`;
    image.alt = `Page ${data.page} of ${data.page_count}`;
    image.src = data.image;

    el.pageInput.value = String(data.page);
    el.pageTotal.textContent = String(data.page_count);
    el.pdfPageBadge.textContent = `Page ${data.page} of ${data.page_count}`;
    updatePageControls();
  } catch (error) {
    if (requestId !== state.pdf.requestId) return;
    showPdfError(error.message || "This page could not be rendered.");
  }
}

function goToPage(pageNumber, { clearSearch = false } = {}) {
  const doc = docById(state.activeDocId);
  if (!doc) return;
  if (!state.drawerOpen) openPdfDrawer(doc.id, 1);
  if (clearSearch && state.pdf.query) clearPdfSearch({ reload: false });
  const total = state.pdf.total || doc.pages || 1;
  state.pdf.page = clamp(Number(pageNumber) || 1, 1, Math.max(1, total));
  loadPdfPage(state.pdf.page);
}

function setZoom(zoom) {
  state.pdf.zoom = clamp(Number(zoom) || 1, ZOOM_MIN, ZOOM_MAX);
  updatePageControls();
  if (docById(state.activeDocId)) loadPdfPage(state.pdf.page);
}

function fitPageToPanel() {
  if (!docById(state.activeDocId)) return;
  const available = Math.max(240, el.pdfScroll.clientWidth - 56);
  state.pdf.zoom = clamp(available / (state.pdf.pageWidth || 595), ZOOM_MIN, ZOOM_MAX);
  updatePageControls();
  loadPdfPage(state.pdf.page);
}

function clearPdfSearch({ reload = true } = {}) {
  const hadQuery = Boolean(state.pdf.query);
  state.pdf.query = "";
  state.pdf.matches = [];
  state.pdf.matchIndex = -1;
  state.pdf.searchBusy = false;
  state.pdf.searchTruncated = false;
  state.pdf.searchToken += 1;
  el.pdfSearchInput.value = "";
  updateSearchUI();
  if (reload && hadQuery) loadPdfPage(state.pdf.page);
}

function updateSearchUI() {
  const total = state.pdf.matches.length;
  if (!docById(state.activeDocId)) {
    el.searchCount.textContent = "";
    el.searchCount.classList.remove("has-results");
    el.prevMatchBtn.disabled = true;
    el.nextMatchBtn.disabled = true;
    return;
  }
  if (state.pdf.searchBusy) {
    el.searchCount.textContent = "Searching…";
    el.searchCount.classList.remove("has-results");
  } else if (!state.pdf.query) {
    el.searchCount.textContent = "";
    el.searchCount.classList.remove("has-results");
  } else if (!total) {
    el.searchCount.textContent = "No matches";
    el.searchCount.classList.remove("has-results");
  } else {
    el.searchCount.textContent = `${state.pdf.matchIndex + 1} / ${total}${
      state.pdf.searchTruncated ? "+" : ""
    }`;
    el.searchCount.classList.add("has-results");
  }
  el.prevMatchBtn.disabled = total === 0;
  el.nextMatchBtn.disabled = total === 0;
  el.searchCount.title = state.pdf.searchTruncated ? "Showing the first matches" : "";
}

async function runPdfSearch(query) {
  const doc = docById(state.activeDocId);
  if (!doc) return;
  const token = ++state.pdf.searchToken;
  state.pdf.searchBusy = true;
  updateSearchUI();
  try {
    const result = await api.search(doc.id, query);
    if (token !== state.pdf.searchToken) return;
    state.pdf.query = query;
    state.pdf.matches = Array.isArray(result.matches) ? result.matches : [];
    state.pdf.searchTruncated = Boolean(result.truncated);
    state.pdf.matchIndex = state.pdf.matches.length ? 0 : -1;
    updateSearchUI();
    if (state.pdf.matches.length) {
      state.pdf.page = Number(state.pdf.matches[0].page) || 1;
    }
    await loadPdfPage(state.pdf.page);
  } catch (error) {
    if (token !== state.pdf.searchToken) return;
    state.pdf.matches = [];
    state.pdf.matchIndex = -1;
    state.pdf.query = query;
    updateSearchUI();
    toast(error.message || "Document search failed.", "error");
  } finally {
    if (token === state.pdf.searchToken) {
      state.pdf.searchBusy = false;
      updateSearchUI();
    }
  }
}

function moveSearchMatch(direction) {
  if (!state.pdf.matches.length) return;
  const total = state.pdf.matches.length;
  state.pdf.matchIndex = (state.pdf.matchIndex + direction + total) % total;
  const match = state.pdf.matches[state.pdf.matchIndex];
  state.pdf.page = Number(match.page) || 1;
  updateSearchUI();
  loadPdfPage(state.pdf.page);
}

function toggleFullscreen() {
  if (!document.fullscreenElement) {
    el.pdfPanel.requestFullscreen?.().catch(() => {
      toast("Full screen is not available in this browser.", "error");
    });
  } else {
    document.exitFullscreen?.();
  }
}

/* --------------------------------------------------------------------------
   Chat
   -------------------------------------------------------------------------- */

function renderChat({ stickToBottom = true } = {}) {
  const docs = selectedDocs();
  if (!state.messages.length) {
    el.chatMessages.innerHTML = emptyChatHTML(docs);
    hydrateIcons(el.chatMessages);
    return;
  }
  const lastAssistant = lastAssistantIndex();
  el.chatMessages.innerHTML = state.messages
    .map((message, index) =>
      messageHTML(message, {
        isLastAssistant: index === lastAssistant && !state.chatBusy,
        modelLabel: modelLabel(),
      })
    )
    .join("");
  hydrateIcons(el.chatMessages);
  if (stickToBottom) {
    requestAnimationFrame(() => {
      el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
    });
  }
}

function updateComposer() {
  const docs = selectedDocs();
  const count = docs.length;
  const ready = count > 0 && docs.every((doc) => doc.status === "indexed");
  el.chatInput.disabled = !count;
  el.sendBtn.disabled = !ready || state.chatBusy || el.chatInput.value.trim().length === 0;
  el.composerShell.classList.toggle("is-disabled", !count);
  el.composerShell.classList.toggle("is-busy", state.chatBusy);
  el.sendBtn.classList.toggle("is-busy", state.chatBusy);
  el.clearChatBtn.disabled = state.messages.length === 0 || state.chatBusy;
  el.chatInput.placeholder = !count
    ? "Select documents in the sidebar to start…"
    : !ready
      ? "Selected documents are not indexed yet…"
      : `Ask anything about ${count === 1 ? "this document" : `these ${count} documents`}…`;
  el.composerHint.textContent = !count
    ? "Select one or more PDFs to begin a conversation"
    : "Enter to send · Shift + Enter for a new line";
}

function autoGrowComposer() {
  el.chatInput.style.height = "auto";
  el.chatInput.style.height = `${Math.min(el.chatInput.scrollHeight, 132)}px`;
}

function findMessage(messageId) {
  return state.messages.find((message) => message.id === messageId) || null;
}

async function askQuestion(question, { replaceMessageId = null } = {}) {
  const docs = selectedDocs();
  if (!docs.length) {
    toast("Select at least one document before asking a question.", "error");
    return;
  }
  if (state.chatBusy) return;

  const session = ensureSession();
  if (!session) return;

  // Regenerate with the documents used for the original answer when possible.
  let requestDocIds = [...state.selectedDocIds];
  if (replaceMessageId) {
    const previous = state.messages.find((message) => message.id === replaceMessageId);
    const savedIds = Array.isArray(previous?.documentIds)
      ? previous.documentIds.filter((id) => docById(id))
      : [];
    if (savedIds.length) requestDocIds = savedIds;
  }

  let targetMessage;
  if (replaceMessageId) {
    const index = state.messages.findIndex((message) => message.id === replaceMessageId);
    if (index < 0) return;
    targetMessage = {
      ...state.messages[index],
      status: "thinking",
      stage: "Searching selected documents and thinking locally…",
      content: "",
      sources: null,
      error: false,
      createdAt: new Date().toISOString(),
    };
    state.messages[index] = targetMessage;
  } else {
    state.messages.push({
      id: uid(),
      role: "user",
      content: question,
      createdAt: new Date().toISOString(),
    });
    targetMessage = {
      id: uid(),
      role: "assistant",
      status: "thinking",
      stage: "Searching selected documents and thinking locally…",
      createdAt: new Date().toISOString(),
    };
    state.messages.push(targetMessage);
  }

  state.chatBusy = true;
  persistSession();
  updateComposer();
  renderChat();

  try {
    const result = await api.chat({
      documentIds: requestDocIds,
      question,
      topK: state.prefs.topK,
    });
    const index = state.messages.findIndex((message) => message.id === targetMessage.id);
    if (index >= 0) {
      state.messages[index] = {
        ...targetMessage,
        status: "done",
        content: result.answer,
        sources: Array.isArray(result.sources) ? result.sources : [],
        model: result.model,
        modelLabel: result.model_label || modelLabel(),
        documentIds: requestDocIds,
        createdAt: new Date().toISOString(),
      };
    }
  } catch (error) {
    const index = state.messages.findIndex((message) => message.id === targetMessage.id);
    if (index >= 0) {
      state.messages[index] = {
        ...targetMessage,
        status: "done",
        error: true,
        sources: null,
        content:
          error.message ||
          "The local model could not answer. Check Ollama and try again.",
        createdAt: new Date().toISOString(),
      };
    }
    if (error instanceof ApiError && error.status === 0) {
      toast("Cannot reach the DocuMind server.", "error");
    }
  } finally {
    state.chatBusy = false;
    persistSession();
    updateComposer();
    renderChat();
    refreshHealth({ silent: true });
    el.chatInput.focus();
  }
}

function newChat() {
  if (state.chatBusy) {
    toast("Wait for the current answer to finish.", "info");
    return;
  }
  forgetCurrentSession();
  renderChat();
  updateComposer();
  closeSidebar();
  el.chatInput.focus();
  toast(
    selectedDocs().length ? "New chat started." : "Select documents to start a conversation.",
    "info",
    2400
  );
}

function clearCurrentChat() {
  if (state.chatBusy) {
    toast("Wait for the current answer to finish.", "info");
    return;
  }
  if (!state.messages.length) {
    toast("This conversation is already empty.", "info");
    return;
  }
  showConfirm({
    title: "Clear conversation?",
    message:
      "This permanently removes the current conversation from your local chat history.",
    confirmLabel: "Clear conversation",
    danger: true,
    onConfirm: async () => {
      if (state.sessionId) store.deleteSession(state.sessionId);
      forgetCurrentSession();
      renderChat();
      updateComposer();
      toast("Conversation cleared.", "success");
    },
  });
}

async function navigateToSource(sourceName, page, documentId = "") {
  const doc =
    (documentId && docById(documentId)) ||
    state.docs.find(
      (item) => item.filename === sourceName && state.selectedDocIds.includes(item.id)
    ) ||
    state.docs.find((item) => item.filename === sourceName);
  if (!doc) {
    toast("That document is no longer in your library.", "error");
    return;
  }
  closeSidebar();
  openPdfDrawer(doc.id, Number(page) || 1);
}

/* --------------------------------------------------------------------------
   Modals
   -------------------------------------------------------------------------- */

function closeModal(force = false) {
  if (!state.modal) return;
  const modal = state.modal;
  if (!force && modal.closeGuard && !modal.closeGuard()) return;
  try {
    modal.onCleanup?.();
  } finally {
    modal.overlay.remove();
    state.modal = null;
  }
}

function openModal({
  title,
  subtitle = "",
  iconName = "sparkles",
  body = "",
  footer = "",
  size = "",
  closeGuard = null,
  onCleanup = null,
}) {
  closeModal(true);
  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  overlay.innerHTML = `<div class="modal ${size}" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
    <div class="modal-header">
      <div class="modal-icon">${icon(iconName)}</div>
      <div class="modal-heading">
        <h2>${escapeHtml(title)}</h2>
        ${subtitle ? `<p>${escapeHtml(subtitle)}</p>` : ""}
      </div>
      <button type="button" class="modal-close" data-close aria-label="Close dialog">${icon("close")}</button>
    </div>
    <div class="modal-body">${body}</div>
    ${footer ? `<div class="modal-footer">${footer}</div>` : ""}
  </div>`;
  el.modalRoot.appendChild(overlay);
  hydrateIcons(overlay);
  state.modal = { overlay, closeGuard, onCleanup };
  overlay.addEventListener("mousedown", (event) => {
    if (event.target === overlay) closeModal();
  });
  $$("[data-close]", overlay).forEach((button) => {
    button.addEventListener("click", () => closeModal());
  });
  requestAnimationFrame(() => {
    overlay
      .querySelector(
        ".modal-body input:not([type='file']), .modal-body textarea, .modal-footer button:not([data-close])"
      )
      ?.focus();
  });
  return overlay;
}

function showConfirm({
  title,
  message,
  confirmLabel = "Confirm",
  danger = true,
  onConfirm,
}) {
  const overlay = openModal({
    title,
    iconName: danger ? "alert" : "sparkles",
    size: "is-small",
    body: `<p class="confirm-copy">${message}</p>`,
    footer: `<button type="button" class="secondary-button" data-close>Cancel</button>
      <button type="button" class="primary-button ${danger ? "is-danger" : ""}" id="confirmActionBtn">${escapeHtml(confirmLabel)}</button>`,
  });
  const button = $("#confirmActionBtn", overlay);
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await onConfirm();
      closeModal(true);
    } catch (error) {
      button.disabled = false;
      toast(error.message || "That action could not be completed.", "error");
    }
  });
}

function openDocumentsModal() {
  closeSidebar();
  const body = state.docs.length
    ? `<p class="modal-hint">Click a document to add or remove it from the chat selection. Double-click to open it in the viewer.</p>
       <div class="documents-modal-list">${state.docs
         .map((doc) =>
           documentItemHTML(
             doc,
             state.selectedDocIds.includes(doc.id),
             doc.id === state.activeDocId
           )
         )
         .join("")}</div>`
    : `<div class="modal-empty">${icon("file")}<h3>No documents yet</h3><p>Upload a PDF to build your local searchable library.</p></div>`;
  const overlay = openModal({
    title: "My Documents",
    subtitle: "Select which PDFs the assistant can search.",
    iconName: "documents",
    size: "is-wide",
    body,
    footer: `<button type="button" class="secondary-button" data-close>Close</button>
      <button type="button" class="primary-button" id="docsUploadBtn">${icon("upload")}Upload PDF</button>`,
  });
  hydrateIcons(overlay);
  $("#docsUploadBtn", overlay).addEventListener("click", () => {
    closeModal(true);
    openUploadModal();
  });
  $$("[data-doc-id]", overlay).forEach((item) => {
    item.addEventListener("click", () => toggleDocumentSelection(item.dataset.docId));
    item.addEventListener("dblclick", () => openPdfDrawer(item.dataset.docId, 1));
  });
}

function openHistoryModal() {
  closeSidebar();
  const sessions = store.loadSessions();
  const body = sessions.length
    ? `<div class="history-list">${sessions
        .map((session) => {
          const ids = Array.isArray(session.documentIds)
            ? session.documentIds
            : session.documentId
              ? [session.documentId]
              : [];
          const names = ids.map((id) => docById(id)?.filename).filter(Boolean);
          return historyItemHTML(session, session.id === state.sessionId, names);
        })
        .join("")}</div>`
    : `<div class="modal-empty">${icon("history")}<h3>No conversations yet</h3><p>Start a chat about a document and it will appear here.</p></div>`;
  const overlay = openModal({
    title: "Chat History",
    subtitle: "Conversations are saved locally in this browser.",
    iconName: "history",
    size: "is-wide",
    body,
    footer: `<button type="button" class="secondary-button" data-close>Close</button>
      <button type="button" class="primary-button" id="historyNewChatBtn">${icon("plus")}New chat</button>`,
  });
  hydrateIcons(overlay);
  $("#historyNewChatBtn", overlay).addEventListener("click", () => {
    closeModal(true);
    newChat();
  });

  overlay.addEventListener("click", (event) => {
    const deleteButton = event.target.closest("[data-delete-session]");
    if (deleteButton) {
      event.stopPropagation();
      const sessionId = deleteButton.dataset.deleteSession;
      store.deleteSession(sessionId);
      if (state.sessionId === sessionId) forgetCurrentSession();
      deleteButton.closest(".history-item")?.remove();
      if (!overlay.querySelector(".history-item")) {
        const list = overlay.querySelector(".history-list");
        if (list) {
          list.outerHTML = `<div class="modal-empty">${icon("history")}<h3>No conversations yet</h3><p>Start a chat about a document and it will appear here.</p></div>`;
          hydrateIcons(overlay);
        }
      }
      toast("Conversation deleted.", "success", 2400);
      return;
    }
    const item = event.target.closest("[data-session-id]");
    if (!item) return;
    const session = store.getSession(item.dataset.sessionId);
    if (!session) return;
    const ids = Array.isArray(session.documentIds)
      ? session.documentIds
      : session.documentId
        ? [session.documentId]
        : [];
    if (!ids.some((id) => docById(id))) {
      toast("The documents for this conversation are no longer in your library.", "error");
      return;
    }
    closeModal(true);
    applySelection(ids, { sessionId: session.id, keepDrawer: false });
  });
}

function settingsBody() {
  const health = state.health;
  const ollama = health?.ollama;
  const topK = clamp(Number(state.prefs.topK) || DEFAULT_TOP_K, 3, 10);
  const label = modelLabel();
  const reachable = Boolean(ollama?.reachable);
  const available = Boolean(ollama?.model_available);
  const dotVariant = !health
    ? "is-offline"
    : reachable && available
      ? "is-online"
      : reachable
        ? "is-warning"
        : "is-offline";
  const connectionText = !health
    ? "Checking local AI…"
    : reachable && available
      ? `${label} connected`
      : reachable
        ? `${label} is not installed`
        : "Ollama is offline";
  const endpoint = health?.ollama_url || "http://127.0.0.1:11434";

  return `
    <div class="settings-group">
      <h3>Local AI</h3>
      <div class="setting-row"><span class="setting-row-label">Model</span><span class="setting-row-value">${escapeHtml(label)}</span></div>
      <div class="setting-row"><span class="setting-row-label">Runtime</span><span class="setting-row-value">Ollama · local only</span></div>
      <div class="setting-row"><span class="setting-row-label">Endpoint</span><span class="setting-row-value is-mono">${escapeHtml(endpoint)}</span></div>
      <div class="connection-row">
        <span class="status-dot ${dotVariant}" id="settingsConnDot"></span>
        <span class="connection-text" id="settingsConnText"><strong>${escapeHtml(connectionText)}</strong> · ${escapeHtml(endpoint)}</span>
      </div>
      <div class="settings-action-row">
        <button type="button" class="secondary-button" id="testConnectionBtn">${icon("refresh")}Test connection</button>
        <span class="test-result" id="testConnectionResult"></span>
      </div>
    </div>

    <div class="settings-group">
      <h3>Retrieval</h3>
      <div class="range-row">
        <input type="range" id="topKRange" min="3" max="10" step="1" value="${topK}" aria-label="Sources per answer">
        <span class="range-value" id="topKValue">${topK}</span>
      </div>
      <p class="setting-help">Passages retrieved from the selected documents for each answer. More sources can improve coverage, but may add context.</p>
    </div>

    <div class="settings-group">
      <h3>Workspace</h3>
      <div class="setting-row"><span class="setting-row-label">Selected documents</span><span class="setting-row-value">${state.selectedDocIds.length} of ${state.docs.length}</span></div>
      <div class="setting-row"><span class="setting-row-label">Indexed chunks</span><span class="setting-row-value">${health?.chunks ?? "—"}</span></div>
      <div class="setting-row"><span class="setting-row-label">Embedding model</span><span class="setting-row-value is-mono">${escapeHtml(health?.embedding_model || "all-MiniLM-L6-v2")}</span></div>
      <div class="setting-row"><span class="setting-row-label">Local model ID</span><span class="setting-row-value is-mono">${escapeHtml(health?.model || "qwen3.5:4b")}</span></div>
    </div>

    <div class="settings-group">
      <h3>Conversations</h3>
      <p class="setting-help">Chat history lives in this browser only. Clearing it does not remove your documents.</p>
      <button type="button" class="secondary-button" id="clearAllHistoryBtn">${icon("trash")}Clear all chat history</button>
    </div>

    <div class="settings-group">
      <h3>Data</h3>
      <div class="danger-zone">
        <p>Remove every indexed document, preview copy, and the local search index. Original PDFs outside DocuMind are untouched. Chat history remains until you clear it above.</p>
        <button type="button" class="secondary-button danger-button" id="clearAllDocsBtn">${icon("trash")}Clear all documents &amp; index</button>
      </div>
    </div>`;
}

function openSettingsModal() {
  closeSidebar();
  const overlay = openModal({
    title: "Settings",
    subtitle: "Local AI, retrieval, and workspace controls.",
    iconName: "settings",
    size: "is-wide",
    body: settingsBody(),
    footer: `<button type="button" class="secondary-button" data-close>Close</button>`,
  });
  hydrateIcons(overlay);
  const range = $("#topKRange", overlay);
  updateRangeFill(range);
  range.addEventListener("input", () => {
    const value = clamp(Number(range.value) || DEFAULT_TOP_K, 3, 10);
    $("#topKValue", overlay).textContent = String(value);
    updateRangeFill(range);
    state.prefs.topK = value;
    savePrefs();
  });

  $("#testConnectionBtn", overlay).addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const result = $("#testConnectionResult", overlay);
    button.disabled = true;
    result.textContent = "Testing…";
    result.className = "test-result";
    try {
      state.health = await api.health();
      state.healthChecked = true;
      updateAIStatus();
      const ok = Boolean(
        state.health?.ollama?.reachable && state.health?.ollama?.model_available
      );
      result.textContent = ok ? "Connection healthy" : "Ollama or model unavailable";
      result.classList.add(ok ? "is-ok" : "is-error");
    } catch (error) {
      result.textContent = error.message || "Connection failed";
      result.classList.add("is-error");
    } finally {
      button.disabled = false;
    }
  });

  $("#clearAllHistoryBtn", overlay).addEventListener("click", () => {
    showConfirm({
      title: "Clear all chat history?",
      message:
        "Every saved conversation in this browser will be removed. Your documents and index stay in place.",
      confirmLabel: "Clear history",
      danger: true,
      onConfirm: async () => {
        store.clearSessions();
        state.sessionId = null;
        state.messages = [];
        state.prefs.activeSessionByDoc = {};
        savePrefs();
        renderChat();
        updateComposer();
        toast("All chat history cleared.", "success");
      },
    });
  });

  $("#clearAllDocsBtn", overlay).addEventListener("click", () => {
    showConfirm({
      title: "Clear all documents?",
      message:
        "This permanently removes every indexed document, preview copy, and the local search index from DocuMind. This cannot be undone.",
      confirmLabel: "Clear documents",
      danger: true,
      onConfirm: async () => {
        await api.clearDocuments();
        state.docs = [];
        state.selectedDocIds = [];
        state.activeDocId = null;
        forgetCurrentSession();
        state.prefs.activeSessionByDoc = {};
        closePdfDrawer();
        savePrefs();
        resetPdfState();
        updateDocumentUI();
        renderChat();
        updateComposer();
        toast("All documents and the index were removed.", "success");
      },
    });
  });
}

function openUploadModal() {
  closeSidebar();
  const upload = {
    file: null,
    busy: false,
    done: false,
    jobId: null,
    timer: null,
  };

  const body = `
    <div class="dropzone" id="dropzone" role="button" tabindex="0" aria-label="Choose a PDF file">
      <input type="file" id="uploadFileInput" accept="application/pdf,.pdf" hidden>
      <div class="dropzone-icon">${icon("uploadCloud")}</div>
      <h3>Drop your PDF here</h3>
      <p>or <span class="browse-link">browse your files</span> · PDF up to 40 MB</p>
    </div>
    <div class="selected-file" id="selectedFile" hidden>
      <div class="selected-file-icon">${icon("pdf")}</div>
      <div class="selected-file-copy">
        <span class="selected-file-name" id="selectedFileName"></span>
        <span class="selected-file-size" id="selectedFileSize"></span>
      </div>
      <button type="button" class="remove-file-btn" id="removeFileBtn" title="Remove file" aria-label="Remove selected file">${icon("close")}</button>
    </div>
    <div class="progress-panel" id="uploadProgressPanel" hidden>
      <div class="progress-head">
        <span class="progress-label" id="uploadProgressLabel"><span class="spinner"></span><span>Preparing…</span></span>
        <span class="progress-percent" id="uploadProgressPercent">0%</span>
      </div>
      <div class="progress-track"><div class="progress-bar" id="uploadProgressBar"></div></div>
      <p class="progress-detail" id="uploadProgressDetail"></p>
    </div>
    <div class="upload-result" id="uploadResult" hidden></div>
    <div class="upload-hint">${icon("database")}Files are stored and indexed locally on this computer.</div>`;

  const footer = `<button type="button" class="secondary-button" data-close id="uploadCancelBtn">Cancel</button>
    <button type="button" class="primary-button" id="uploadSubmitBtn" disabled>${icon("upload")}Upload &amp; index</button>`;

  const overlay = openModal({
    title: "Upload a document",
    subtitle: "Add a PDF to your private local library.",
    iconName: "uploadCloud",
    body,
    footer,
    closeGuard: () => !upload.busy,
    onCleanup: () => window.clearTimeout(upload.timer),
  });
  hydrateIcons(overlay);

  const dropzone = $("#dropzone", overlay);
  const fileInput = $("#uploadFileInput", overlay);
  const selectedFile = $("#selectedFile", overlay);
  const selectedName = $("#selectedFileName", overlay);
  const selectedSize = $("#selectedFileSize", overlay);
  const removeButton = $("#removeFileBtn", overlay);
  const progressPanel = $("#uploadProgressPanel", overlay);
  const progressBar = $("#uploadProgressBar", overlay);
  const progressPercent = $("#uploadProgressPercent", overlay);
  const progressLabel = $("#uploadProgressLabel", overlay);
  const progressDetail = $("#uploadProgressDetail", overlay);
  const result = $("#uploadResult", overlay);
  const submit = $("#uploadSubmitBtn", overlay);
  const cancel = $("#uploadCancelBtn", overlay);

  function setProgress(percent, label, { done = false, detail = "" } = {}) {
    const value = clamp(Number(percent) || 0, 0, 100);
    progressPanel.hidden = false;
    progressBar.style.width = `${value}%`;
    progressPercent.textContent = `${Math.round(value)}%`;
    progressLabel.innerHTML = `${done ? icon("check") : '<span class="spinner"></span>'}<span>${escapeHtml(label)}</span>`;
    progressDetail.textContent = detail;
  }

  function showResult(type, title, message) {
    result.hidden = false;
    result.className = `upload-result is-${type}`;
    result.innerHTML = `${icon(type === "success" ? "check" : "alert")}<div><strong>${escapeHtml(title)}</strong><p>${escapeHtml(message)}</p></div>`;
  }

  function resetProgress() {
    progressPanel.hidden = true;
    result.hidden = true;
    progressBar.style.width = "0%";
    progressPercent.textContent = "0%";
    progressLabel.innerHTML = '<span class="spinner"></span><span>Preparing…</span>';
    progressDetail.textContent = "";
  }

  function setFile(file) {
    if (!file || upload.busy) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      showResult("error", "Unsupported file", "Choose a PDF file. Other formats are not supported.");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      showResult("error", "File too large", "PDFs must be 40 MB or smaller.");
      return;
    }
    if (file.size === 0) {
      showResult("error", "Empty file", "This file has no content.");
      return;
    }
    upload.file = file;
    upload.done = false;
    selectedFile.hidden = false;
    selectedName.textContent = file.name;
    selectedSize.textContent = `${formatBytes(file.size)} · PDF`;
    submit.disabled = false;
    submit.innerHTML = `${icon("upload")}Upload &amp; index`;
    resetProgress();
  }

  function resetSelectedFile() {
    if (upload.busy) return;
    upload.file = null;
    upload.done = false;
    selectedFile.hidden = true;
    selectedName.textContent = "";
    selectedSize.textContent = "";
    submit.disabled = true;
    submit.innerHTML = `${icon("upload")}Upload &amp; index`;
    fileInput.value = "";
    resetProgress();
  }

  function pollJob(jobId) {
    return new Promise((resolve, reject) => {
      let failures = 0;
      async function tick() {
        try {
          const job = await api.job(jobId);
          failures = 0;
          if (job.status === "done") {
            resolve(job);
            return;
          }
          if (job.status === "error") {
            reject(new Error(job.error || "Indexing failed."));
            return;
          }
          const combined = 28 + (Number(job.progress) || 0) * 0.7;
          setProgress(combined, job.stage || "Processing document…", {
            detail: `${job.pages ? `${job.pages} pages` : "Extracting text"}${
              job.chunks ? ` · ${job.chunks} chunks` : ""
            }`,
          });
          upload.timer = window.setTimeout(tick, 800);
        } catch (error) {
          failures += 1;
          if (failures >= 3) {
            reject(error);
            return;
          }
          upload.timer = window.setTimeout(tick, 1500);
        }
      }
      tick();
    });
  }

  async function startUpload() {
    if (!upload.file || upload.busy) return;
    upload.busy = true;
    upload.done = false;
    upload.jobId = null;
    submit.disabled = true;
    submit.innerHTML = `${icon("upload")}Uploading…`;
    dropzone.classList.add("is-disabled");
    result.hidden = true;
    cancel.disabled = true;
    setProgress(0, "Uploading PDF…", { detail: upload.file.name });

    try {
      const job = await api.uploadPdf(upload.file, (percent) => {
        setProgress(percent * 0.28, "Uploading PDF…", {
          detail: `${upload.file.name} · ${Math.round(percent)}% uploaded`,
        });
      });
      upload.jobId = job.job_id;
      setProgress(28, "Document received. Starting local index…");
      const finished = await pollJob(job.job_id);
      upload.busy = false;
      upload.done = true;
      setProgress(100, "Indexed successfully", {
        done: true,
        detail: `${finished.pages} pages · ${finished.chunks} chunks embedded locally`,
      });
      showResult(
        "success",
        "Indexed successfully",
        `${finished.filename} is ready. ${finished.pages} pages and ${finished.chunks} chunks are now searchable.`
      );
      submit.disabled = false;
      submit.innerHTML = `${icon("arrowRight")}Done`;
      cancel.disabled = false;
      await refreshDocuments({ selectId: finished.document_id });
      toast(`${finished.filename} indexed successfully.`, "success");
    } catch (error) {
      upload.busy = false;
      upload.done = false;
      upload.jobId = null;
      submit.disabled = false;
      submit.innerHTML = `${icon("upload")}Upload &amp; index`;
      cancel.disabled = false;
      dropzone.classList.remove("is-disabled");
      progressLabel.innerHTML = `${icon("alert")}<span>Indexing failed</span>`;
      progressDetail.textContent = "";
      showResult("error", "Upload failed", error.message || "The PDF could not be indexed.");
      toast(error.message || "The PDF could not be indexed.", "error");
    }
  }

  dropzone.addEventListener("click", () => {
    if (!upload.busy) fileInput.click();
  });
  dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (!upload.busy) fileInput.click();
    }
  });
  fileInput.addEventListener("change", () => setFile(fileInput.files?.[0]));
  ["dragenter", "dragover"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      if (!upload.busy) dropzone.classList.add("is-dragover");
    });
  });
  ["dragleave", "drop"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.remove("is-dragover");
    });
  });
  dropzone.addEventListener("drop", (event) => {
    if (upload.busy) return;
    setFile(event.dataTransfer?.files?.[0]);
  });
  removeButton.addEventListener("click", resetSelectedFile);
  submit.addEventListener("click", () => {
    if (upload.done) {
      closeModal(true);
      return;
    }
    startUpload();
  });
  cancel.addEventListener("click", () => closeModal());
}

/* --------------------------------------------------------------------------
   Events
   -------------------------------------------------------------------------- */

function bindEvents() {
  el.menuBtn.addEventListener("click", () => {
    if (el.sidebar.classList.contains("is-open")) closeSidebar();
    else openSidebar();
  });
  el.sidebarScrim.addEventListener("click", closeSidebar);
  el.newChatBtn.addEventListener("click", newChat);
  el.navDocuments.addEventListener("click", openDocumentsModal);
  el.navHistory.addEventListener("click", openHistoryModal);
  el.navSettings.addEventListener("click", openSettingsModal);
  el.settingsBtn.addEventListener("click", openSettingsModal);
  el.uploadBtn.addEventListener("click", openUploadModal);
  el.pdfEmptyUploadBtn.addEventListener("click", openUploadModal);
  el.sidebarModelCard.addEventListener("click", openSettingsModal);
  el.headerAiStatus.addEventListener("click", openSettingsModal);
  el.clearChatBtn.addEventListener("click", clearCurrentChat);
  el.viewDocBtn.addEventListener("click", () => openPdfDrawer());
  el.closePdfBtn.addEventListener("click", closePdfDrawer);
  el.pdfScrim.addEventListener("click", closePdfDrawer);

  el.docList.addEventListener("click", (event) => {
    const item = event.target.closest("[data-doc-id]");
    if (!item) return;
    toggleDocumentSelection(item.dataset.docId);
    closeSidebar();
  });
  el.docList.addEventListener("dblclick", (event) => {
    const item = event.target.closest("[data-doc-id]");
    if (!item) return;
    openPdfDrawer(item.dataset.docId, 1);
    closeSidebar();
  });

  el.pdfDocSwitcher?.addEventListener("click", (event) => {
    const chip = event.target.closest("[data-view-doc-id]");
    if (!chip) return;
    openPdfDrawer(chip.dataset.viewDocId, 1);
  });

  el.chatMessages.addEventListener("click", async (event) => {
    const prompt = event.target.closest("[data-prompt]");
    if (prompt) {
      el.chatInput.value = prompt.dataset.prompt || "";
      autoGrowComposer();
      updateComposer();
      el.chatInput.focus();
      return;
    }
    const actionElement = event.target.closest("[data-action]");
    if (!actionElement) return;
    const action = actionElement.dataset.action;

    if (action === "upload") {
      openUploadModal();
      return;
    }
    if (action === "copy") {
      const message = findMessage(actionElement.dataset.messageId);
      if (!message) return;
      const copied = await copyText(message.content || "");
      if (copied) {
        actionElement.innerHTML = `${icon("check")}Copied`;
        actionElement.classList.add("is-copied");
        window.setTimeout(() => {
          actionElement.innerHTML = `${icon("copy")}Copy`;
          actionElement.classList.remove("is-copied");
        }, 1600);
      } else {
        toast("Could not copy to the clipboard.", "error");
      }
      return;
    }
    if (action === "toggle-sources") {
      const sources = actionElement.closest(".sources");
      const details = sources?.querySelector(".source-details");
      if (!details) return;
      details.hidden = !details.hidden;
      actionElement.textContent = details.hidden
        ? "View source passages"
        : "Hide source passages";
      return;
    }
    if (action === "source") {
      await navigateToSource(
        actionElement.dataset.source,
        Number(actionElement.dataset.page) || 1,
        actionElement.dataset.docId || ""
      );
      return;
    }
    if (action === "regenerate" || action === "retry") {
      if (state.chatBusy) {
        toast("Wait for the current answer to finish.", "info");
        return;
      }
      const message = findMessage(actionElement.dataset.messageId);
      if (!message) return;
      const index = state.messages.findIndex((item) => item.id === message.id);
      const question = previousUserQuestion(index);
      if (!question) {
        toast("No question was found to regenerate.", "error");
        return;
      }
      await askQuestion(question, { replaceMessageId: message.id });
    }
  });

  el.chatInput.addEventListener("input", () => {
    autoGrowComposer();
    updateComposer();
  });
  el.chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      sendCurrentMessage();
    }
  });
  el.sendBtn.addEventListener("click", sendCurrentMessage);

  el.prevPageBtn.addEventListener("click", () => {
    if (state.pdf.page > 1) goToPage(state.pdf.page - 1);
  });
  el.nextPageBtn.addEventListener("click", () => {
    if (state.pdf.page < state.pdf.total) goToPage(state.pdf.page + 1);
  });
  el.pageInput.addEventListener("change", () => {
    const page = clamp(
      Number(el.pageInput.value) || 1,
      1,
      state.pdf.total || docById(state.activeDocId)?.pages || 1
    );
    goToPage(page);
  });
  el.pageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      el.pageInput.blur();
    }
  });
  el.zoomOutBtn.addEventListener("click", () => setZoom(state.pdf.zoom - ZOOM_STEP));
  el.zoomInBtn.addEventListener("click", () => setZoom(state.pdf.zoom + ZOOM_STEP));
  el.fitBtn.addEventListener("click", fitPageToPanel);
  el.fullscreenBtn.addEventListener("click", toggleFullscreen);

  el.pdfSearchInput.addEventListener("input", () => {
    const query = el.pdfSearchInput.value.trim();
    window.clearTimeout(state.searchTimer);
    if (query.length < 2) {
      const hadQuery = Boolean(state.pdf.query);
      state.pdf.query = "";
      state.pdf.matches = [];
      state.pdf.matchIndex = -1;
      state.pdf.searchBusy = false;
      state.pdf.searchToken += 1;
      updateSearchUI();
      if (hadQuery) loadPdfPage(state.pdf.page);
      return;
    }
    state.searchTimer = window.setTimeout(() => runPdfSearch(query), 350);
  });
  el.pdfSearchInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) {
      event.preventDefault();
      const query = el.pdfSearchInput.value.trim();
      if (query.length >= 2) {
        window.clearTimeout(state.searchTimer);
        runPdfSearch(query);
      }
    }
    if (event.key === "Escape") {
      clearPdfSearch();
      el.pdfSearchInput.blur();
    }
  });
  el.prevMatchBtn.addEventListener("click", () => moveSearchMatch(-1));
  el.nextMatchBtn.addEventListener("click", () => moveSearchMatch(1));

  document.addEventListener("fullscreenchange", () => {
    const active = Boolean(document.fullscreenElement);
    el.fullscreenBtn.title = active ? "Exit full screen" : "Full screen";
    el.fullscreenBtn.setAttribute(
      "aria-label",
      active ? "Exit full screen" : "Toggle full screen"
    );
  });

  setupSidebarResizer();

  window.addEventListener("resize", () => {
    if (window.innerWidth <= 860) {
      document.documentElement.style.removeProperty("--sidebar-width");
      closeSidebar();
    } else {
      applyLayout();
    }
  });
  window.addEventListener("online", () => refreshHealth({ silent: true }));
  window.addEventListener("offline", () => updateAIStatus());
  window.addEventListener("beforeunload", persistSession);

  document.addEventListener("keydown", (event) => {
    const target = event.target;
    const typing =
      target instanceof HTMLElement &&
      (target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.isContentEditable);

    if (event.key === "Escape") {
      if (state.modal) closeModal();
      else if (state.drawerOpen) closePdfDrawer();
      else if (el.sidebar.classList.contains("is-open")) closeSidebar();
      return;
    }
    if (typing || state.modal) return;
    if ((event.key === "n" || event.key === "N") && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      newChat();
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "f") {
      if (docById(state.activeDocId)) {
        event.preventDefault();
        if (!state.drawerOpen) openPdfDrawer(state.activeDocId, state.pdf.page);
        el.pdfSearchInput.focus();
        el.pdfSearchInput.select();
      }
      return;
    }
    if (state.drawerOpen) {
      if (event.key === "ArrowLeft" && state.pdf.page > 1) {
        event.preventDefault();
        goToPage(state.pdf.page - 1);
      } else if (
        event.key === "ArrowRight" &&
        state.pdf.page < state.pdf.total
      ) {
        event.preventDefault();
        goToPage(state.pdf.page + 1);
      }
    }
  });
}

function sendCurrentMessage() {
  const question = el.chatInput.value.trim();
  if (!question) return;
  if (!selectedDocs().length) {
    toast("Select at least one document before asking a question.", "error");
    return;
  }
  if (state.chatBusy) return;
  el.chatInput.value = "";
  autoGrowComposer();
  updateComposer();
  askQuestion(question);
}

/* --------------------------------------------------------------------------
   Boot
   -------------------------------------------------------------------------- */

async function init() {
  hydrateIcons();
  applyLayout();
  bindEvents();
  updateDocumentUI();
  renderChat();
  updateComposer();
  updateAIStatus();

  try {
    await refreshDocuments();
  } catch (error) {
    toast(
      error.message || "Could not load documents. Is the server running?",
      "error",
      7000
    );
  }

  await refreshHealth({ silent: true });
  window.setInterval(() => {
    if (!document.hidden) refreshHealth({ silent: true });
  }, 25000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refreshHealth({ silent: true });
  });
}

init();

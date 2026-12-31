/* Reusable, dependency-free UI pieces. */

const ICONS = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  documents: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8M8 17h5"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/>',
  settings: '<circle cx="12" cy="12" r="3.2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  upload: '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  pdf: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 16h1.4a1.4 1.4 0 0 0 0-2.8H8V18"/><path d="M13 18v-4.8h1.1a2.4 2.4 0 0 1 0 4.8z"/>',
  maximize: '<path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5"/>',
  'chevron-left': '<path d="m15 18-6-6 6-6"/>',
  'chevron-right': '<path d="m9 18 6-6-6-6"/>',
  'chevron-up': '<path d="m18 15-6-6-6 6"/>',
  'chevron-down': '<path d="m6 9 6 6 6-6"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
  sparkles: '<path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
  trash: '<path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/>',
  check: '<path d="m20 6-11 11-5-5"/>',
  alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  refresh: '<path d="M21 12a9 9 0 0 1-15 6.7L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
  close: '<path d="M18 6 6 18M6 6l12 12"/>',
  uploadCloud: '<path d="M12 13v8"/><path d="m8 17 4-4 4 4"/><path d="M20.4 17.5A5 5 0 0 0 18 8.2 7 7 0 0 0 4.3 10.3 4 4 0 0 0 4 18.5"/>',
  message: '<path d="M21 15a4 4 0 0 1-4 4H8l-5 3V6a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"/>',
  arrowRight: '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
};

export function icon(name, className = "") {
  const body = ICONS[name] || ICONS.file;
  return `<svg class="icon ${className}" viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;
}

export function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((element) => {
    if (element.dataset.iconReady === "1") return;
    element.innerHTML = icon(element.dataset.icon);
    element.dataset.iconReady = "1";
  });
}

export function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * Small, safe markdown renderer for model answers.
 * HTML is escaped first, then a limited set of markdown is restored.
 */
export function renderMarkdown(text) {
  const escaped = escapeHtml(String(text ?? "")).replace(/\r\n/g, "\n");
  const codeBlocks = [];

  let source = escaped.replace(/```[^\n]*\n?([\s\S]*?)```/g, (_match, code) => {
    const token = `\u0000CODE${codeBlocks.length}\u0000`;
    codeBlocks.push(code.replace(/\n$/, ""));
    return `\n${token}\n`;
  });

  function inline(value) {
    return value
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  }

  const lines = source.split("\n");
  let html = "";
  let listType = null;

  function closeList() {
    if (listType) {
      html += `</${listType}>`;
      listType = null;
    }
  }

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    const trimmed = line.trim();

    const codeMatch = trimmed.match(/^\u0000CODE(\d+)\u0000$/);
    if (codeMatch) {
      closeList();
      html += `<pre><code>${codeBlocks[Number(codeMatch[1])]}</code></pre>`;
      continue;
    }

    if (!trimmed) {
      closeList();
      if (!html.endsWith('<div class="md-spacer"></div>')) {
        html += '<div class="md-spacer"></div>';
      }
      continue;
    }

    const heading = trimmed.match(/^#{1,4}\s+(.+)$/);
    if (heading) {
      closeList();
      html += `<h4>${inline(heading[1])}</h4>`;
      continue;
    }

    const bullet = trimmed.match(/^[-*•]\s+(.+)$/);
    if (bullet) {
      if (listType !== "ul") {
        closeList();
        html += "<ul>";
        listType = "ul";
      }
      html += `<li>${inline(bullet[1])}</li>`;
      continue;
    }

    const ordered = trimmed.match(/^\d+[.)]\s+(.+)$/);
    if (ordered) {
      if (listType !== "ol") {
        closeList();
        html += "<ol>";
        listType = "ol";
      }
      html += `<li>${inline(ordered[1])}</li>`;
      continue;
    }

    closeList();
    html += `<p>${inline(trimmed)}</p>`;
  }

  closeList();
  return html
    .replace(/\u0000CODE(\d+)\u0000/g, (_match, index) => {
      return `<pre><code>${codeBlocks[Number(index)]}</code></pre>`;
    })
    .replace(/(<div class="md-spacer"><\/div>)+$/, "");
}

export function formatBytes(bytes) {
  const value = Number(bytes) || 0;
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatRelativeTime(isoString) {
  if (!isoString) return "just now";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "just now";
  const seconds = Math.max(0, (Date.now() - date.getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  if (seconds < 604800) return `${Math.floor(seconds / 86400)}d ago`;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function truncate(text, maxLength = 60) {
  const value = String(text ?? "").replace(/\s+/g, " ").trim();
  return value.length > maxLength ? `${value.slice(0, maxLength - 1)}…` : value;
}

export function documentItemHTML(doc, isSelected = false, isViewing = false) {
  const meta = `${doc.pages || 0} ${doc.pages === 1 ? "page" : "pages"} · ${doc.chunks || 0} chunks`;
  const title = `${isSelected ? "Selected for chat · " : ""}${doc.filename}${
    doc.pdf_available === false ? " (preview unavailable)" : ""
  }`;
  const classes = [
    "document-item",
    isSelected ? "is-selected" : "",
    isViewing ? "is-viewing" : "",
  ]
    .filter(Boolean)
    .join(" ");
  return `
    <button type="button" class="${classes}" data-doc-id="${escapeHtml(doc.id)}" aria-pressed="${isSelected}" title="${escapeHtml(title)}">
      <span class="document-item-check">${icon("check")}</span>
      <span class="document-item-icon">${icon("pdf")}</span>
      <span class="document-item-copy">
        <span class="document-item-name">${escapeHtml(doc.filename)}</span>
        <span class="document-item-meta">${escapeHtml(meta)}</span>
      </span>
    </button>`;
}

function sourcesHTML(sources) {
  if (!Array.isArray(sources) || sources.length === 0) return "";
  const chips = sources
    .map((source, index) => {
      const target = escapeHtml(`Open ${source.source || "PDF"}, page ${Number(source.page) || 1}`);
      return `<button type="button" class="source-chip" data-action="source" data-page="${Number(source.page) || 1}" data-source="${escapeHtml(source.source || "")}" data-doc-id="${escapeHtml(source.document_id || "")}" title="${target}" aria-label="Source ${index+1}. ${target}">
        ${icon("book")}<span>[${index + 1}] p.${Number(source.page) || 1}</span>
      </button>`;
    })
    .join("");

  const cards = sources
    .map((source, index) => {
      const score = Number(source.score);
      const scoreLabel = Number.isFinite(score) ? score.toFixed(2) : "—";
      return `<button type="button" class="source-card" data-action="source" data-page="${Number(source.page) || 1}" data-source="${escapeHtml(source.source || "")}" data-doc-id="${escapeHtml(source.document_id || "")}">
        <span class="source-card-head">
          <span>Source ${index + 1} · Page ${Number(source.page) || 1}${source.kind === "table" ? " · Table" : ""}${source.ocr ? " · OCR" : ""}</span>
          <span class="score" title="Cosine similarity between the question and passage. This is not answer confidence.">similarity ${scoreLabel}</span>
        </span>
        <span class="source-card-snippet"><strong>${escapeHtml(source.source || "")}</strong><br>${escapeHtml(source.text || "").replace(/\n/g, "<br>")}</span>
      </button>`;
    })
    .join("");

  return `<div class="sources">
    <div class="source-chips">${chips}</div>
    <button type="button" class="source-details-toggle" data-action="toggle-sources">View source passages</button>
    <div class="source-details" hidden>${cards}</div>
  </div>`;
}

export function messageHTML(message, options = {}) {
  const { isLastAssistant = false, modelLabel = "Qwen 3.5 4B" } = options;
  const messageId = escapeHtml(message.id || "");

  if (message.role === "user") {
    return `<div class="message user" data-message-id="${messageId}">
      <div class="message-main">
        <div class="message-bubble">${renderMarkdown(message.content)}</div>
        <div class="msg-meta">You</div>
      </div>
    </div>`;
  }

  if (message.status === "thinking") {
    return `<div class="message assistant" data-message-id="${messageId}">
      <div class="message-avatar">${icon("sparkles")}</div>
      <div class="message-main">
        <div class="message-bubble">
          <div class="thinking-bubble">
            <span class="thinking-dots"><span></span><span></span><span></span></span>
            <span>${escapeHtml(message.stage || `Thinking with ${modelLabel}`)}</span>
          </div>
        </div>
      </div>
    </div>`;
  }

  const isError = Boolean(message.error);
  const sources = sourcesHTML(message.sources);
  const copyAction = isError
    ? ""
    : `<button type="button" class="message-action" data-action="copy" data-message-id="${messageId}">${icon("copy")}Copy</button>`;
  const regenerateAction = isLastAssistant
    ? `<button type="button" class="message-action" data-action="regenerate" data-message-id="${messageId}">${icon("refresh")}Regenerate</button>`
    : "";
  const retryAction = isError
    ? `<button type="button" class="retry-button" data-action="retry" data-message-id="${messageId}">${icon("refresh")}Try again</button>`
    : "";

  return `<div class="message assistant${isError ? " error" : ""}" data-message-id="${messageId}">
    <div class="message-avatar">${icon(isError ? "alert" : "sparkles")}</div>
    <div class="message-main">
      <div class="message-bubble">${renderMarkdown(message.content)}</div>
      ${sources}
      ${retryAction}
      <div class="message-actions${isError ? " is-visible" : ""}">
        ${copyAction}
        ${regenerateAction}
      </div>
      <div class="msg-meta">${isError ? "Local AI error" : `DocuMind · ${escapeHtml(modelLabel)}`}</div>
    </div>
  </div>`;
}

export function emptyChatHTML(docs) {
  const selected = Array.isArray(docs) ? docs.filter(Boolean) : docs ? [docs] : [];

  if (!selected.length) {
    return `<div class="chat-empty no-doc">
      <div class="chat-empty-orb">${icon("sparkles")}</div>
      <h2>Local answers, grounded in your pages</h2>
      <p>Select one or more PDFs in the sidebar, then ask questions. Everything stays on this computer.</p>
      <button type="button" class="primary-button" data-action="upload">
        ${icon("upload")}<span>Upload a PDF</span>
      </button>
    </div>`;
  }

  const unindexed = selected.filter((doc) => doc.status !== "indexed");
  const statusNote = unindexed.length
    ? `<p class="setting-help">Not indexed yet: ${escapeHtml(
        unindexed.map((doc) => doc.filename).join(", ")
      )}. Re-upload to make them searchable.</p>`
    : "";

  const chips = selected
    .map(
      (doc) =>
        `<div class="chat-empty-doc">${icon("pdf")}<span>${escapeHtml(doc.filename)}</span></div>`
    )
    .join("");

  const heading =
    selected.length === 1 ? "Ask this document anything" : `Ask these ${selected.length} documents anything`;

  return `<div class="chat-empty">
    <div class="chat-empty-orb">${icon("sparkles")}</div>
    <h2>${heading}</h2>
    <p>Answers come from passages retrieved across your selected PDFs, with page references you can open.</p>
    <div class="chat-empty-docs">${chips}</div>
    <div class="prompt-row">
      <button type="button" class="prompt-chip" data-prompt="Summarize the key points">Summarize the key points</button>
      <button type="button" class="prompt-chip" data-prompt="What should I know about these documents?">What should I know?</button>
    </div>
    ${statusNote}
  </div>`;
}

export function historyItemHTML(session, isActive, docName) {
  const title = session.title || "New conversation";
  const messageCount = Array.isArray(session.messages) ? session.messages.length : 0;
  const names = Array.isArray(docName) ? docName : docName ? [docName] : [];
  const docLabel = names.length ? truncate(names.join(", "), 64) : "Document unavailable";
  return `<div class="history-item${isActive ? " is-active" : ""}" data-session-id="${escapeHtml(session.id)}" role="button" tabindex="0">
    <span class="history-icon">${icon("message")}</span>
    <span class="history-copy">
      <span class="history-title">${escapeHtml(title)}</span>
      <span class="history-meta">${escapeHtml(docLabel)} · ${messageCount} ${messageCount === 1 ? "message" : "messages"} · ${formatRelativeTime(session.updatedAt)}</span>
    </span>
    <button type="button" class="history-delete" data-delete-session="${escapeHtml(session.id)}" title="Delete conversation" aria-label="Delete conversation">
      ${icon("trash")}
    </button>
  </div>`;
}

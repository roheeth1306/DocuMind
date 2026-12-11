/* Local persistence for preferences and conversation history. */

const PREFS_KEY = "documind.prefs.v1";
const SESSIONS_KEY = "documind.sessions.v1";
const MAX_SESSIONS = 60;

export function uid() {
  if (globalThis.crypto && typeof globalThis.crypto.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `m${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
}

function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

export const store = {
  loadPrefs() {
    const saved = readJson(PREFS_KEY, {});
    return {
      topK: Number(saved.topK) || 6,
      selectedDocIds: Array.isArray(saved.selectedDocIds) ? saved.selectedDocIds : [],
      activeDocId: saved.activeDocId || null,
      activeSessionByDoc: saved.activeSessionByDoc || {},
      layout: saved.layout || {},
    };
  },

  savePrefs(prefs) {
    return writeJson(PREFS_KEY, prefs);
  },

  loadSessions() {
    const sessions = readJson(SESSIONS_KEY, []);
    return Array.isArray(sessions) ? sessions : [];
  },

  getSession(id) {
    if (!id) return null;
    return this.loadSessions().find((session) => session.id === id) || null;
  },

  saveSession(session) {
    if (!session || !session.id) return;
    const sessions = this.loadSessions();
    const index = sessions.findIndex((item) => item.id === session.id);
    const record = { ...session, updatedAt: session.updatedAt || new Date().toISOString() };
    if (index >= 0) {
      sessions[index] = record;
    } else {
      sessions.unshift(record);
    }
    sessions.sort(
      (a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime()
    );
    writeJson(SESSIONS_KEY, sessions.slice(0, MAX_SESSIONS));
  },

  deleteSession(id) {
    const sessions = this.loadSessions().filter((session) => session.id !== id);
    writeJson(SESSIONS_KEY, sessions);
  },

  clearSessions() {
    writeJson(SESSIONS_KEY, []);
  },

  sessionsForDocument(documentId) {
    return this.loadSessions().filter(
      (session) => session.documentId === documentId
    );
  },
};

export function newSession(documentId) {
  const now = new Date().toISOString();
  return {
    id: uid(),
    documentId,
    title: "",
    messages: [],
    createdAt: now,
    updatedAt: now,
  };
}

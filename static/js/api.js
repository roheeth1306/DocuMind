/* Local API client. All requests stay on this machine. */

export class ApiError extends Error {
  constructor(message, status = 0, body = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers || {}),
      },
    });
  } catch (error) {
    throw new ApiError(
      "Cannot reach the DocuMind server. Make sure it is still running.",
      0,
      null
    );
  }

  let body = null;
  const text = await response.text();
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }

  if (!response.ok) {
    const detail =
      (body && body.detail) ||
      `Request failed with status ${response.status}.`;
    throw new ApiError(detail, response.status, body);
  }
  return body;
}

export const api = {
  health() {
    return request("/api/health");
  },

  documents() {
    return request("/api/documents");
  },

  page(documentId, pageNumber, { zoom = 1, query = "", hit = 0 } = {}) {
    const params = new URLSearchParams({ zoom: String(zoom) });
    if (query) {
      params.set("q", query);
      params.set("hit", String(hit));
    }
    return request(
      `/api/documents/${encodeURIComponent(documentId)}/page/${pageNumber}?${params}`
    );
  },

  search(documentId, query) {
    const params = new URLSearchParams({ q: query });
    return request(
      `/api/documents/${encodeURIComponent(documentId)}/search?${params}`
    );
  },

  chat({ documentIds, question, topK }) {
    return request("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        document_ids: documentIds,
        question,
        top_k: topK,
      }),
    });
  },

  job(jobId) {
    return request(`/api/jobs/${encodeURIComponent(jobId)}`);
  },

  clearDocuments() {
    return request("/api/documents", { method: "DELETE" });
  },

  /**
   * Upload with XMLHttpRequest so the modal can show real upload progress.
   * Resolves with the 202 job payload.
   */
  uploadPdf(file, onProgress = () => {}) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/documents/upload");
      xhr.responseType = "json";

      xhr.upload.addEventListener("progress", (event) => {
        if (event.lengthComputable) {
          onProgress((event.loaded / event.total) * 100);
        }
      });

      xhr.addEventListener("load", () => {
        let body = xhr.response;
        if (!body && xhr.responseText) {
          try {
            body = JSON.parse(xhr.responseText);
          } catch {
            body = null;
          }
        }
        if (xhr.status >= 200 && xhr.status < 300 && body) {
          resolve(body);
        } else {
          reject(
            new ApiError(
              (body && body.detail) || `Upload failed (${xhr.status}).`,
              xhr.status,
              body
            )
          );
        }
      });

      xhr.addEventListener("error", () => {
        reject(
          new ApiError(
            "Cannot reach the DocuMind server. Make sure it is still running."
          )
        );
      });

      const form = new FormData();
      form.append("file", file, file.name);
      xhr.send(form);
    });
  },
};

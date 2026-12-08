/**
 * The only frontend-to-API seam.
 *
 * The production build is served by FastAPI, so every URL is same-origin by
 * default. VITE_API_BASE can point at the backend during `npm run dev` when the
 * Vite proxy is not enough. No secrets, tokens, or third-party hosts.
 */

const API_BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/+$/, "");

function url(path) {
  return `${API_BASE}${path}`;
}

async function request(path, options = {}) {
  const headers = { Accept: "application/json", ...(options.headers || {}) };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let response;
  try {
    response = await fetch(url(path), { ...options, headers });
  } catch (cause) {
    throw new Error(
      "Cannot reach the Parchahi API. Start the server with `python serve.py`.",
      { cause },
    );
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (body && body.detail) {
        detail =
          typeof body.detail === "string"
            ? body.detail
            : JSON.stringify(body.detail);
      }
    } catch {
      // Keep the status-based message when the body is not JSON.
    }
    throw new Error(detail);
  }

  if (response.status === 204) {
    return null;
  }

  const type = response.headers.get("content-type") || "";
  return type.includes("application/json") ? response.json() : response;
}

export async function enrollDemo(name) {
  return request("/demo/enroll", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export async function enroll(name, selfiesBase64) {
  return request("/enroll", {
    method: "POST",
    body: JSON.stringify({ name, selfies: selfiesBase64 }),
  });
}

export async function deleteFacePrint(userId) {
  return request(`/enroll/${userId}`, { method: "DELETE" });
}

export async function loadDemo(userId) {
  return request("/demo/load", {
    method: "POST",
    body: JSON.stringify({ user_id: userId }),
  });
}

export async function scan(userId) {
  return request("/scan", {
    method: "POST",
    body: JSON.stringify({ user_id: userId }),
  });
}

export async function listCases(userId) {
  return request(`/cases/${userId}`);
}

export function mediaUrl(caseId) {
  return url(`/media/${caseId}`);
}

export async function confirm(caseId, isMe, nonConsensual) {
  return request(`/cases/${caseId}/confirm`, {
    method: "POST",
    body: JSON.stringify({ is_me: isMe, non_consensual: nonConsensual }),
  });
}

/** The deterministic draft notice as text, before or after the clock starts. */
export async function noticeDraft(caseId, name = "") {
  const query = name ? `?name=${encodeURIComponent(name)}` : "";
  return request(`/cases/${caseId}/notice_draft${query}`);
}

export async function createNotice(caseId, name = "") {
  return request(`/cases/${caseId}/notice`, {
    method: "POST",
    body: JSON.stringify({ name: name || null }),
  });
}

export async function timewarp(caseId) {
  return request(`/timewarp/${caseId}`, { method: "POST" });
}

export function packetUrl(caseId) {
  return url(`/cases/${caseId}/packet`);
}

export async function audit(caseId) {
  return request(`/audit/${caseId}`);
}

/**
 * Optional online check. The Watch button is always visible; the server's
 * /online/status decides whether the panel is enabled and whether uploads are
 * accepted by the active provider.
 */
export async function onlineStatus() {
  return request("/online/status");
}

export async function onlineCheck(subjectLabel, consent, { imageUrl, photoBase64 } = {}) {
  const body = { subject_label: subjectLabel, consent };
  if (imageUrl) body.image_url = imageUrl;
  if (photoBase64) body.photo = photoBase64;
  return request("/online/check", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

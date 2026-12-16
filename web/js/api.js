// Thin JSON client. Token-based so the same API serves a future mobile app.
let token = localStorage.getItem("omi.token");

// Views keep page state in memory; it belongs to the signed-in person, so it is cleared when they change.
const sessionHooks = [];
export function onSessionChange(fn) { sessionHooks.push(fn); }

export function setToken(tok) {
  sessionHooks.forEach((f) => f());
  token = tok;
  if (tok) localStorage.setItem("omi.token", tok); else localStorage.removeItem("omi.token");
}
export function hasToken() { return !!token; }

export class ApiError extends Error {
  constructor(status, body) { super(body.error || "error"); this.status = status; this.body = body; }
}

export async function api(method, path, body) {
  let r, data;
  try {
    if (window.OMI_BACKEND) {
      // Static build (GitHub Pages): the same Python API runs in the browser (see docs/backend.js)
      r = await window.OMI_BACKEND(method, path, token ? "Bearer " + token : "", body ? JSON.stringify(body) : "");
      data = r.data;
    } else {
      r = await fetch(path, {
        method,
        headers: Object.assign({ "Content-Type": "application/json" }, token ? { Authorization: "Bearer " + token } : {}),
        body: body ? JSON.stringify(body) : undefined,
      });
      data = await r.json().catch(() => ({}));
    }
  } catch (e) {
    throw new ApiError(0, { error: "network" });
  }
  if (!r.ok) {
    if (r.status === 401 && path !== "/api/login") {
      setToken(null);
      window.dispatchEvent(new Event("omi:logout"));
    }
    throw new ApiError(r.status, data);
  }
  return data;
}

export const get = (p) => api("GET", p);
export const post = (p, b) => api("POST", p, b);
export const put = (p, b) => api("PUT", p, b);
export const del = (p) => api("DELETE", p);

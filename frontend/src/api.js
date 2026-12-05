const BASE = import.meta.env.VITE_API_URL || "/api";

async function request(path, options) {
  let res;
  try {
    res = await fetch(BASE + path, options);
  } catch {
    throw new Error("Cannot reach the backend. Is it running on port 8000?");
  }
  if (!res.ok) {
    let message = res.statusText;
    try {
      message = (await res.json()).detail || message;
    } catch {}
    throw new Error(typeof message === "string" ? message : "Request failed");
  }
  return res.json();
}

export const uploadZip = (file) => {
  const form = new FormData();
  form.append("file", file);
  return request("/repos/zip", { method: "POST", body: form });
};
export const importGithub = (url) =>
  request("/repos/github", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) });
export const getSummary = (id) => request(`/repos/${id}/summary`);
export const getExplanation = (id) => request(`/repos/${id}/explanation`);
export const getFiles = (id) => request(`/repos/${id}/files`);
export const getArchitecture = (id) => request(`/repos/${id}/architecture`);
export const getFlow = (id) => request(`/repos/${id}/flow`);
export const locateBug = (id, trace) =>
  request(`/repos/${id}/bug`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ trace }) });

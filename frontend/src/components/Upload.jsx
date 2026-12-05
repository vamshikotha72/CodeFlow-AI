import { useRef, useState } from "react";
import { importGithub, uploadZip } from "../api.js";

export default function Upload({ onReady }) {
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [drag, setDrag] = useState(false);
  const fileRef = useRef(null);

  const run = async (label, job) => {
    setError("");
    setBusy(label);
    try {
      onReady(await job());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  };

  const pickFile = (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".zip")) return setError("Please choose a .zip file.");
    run("Reading your zip and mapping its imports…", () => uploadZip(file));
  };

  return (
    <main className="upload">
      <h1>Get oriented in an unfamiliar repo</h1>
      <p className="lede">Upload a project and see how it is built, what each file does, how the code flows, and where a bug lives.</p>

      <div className="upload-grid">
        <div
          className={`drop ${drag ? "drag" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); pickFile(e.dataTransfer.files[0]); }}
        >
          <h2>Upload a zip</h2>
          <p>Drop a .zip of your project here (max 50 MB).</p>
          <input ref={fileRef} type="file" accept=".zip" hidden onChange={(e) => pickFile(e.target.files[0])} />
          <button className="btn primary" disabled={!!busy} onClick={() => fileRef.current.click()}>Choose zip file</button>
        </div>

        <form
          className="gh"
          onSubmit={(e) => { e.preventDefault(); if (url.trim()) run("Downloading the repo from GitHub…", () => importGithub(url.trim())); }}
        >
          <h2>Or paste a GitHub link</h2>
          <p>Public repositories only.</p>
          <input type="url" placeholder="https://github.com/owner/repo" value={url} onChange={(e) => setUrl(e.target.value)} aria-label="GitHub repository URL" />
          <button className="btn primary" disabled={!!busy || !url.trim()}>Analyze repository</button>
        </form>
      </div>

      {busy && <div className="status"><span className="spinner" aria-hidden="true" />{busy}</div>}
      {error && <div className="status error" role="alert">{error}</div>}
    </main>
  );
}

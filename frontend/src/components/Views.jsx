import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import { getArchitecture, getExplanation, getFiles, getFlow, getSummary, locateBug } from "../api.js";
import { useAsync } from "../useAsync.js";
import Graph from "./Graph.jsx";
import Player from "./Player.jsx";
import { AiNotice, ErrorBox, Loading } from "./Status.jsx";

function Markdown({ children }) {
  return <div className="prose"><ReactMarkdown>{children}</ReactMarkdown></div>;
}

export function TextView({ id, fetcher, what }) {
  const { loading, error, data } = useAsync(() => fetcher(id), [id]);
  if (loading) return <Loading what={what} />;
  if (error) return <ErrorBox message={error} />;
  return (
    <>
      <AiNotice ai={data.ai} />
      <Markdown>{data.markdown}</Markdown>
    </>
  );
}
export const SummaryView = ({ id }) => <TextView id={id} fetcher={getSummary} what="Writing the project summary…" />;
export const ExplanationView = ({ id }) => <TextView id={id} fetcher={getExplanation} what="Reading the code and writing the explanation…" />;

export function ArchitectureView({ id }) {
  const { loading, error, data } = useAsync(() => getArchitecture(id), [id]);
  if (loading) return <Loading what="Building the architecture map…" />;
  if (error) return <ErrorBox message={error} />;
  const groups = [...new Set(data.nodes.map((n) => n.group))];
  return (
    <>
      <p className="hint">Columns show distance from the entry file: the first column is where execution starts, each next column is what it pulls in. Arrows point from a file to the files it imports.</p>
      <Graph nodes={data.nodes} edges={data.edges} />
      {data.hidden > 0 && <p className="hint">Showing the {data.nodes.length} most connected files; {data.hidden} more are hidden to keep the map readable.</p>}
      {data.cycles.length > 0 && (
        <div className="notice warn">
          <strong>Circular imports found.</strong> These files import each other, which often causes hard-to-trace bugs:
          <ul>{data.cycles.map((c, i) => <li key={i}>{c.join(" ↔ ")}</li>)}</ul>
        </div>
      )}
      <AiNotice ai={data.text.ai} />
      <Markdown>{data.text.markdown}</Markdown>
      <p className="hint">Folders in this map: {groups.join(", ")}</p>
    </>
  );
}

export function FilesView({ id }) {
  const { loading, error, data } = useAsync(() => getFiles(id), [id]);
  const [q, setQ] = useState("");
  const rows = useMemo(() => {
    if (!data) return [];
    const needle = q.toLowerCase();
    return data.files.filter((f) => !needle || f.path.toLowerCase().includes(needle) || f.brief.toLowerCase().includes(needle) || f.role.toLowerCase().includes(needle));
  }, [data, q]);
  if (loading) return <Loading what="Describing each file (the first time takes a little while)…" />;
  if (error) return <ErrorBox message={error} />;
  return (
    <>
      <AiNotice ai={data.ai} />
      <input className="search" placeholder="Filter by file name, folder or description" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter files" />
      <table className="files">
        <thead><tr><th>File</th><th>What it does</th><th>Lines</th></tr></thead>
        <tbody>
          {rows.map((f) => (
            <tr key={f.path}>
              <td><code>{f.path}</code><small>{f.language}</small></td>
              <td>{f.brief}</td>
              <td className="num">{f.lines}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

export function FlowView({ id }) {
  const { loading, error, data } = useAsync(() => getFlow(id), [id]);
  if (loading) return <Loading what="Tracing the code flow…" />;
  if (error) return <ErrorBox message={error} />;
  return (
    <>
      <p className="hint">Starts at the entry file and follows imports level by level (breadth-first). Each step lights up the next file and the import that led to it.</p>
      <Player nodes={data.nodes} edges={data.edges} steps={data.steps} />
      {data.truncated && <p className="hint">Long repo: the animation stops after the first 60 files.</p>}
    </>
  );
}

const PLACEHOLDER = `Paste a stack trace, an error message, or describe the bug.

Example:
Traceback (most recent call last):
  File "app/main.py", line 42, in create_order
    total = pricing.compute(cart)
  File "app/pricing.py", line 17, in compute
    return sum(i.price * i.qty for i in cart.items)
AttributeError: 'NoneType' object has no attribute 'items'`;

export function BugView({ id }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [done, setDone] = useState(false);

  const submit = async () => {
    setBusy(true); setError(""); setResult(null); setDone(false);
    try {
      setResult(await locateBug(id, text));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <textarea className="trace" rows={8} placeholder={PLACEHOLDER} value={text} onChange={(e) => setText(e.target.value)} aria-label="Stack trace or bug description" />
      <div className="row">
        <button className="btn primary" disabled={busy || text.trim().length < 10} onClick={submit}>{busy ? "Tracing…" : "Find the bug"}</button>
        <span className="hint">A full stack trace gives an exact answer. A plain description gives a ranked guess.</span>
      </div>
      {error && <ErrorBox message={error} />}
      {result && (
        <>
          {result.mode === "search" && <p className="notice">No stack trace was recognised, so these files are ranked guesses based on your description. The last one is the most likely.</p>}
          <Player nodes={result.nodes} edges={result.edges} steps={result.steps} bug onFinish={() => setDone(true)} />
          {done && (
            <section className="reveal">
              <h3>{result.culprit}{result.snippet.highlight ? `:${result.snippet.highlight}` : ""}</h3>
              {result.snippet.text && (
                <pre className="code">
                  {result.snippet.text.split("\n").map((line, i) => {
                    const n = result.snippet.start + i;
                    return <div key={n} className={n === result.snippet.highlight ? "hl" : ""}><span className="ln">{n}</span>{line}</div>;
                  })}
                </pre>
              )}
              <Markdown>{result.explanation}</Markdown>
              {result.impacted.length > 0 && <p className="hint">Files that depend on it and may be affected: {result.impacted.join(", ")}</p>}
            </section>
          )}
        </>
      )}
    </>
  );
}

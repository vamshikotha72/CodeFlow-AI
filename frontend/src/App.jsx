import { useState } from "react";
import Options, { OPTIONS } from "./components/Options.jsx";
import Upload from "./components/Upload.jsx";
import { ArchitectureView, BugView, ExplanationView, FilesView, FlowView, SummaryView } from "./components/Views.jsx";

const VIEWS = {
  architecture: ArchitectureView, explanation: ExplanationView, files: FilesView,
  flow: FlowView, bug: BugView, summary: SummaryView,
};

export default function App() {
  const [repo, setRepo] = useState(null);
  const [active, setActive] = useState(null);

  if (!repo) return <Upload onReady={setRepo} />;

  const View = active ? VIEWS[active] : null;
  const stats = repo.stats;
  return (
    <div className="app">
      <header className="top">
        <div>
          <h1 className="repo">{repo.name}</h1>
          <p className="meta">
            {stats.code_files} code files · {stats.lines.toLocaleString()} lines
            {repo.stack.length > 0 && ` · ${repo.stack.slice(0, 5).join(", ")}`}
          </p>
        </div>
        <button className="btn" onClick={() => { setRepo(null); setActive(null); }}>Analyze another repo</button>
      </header>

      {!active ? (
        <section>
          <h2 className="choose">What do you want to understand?</h2>
          <Options onPick={setActive} />
        </section>
      ) : (
        <div className="layout">
          <nav className="side" aria-label="Views">
            {OPTIONS.map((o) => (
              <button key={o.id} className={o.id === active ? "on" : ""} aria-current={o.id === active} onClick={() => setActive(o.id)}>{o.title}</button>
            ))}
          </nav>
          <section className="content">
            <h2>{OPTIONS.find((o) => o.id === active).title}</h2>
            <View key={active + repo.id} id={repo.id} />
          </section>
        </div>
      )}
    </div>
  );
}

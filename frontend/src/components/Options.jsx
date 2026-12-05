export const OPTIONS = [
  { id: "architecture", title: "Architecture", blurb: "A map of the files and how they depend on each other." },
  { id: "explanation", title: "Code explanation", blurb: "A written walkthrough of how the code works, in plain English." },
  { id: "files", title: "File guide", blurb: "A one-line description of what each file does." },
  { id: "flow", title: "Code-flow animation", blurb: "Watch execution move from the entry file through the repo." },
  { id: "bug", title: "Bug-finder animation", blurb: "Paste an error and watch it trace to the file that causes it." },
  { id: "summary", title: "Project summary", blurb: "What the project is, its stack, and where to start reading." },
];

export default function Options({ onPick }) {
  return (
    <div className="options">
      {OPTIONS.map((o) => (
        <button key={o.id} className="option" onClick={() => onPick(o.id)}>
          <strong>{o.title}</strong>
          <span>{o.blurb}</span>
        </button>
      ))}
    </div>
  );
}

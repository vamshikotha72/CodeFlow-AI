import { useEffect, useState } from "react";
import Graph from "./Graph.jsx";

/** Graph + playback controls. Used by both the code-flow animation and the bug-finder animation. */
export default function Player({ nodes, edges, steps, bug = false, onFinish }) {
  const [current, setCurrent] = useState(-1);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1200);
  const last = steps.length - 1;

  useEffect(() => {
    setCurrent(-1);
    setPlaying(false);
  }, [steps]);

  useEffect(() => {
    if (!playing) return;
    if (current >= last) {
      setPlaying(false);
      return;
    }
    const t = setTimeout(() => setCurrent((c) => c + 1), speed);
    return () => clearTimeout(t);
  }, [playing, current, speed, last]);

  useEffect(() => {
    if (current === last && last >= 0 && onFinish) onFinish();
  }, [current, last]);

  const step = current >= 0 ? steps[current] : null;
  const play = () => {
    if (current >= last) setCurrent(-1);
    setPlaying(true);
    if (current < 0 || current >= last) setCurrent(0);
  };

  return (
    <div className="player">
      <Graph nodes={nodes} edges={edges} steps={steps} current={current} bug={bug} />
      <div className="controls">
        <button className="btn primary" onClick={playing ? () => setPlaying(false) : play}>
          {playing ? "Pause" : current >= last ? "Replay" : current < 0 ? "Play" : "Resume"}
        </button>
        <button className="btn" disabled={current <= 0} onClick={() => { setPlaying(false); setCurrent((c) => c - 1); }}>Back</button>
        <button className="btn" disabled={current >= last} onClick={() => { setPlaying(false); setCurrent((c) => c + 1); }}>Next step</button>
        <button className="btn" onClick={() => { setPlaying(false); setCurrent(-1); }}>Reset</button>
        <label className="speed">
          Speed
          <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
            <option value={2200}>Slow</option>
            <option value={1200}>Normal</option>
            <option value={500}>Fast</option>
          </select>
        </label>
        <span className="progress">{current < 0 ? "Not started" : `Step ${current + 1} of ${steps.length}`}</span>
      </div>
      <div className={`stepbox ${step?.culprit ? "bug" : ""}`} aria-live="polite">
        {step ? (
          <>
            <p className="steptitle">{step.label}</p>
            <p className="stepnote">{step.note}</p>
          </>
        ) : (
          <p className="stepnote">Press Play to walk through the {bug ? "failing call path" : "code flow"} one file at a time.</p>
        )}
      </div>
    </div>
  );
}

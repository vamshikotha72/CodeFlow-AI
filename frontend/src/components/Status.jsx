export function Loading({ what }) {
  return <div className="status"><span className="spinner" aria-hidden="true" />{what}</div>;
}

export function ErrorBox({ message }) {
  return <div className="status error" role="alert">{message}</div>;
}

export function AiNotice({ ai }) {
  if (ai) return null;
  return (
    <p className="notice">
      This was generated from static analysis only. Add a free <code>GEMINI_API_KEY</code> to <code>backend/.env</code> for richer, AI-written explanations.
    </p>
  );
}

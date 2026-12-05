import { useEffect, useState } from "react";

// Runs `fn` when `deps` change and tracks loading / error / data.
export function useAsync(fn, deps) {
  const [state, setState] = useState({ loading: true, error: null, data: null });
  useEffect(() => {
    let alive = true;
    setState({ loading: true, error: null, data: null });
    fn()
      .then((data) => alive && setState({ loading: false, error: null, data }))
      .catch((error) => alive && setState({ loading: false, error: error.message, data: null }));
    return () => { alive = false; };
  }, deps);
  return state;
}

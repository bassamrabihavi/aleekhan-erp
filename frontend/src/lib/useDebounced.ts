// The value after `ms` without change (server search while typing, one request per pause).
import { useEffect, useState } from "react";

import { SEARCH_DEBOUNCE_MS } from "../components/SearchPicker";

export function useDebounced(value: string, ms = SEARCH_DEBOUNCE_MS): string {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => { setV(value); }, ms);
    return () => { clearTimeout(t); };
  }, [value, ms]);
  return v;
}

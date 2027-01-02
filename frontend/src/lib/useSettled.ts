import { useEffect, useState } from "react";

/** `value` once it has not changed for `ms`: a search asks the server after the typing, not for each letter. */
export function useSettled<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => { setSettled(value); }, ms);
    return () => { clearTimeout(t); };
  }, [value, ms]);
  return settled;
}

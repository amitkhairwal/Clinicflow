import { useEffect } from "react";

const EVENTS = [
  "mousemove",
  "mousedown",
  "keydown",
  "touchstart",
  "scroll",
] as const;

// Calls onIdle once the person has done nothing for `minutes`. This is a courtesy for a screen
// left open on a shared desk. It is not a security boundary: the server's own token expires too.
export function useIdleLogout(
  minutes: number,
  active: boolean,
  onIdle: () => void,
): void {
  useEffect(() => {
    if (!active) return;
    let timer = window.setTimeout(onIdle, minutes * 60_000);
    const reset = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(onIdle, minutes * 60_000);
    };
    EVENTS.forEach((e) => window.addEventListener(e, reset, { passive: true }));
    return () => {
      window.clearTimeout(timer);
      EVENTS.forEach((e) => window.removeEventListener(e, reset));
    };
  }, [minutes, active, onIdle]);
}

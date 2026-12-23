import { useCallback, useEffect, useState } from "react";
import { api, RunDetail, RunEvent } from "./api";

export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => { setData(null); }, deps);
  useEffect(() => {
    let live = true;
    load().then((d) => { if (live) { setData(d); setError(""); } })
      .catch((e: Error) => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [...deps, tick]);
  return { data, error, reload: useCallback(() => setTick((t) => t + 1), []) };
}

/** Follows a run through Server-Sent Events. Everything shown comes from persisted backend state. */
export function useRun(runId: string | null) {
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    setDetail(null);
    setEvents([]);
    if (!runId) return;
    let live = true;
    let timer: number | undefined;
    const reload = () => api.run(runId).then((d) => { if (live) setDetail(d); }).catch(() => {});
    reload();
    const source = new EventSource(`/api/runs/${runId}/events`);
    source.onmessage = (message) => {
      const event = JSON.parse(message.data) as RunEvent;
      setEvents((old) => (old.some((e) => e.seq === event.seq) ? old : [...old, event]));
      window.clearTimeout(timer);
      timer = window.setTimeout(reload, 120);
    };
    source.addEventListener("end", () => { source.close(); reload(); });
    return () => { live = false; source.close(); window.clearTimeout(timer); };
  }, [runId, version]);

  return { detail, events, refresh };
}

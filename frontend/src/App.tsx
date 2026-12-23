import { useState } from "react";
import { api } from "./api";
import { useLoad } from "./hooks";
import { ErrorNote } from "./components/ui";
import { Command } from "./views/Command";
import { Dashboard, Go } from "./views/Dashboard";
import { Activity, Approvals, DataView } from "./views/Records";

const VIEWS: [string, string][] = [["command", "Command Centre"], ["dashboard", "Dashboard"], ["data", "Event data"],
  ["approvals", "Approvals"], ["activity", "Activity"]];

function Logo() {
  return (
    <svg viewBox="0 0 40 40" className="h-9 w-9" aria-hidden="true">
      <circle cx="20" cy="20" r="19" fill="#541D2A" />
      {[[20, 7], [32, 16], [28, 31], [12, 31], [8, 16]].map(([x, y]) => (
        <g key={`${x}-${y}`}><line x1="20" y1="20" x2={x} y2={y} stroke="#B6A797" /><circle cx={x} cy={y} r="2.4" fill="#F7F2E9" /></g>
      ))}
      <circle cx="20" cy="20" r="4.5" fill="#D6A45C" />
    </svg>
  );
}

export function App() {
  const [ws, setWs] = useState("kreya");
  const [view, setView] = useState("command");
  const [section, setSection] = useState("events");
  const [runId, setRunId] = useState<string | null>(null);
  const [epoch, setEpoch] = useState(0);
  const [notice, setNotice] = useState("");
  const health = useLoad(api.health, []);
  const workspaces = useLoad(api.workspaces, [epoch]);
  const current = workspaces.data?.find((w) => w.id === ws);

  const go: Go = (nextView, nextSection, nextRun) => {
    setView(nextView);
    if (nextSection) setSection(nextSection);
    if (nextRun) setRunId(nextRun);
  };

  async function reset() {
    if (!window.confirm("Reset all four demo workspaces and erase execution history?")) return;
    try { await api.reset(); setRunId(null); setEpoch((e) => e + 1); setNotice(""); }
    catch (e) { setNotice((e as Error).message); }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 pb-16">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-taupe py-4">
        <div className="flex items-center gap-3"><Logo />
          <div><h1 className="font-display text-2xl tracking-[.35em] text-wine">SYNTRA</h1><p className="label">Event orchestration</p></div>
        </div>
        <nav className="flex flex-wrap gap-1">
          {VIEWS.map(([key, label]) => (
            <button key={key} onClick={() => setView(key)} className={`cursor-pointer border-b-2 px-3 py-1 text-sm ${view === key ? "border-burgundy font-semibold text-burgundy" : "border-transparent"}`}>{label}</button>
          ))}
        </nav>
      </header>
      <div className="my-4 flex flex-wrap items-center gap-2">
        {workspaces.data?.map((w) => (
          <button key={w.id} className={`btn ${w.id === ws ? "btn-solid" : ""}`} onClick={() => { setWs(w.id); setRunId(null); }}>{w.name}</button>
        ))}
        <button className="ml-auto cursor-pointer text-xs underline" onClick={reset}>Reset demo data</button>
      </div>
      {current && <p className="mb-4 text-sm">{current.organisation} · {current.event_type} · {current.start_date} to {current.end_date}<span className="ml-2 rounded-full bg-cream px-2 py-0.5 text-xs">Illustrative demo data</span></p>}
      <ErrorNote message={health.error || workspaces.error || notice} />
      {health.data && !health.data.llm_configured && <ErrorNote message={health.data.setup_message!} />}
      <main key={`${ws}-${epoch}`}>
        {view === "command" && <Command ws={ws} health={health.data} runId={runId} onRun={setRunId} />}
        {view === "dashboard" && <Dashboard ws={ws} go={go} />}
        {view === "data" && <DataView ws={ws} section={section} go={go} />}
        {view === "approvals" && <Approvals ws={ws} />}
        {view === "activity" && <Activity ws={ws} go={go} />}
      </main>
    </div>
  );
}

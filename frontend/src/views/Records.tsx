import { api } from "../api";
import { useLoad } from "../hooks";
import { ApprovalCard } from "../components/ApprovalCard";
import { AGENT_NAMES, Badge, Card, ErrorNote, Json, Table } from "../components/ui";
import type { Go } from "./Dashboard";

export const SECTIONS = ["events", "venues", "participants", "teams", "people", "tasks", "announcements"];

export function DataView({ ws, section, go }: { ws: string; section: string; go: Go }) {
  const { data, error } = useLoad(() => api.section(ws, section), [ws, section]);
  return (
    <Card>
      <div className="mb-3 flex flex-wrap gap-2">
        {SECTIONS.map((s) => <button key={s} className={`btn capitalize ${s === section ? "btn-solid" : ""}`} onClick={() => go("data", s)}>{s}</button>)}
      </div>
      <ErrorNote message={error} />
      {data && <Table rows={data} />}
    </Card>
  );
}

export function Approvals({ ws }: { ws: string }) {
  const { data, error, reload } = useLoad(() => api.approvals(ws), [ws]);
  return (
    <div className="space-y-3">
      <ErrorNote message={error} />
      {data && !data.length && <Card title="Approvals"><p className="text-sm text-sage">No proposals yet. Agents create them when a command asks for a change.</p></Card>}
      {data?.map((a) => <ApprovalCard key={a.id} item={a} onDecided={reload} />)}
    </div>
  );
}

export function Activity({ ws, go }: { ws: string; go: Go }) {
  const runs = useLoad(() => api.runs(ws), [ws]);
  const log = useLoad(() => api.activity(ws), [ws]);
  return (
    <div className="space-y-4">
      <ErrorNote message={runs.error || log.error} />
      <Card title="Orchestration runs">
        {runs.data && !runs.data.length && <p className="text-sm text-sage">No runs yet.</p>}
        {runs.data?.map((r) => (
          <button key={r.id} className="mb-2 flex w-full cursor-pointer justify-between gap-3 border-b border-cream pb-2 text-left text-sm" onClick={() => go("command", undefined, r.id)}>
            <span>{r.command}<span className="block text-xs text-sage">{new Date(r.created_at).toLocaleString()}</span></span><Badge status={r.status} />
          </button>
        ))}
      </Card>
      <Card title="Agent assignments">
        {log.data?.tasks.map((t) => (
          <div key={t.id} className="mb-2 flex justify-between gap-3 text-sm"><span><b>{AGENT_NAMES[t.agent]}</b> — {t.instruction}</span><Badge status={t.status} /></div>
        ))}
      </Card>
      <Card title="Tool executions">
        {log.data?.tool_calls.map((c) => (
          <details key={c.id} className="mb-1 text-sm">
            <summary className="cursor-pointer"><code className="mr-2">{c.tool}</code><span className="mr-2 text-sage">{AGENT_NAMES[c.agent]}</span><Badge status={c.status} /></summary>
            <Json value={{ arguments: c.arguments, result: c.result }} />
          </details>
        ))}
      </Card>
      <Card title="Audit log">
        {log.data?.audit.map((a) => (
          <details key={a.id} className="mb-1 text-sm"><summary className="cursor-pointer">{new Date(a.created_at).toLocaleString()} · {a.actor} · {a.action}</summary><Json value={a.detail} /></details>
        ))}
      </Card>
    </div>
  );
}

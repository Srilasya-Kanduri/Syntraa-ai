import { api } from "../api";
import { useLoad } from "../hooks";
import { AGENT_NAMES, Badge, Card, ErrorNote } from "../components/ui";

export type Go = (view: string, section?: string, runId?: string) => void;

const Bar = ({ percent }: { percent: number }) => (
  <div className="h-1.5 rounded-full bg-cream"><div className="h-1.5 rounded-full bg-burgundy" style={{ width: `${Math.min(percent, 100)}%` }} /></div>
);

export function Dashboard({ ws, go }: { ws: string; go: Go }) {
  const { data: d, error } = useLoad(() => api.dashboard(ws), [ws]);
  if (!d) return <ErrorNote message={error} />;
  const metrics: [string, string | number, string, string?][] = [
    ["Readiness", `${d.readiness.score}%`, "command"],
    ["Participants", d.participants, "data", "participants"],
    ["Teams", d.teams, "data", "teams"],
    ["Pending registrations", d.pending_registrations, "data", "participants"],
    ["Events scheduled", `${d.scheduled}/${d.events}`, "data", "events"],
    ["Venues assigned", `${d.with_venue}/${d.events}`, "data", "venues"],
    ["Hard conflicts", d.hard_conflicts.length, "data", "events"],
    ["Pending approvals", d.pending_approvals, "approvals"],
  ];
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {metrics.map(([label, value, view, section]) => (
          <button key={label} className="card cursor-pointer text-left hover:!border-burgundy" onClick={() => go(view, section)}>
            <span className="label">{label}</span><span className="block font-display text-4xl text-burgundy">{value}</span>
          </button>
        ))}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <Card title="Event readiness">
          {d.readiness.areas.map((a) => (
            <div key={a.area} className="mb-3 text-sm"><div className="flex justify-between"><span>{a.area}</span><span>{a.done}/{a.total}</span></div><Bar percent={a.percent} /></div>
          ))}
        </Card>
        <Card title="Venue utilisation (booked share of opening hours)">
          {d.venue_utilisation.map((v) => (
            <button key={v.venue} className="mb-3 block w-full cursor-pointer text-left text-sm" onClick={() => go("data", "venues")}>
              <div className="flex justify-between"><span>{v.venue}</span><span>{v.percent}%</span></div><Bar percent={v.percent} />
            </button>
          ))}
        </Card>
        <Card title="Current hard conflicts">
          {d.hard_conflicts.length ? <ul className="ml-5 list-disc text-sm">{d.hard_conflicts.map((c) => <li key={c}>{c}</li>)}</ul>
            : <p className="text-sm text-sage">None detected.</p>}
        </Card>
        <Card title="Agent activity and recent runs">
          <p className="mb-3 text-sm">{d.agent_activity.length ? d.agent_activity.map((a) => `${AGENT_NAMES[a.agent]}: ${a.tasks} task(s)${a.failed ? `, ${a.failed} failed` : ""}`).join(" · ") : "No agent tasks yet."}</p>
          {d.recent_runs.map((r) => (
            <button key={r.id} className="mb-2 flex w-full cursor-pointer justify-between gap-2 text-left text-sm" onClick={() => go("command", undefined, r.id)}>
              <span className="truncate">{r.command}</span><Badge status={r.status} />
            </button>
          ))}
        </Card>
      </div>
    </div>
  );
}

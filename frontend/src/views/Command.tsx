import { FormEvent, useState } from "react";
import { api, Health, RunEvent } from "../api";
import { useRun } from "../hooks";
import { ApprovalCard } from "../components/ApprovalCard";
import { Theatre } from "../components/Theatre";
import { AGENT_NAMES, Badge, Card, ErrorNote, Json } from "../components/ui";

const EXAMPLES: Record<string, string[]> = {
  kreya: ["Prepare a schedule for KREYA, check venue availability, identify conflicts, and draft participant announcements.",
    "Find suitable venues for all KREYA competitions.", "Check whether all KREYA events have venues."],
  srk: ["Prepare a presentation schedule for SRK Hackathon and check judge availability.",
    "Find all teams with incomplete registrations in SRK Hackathon.", "Prepare a reminder for all teams whose project submissions are pending."],
  technova: ["Give me a readiness report for TECHNOVA.", "Identify all venue conflicts in TECHNOVA."],
  connect: ["Prepare announcements for all registered Campus Connect participants.", "Check speaker clashes and propose a fix."],
};

function describe(e: RunEvent): string {
  const who = e.data.agent ? AGENT_NAMES[e.data.agent] : "";
  switch (e.type) {
    case "run.received": return "Orchestrator received the request";
    case "run.planning": return "Orchestrator is planning";
    case "plan.created": return `Plan created with ${e.data.tasks.length} task(s)`;
    case "plan.extended": return `Orchestrator added ${e.data.tasks.length} follow-up task(s)`;
    case "task.assigned": return `${who} assigned ${e.data.key}${e.data.depends_on.length ? ` (waits for ${e.data.depends_on.join(", ")})` : ""}`;
    case "task.started": return `${who} started ${e.data.key}`;
    case "handoff": return `${AGENT_NAMES[e.data.from_agent]} handed results to ${who}`;
    case "tool.called": return `${who} called ${e.data.tool}`;
    case "tool.result": return `${e.data.tool} → ${e.data.status === "pending_approval" ? "proposal created (not executed)" : e.data.status}`;
    case "approval.requested": return `Approval requested: ${e.data.summary}`;
    case "approval.decided": return `Approval ${e.data.status}`;
    case "task.completed": return `${who} completed ${e.data.key}${e.data.needs_approval ? " — needs approval" : ""}`;
    case "task.failed": return `${who} failed ${e.data.key}: ${e.data.error}`;
    case "run.synthesizing": return "Orchestrator is evaluating and consolidating results";
    case "run.completed": return `Run finished: ${e.data.status.replace(/_/g, " ")}`;
    case "run.failed": return `Run failed: ${e.data.error}`;
    default: return e.type;
  }
}

export function Command({ ws, health, runId, onRun }:
  { ws: string; health: Health | null; runId: string | null; onRun: (id: string | null) => void }) {
  const [command, setCommand] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const [agent, setAgent] = useState<string | null>(null);
  const { detail, events, refresh } = useRun(runId);
  const run = detail?.run;
  const active = run?.status === "planning" || run?.status === "running";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSending(true);
    try {
      const { run_id } = await api.start(ws, command);
      setAgent(null);
      onRun(run_id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }

  const inspected = detail?.tasks.filter((t) => !agent || t.agent === agent) ?? [];
  return (
    <div className="space-y-4">
      <Card title="AI Command Centre">
        <form onSubmit={submit} className="flex flex-col gap-3 sm:flex-row">
          <textarea aria-label="Command" className="min-h-16 flex-1 rounded-2xl border border-taupe bg-white p-3 font-display text-lg"
            placeholder="Tell SYNTRA what you need done…" value={command} onChange={(e) => setCommand(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} />
          <button className="btn btn-solid self-stretch" disabled={sending || active || command.trim().length < 3 || !health?.llm_configured}>
            {active ? "Orchestrating…" : "Orchestrate"}
          </button>
        </form>
        <div className="mt-3 flex flex-wrap gap-2">
          {(EXAMPLES[ws] ?? []).map((x) => <button key={x} className="btn text-left !font-normal" onClick={() => setCommand(x)}>{x}</button>)}
        </div>
        <ErrorNote message={error} />
      </Card>

      <Theatre detail={detail} events={events} selected={agent} onSelect={(a) => setAgent(a === agent ? null : a)} />

      {!run && <p className="text-center text-sm text-sage">Submit a command, or open a past run from Activity, to watch the agents work.</p>}
      {run && (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <Card title="Request">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p className="font-display text-xl">“{run.command}”</p><Badge status={run.status} />
              </div>
              <ErrorNote message={run.error ?? ""} />
            </Card>
            {run.plan && (
              <Card title="Orchestrator plan">
                <p className="text-sm"><b>Objective:</b> {run.plan.objective}</p>
                <p className="mt-1 text-sm">{run.plan.reasoning_summary}</p>
                <ul className="mt-2 text-sm">
                  {run.plan.selected_agents.map((s) => <li key={s.agent}><b>{AGENT_NAMES[s.agent] ?? s.agent}:</b> {s.reason}</li>)}
                </ul>
              </Card>
            )}
            {run.result && (
              <Card title="Final consolidated result" className="rise !border-burgundy">
                <p className="whitespace-pre-wrap">{run.result.summary}</p>
                {([["Highlights", run.result.highlights], ["Conflicts", run.result.conflicts], ["Unresolved", run.result.unresolved]] as const)
                  .map(([title, items]) => items.length > 0 && (
                    <div key={title} className="mt-3"><h3 className="label">{title}</h3>
                      <ul className="ml-5 list-disc text-sm">{items.map((t, i) => <li key={i}>{t}</li>)}</ul></div>
                  ))}
              </Card>
            )}
            {detail!.approvals.map((a) => <ApprovalCard key={a.id} item={a} onDecided={refresh} />)}
            <Card title={agent ? `Task inspector — ${AGENT_NAMES[agent]}` : "Task log (click an agent to filter)"}>
              {!inspected.length && <p className="text-sm text-sage">No tasks were assigned{agent ? " to this agent" : ""}.</p>}
              {inspected.map((t) => (
                <details key={t.id} className="mb-2 rounded-xl border border-cream p-3" open={!!agent}>
                  <summary className="cursor-pointer text-sm">
                    <span className="mr-2 font-semibold">{t.task_key} · {AGENT_NAMES[t.agent]}</span><Badge status={t.status} />
                    <span className="mt-1 block">{t.instruction}</span>
                  </summary>
                  <ErrorNote message={t.error ?? ""} />
                  <h4 className="label mt-3">Input context</h4><Json value={t.input_context} />
                  <h4 className="label mt-3">Tool calls</h4>
                  {detail!.tool_calls.filter((c) => c.task_id === t.id).map((c) => (
                    <details key={c.id} className="my-1 text-sm">
                      <summary className="cursor-pointer"><code className="mr-2">{c.tool}</code><Badge status={c.status} /></summary>
                      <h5 className="label mt-1">Arguments</h5><Json value={c.arguments} />
                      <h5 className="label mt-1">Result</h5><Json value={c.result} />
                    </details>
                  ))}
                  <h4 className="label mt-3">Output</h4><Json value={t.output} />
                </details>
              ))}
            </Card>
          </div>
          <Card title="Execution timeline" className="self-start">
            <ol className="max-h-[40rem] overflow-auto border-l border-taupe pl-3 text-sm" aria-live="polite">
              {events.map((e) => (
                <li key={e.seq} className="rise mb-2"><span className="block text-[10px] text-sage">{new Date(e.created_at).toLocaleTimeString()}</span>{describe(e)}</li>
              ))}
            </ol>
            <p className="mt-2 text-xs text-sage">Tokens: {run.input_tokens} in · {run.output_tokens} out</p>
          </Card>
        </div>
      )}
    </div>
  );
}

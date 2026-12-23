import type { RunDetail, RunEvent } from "../api";
import { AGENT_NAMES, STATUS } from "./ui";

const AGENTS = Object.keys(AGENT_NAMES);
const X = (i: number) => 100 + i * 200;
const HUB = { x: 500, y: 68 };
const ROW = 260;

/** Derives each agent's status from its real tasks. Agents with no task stay Idle. */
export function agentStatus(agent: string, detail: RunDetail | null): string {
  const tasks = detail?.tasks.filter((t) => t.agent === agent) ?? [];
  if (!tasks.length) return "idle";
  for (const status of ["failed", "running", "waiting", "assigned"]) {
    if (tasks.some((t) => t.status === status)) return status;
  }
  const waiting = detail!.approvals.some((a) => a.agent === agent && a.status === "pending");
  return waiting ? "needs_approval" : "completed";
}

export function orchestratorStatus(detail: RunDetail | null, events: RunEvent[]): string {
  const run = detail?.run;
  if (!run) return "idle";
  if (run.status === "running") return events.at(-1)?.type === "run.synthesizing" ? "running" : "waiting";
  if (run.status.startsWith("completed") && detail!.approvals.some((a) => a.status === "pending")) return "needs_approval";
  return run.status;
}

export function Theatre({ detail, events, selected, onSelect }:
  { detail: RunDetail | null; events: RunEvent[]; selected: string | null; onSelect: (agent: string) => void }) {
  const hub = orchestratorStatus(detail, events);
  const handoffs = events.filter((e) => e.type === "handoff" && e.data.from_agent !== e.data.agent);
  return (
    <div className="overflow-x-auto rounded-3xl bg-wine p-3">
      <svg viewBox="0 0 1000 380" className="min-w-[640px] w-full" role="group" aria-label="Orchestration Theatre">
        {[130, 210, 290].map((r) => <circle key={r} cx={HUB.x} cy={HUB.y} r={r} fill="none" stroke="#F7F2E9" strokeOpacity=".06" />)}
        {AGENTS.map((agent, i) => {
          const s = agentStatus(agent, detail);
          const cls = s === "running" || s === "assigned" ? "edge edge-active" : s === "completed" || s === "needs_approval" ? "edge edge-done" : "edge";
          return <path key={agent} className={cls} d={`M${HUB.x} ${HUB.y + 36} C ${HUB.x} 180, ${X(i)} 150, ${X(i)} ${ROW - 38}`} />;
        })}
        {handoffs.map((h) => {
          const a = X(AGENTS.indexOf(h.data.from_agent)), b = X(AGENTS.indexOf(h.data.agent));
          return (
            <g key={h.seq}>
              <path d={`M${a} ${ROW + 46} Q ${(a + b) / 2} ${ROW + 130} ${b} ${ROW + 46}`} fill="none" stroke="#D6A45C" strokeWidth="1.2" strokeDasharray="3 5" />
              <circle cx={b} cy={ROW + 46} r="3.5" fill="#D6A45C" />
              <text x={(a + b) / 2} y={ROW + 93} textAnchor="middle" fontSize="11" fill="#B6A797">handoff</text>
            </g>
          );
        })}
        <g className="rise">
          <circle cx={HUB.x} cy={HUB.y} r="36" fill="#541D2A" stroke={STATUS[hub]?.color} strokeWidth="2" className={hub === "planning" || hub === "running" ? "pulse" : ""} />
          <circle cx={HUB.x} cy={HUB.y} r="7" fill="#D6A45C" />
          <text x={HUB.x + 50} y={HUB.y - 4} fill="#F7F2E9" fontSize="18" fontFamily="Palatino Linotype, Georgia, serif">Central Orchestrator</text>
          <text x={HUB.x + 50} y={HUB.y + 16} fill={STATUS[hub]?.color} fontSize="12">{STATUS[hub]?.label}</text>
        </g>
        {AGENTS.map((agent, i) => {
          const s = agentStatus(agent, detail);
          const idle = s === "idle";
          return (
            <g key={agent} role="button" tabIndex={0} aria-label={`${AGENT_NAMES[agent]} agent: ${STATUS[s].label}`}
              className="cursor-pointer" onClick={() => onSelect(agent)} onKeyDown={(e) => e.key === "Enter" && onSelect(agent)}>
              <rect x={X(i) - 90} y={ROW - 38} width="180" height="84" rx="16" fill={idle ? "#35131D" : "#541D2A"}
                stroke={selected === agent ? "#F7F2E9" : STATUS[s].color} strokeOpacity={idle ? 0.4 : 1} strokeWidth={selected === agent ? 2 : 1.2} />
              <circle cx={X(i)} cy={ROW - 38} r="5" fill={STATUS[s].color} className={s === "running" ? "pulse" : ""} />
              <text x={X(i)} y={ROW - 6} textAnchor="middle" fill={idle ? "#B6A797" : "#F7F2E9"} fontSize="16" fontFamily="Palatino Linotype, Georgia, serif">{AGENT_NAMES[agent]}</text>
              <text x={X(i)} y={ROW + 22} textAnchor="middle" fill={STATUS[s].color} fontSize="12">{STATUS[s].label}</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

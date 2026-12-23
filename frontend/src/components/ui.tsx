import type { ReactNode } from "react";

export const AGENT_NAMES: Record<string, string> = {
  registration: "Registration", venue: "Venue Allocation", scheduling: "Scheduling",
  communication: "Communication", monitoring: "Monitoring",
};

export const STATUS: Record<string, { label: string; color: string }> = {
  idle: { label: "Idle", color: "#B6A797" }, planning: { label: "Planning", color: "#D6A45C" },
  assigned: { label: "Assigned", color: "#D6A45C" }, running: { label: "Running", color: "#D6A45C" },
  waiting: { label: "Waiting", color: "#B6A797" }, completed: { label: "Completed", color: "#899184" },
  needs_approval: { label: "Needs approval", color: "#c9822f" }, failed: { label: "Failed", color: "#a8322d" },
  completed_with_errors: { label: "Completed with errors", color: "#c9822f" },
  needs_clarification: { label: "Needs clarification", color: "#c9822f" },
  pending: { label: "Pending", color: "#c9822f" }, pending_approval: { label: "Proposed", color: "#c9822f" },
  executed: { label: "Executed", color: "#899184" }, rejected: { label: "Rejected", color: "#8a6f6f" },
  executing: { label: "Executing", color: "#D6A45C" }, ok: { label: "OK", color: "#899184" },
  error: { label: "Error", color: "#a8322d" },
};

export function Badge({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status, color: "#B6A797" };
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-cream px-2 py-0.5 text-xs whitespace-nowrap">
      <span className="h-2 w-2 rounded-full" style={{ background: s.color }} />{s.label}
    </span>
  );
}

export function Card({ title, children, className = "" }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {title && <h2 className="label mb-3">{title}</h2>}
      {children}
    </section>
  );
}

export const Json = ({ value }: { value: unknown }) => <pre className="json">{JSON.stringify(value, null, 2)}</pre>;

export const ErrorNote = ({ message }: { message: string }) =>
  message ? <p role="alert" className="my-2 rounded-xl border border-burgundy bg-cream p-3 text-sm text-burgundy">{message}</p> : null;

export function Table({ rows }: { rows: Record<string, unknown>[] }) {
  if (!rows.length) return <p className="text-sm text-sage">No records.</p>;
  const columns = Object.keys(rows[0]);
  return (
    <div className="overflow-x-auto">
      <table className="tbl">
        <thead><tr>{columns.map((c) => <th key={c}>{c.replace(/_/g, " ")}</th>)}</tr></thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>{columns.map((c) => {
              const v = row[c];
              return <td key={c}>{v === null || v === "" ? <span className="text-taupe">—</span>
                : Array.isArray(v) ? v.join(", ") : String(v).replace(/(\d{4}-\d\d-\d\d)T/, "$1 ")}</td>;
            })}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

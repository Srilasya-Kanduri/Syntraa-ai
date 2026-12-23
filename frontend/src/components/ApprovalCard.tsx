import { useState } from "react";
import { api, Approval } from "../api";
import { AGENT_NAMES, Badge, ErrorNote, Json } from "./ui";

/** A proposed change. Nothing happens in the database until Approve is pressed. */
export function ApprovalCard({ item, onDecided }: { item: Approval; onDecided: () => void }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function decide(decision: string) {
    setBusy(true);
    setError("");
    try {
      await api.decide(item.id, decision, decision === "modify" ? JSON.parse(draft) : undefined);
      setEditing(false);
      onDecided();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const pending = item.status === "pending";
  return (
    <article className={`rise rounded-2xl border p-4 ${pending ? "border-amber bg-[#fdf6ea]" : "border-cream bg-white"}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="label">{pending ? "Proposed action — not yet executed" : "Decision recorded"} · {AGENT_NAMES[item.agent]}</span>
        <Badge status={item.status} />
      </div>
      <p className="mt-2 font-display text-xl text-wine">{item.summary}</p>
      <p className="mt-1 text-sm"><b>Reason:</b> {item.reason}</p>
      {item.decided_by && <p className="mt-1 text-xs text-sage">By {item.decided_by} at {item.decided_at}</p>}
      {!!item.outcome && <details className="mt-2 text-sm"><summary className="cursor-pointer">Outcome</summary><Json value={item.outcome} /></details>}
      {editing && (
        <textarea aria-label="Proposed arguments" className="mt-3 h-44 w-full rounded-xl border border-taupe bg-white p-3 font-mono text-xs"
          value={draft} onChange={(e) => setDraft(e.target.value)} />
      )}
      <ErrorNote message={error} />
      {pending && (
        <div className="mt-3 flex flex-wrap gap-2">
          {editing ? (
            <>
              <button className="btn btn-solid" disabled={busy} onClick={() => decide("modify")}>Approve modified</button>
              <button className="btn" onClick={() => setEditing(false)}>Cancel</button>
            </>
          ) : (
            <>
              <button className="btn btn-solid" disabled={busy} onClick={() => decide("approve")}>Approve</button>
              <button className="btn" disabled={busy} onClick={() => decide("reject")}>Reject</button>
              <button className="btn" onClick={() => { setDraft(JSON.stringify(item.arguments, null, 2)); setEditing(true); }}>Modify</button>
            </>
          )}
        </div>
      )}
    </article>
  );
}

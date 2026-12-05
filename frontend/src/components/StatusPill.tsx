import { label } from "../lib/format";

/** One colour map for every backend status value (appointments, identity, acts, matters, tasks, invoices, …). */
const TONES: Record<string, string> = {
  // neutral / waiting
  requested: "bg-sky-100 text-sky-800",
  pending: "bg-amber-100 text-amber-800",
  draft: "bg-slate-100 text-slate-700",
  intake: "bg-slate-100 text-slate-700",
  todo: "bg-slate-100 text-slate-700",
  unverified: "bg-slate-100 text-slate-700",
  // in flight
  confirmed: "bg-blue-100 text-blue-800",
  rescheduled: "bg-indigo-100 text-indigo-800",
  in_progress: "bg-blue-100 text-blue-800",
  in_review: "bg-violet-100 text-violet-800",
  conflict_check: "bg-amber-100 text-amber-800",
  open: "bg-blue-100 text-blue-800",
  issued: "bg-blue-100 text-blue-800",
  partially_paid: "bg-amber-100 text-amber-800",
  returned_for_evidence: "bg-orange-100 text-orange-800",
  potential_conflict: "bg-orange-100 text-orange-800",
  // done / good
  completed: "bg-emerald-100 text-emerald-800",
  verified: "bg-emerald-100 text-emerald-800",
  done: "bg-emerald-100 text-emerald-800",
  paid: "bg-emerald-100 text-emerald-800",
  approved: "bg-emerald-100 text-emerald-800",
  clear: "bg-emerald-100 text-emerald-800",
  resolved: "bg-emerald-100 text-emerald-800",
  fulfilled: "bg-emerald-100 text-emerald-800",
  met: "bg-emerald-100 text-emerald-800",
  succeeded: "bg-emerald-100 text-emerald-800",
  closed: "bg-slate-200 text-slate-800",
  archived: "bg-slate-200 text-slate-600",
  original: "bg-slate-100 text-slate-700",
  correction: "bg-orange-100 text-orange-800",
  // bad
  cancelled: "bg-slate-200 text-slate-600",
  rejected: "bg-red-100 text-red-800",
  expired: "bg-red-100 text-red-800",
  refunded: "bg-rose-100 text-rose-800",
  void: "bg-slate-200 text-slate-600",
  failed: "bg-red-100 text-red-800",
  missed: "bg-red-100 text-red-800",
  // priorities
  urgent: "bg-red-100 text-red-800",
  high: "bg-orange-100 text-orange-800",
  medium: "bg-sky-100 text-sky-800",
  low: "bg-slate-100 text-slate-700",
};

export const STATUS_HEX: Record<string, string> = {
  requested: "#38bdf8", confirmed: "#0047b8", rescheduled: "#6366f1", cancelled: "#94a3b8", rejected: "#ef4444",
  returned_for_evidence: "#f59e0b", completed: "#10b981",
};

export function StatusPill({ status, className = "" }: { status?: string | null; className?: string }) {
  if (!status) return <span className="text-slate-400">—</span>;
  return (
    <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${TONES[status] ?? "bg-slate-100 text-slate-700"} ${className}`}>
      {label(status)}
    </span>
  );
}

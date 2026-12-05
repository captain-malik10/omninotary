import { useNavigate } from "react-router-dom";
import { post } from "../../lib/api";
import { useAction, useList } from "../../lib/hooks";
import { ago, label } from "../../lib/format";
import { Button, Card, PageHeader } from "../../components/ui";
import { DemoBadge } from "../../components/misc";
import { useAuth } from "../../lib/auth";

export function NotificationsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const q = useList("/notifications");
  const readAll = useAction(() => post("/notifications/read-all"), { success: "All marked as read" });
  const read = useAction((id: number) => post(`/notifications/${id}/read`));
  return (
    <div>
      <PageHeader title="Notifications" actions={<Button variant="secondary" loading={readAll.isPending} onClick={() => readAll.mutate()}>Mark all as read</Button>} />
      <Card>
        <ul className="divide-y">
          {(q.data ?? []).map((n) => (
            <li key={n.id} className={`flex flex-wrap items-start justify-between gap-2 py-3 ${n.read_at ? "opacity-60" : ""}`}>
              <button className="text-left" onClick={() => {
                if (!n.read_at) read.mutate(n.id);
                if (n.link) navigate(user?.role === "client" && !n.link.startsWith("/portal") ? "/portal" : n.link.startsWith("/appointments") ? "/calendar" : n.link);
              }}>
                <p className="text-sm font-medium text-slate-900">{!n.read_at && <span className="mr-1 inline-block h-2 w-2 rounded-full bg-brand" aria-label="unread" />}{n.title}</p>
                {n.body && <p className="text-sm text-slate-600">{n.body}</p>}
                <p className="text-xs text-slate-500">{label(n.type)} · {ago(n.created_at)} · {label(n.channel)} {n.is_demo && <DemoBadge />}</p>
              </button>
            </li>
          ))}
          {!q.isLoading && (q.data ?? []).length === 0 && <li className="py-6 text-center text-sm text-slate-500">No notifications.</li>}
        </ul>
      </Card>
    </div>
  );
}

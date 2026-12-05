import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import axios from "axios";
import { format, parseISO } from "date-fns";
import { Input } from "./ui";
import { cx } from "./ui";

/** Free-slot picker backed by GET /api/public/{slug}/slots (Availability minus confirmed appointments). */
export function SlotPicker({ slug, serviceId, value, onChange }: { slug: string; serviceId?: number | string; value: string; onChange: (iso: string) => void }) {
  const [day, setDay] = useState(format(new Date(Date.now() + 864e5), "yyyy-MM-dd"));
  const q = useQuery({
    queryKey: ["slots", slug, serviceId, day],
    queryFn: async () => (await axios.get(`/api/public/${slug}/slots`, { params: { service: serviceId, date: day } })).data,
    enabled: !!serviceId && !!day,
  });
  const slots: { start_at: string; available_notaries: number }[] = q.data?.slots ?? [];
  return (
    <div>
      <Input label="Date" type="date" value={day} min={format(new Date(), "yyyy-MM-dd")} onChange={(e) => setDay(e.target.value)} />
      <p className="mb-1 mt-3 text-sm font-medium text-slate-700" id="slots-label">Available times</p>
      {!serviceId ? <p className="text-sm text-slate-500">Choose a service first.</p> : q.isLoading ? <p className="text-sm text-slate-500">Loading…</p> :
        slots.length === 0 ? <p className="text-sm text-slate-500">No free slots on this day (the office works Saturday–Thursday). Try another date.</p> : (
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-5" role="radiogroup" aria-labelledby="slots-label">
            {slots.map((s) => (
              <button key={s.start_at} type="button" role="radio" aria-checked={value === s.start_at} onClick={() => onChange(s.start_at)}
                className={cx("rounded-lg border px-2 py-1.5 text-sm", value === s.start_at ? "border-brand-dark bg-brand-dark text-white" : "border-slate-300 hover:border-brand")}>
                {format(parseISO(s.start_at), "HH:mm")}
              </button>
            ))}
          </div>
        )}
    </div>
  );
}

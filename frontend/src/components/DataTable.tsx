import { useMemo, useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { EmptyState, ErrorState, Spinner } from "./ui";

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => ReactNode;
  sortValue?: (row: T) => string | number;
  className?: string;
  hideOnMobile?: boolean;
}

interface Props<T> {
  rows: T[] | undefined;
  columns: Column<T>[];
  loading?: boolean;
  error?: unknown;
  searchKeys?: (row: T) => string;
  pageSize?: number;
  empty?: string;
  onRowClick?: (row: T) => void;
  toolbar?: ReactNode;
  rowKey?: (row: T) => string | number;
}

/** Client-side search, sort and pagination; stacked cards on small screens. */
export function DataTable<T extends Record<string, any>>({
  rows, columns, loading, error, searchKeys, pageSize = 15, empty = "Nothing here yet.", onRowClick, toolbar, rowKey,
}: Props<T>) {
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [page, setPage] = useState(0);

  const filtered = useMemo(() => {
    let list = rows ?? [];
    if (q && searchKeys) {
      const needle = q.toLowerCase();
      list = list.filter((r) => searchKeys(r).toLowerCase().includes(needle));
    }
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      const val = (r: T) => (col?.sortValue ? col.sortValue(r) : (r[sort.key] ?? ""));
      list = [...list].sort((a, b) => (val(a) > val(b) ? sort.dir : val(a) < val(b) ? -sort.dir : 0));
    }
    return list;
  }, [rows, q, sort, columns, searchKeys]);

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pages - 1);
  const slice = filtered.slice(current * pageSize, current * pageSize + pageSize);
  const toggle = (key: string) => setSort((s) => (s?.key === key ? { key, dir: s.dir === 1 ? -1 : 1 } : { key, dir: 1 }));

  return (
    <div>
      {(searchKeys || toolbar) && (
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {searchKeys && (
            <label className="relative w-full max-w-xs">
              <span className="sr-only">Search</span>
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" aria-hidden />
              <input className="input pl-8" placeholder="Search…" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />
            </label>
          )}
          {toolbar}
        </div>
      )}
      {loading ? <Spinner /> : error ? <ErrorState error={error} /> : filtered.length === 0 ? <EmptyState title={empty} /> : (
        <>
          {/* desktop table */}
          <div className="hidden overflow-x-auto rounded-lg border border-slate-200 md:block">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50">
                <tr>
                  {columns.map((c) => (
                    <th key={c.key} scope="col" className={`px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600 ${c.className ?? ""}`}>
                      <button type="button" className="inline-flex items-center gap-1 hover:text-slate-900" onClick={() => toggle(c.key)}>
                        {c.header}
                        {sort?.key === c.key && (sort.dir === 1 ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />)}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {slice.map((r, i) => (
                  <tr key={rowKey ? rowKey(r) : (r.id ?? i)} onClick={onRowClick ? () => onRowClick(r) : undefined}
                      className={onRowClick ? "cursor-pointer hover:bg-sky-50" : ""}>
                    {columns.map((c) => (
                      <td key={c.key} className={`px-3 py-2 align-top ${c.className ?? ""}`}>{c.render ? c.render(r) : String(r[c.key] ?? "—")}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {/* mobile stacked cards */}
          <ul className="space-y-2 md:hidden">
            {slice.map((r, i) => (
              <li key={rowKey ? rowKey(r) : (r.id ?? i)} className="card p-3" onClick={onRowClick ? () => onRowClick(r) : undefined}>
                {columns.filter((c) => !c.hideOnMobile).map((c) => (
                  <div key={c.key} className="flex min-w-0 flex-wrap items-start justify-between gap-x-3 gap-y-1 py-0.5 text-sm">
                    <span className="text-xs uppercase text-slate-500">{c.header}</span>
                    <span className="min-w-0 max-w-full break-words text-right">{c.render ? c.render(r) : String(r[c.key] ?? "—")}</span>
                  </div>
                ))}
              </li>
            ))}
          </ul>
          {pages > 1 && (
            <nav className="mt-3 flex items-center justify-between text-sm text-slate-600" aria-label="Pagination">
              <span>{filtered.length} rows · page {current + 1} of {pages}</span>
              <span className="flex gap-1">
                <button className="rounded-md border px-2 py-1 disabled:opacity-40" disabled={current === 0} onClick={() => setPage(current - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
                <button className="rounded-md border px-2 py-1 disabled:opacity-40" disabled={current >= pages - 1} onClick={() => setPage(current + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
              </span>
            </nav>
          )}
        </>
      )}
    </div>
  );
}

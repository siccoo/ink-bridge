"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { CheckCheck, Loader2, RefreshCw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { AppConfig, BatchDetail, Destination, RecordRow } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { StatusBadge } from "@/components/status-badge";
import { PageViewer } from "@/components/batch/page-viewer";
import { ReviewGrid } from "@/components/batch/review-grid";
import { MappingEditor } from "@/components/batch/mapping-editor";
import { TransferPanel } from "@/components/batch/transfer-panel";

type Filter = "all" | "review" | "pending" | "verified";

export default function BatchPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [data, setData] = useState<BatchDetail | null>(null);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [destinations, setDestinations] = useState<Destination[]>([]);
  const [pageId, setPageId] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [tab, setTab] = useState("review");
  const [transferKey, setTransferKey] = useState(0);

  const load = useCallback(() => api.get<BatchDetail>(`/api/batches/${id}`).then(setData).catch((e) => toast.error(e.message)), [id]);

  useEffect(() => {
    load();
    api.get<AppConfig>("/api/config").then(setConfig).catch(() => {});
    api.get<Destination[]>("/api/destinations").then(setDestinations).catch(() => {});
  }, [load]);

  const working = data && (data.batch.status === "processing" || data.pages.some((p) => p.status === "pending" || p.status === "processing"));
  useEffect(() => {
    if (!working) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [working, load]);

  useEffect(() => {
    if (data && !pageId && data.pages.length) setPageId(data.pages[0].id);
  }, [data, pageId]);

  const page = data?.pages.find((p) => p.id === pageId) ?? data?.pages[0];
  const records = useMemo(() => {
    const rs = (data?.records ?? []).filter((r) => r.page_id === page?.id);
    if (filter === "review") return rs.filter((r) => r.needs_review && r.status === "pending");
    if (filter === "pending") return rs.filter((r) => r.status === "pending");
    if (filter === "verified") return rs.filter((r) => r.status === "verified" || r.status === "transferred");
    return rs;
  }, [data, page, filter]);

  if (!data) return <div className="p-8 text-center text-sm text-muted-foreground">Loading batch…</div>;
  const { batch, stats, template } = data;

  const updateRecord = (r: RecordRow) => {
    setData((d) => d && { ...d, records: d.records.map((x) => (x.id === r.id ? r : x)) });
    load();
  };

  const patchBatch = async (body: Record<string, unknown>) => {
    try {
      await api.patch(`/api/batches/${id}`, body);
      await load();
      setTransferKey((k) => k + 1);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const verifyClean = async () => {
    const r = await api.post<{ verified: number }>(`/api/batches/${id}/verify`, { all_clean: true });
    toast.success(r.verified ? `Verified ${r.verified} row(s) with no issues` : "No clean rows left to verify");
    load();
  };

  const done = stats.verified + stats.transferred + stats.rejected;
  const pct = stats.total ? Math.round((done / stats.total) * 100) : 0;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="truncate text-2xl font-semibold tracking-tight">{batch.name}</h1>
            <StatusBadge status={working ? "processing" : batch.status} />
          </div>
          <p className="text-sm text-muted-foreground">
            {template.name} · {data.pages.length} sheet{data.pages.length === 1 ? "" : "s"} · {stats.total} records
          </p>
          {batch.error && <p className="mt-1 text-sm text-destructive">{batch.error}</p>}
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={!!working}
            onClick={() => api.post(`/api/batches/${id}/process`, {}).then(load).catch((e) => toast.error(e.message))}
          >
            <RefreshCw /> Re-read all
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Delete batch"
            onClick={async () => {
              if (!confirm("Delete this batch and all its records?")) return;
              await api.del(`/api/batches/${id}`);
              router.push("/");
            }}
          >
            <Trash2 />
          </Button>
        </div>
      </div>

      <div className="grid gap-3 rounded-lg border p-3 sm:grid-cols-[1fr_auto] sm:items-center">
        <div className="space-y-1.5">
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
            <span>
              <b className="text-foreground tabular-nums">{stats.needs_review}</b> need review
            </span>
            <span>
              <b className="text-foreground tabular-nums">{stats.pending}</b> pending
            </span>
            <span>
              <b className="text-foreground tabular-nums">{stats.verified}</b> verified
            </span>
            <span>
              <b className="text-foreground tabular-nums">{stats.transferred}</b> transferred
            </span>
          </div>
          <Progress value={pct} className="h-1.5" />
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-muted-foreground">Send to</span>
          <Select value={batch.destination_id ?? ""} onValueChange={(v) => patchBatch({ destination_id: v })}>
            <SelectTrigger size="sm" className="w-56">
              <SelectValue placeholder="Choose destination" />
            </SelectTrigger>
            <SelectContent>
              {destinations.map((d) => (
                <SelectItem key={d.id} value={d.id}>
                  {d.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {template.header_fields.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {template.header_fields.map((h) => (
            <label key={h.key} className="space-y-1">
              <span className="text-xs text-muted-foreground">Sheet {h.label.toLowerCase()}</span>
              <Input
                className="h-8"
                defaultValue={batch.header[h.key] ?? ""}
                key={`${h.key}-${batch.header[h.key] ?? ""}`}
                placeholder="Not found on sheet"
                onBlur={(e) => e.target.value !== (batch.header[h.key] ?? "") && patchBatch({ header: { ...batch.header, [h.key]: e.target.value } })}
              />
            </label>
          ))}
        </div>
      )}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="review">
            Review {stats.needs_review > 0 && <span className="ml-1 rounded-full bg-amber-500/20 px-1.5 text-[11px] tabular-nums">{stats.needs_review}</span>}
          </TabsTrigger>
          <TabsTrigger value="mapping" disabled={!batch.destination_id}>
            Mapping
          </TabsTrigger>
          <TabsTrigger value="transfer" disabled={!batch.destination_id}>
            Transfer
          </TabsTrigger>
        </TabsList>

        <TabsContent value="review" className="mt-4 space-y-3">
          {data.pages.length > 1 && (
            <div className="flex gap-2 overflow-x-auto pb-1">
              {data.pages.map((p, i) => {
                const n = data.records.filter((r) => r.page_id === p.id && r.needs_review && r.status === "pending").length;
                return (
                  <button
                    key={p.id}
                    onClick={() => setPageId(p.id)}
                    className={cn(
                      "flex shrink-0 items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs",
                      p.id === page?.id ? "border-primary bg-primary/5 font-medium" : "hover:bg-muted",
                    )}
                  >
                    {(p.status === "processing" || p.status === "pending") && <Loader2 className="size-3 animate-spin" />}
                    Sheet {i + 1}
                    {n > 0 && <span className="rounded-full bg-amber-500/20 px-1.5 tabular-nums">{n}</span>}
                    {p.status === "failed" && <span className="text-destructive">failed</span>}
                  </button>
                );
              })}
            </div>
          )}

          <div className="grid gap-4 xl:grid-cols-[minmax(0,4fr)_minmax(0,8fr)]">
            {page && (
              <div className="xl:sticky xl:top-4 xl:self-start">
                <PageViewer
                  page={page}
                  onRotate={(turns) =>
                    api
                      .post(`/api/pages/${page.id}/rotate`, { quarter_turns: turns })
                      .then(load)
                      .catch((e) => toast.error(e.message))
                  }
                />
              </div>
            )}
            <div className="min-w-0 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex gap-1">
                  {(
                    [
                      ["all", "All"],
                      ["review", "Needs review"],
                      ["pending", "Pending"],
                      ["verified", "Verified"],
                    ] as const
                  ).map(([k, label]) => (
                    <Button key={k} size="xs" variant={filter === k ? "secondary" : "ghost"} onClick={() => setFilter(k)}>
                      {label}
                    </Button>
                  ))}
                </div>
                <Button size="sm" variant="outline" onClick={verifyClean} disabled={!stats.pending}>
                  <CheckCheck /> Verify all rows without issues
                </Button>
              </div>
              <ReviewGrid columns={template.columns} records={records} threshold={config?.review_threshold ?? 0.8} onChange={updateRecord} />
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-muted-foreground">
                <span className="flex items-center gap-1">
                  <span className="size-2.5 rounded-sm bg-amber-500/30" /> hard to read
                </span>
                <span className="flex items-center gap-1">
                  <span className="size-2.5 rounded-sm border border-destructive/50 bg-destructive/10" /> fails a check
                </span>
                <span className="flex items-center gap-1">
                  <span className="size-2.5 rounded-sm bg-sky-500/20" /> edited by you
                </span>
                <span className="flex items-center gap-1">
                  <span className="size-2.5 rounded-sm bg-violet-600" /> AI suggestion, click to accept
                </span>
                <span>Hover a highlighted cell to see why.</span>
              </div>
            </div>
          </div>
        </TabsContent>

        <TabsContent value="mapping" className="mt-4">
          {batch.destination_id && (
            <MappingEditor
              templateId={batch.source_template_id}
              destinationId={batch.destination_id}
              transforms={config?.transforms ?? []}
              onSaved={() => setTransferKey((k) => k + 1)}
            />
          )}
        </TabsContent>

        <TabsContent value="transfer" className="mt-4">
          {batch.destination_id && <TransferPanel key={`${transferKey}-${tab}`} batchId={id} config={config} refresh={load} />}
        </TabsContent>
      </Tabs>
    </div>
  );
}

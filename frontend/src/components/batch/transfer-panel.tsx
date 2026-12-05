"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Bot, ChevronLeft, ChevronRight, Copy, Download, ExternalLink, Keyboard, Send } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { AppConfig, Destination, PreviewRow } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { StatusBadge } from "@/components/status-badge";

const show = (v: unknown) => (Array.isArray(v) ? v.join(", ") : v === null || v === undefined ? "" : String(v));

function EntryAssistant({ dest, rows, onDone }: { dest: Destination; rows: PreviewRow[]; onDone: (id: string) => Promise<void> }) {
  const queue = rows.filter((r) => r.status === "verified");
  const [i, setI] = useState(0);
  const row = queue[Math.min(i, queue.length - 1)];
  const fields = dest.fields.filter((f) => !f.generated);
  const url = typeof dest.config.url === "string" ? dest.config.url : null;

  if (!queue.length) return <p className="text-sm text-muted-foreground">No verified records waiting. Verify rows in the Review tab first.</p>;
  const copy = (v: string) => navigator.clipboard.writeText(v).then(() => toast.success(`Copied “${v}”`));

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="icon-sm" variant="outline" disabled={i === 0} onClick={() => setI(i - 1)} aria-label="Previous">
          <ChevronLeft />
        </Button>
        <span className="text-sm tabular-nums">
          Record {Math.min(i, queue.length - 1) + 1} of {queue.length}
        </span>
        <Button size="icon-sm" variant="outline" disabled={i >= queue.length - 1} onClick={() => setI(i + 1)} aria-label="Next">
          <ChevronRight />
        </Button>
        {url && (
          <Button size="sm" variant="ghost" asChild>
            <a href={url} target="_blank" rel="noreferrer">
              Open {dest.name.split("–")[0].trim()} <ExternalLink />
            </a>
          </Button>
        )}
      </div>
      <div className="divide-y rounded-lg border">
        {fields.map((f) => {
          const v = show(row.values[f.key]);
          return (
            <div key={f.key} className="flex items-center gap-3 px-3 py-1.5">
              <div className="w-44 shrink-0 text-xs text-muted-foreground">{f.label}</div>
              <div className={cn("min-w-0 flex-1 truncate text-sm", !v && "text-muted-foreground/60")}>{v || "—"}</div>
              {v && (
                <Button size="icon-xs" variant="ghost" onClick={() => copy(v)} aria-label={`Copy ${f.label}`}>
                  <Copy />
                </Button>
              )}
            </div>
          );
        })}
      </div>
      <Button
        size="sm"
        onClick={async () => {
          await onDone(row.record_id);
          setI((n) => Math.min(n, queue.length - 2));
        }}
      >
        Entered — mark as transferred
      </Button>
    </div>
  );
}

export function TransferPanel({ batchId, config, refresh }: { batchId: string; config: AppConfig | null; refresh: () => void }) {
  const [dest, setDest] = useState<Destination | null>(null);
  const [rows, setRows] = useState<PreviewRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [includeUnverified, setIncludeUnverified] = useState(false);
  const [mode, setMode] = useState<"assist" | null>(null);

  const load = useCallback(() => {
    api
      .get<{ destination: Destination; rows: PreviewRow[] }>(`/api/batches/${batchId}/preview`)
      .then((d) => {
        setDest(d.destination);
        setRows(d.rows);
        setError(null);
      })
      .catch((e) => setError(e.message));
  }, [batchId]);
  useEffect(load, [load]);

  if (error) return <p className="text-sm text-destructive">{error}</p>;
  if (!dest) return <div className="p-8 text-center text-sm text-muted-foreground">Loading…</div>;

  const fields = dest.fields.filter((f) => !f.generated);
  const verified = rows.filter((r) => r.status === "verified");
  const ready = verified.filter((r) => !r.missing.length);
  const incomplete = verified.length - ready.length;

  async function transfer(method: "webhook" | "browser", dry_run = false) {
    try {
      const r = await api.post<{ queued: number }>(`/api/batches/${batchId}/transfer`, { method, dry_run });
      toast.success(dry_run ? "Test run started: a browser window will open" : `Sending ${r.queued} record(s)…`);
      setTimeout(() => {
        load();
        refresh();
      }, 4000);
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  async function markDone(id: string) {
    await api.patch(`/api/records/${id}`, { status: "transferred" });
    load();
    refresh();
  }

  const exp = (format: string) =>
    api.download(`/api/batches/${batchId}/export?format=${format}&include_unverified=${includeUnverified}`).catch((e) => toast.error(e.message));

  return (
    <div className="space-y-5">
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Download className="size-4" /> Export
            </CardTitle>
            <CardDescription>Spreadsheet laid out with {dest.name}&apos;s field names, plus the raw extraction.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => exp("xlsx")}>Excel</Button>
              <Button size="sm" variant="outline" onClick={() => exp("csv")}>CSV</Button>
              <Button size="sm" variant="outline" onClick={() => exp("json")}>JSON</Button>
            </div>
            <div className="flex items-center gap-2">
              <Checkbox id="unv" checked={includeUnverified} onCheckedChange={(v) => setIncludeUnverified(v === true)} />
              <Label htmlFor="unv" className="text-xs font-normal text-muted-foreground">Include rows not yet verified</Label>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              {dest.kind === "webhook" ? <Send className="size-4" /> : <Bot className="size-4" />}
              {dest.kind === "webhook" ? "Send by API" : "Fill the web form automatically"}
            </CardTitle>
            <CardDescription>
              {dest.kind === "webhook"
                ? "POSTs each verified record to the destination's API."
                : "Opens the destination in a browser and types each verified record into its form, then presses submit."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {dest.kind === "webhook" ? (
              <Button size="sm" disabled={!ready.length} onClick={() => transfer("webhook")}>
                Send {ready.length} record{ready.length === 1 ? "" : "s"}
              </Button>
            ) : dest.kind === "browser" ? (
              config?.browser_transfer_available ? (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" disabled={!ready.length} onClick={() => transfer("browser", true)}>
                    Test on 1 record
                  </Button>
                  <Button size="sm" disabled={!ready.length} onClick={() => transfer("browser")}>
                    Fill {ready.length} record{ready.length === 1 ? "" : "s"}
                  </Button>
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Install Playwright on the API machine to enable this: <code>pip install playwright &amp;&amp; playwright install chromium</code>
                </p>
              )
            ) : (
              <p className="text-xs text-muted-foreground">This destination is export-only. Set it to webhook or browser in Destinations.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Keyboard className="size-4" /> Entry assistant
            </CardTitle>
            <CardDescription>Entering by hand? Step through records in the destination&apos;s field order with one-click copy.</CardDescription>
          </CardHeader>
          <CardContent>
            <Button size="sm" variant="outline" onClick={() => setMode(mode ? null : "assist")}>
              {mode ? "Hide" : "Start"}
            </Button>
          </CardContent>
        </Card>
      </div>

      {mode === "assist" && (
        <Card>
          <CardContent>
            <EntryAssistant dest={dest} rows={rows} onDone={markDone} />
          </CardContent>
        </Card>
      )}

      {incomplete > 0 && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-900 dark:text-amber-200">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          {incomplete} verified record{incomplete === 1 ? " is" : "s are"} missing a required field and won&apos;t be sent. Fix the
          row or set a fixed value in Mapping.
        </div>
      )}

      <div>
        <div className="mb-2 flex items-baseline justify-between">
          <h3 className="text-sm font-medium">What {dest.name} will receive</h3>
          <span className="text-xs text-muted-foreground">
            {ready.length} ready · {rows.length} total
          </span>
        </div>
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-left font-medium">Status</th>
                {fields.map((f) => (
                  <th key={f.key} className="px-3 py-2 text-left font-medium whitespace-nowrap">
                    {f.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.record_id} className="border-t">
                  <td className="px-3 py-1.5 whitespace-nowrap">
                    <StatusBadge status={r.status} />
                    {(r.missing.length > 0 || r.warnings.length > 0) && (
                      <span title={[...r.missing.map((m) => `Missing: ${m}`), ...r.warnings].join("\n")}>
                        <AlertTriangle className="ml-1 inline size-3.5 text-amber-600" />
                      </span>
                    )}
                  </td>
                  {fields.map((f) => (
                    <td
                      key={f.key}
                      className={cn("px-3 py-1.5 whitespace-nowrap", f.required && r.missing.includes(f.label) && "bg-destructive/10")}
                    >
                      {show(r.values[f.key]) || <span className="text-muted-foreground/50">—</span>}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

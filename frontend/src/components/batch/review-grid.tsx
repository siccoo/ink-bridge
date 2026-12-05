"use client";

import { useEffect, useState } from "react";
import { Check, Sparkles, Undo2, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { flagLabel } from "@/lib/format";
import type { Cell, Column, RecordRow } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { StatusBadge } from "@/components/status-badge";

const COL_WIDTH: Record<string, string> = {
  name: "min-w-44",
  text: "min-w-40",
  phone: "min-w-32",
  age: "min-w-16",
  int: "min-w-16",
  enum: "min-w-28",
  date: "min-w-28",
};

const display = (v: Cell["value"] | undefined) => (v === null || v === undefined ? "" : String(v));

function CellInput({
  col,
  cell,
  threshold,
  disabled,
  onSave,
}: {
  col: Column;
  cell: Cell | undefined;
  threshold: number;
  disabled: boolean;
  onSave: (value: string) => void;
}) {
  const [draft, setDraft] = useState(display(cell?.value));
  useEffect(() => setDraft(display(cell?.value)), [cell?.value]);

  const flags = (cell?.flags ?? []).filter((f) => f !== "auto_corrected");
  const low = cell && cell.value !== null && cell.confidence < threshold;
  const problem = flags.some((f) => f !== "low_confidence" && f !== "repaired" && f !== "fuzzy_matched");
  const commit = () => draft !== display(cell?.value) && onSave(draft);

  const input = (
    <div className="relative">
      <input
        value={draft}
        disabled={disabled}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") (e.target as HTMLInputElement).blur();
          if (e.key === "Escape") setDraft(display(cell?.value));
        }}
        aria-label={col.label}
        aria-invalid={problem || undefined}
        className={cn(
          "h-8 w-full min-w-0 rounded-md border border-transparent bg-transparent px-2 text-sm outline-none transition-colors",
          "hover:border-border focus:border-ring focus:bg-background focus:ring-2 focus:ring-ring/30 disabled:opacity-70",
          low && "bg-amber-500/15",
          problem && "border-destructive/50 bg-destructive/10",
          cell?.edited && "bg-sky-500/10",
        )}
      />
      {cell?.suggestion !== undefined && cell.suggestion !== cell.value && (
        <button
          onClick={() => onSave(String(cell.suggestion))}
          className="absolute -bottom-2 left-1 z-10 inline-flex max-w-[95%] items-center gap-0.5 truncate rounded bg-violet-600 px-1 text-[10px] leading-4 text-white shadow hover:bg-violet-700"
          title="AI re-read this cell. Click to accept."
        >
          <Sparkles className="size-2.5 shrink-0" /> {String(cell.suggestion)}
        </button>
      )}
    </div>
  );

  if (!cell || (!flags.length && !low && cell.raw === display(cell.value))) return input;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{input}</TooltipTrigger>
      <TooltipContent side="bottom" className="max-w-64">
        <div className="space-y-0.5 text-xs">
          {cell.raw && cell.raw !== display(cell.value) && <div>Read as: “{cell.raw}”</div>}
          <div>Confidence: {Math.round(cell.confidence * 100)}%</div>
          {flags.map((f) => (
            <div key={f}>• {flagLabel(f)}</div>
          ))}
        </div>
      </TooltipContent>
    </Tooltip>
  );
}

export function ReviewGrid({
  columns,
  records,
  threshold,
  onChange,
}: {
  columns: Column[];
  records: RecordRow[];
  threshold: number;
  onChange: (r: RecordRow) => void;
}) {
  const visible = columns.filter((c) => c.key !== "sn");

  async function patch(r: RecordRow, body: { values?: Record<string, string>; status?: string }) {
    try {
      onChange(await api.patch<RecordRow>(`/api/records/${r.id}`, body));
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  if (!records.length) {
    return <div className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">No rows to show.</div>;
  }

  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full border-collapse text-sm">
        <thead className="bg-muted/50 text-xs text-muted-foreground">
          <tr>
            <th className="w-8 px-2 py-2 text-left font-medium">#</th>
            {visible.map((c) => (
              <th key={c.key} className={cn("px-2 py-2 text-left font-medium whitespace-nowrap", COL_WIDTH[c.type ?? "text"] ?? "min-w-28")}>
                {c.label}
                {c.required && <span className="text-destructive">*</span>}
              </th>
            ))}
            <th className="sticky right-0 bg-muted px-2 py-2 text-right font-medium">Status</th>
          </tr>
        </thead>
        <tbody>
          {records.map((r, i) => {
            const locked = r.status === "transferred";
            return (
              <tr
                key={r.id}
                className={cn(
                  "border-t align-top",
                  r.status === "verified" && "bg-emerald-500/5",
                  r.status === "rejected" && "opacity-50",
                )}
              >
                <td className="px-2 py-2 text-xs text-muted-foreground tabular-nums">
                  {i + 1}
                  {r.flags.includes("duplicate_suspected") && (
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <span className="ml-1 rounded bg-amber-500/20 px-1 text-[10px] text-amber-800 dark:text-amber-300">dup?</span>
                      </TooltipTrigger>
                      <TooltipContent>Same name and phone or age appears more than once</TooltipContent>
                    </Tooltip>
                  )}
                </td>
                {visible.map((c) => (
                  <td key={c.key} className="px-0.5 py-1">
                    <CellInput
                      col={c}
                      cell={r.cells[c.key]}
                      threshold={threshold}
                      disabled={locked || r.status === "rejected"}
                      onSave={(v) => patch(r, { values: { [c.key]: v } })}
                    />
                  </td>
                ))}
                <td className="sticky right-0 bg-background px-2 py-1">
                  <div className="flex items-center justify-end gap-1">
                    {r.status === "pending" ? (
                      <>
                        {r.needs_review && <span className="mr-1 size-2 rounded-full bg-amber-500" title="Needs review" />}
                        <Button size="icon-sm" variant="outline" aria-label="Verify row" onClick={() => patch(r, { status: "verified" })}>
                          <Check />
                        </Button>
                        <Button size="icon-sm" variant="ghost" aria-label="Reject row" onClick={() => patch(r, { status: "rejected" })}>
                          <X />
                        </Button>
                      </>
                    ) : (
                      <>
                        <StatusBadge status={r.status} />
                        {!locked && (
                          <Button size="icon-xs" variant="ghost" aria-label="Undo" onClick={() => patch(r, { status: "pending" })}>
                            <Undo2 />
                          </Button>
                        )}
                      </>
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { Loader2, RotateCcw, RotateCw, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "@/lib/api";
import type { Page } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

export function PageViewer({ page, onRotate }: { page: Page; onRotate: (turns: number) => void }) {
  const [src, setSrc] = useState<string | null>(null);
  const [processed, setProcessed] = useState(true);
  const [zoom, setZoom] = useState(1);
  const busy = page.status === "processing" || page.status === "pending";

  useEffect(() => {
    let url: string | null = null;
    let cancelled = false;
    setSrc(null);
    api
      .blobUrl(`/api/pages/${page.id}/image?processed=${processed && page.status === "done"}`)
      .then((u) => {
        url = u;
        if (!cancelled) setSrc(u);
      })
      .catch(() => setSrc(null));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [page.id, page.status, processed, page.meta.rotation]);

  return (
    <div className="flex flex-col overflow-hidden rounded-lg border bg-muted/30">
      <div className="flex items-center gap-1 border-b bg-background px-2 py-1.5">
        <div className="min-w-0 flex-1 truncate text-xs text-muted-foreground" title={page.filename}>
          {page.filename}
        </div>
        <Button variant={processed ? "secondary" : "ghost"} size="xs" onClick={() => setProcessed(true)}>
          Cleaned
        </Button>
        <Button variant={!processed ? "secondary" : "ghost"} size="xs" onClick={() => setProcessed(false)}>
          Original
        </Button>
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-xs" disabled={busy} onClick={() => onRotate(3)} aria-label="Rotate left and re-read">
              <RotateCcw />
            </Button>
          </TooltipTrigger>
          <TooltipContent>Rotate left and re-read</TooltipContent>
        </Tooltip>
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-xs" disabled={busy} onClick={() => onRotate(1)} aria-label="Rotate right and re-read">
              <RotateCw />
            </Button>
          </TooltipTrigger>
          <TooltipContent>Rotate right and re-read</TooltipContent>
        </Tooltip>
        <Button variant="ghost" size="icon-xs" onClick={() => setZoom((z) => Math.max(1, z - 0.5))} aria-label="Zoom out">
          <ZoomOut />
        </Button>
        <Button variant="ghost" size="icon-xs" onClick={() => setZoom((z) => Math.min(4, z + 0.5))} aria-label="Zoom in">
          <ZoomIn />
        </Button>
      </div>
      <div className="relative max-h-[70vh] min-h-48 overflow-auto">
        {src ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={src} alt={page.filename} style={{ width: `${zoom * 100}%`, maxWidth: "none" }} className="block" />
        ) : (
          <div className="grid h-48 place-items-center text-xs text-muted-foreground">Loading image…</div>
        )}
        {busy && (
          <div className="absolute inset-0 grid place-items-center bg-background/60 backdrop-blur-[1px]">
            <div className="flex items-center gap-2 text-sm">
              <Loader2 className="size-4 animate-spin" /> Reading sheet…
            </div>
          </div>
        )}
      </div>
      {page.status === "failed" && <div className="border-t bg-destructive/10 px-3 py-2 text-xs text-destructive">{page.error}</div>}
      {page.status === "done" && (
        <div className="border-t bg-background px-3 py-1.5 text-[11px] text-muted-foreground">
          {page.meta.rows ?? 0} rows · read by {page.ocr_provider}
          {page.meta.table_quality !== undefined && ` · ${Math.round((page.meta.table_quality ?? 0) * 100)}% of columns found`}
          {page.meta.synthetic && " · synthetic demo data"}
        </div>
      )}
    </div>
  );
}

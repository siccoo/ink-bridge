"use client";

import { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

export interface JsonSection {
  key: string;
  label: string;
  help: React.ReactNode;
}

interface Item {
  id: string;
  name: string;
  description: string;
}

/** List + editor for JSON-configured entities (paper forms, destinations). */
export function ConfigEditor<T extends Item>({
  title,
  intro,
  items,
  sections,
  blank,
  extra,
  summary,
  onSave,
}: {
  title: string;
  intro: string;
  items: T[];
  sections: JsonSection[];
  blank: Omit<T, "id">;
  extra?: (draft: Record<string, unknown>, set: (k: string, v: unknown) => void) => React.ReactNode;
  summary: (item: T) => string;
  onSave: (id: string | null, body: Record<string, unknown>) => Promise<T>;
}) {
  const [selected, setSelected] = useState<string | null>(null);
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  const [json, setJson] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (selected === null && items.length) setSelected(items[0].id);
  }, [items, selected]);

  useEffect(() => {
    const src = (selected === "new" ? blank : items.find((i) => i.id === selected)) as Record<string, unknown> | undefined;
    if (!src) return;
    setDraft({ ...src });
    setJson(Object.fromEntries(sections.map((s) => [s.key, JSON.stringify(src[s.key] ?? (s.key === "config" ? {} : []), null, 2)])));
  }, [selected, items, blank, sections]);

  async function save() {
    const body: Record<string, unknown> = { ...draft };
    delete body.id;
    delete body.owner_id;
    delete body.created_at;
    for (const s of sections) {
      try {
        body[s.key] = JSON.parse(json[s.key] || "null");
      } catch (e) {
        return toast.error(`${s.label}: invalid JSON (${(e as Error).message})`);
      }
    }
    setBusy(true);
    try {
      const saved = await onSave(selected === "new" ? null : selected, body);
      setSelected(saved.id);
      toast.success("Saved");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          <p className="max-w-2xl text-sm text-muted-foreground">{intro}</p>
        </div>
        <Button variant="outline" onClick={() => setSelected("new")}>
          <Plus /> Add
        </Button>
      </div>
      <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
        <div className="flex flex-col gap-1">
          {items.map((i) => (
            <button
              key={i.id}
              onClick={() => setSelected(i.id)}
              className={cn("rounded-md border px-3 py-2 text-left text-sm", selected === i.id ? "border-primary bg-primary/5" : "hover:bg-muted")}
            >
              <div className="font-medium">{i.name}</div>
              <div className="text-xs text-muted-foreground">{summary(i)}</div>
            </button>
          ))}
          {selected === "new" && <div className="rounded-md border border-primary bg-primary/5 px-3 py-2 text-sm font-medium">New…</div>}
        </div>
        {selected && (
          <Card>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Name</Label>
                  <Input value={String(draft.name ?? "")} onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))} />
                </div>
                <div className="space-y-1.5">
                  <Label>Description</Label>
                  <Input value={String(draft.description ?? "")} onChange={(e) => setDraft((d) => ({ ...d, description: e.target.value }))} />
                </div>
              </div>
              {extra?.(draft, (k, v) => setDraft((d) => ({ ...d, [k]: v })))}
              {sections.map((s) => (
                <div key={s.key} className="space-y-1.5">
                  <Label>{s.label}</Label>
                  <div className="text-xs text-muted-foreground">{s.help}</div>
                  <Textarea
                    spellCheck={false}
                    className="min-h-64 font-mono text-xs"
                    value={json[s.key] ?? ""}
                    onChange={(e) => setJson((j) => ({ ...j, [s.key]: e.target.value }))}
                  />
                </div>
              ))}
              <div className="flex justify-end">
                <Button onClick={save} disabled={busy}>
                  Save
                </Button>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}

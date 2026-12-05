"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, Loader2, Sparkles, Wand2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { MappingView, Rule } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const NONE = "__none";
const METHOD_STYLE: Record<string, string> = {
  synonym: "bg-emerald-500/15 text-emerald-800 dark:text-emerald-300",
  fuzzy: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
  ai: "bg-violet-500/15 text-violet-800 dark:text-violet-300",
  manual: "bg-sky-500/15 text-sky-800 dark:text-sky-300",
  default: "bg-muted text-muted-foreground",
  generated: "bg-muted text-muted-foreground",
  unmapped: "bg-muted text-muted-foreground",
};
const METHOD_LABEL: Record<string, string> = {
  synonym: "Same meaning",
  fuzzy: "Similar label",
  ai: "AI suggested",
  manual: "Set by you",
  default: "Default value",
  generated: "Filled by destination",
  unmapped: "Not mapped",
};

export function MappingEditor({
  templateId,
  destinationId,
  transforms,
  onSaved,
}: {
  templateId: string;
  destinationId: string;
  transforms: string[];
  onSaved: () => void;
}) {
  const [view, setView] = useState<MappingView | null>(null);
  const [rules, setRules] = useState<Record<string, Rule>>({});
  const [busy, setBusy] = useState(false);
  const q = `template_id=${templateId}&destination_id=${destinationId}`;

  useEffect(() => {
    api
      .get<MappingView>(`/api/mappings?${q}`)
      .then((v) => {
        setView(v);
        setRules(v.rules);
      })
      .catch((e) => toast.error(e.message));
  }, [q]);

  const dirty = view && JSON.stringify(view.rules) !== JSON.stringify(rules);
  const set = (key: string, patch: Partial<Rule>) => setRules((r) => ({ ...r, [key]: { ...r[key], ...patch } }));

  async function save(path: "put" | "suggest") {
    setBusy(true);
    try {
      const body = { template_id: templateId, destination_id: destinationId, rules };
      const v = path === "put" ? await api.put<MappingView>("/api/mappings", body) : await api.post<MappingView>("/api/mappings/suggest", body);
      setView(v);
      setRules(v.rules);
      toast.success(path === "put" ? "Mapping saved" : "Suggestions refreshed");
      onSaved();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!view) return <div className="p-8 text-center text-sm text-muted-foreground">Loading mapping…</div>;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="max-w-2xl text-sm text-muted-foreground">
          Which column on the paper fills each field in the destination. InkBridge matched what it could; check the amber ones
          and fill any gaps. Saved per paper form and destination, so you only do this once.
        </p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" disabled={busy} onClick={() => save("suggest")}>
            <Wand2 /> Re-suggest
          </Button>
          <Button size="sm" disabled={busy || !dirty} onClick={() => save("put")}>
            {busy && <Loader2 className="animate-spin" />} Save mapping
          </Button>
        </div>
      </div>

      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 text-xs text-muted-foreground">
            <tr>
              <th className="px-3 py-2 text-left font-medium">Destination field</th>
              <th className="px-3 py-2 text-left font-medium">Comes from</th>
              <th className="px-3 py-2 text-left font-medium">Match</th>
              <th className="px-3 py-2 text-left font-medium">Adjust value</th>
            </tr>
          </thead>
          <tbody>
            {view.fields.map((f) => {
              const rule = rules[f.key] ?? { source: null, method: "unmapped", confidence: 0 };
              const src = view.sources.find((s) => s.key === rule.source);
              const srcValues = src ? Object.values(src.values) : [];
              const fixedOnly = !rule.source;
              return (
                <tr key={f.key} className="border-t align-top">
                  <td className="px-3 py-2.5">
                    <div className="font-medium">
                      {f.label}
                      {f.required && <span className="text-destructive">*</span>}
                    </div>
                    {f.options && (
                      <div className="mt-0.5 max-w-56 truncate text-xs text-muted-foreground" title={f.options.join(", ")}>
                        {f.multi ? "Pick any: " : "One of: "}
                        {f.options.join(", ")}
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    {f.generated ? (
                      <span className="text-xs text-muted-foreground">Generated by the destination app</span>
                    ) : (
                      <div className="flex min-w-52 flex-col gap-1.5">
                        <Select
                          value={rule.source ?? NONE}
                          onValueChange={(v) => set(f.key, { source: v === NONE ? null : v, value_map: undefined })}
                        >
                          <SelectTrigger size="sm" className="w-full">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value={NONE}>— Nothing / fixed value —</SelectItem>
                            {view.sources.map((s) => (
                              <SelectItem key={s.key} value={s.key}>
                                {s.key.startsWith("header.") ? `Sheet: ${s.label}` : s.label}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        <div className="flex items-center gap-1.5">
                          <ArrowLeft className="size-3 shrink-0 text-muted-foreground" />
                          {f.options && !f.multi ? (
                            <Select value={rule.constant ?? NONE} onValueChange={(v) => set(f.key, { constant: v === NONE ? null : v })}>
                              <SelectTrigger size="sm" className="w-full">
                                <SelectValue />
                              </SelectTrigger>
                              <SelectContent>
                                <SelectItem value={NONE}>{fixedOnly ? "No fixed value" : "No fallback"}</SelectItem>
                                {f.options.map((o) => (
                                  <SelectItem key={o} value={o}>
                                    {fixedOnly ? `Always “${o}”` : `If blank: “${o}”`}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                          ) : (
                            <Input
                              className="h-7 text-xs"
                              placeholder={fixedOnly ? "Fixed value for every record" : "Value if blank"}
                              value={rule.constant ?? ""}
                              onChange={(e) => set(f.key, { constant: e.target.value || null })}
                            />
                          )}
                        </div>
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2.5">
                    <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs whitespace-nowrap", METHOD_STYLE[rule.method])}>
                      {rule.method === "ai" && <Sparkles className="size-3" />}
                      {METHOD_LABEL[rule.method]}
                      {(rule.method === "fuzzy" || rule.method === "ai") && ` · ${Math.round(rule.confidence * 100)}%`}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    {!f.generated && rule.source && (
                      <div className="flex min-w-44 flex-col gap-1.5">
                        <Select value={rule.transform ?? NONE} onValueChange={(v) => set(f.key, { transform: v === NONE ? null : v })}>
                          <SelectTrigger size="sm" className="w-full">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value={NONE}>Use as is</SelectItem>
                            {transforms.map((t) => (
                              <SelectItem key={t} value={t}>
                                {t.replaceAll("_", " ")}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        {f.options && srcValues.length > 0 &&
                          srcValues.map((sv) => (
                            <div key={sv} className="flex items-center gap-1.5 text-xs">
                              <span className="w-20 shrink-0 truncate text-muted-foreground">{sv}</span>→
                              <Select
                                value={rule.value_map?.[sv] ?? NONE}
                                onValueChange={(v) => {
                                  const vm = { ...(rule.value_map ?? {}) };
                                  if (v === NONE) delete vm[sv];
                                  else vm[sv] = v;
                                  set(f.key, { value_map: vm });
                                }}
                              >
                                <SelectTrigger size="sm" className="h-6 w-full text-xs">
                                  <SelectValue />
                                </SelectTrigger>
                                <SelectContent>
                                  <SelectItem value={NONE}>(closest match)</SelectItem>
                                  {f.options!.map((o) => (
                                    <SelectItem key={o} value={o}>
                                      {o}
                                    </SelectItem>
                                  ))}
                                </SelectContent>
                              </Select>
                            </div>
                          ))}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { Destination } from "@/lib/types";
import { ConfigEditor } from "@/components/config-editor";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const BLANK: Omit<Destination, "id"> = {
  name: "New destination",
  description: "",
  kind: "export",
  fields: [
    { key: "full_name", label: "Full Name", type: "text", required: true },
    { key: "gender", label: "Gender", type: "select", options: ["Male", "Female"] },
  ],
  config: {},
};

const SECTIONS = [
  {
    key: "fields",
    label: "Form fields",
    help: (
      <>
        The fields the destination app asks for, in order: <code>key</code>, <code>label</code> as shown in the app, <code>type</code>,{" "}
        <code>required</code>, <code>options</code> for dropdowns, <code>multi</code> for multi-select chips, <code>default</code>, and{" "}
        <code>generated</code> for fields the app fills itself.
      </>
    ),
  },
  {
    key: "config",
    label: "Connection settings",
    help: (
      <>
        <b>webhook</b>: <code>{`{"url": "...", "headers": {"Authorization": "Bearer ..."}, "batch": false}`}</code>. <b>browser</b>:{" "}
        <code>url</code>, <code>flutter</code> (true for Dreamflow/FlutterFlow apps), <code>form_steps</code> (clicks needed to reach the
        form), <code>submit_text</code>, and <code>field_overrides</code> per field (<code>label</code>, <code>selector</code>,{" "}
        <code>kind</code>: text | dropdown | chips | skip).
      </>
    ),
  },
];

export default function DestinationsPage() {
  const [items, setItems] = useState<Destination[]>([]);
  useEffect(() => {
    api.get<Destination[]>("/api/destinations").then(setItems).catch((e) => toast.error(e.message));
  }, []);

  return (
    <ConfigEditor
      title="Destinations"
      intro="The software your records end up in. List its form fields as they appear in the app; InkBridge maps paper columns onto them and delivers by export, API or by filling the web form."
      items={items}
      sections={SECTIONS}
      blank={BLANK}
      summary={(d) => `${d.fields.length} fields · ${d.kind}`}
      extra={(draft, set) => (
        <div className="space-y-1.5">
          <Label>Delivery</Label>
          <Select value={String(draft.kind ?? "export")} onValueChange={(v) => set("kind", v)}>
            <SelectTrigger className="w-full sm:w-72">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="export">Export only (Excel / CSV / JSON)</SelectItem>
              <SelectItem value="webhook">REST API (webhook)</SelectItem>
              <SelectItem value="browser">Fill web form (browser automation)</SelectItem>
            </SelectContent>
          </Select>
        </div>
      )}
      onSave={async (id, body) => {
        const saved = id ? await api.put<Destination>(`/api/destinations/${id}`, body) : await api.post<Destination>("/api/destinations", body);
        setItems((xs) => (id ? xs.map((x) => (x.id === id ? saved : x)) : [...xs, saved]));
        return saved;
      }}
    />
  );
}

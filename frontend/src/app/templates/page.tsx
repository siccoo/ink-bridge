"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { SourceTemplate } from "@/lib/types";
import { ConfigEditor } from "@/components/config-editor";

const BLANK: Omit<SourceTemplate, "id"> = {
  name: "New paper form",
  description: "",
  columns: [
    { key: "name", label: "Name", type: "name", required: true },
    { key: "age", label: "Age", type: "age" },
  ],
  header_fields: [{ key: "date", label: "Date", type: "date" }],
};

const SECTIONS = [
  {
    key: "columns",
    label: "Columns (left to right)",
    help: (
      <>
        Each column: <code>key</code>, the printed <code>label</code>, a <code>type</code> (text, name, age, int, phone, enum, date),
        optional <code>required</code>, <code>aliases</code> (other header wordings), and for enum the <code>values</code> map from what is
        written to what it means, e.g. <code>{`{"NR": "Non-Reactive"}`}</code>.
      </>
    ),
  },
  { key: "header_fields", label: "Sheet-level fields", help: "Written once per sheet, e.g. venue, community, date." },
];

export default function TemplatesPage() {
  const [items, setItems] = useState<SourceTemplate[]>([]);
  useEffect(() => {
    api.get<SourceTemplate[]>("/api/templates").then(setItems).catch((e) => toast.error(e.message));
  }, []);

  return (
    <ConfigEditor
      title="Paper forms"
      intro="Describe each paper register once: its columns and what the codes written in them mean. InkBridge uses this to find the table on a photo and to validate every value."
      items={items}
      sections={SECTIONS}
      blank={BLANK}
      summary={(t) => `${t.columns.length} columns`}
      onSave={async (id, body) => {
        const saved = id ? await api.put<SourceTemplate>(`/api/templates/${id}`, body) : await api.post<SourceTemplate>("/api/templates", body);
        setItems((xs) => (id ? xs.map((x) => (x.id === id ? saved : x)) : [...xs, saved]));
        return saved;
      }}
    />
  );
}

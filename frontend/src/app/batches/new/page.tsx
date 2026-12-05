"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { useDropzone } from "react-dropzone";
import { FileText, ScanLine, Upload, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { Destination, SourceTemplate } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export default function NewBatch() {
  const router = useRouter();
  const [templates, setTemplates] = useState<SourceTemplate[]>([]);
  const [destinations, setDestinations] = useState<Destination[]>([]);
  const [templateId, setTemplateId] = useState("");
  const [destinationId, setDestinationId] = useState("");
  const [name, setName] = useState(() => `Batch ${new Date().toLocaleDateString()}`);
  const [header, setHeader] = useState<Record<string, string>>({});
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([api.get<SourceTemplate[]>("/api/templates"), api.get<Destination[]>("/api/destinations")])
      .then(([t, d]) => {
        setTemplates(t);
        setDestinations(d);
        setTemplateId((v) => v || t[0]?.id || "");
        setDestinationId((v) => v || d[0]?.id || "");
      })
      .catch((e) => toast.error(e.message));
  }, []);

  const template = templates.find((t) => t.id === templateId);
  const previews = useMemo(() => files.map((f) => (f.type.startsWith("image/") ? URL.createObjectURL(f) : null)), [files]);
  useEffect(() => () => previews.forEach((p) => p && URL.revokeObjectURL(p)), [previews]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: { "image/*": [".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"], "application/pdf": [".pdf"] },
    maxSize: 25 * 1024 * 1024,
    onDrop: (accepted, rejected) => {
      setFiles((f) => [...f, ...accepted]);
      rejected.forEach((r) => toast.error(`${r.file.name}: ${r.errors[0]?.message}`));
    },
  });

  async function submit() {
    if (!files.length || !templateId) return;
    setBusy(true);
    const fd = new FormData();
    fd.append("name", name);
    fd.append("template_id", templateId);
    if (destinationId) fd.append("destination_id", destinationId);
    fd.append("header", JSON.stringify(header));
    files.forEach((f) => fd.append("files", f));
    try {
      const { id } = await api.post<{ id: string }>("/api/batches", fd);
      router.push(`/batches/${id}`);
    } catch (e) {
      toast.error((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">New batch</h1>
        <p className="text-sm text-muted-foreground">Upload photos or scans of filled sheets. Several sheets can go in one batch.</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Sheets</CardTitle>
          <CardDescription>JPG, PNG, WEBP, TIFF or PDF, up to 25 MB each. Shoot straight on, in good light, with the whole sheet in frame.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            {...getRootProps()}
            className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed px-4 py-10 text-center transition-colors ${
              isDragActive ? "border-primary bg-primary/5" : "border-border hover:bg-muted/50"
            }`}
          >
            <input {...getInputProps()} />
            <Upload className="size-6 text-muted-foreground" />
            <div className="text-sm font-medium">Drop sheets here, or click to choose files</div>
            <div className="text-xs text-muted-foreground">On a phone this opens your camera roll</div>
          </div>
          {files.length > 0 && (
            <div className="grid grid-cols-3 gap-3 sm:grid-cols-5">
              {files.map((f, i) => (
                <div key={i} className="group relative overflow-hidden rounded-md border bg-muted">
                  {previews[i] ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={previews[i]!} alt={f.name} className="aspect-[3/4] w-full object-cover" />
                  ) : (
                    <div className="grid aspect-[3/4] place-items-center">
                      <FileText className="size-6 text-muted-foreground" />
                    </div>
                  )}
                  <div className="truncate px-1.5 py-1 text-[11px]">{f.name}</div>
                  <button
                    onClick={() => setFiles((fs) => fs.filter((_, j) => j !== i))}
                    className="absolute top-1 right-1 rounded-full bg-background/90 p-0.5 opacity-0 shadow group-hover:opacity-100"
                    aria-label={`Remove ${f.name}`}
                  >
                    <X className="size-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="name">Batch name</Label>
            <Input id="name" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label>Paper form</Label>
            <Select value={templateId} onValueChange={setTemplateId}>
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Choose the form" />
              </SelectTrigger>
              <SelectContent>
                {templates.map((t) => (
                  <SelectItem key={t.id} value={t.id}>
                    {t.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label>Send to</Label>
            <Select value={destinationId} onValueChange={setDestinationId}>
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Choose a destination" />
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
          {template?.header_fields.length ? (
            <div className="space-y-2 sm:col-span-2">
              <div className="text-sm font-medium">Sheet details</div>
              <p className="text-xs text-muted-foreground">Optional. Anything left blank is read from the sheet itself.</p>
              <div className="grid gap-3 sm:grid-cols-2">
                {template.header_fields.map((h) => (
                  <div key={h.key} className="space-y-1">
                    <Label htmlFor={h.key} className="text-xs text-muted-foreground">
                      {h.label}
                    </Label>
                    <Input
                      id={h.key}
                      type={h.type === "date" ? "date" : "text"}
                      value={header[h.key] ?? ""}
                      onChange={(e) => setHeader((v) => ({ ...v, [h.key]: e.target.value }))}
                    />
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      <div className="flex justify-end">
        <Button size="lg" disabled={!files.length || !templateId || busy} onClick={submit}>
          <ScanLine /> {busy ? "Uploading…" : `Parse ${files.length || ""} sheet${files.length === 1 ? "" : "s"}`}
        </Button>
      </div>
    </div>
  );
}

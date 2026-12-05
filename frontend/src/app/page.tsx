"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { FileImage, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import type { Batch } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { StatusBadge } from "@/components/status-badge";

export default function Dashboard() {
  const [batches, setBatches] = useState<Batch[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = () => api.get<Batch[]>("/api/batches").then(setBatches).catch((e) => setError(e.message));
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  const totals = (batches ?? []).reduce(
    (a, b) => ({
      records: a.records + (b.stats?.total ?? 0),
      review: a.review + (b.stats?.needs_review ?? 0),
      transferred: a.transferred + (b.stats?.transferred ?? 0),
    }),
    { records: 0, review: 0, transferred: 0 },
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Batches</h1>
          <p className="text-sm text-muted-foreground">Each batch is a set of photographed or scanned sheets.</p>
        </div>
        <Button asChild>
          <Link href="/batches/new">
            <Plus /> New batch
          </Link>
        </Button>
      </div>

      {error && <p className="text-sm text-destructive">Couldn&apos;t reach the API: {error}</p>}

      <div className="grid gap-3 sm:grid-cols-3">
        {[
          ["Records extracted", totals.records],
          ["Waiting for review", totals.review],
          ["Transferred", totals.transferred],
        ].map(([label, n]) => (
          <Card key={label} className="py-4">
            <CardContent className="px-4">
              <div className="text-xs text-muted-foreground">{label}</div>
              <div className="text-2xl font-semibold tabular-nums">{batches ? n : "–"}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      {batches === null && !error ? (
        <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
      ) : batches && batches.length === 0 ? (
        <Card className="items-center py-14 text-center">
          <FileImage className="size-8 text-muted-foreground" />
          <div className="font-medium">No batches yet</div>
          <p className="max-w-sm text-sm text-muted-foreground">
            Photograph your filled registers, upload them, and InkBridge reads every row into reviewable records.
          </p>
          <Button asChild className="mt-2">
            <Link href="/batches/new">Upload sheets</Link>
          </Button>
        </Card>
      ) : (
        <Card className="py-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Name</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Sheets</TableHead>
                <TableHead className="text-right">Records</TableHead>
                <TableHead className="text-right">To review</TableHead>
                <TableHead className="text-right">Verified</TableHead>
                <TableHead className="pr-4 text-right">Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {batches?.map((b) => (
                <TableRow key={b.id} className="cursor-pointer">
                  <TableCell className="pl-4 font-medium">
                    <Link href={`/batches/${b.id}`} className="hover:underline">
                      {b.name}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <StatusBadge status={b.status} />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{b.pages}</TableCell>
                  <TableCell className="text-right tabular-nums">{b.stats?.total}</TableCell>
                  <TableCell className="text-right tabular-nums">{b.stats?.needs_review || "–"}</TableCell>
                  <TableCell className="text-right tabular-nums">{(b.stats?.verified ?? 0) + (b.stats?.transferred ?? 0)}</TableCell>
                  <TableCell className="pr-4 text-right text-muted-foreground">{timeAgo(b.created_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </div>
  );
}

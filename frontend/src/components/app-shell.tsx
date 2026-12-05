"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { FileStack, LayoutDashboard, LogOut, Plus, Send, Table2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import { supabase } from "@/lib/supabase";
import type { AppConfig } from "@/lib/types";
import { Button } from "@/components/ui/button";

const NAV = [
  { href: "/", label: "Batches", icon: LayoutDashboard },
  { href: "/batches/new", label: "New batch", icon: Plus },
  { href: "/templates", label: "Paper forms", icon: Table2 },
  { href: "/destinations", label: "Destinations", icon: Send },
];

function Logo() {
  return (
    <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
      <span className="grid size-7 place-items-center rounded-md bg-primary text-primary-foreground">
        <FileStack className="size-4" />
      </span>
      InkBridge
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [config, setConfig] = useState<AppConfig | null>(null);

  useEffect(() => {
    if (pathname === "/login") return;
    api.get<AppConfig>("/api/config").then(setConfig).catch(() => setConfig(null));
  }, [pathname]);

  if (pathname === "/login") return <>{children}</>;

  const active = (href: string) => (href === "/" ? pathname === "/" || /^\/batches\/(?!new)/.test(pathname) : pathname.startsWith(href));

  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <aside className="flex shrink-0 flex-col gap-1 border-b bg-sidebar p-3 md:h-dvh md:w-56 md:border-r md:border-b-0 md:sticky md:top-0">
        <div className="flex items-center justify-between px-2 py-2 md:mb-4">
          <Logo />
        </div>
        <nav className="flex gap-1 overflow-x-auto md:flex-col">
          {NAV.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2 whitespace-nowrap rounded-md px-2.5 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
                active(href) && "bg-muted font-medium text-foreground",
              )}
            >
              <Icon className="size-4" />
              {label}
            </Link>
          ))}
        </nav>
        <div className="mt-auto hidden space-y-2 px-2 pt-4 text-xs text-muted-foreground md:block">
          {config && (
            <div className="space-y-1">
              <div>
                OCR: <span className="font-medium text-foreground">{config.ocr_provider === "google" ? "Google Document AI" : config.ocr_provider === "openai" ? "OpenAI vision" : "Demo (offline)"}</span>
              </div>
              <div>AI assist: {config.openai_enabled ? "on" : "off"}</div>
            </div>
          )}
          {supabase && (
            <Button variant="ghost" size="sm" className="-ml-2 text-muted-foreground" onClick={() => supabase!.auth.signOut()}>
              <LogOut /> Sign out
            </Button>
          )}
        </div>
      </aside>
      <main className="min-w-0 flex-1">
        {config?.ocr_provider === "demo" && (
          <div className="border-b bg-amber-500/10 px-4 py-2 text-xs text-amber-900 md:px-8 dark:text-amber-200">
            Demo mode: uploads produce synthetic sample rows, not a real reading. Set <code>OCR_PROVIDER=google</code> or{" "}
            <code>openai</code> in <code>backend/.env</code> to read your sheets.
          </div>
        )}
        <div className="mx-auto w-full max-w-7xl px-4 py-6 md:px-8 md:py-8">{children}</div>
      </main>
    </div>
  );
}

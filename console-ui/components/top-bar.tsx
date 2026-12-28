"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Moon,
  Pause,
  Play,
  ScrollText,
  ShieldAlert,
  Sun,
  Users,
  Network,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useEventStream } from "@/hooks/use-event-stream";
import { useTheme } from "@/components/providers";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: Network },
  { href: "/agents", label: "Agents", icon: Users },
  { href: "/attacks", label: "Attacks", icon: ShieldAlert },
  { href: "/log", label: "Event Log", icon: ScrollText },
];

export function TopBar() {
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const { connected, reconnecting, paused: wsPaused } = useEventStream();
  const { theme, toggleTheme } = useTheme();

  const { data: overview } = useQuery({
    queryKey: ["overview"],
    queryFn: api.overview,
    refetchInterval: 5000,
  });

  const backendOnline = Boolean(overview) || connected;
  const isPaused = overview?.paused ?? wsPaused;
  const totalAgents = overview?.total_agents ?? 0;

  const handlePauseToggle = async () => {
    try {
      if (isPaused) {
        await api.resumeNetwork();
        toast.success("Network resumed — new task requests accepted.");
      } else {
        await api.pauseNetwork();
        toast.warning("Network paused — new task requests blocked.");
      }
      queryClient.invalidateQueries({ queryKey: ["overview"] });
    } catch (err) {
      toast.error(`Failed to toggle network state: ${String(err)}`);
    }
  };

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-background/90 backdrop-blur-md">
      <div className="mx-auto flex h-13 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="accent-gradient flex h-7 w-7 items-center justify-center rounded-md">
              <Activity className="h-4 w-4 text-white" />
            </span>
            <div className="leading-none">
              <div className="text-sm font-semibold tracking-tight text-foreground">
                Dumroo TrustNet
              </div>
              <div className="font-mono text-[10px] text-muted-foreground">
                AI Agent Network
              </div>
            </div>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
              const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
              return (
                <Link
                  key={href}
                  href={href}
                  className={cn(
                    "inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                    active
                      ? "bg-surface-elevated text-foreground border border-border"
                      : "text-muted-foreground hover:text-foreground hover:bg-muted/60 border border-transparent"
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          {/* WebSocket live signal indicator (§2: accent gradient when active, red when down) */}
          <div className="flex items-center gap-1.5 whitespace-nowrap rounded-full border border-border bg-surface px-2.5 py-1 text-[11px]">
            <span
              className={cn(
                "h-2 w-2 shrink-0 rounded-full",
                connected ? "accent-gradient" : reconnecting ? "bg-status-amber" : "bg-status-red"
              )}
            />
            <span className="font-mono whitespace-nowrap text-muted-foreground">
              {connected ? "WS LIVE" : reconnecting ? "RECONNECTING" : "OFFLINE"}
            </span>
          </div>

          <Badge variant="default" className="hidden whitespace-nowrap font-mono sm:inline-flex">
            {totalAgents} agents
          </Badge>

          <Badge
            variant={!backendOnline ? "slate" : isPaused ? "red" : "green"}
            className="hidden whitespace-nowrap font-mono sm:inline-flex"
          >
            {!backendOnline ? "OFFLINE" : isPaused ? "PAUSED" : "ACTIVE"}
          </Badge>

          <Button
            variant="ghost"
            size="icon"
            onClick={toggleTheme}
            aria-label="Toggle theme"
          >
            {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </Button>

          {/* Persistent global kill switch with AlertDialog confirmation (§3, §4.5) */}
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant={isPaused ? "success" : "destructive"} size="sm">
                {isPaused ? (
                  <>
                    <Play className="h-3.5 w-3.5" />
                    Resume
                  </>
                ) : (
                  <>
                    <Pause className="h-3.5 w-3.5" />
                    Pause network
                  </>
                )}
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>
                  {isPaused ? "Resume AI Agent Network?" : "Pause AI Agent Network?"}
                </AlertDialogTitle>
                <AlertDialogDescription>
                  {isPaused
                    ? "This signs a UNPAUSE_ALL action into the hash-chained ledger and allows new task_request envelopes to be relayed again."
                    : "This signs a PAUSE_ALL human override into the hash-chained ledger. The Registry will immediately reject all new task_request messages with HTTP 503."}
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction
                  onClick={handlePauseToggle}
                  className={
                    isPaused
                      ? "bg-status-green/20 text-status-green border border-status-green/40 hover:bg-status-green/30"
                      : undefined
                  }
                >
                  {isPaused ? "Confirm Resume" : "Confirm Pause"}
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </div>
    </header>
  );
}

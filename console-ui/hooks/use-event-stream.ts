"use client";

import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { WS_URL } from "@/lib/api";
import type { LedgerEvent } from "@/lib/types";

type EventStreamContextValue = {
  connected: boolean;
  reconnecting: boolean;
  events: LedgerEvent[];
  latestEvent: LedgerEvent | null;
  lastTransit: {
    id: string;
    from: string;
    to: string;
    verified: boolean;
    eventType: string;
    timestamp: number;
  } | null;
  chainValid: boolean;
  paused: boolean;
  eventCount: number;
};

const EventStreamContext = createContext<EventStreamContextValue>({
  connected: false,
  reconnecting: false,
  events: [],
  latestEvent: null,
  lastTransit: null,
  chainValid: true,
  paused: false,
  eventCount: 0,
});

export function EventStreamProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [connected, setConnected] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const [events, setEvents] = useState<LedgerEvent[]>([]);
  const [latestEvent, setLatestEvent] = useState<LedgerEvent | null>(null);
  const [lastTransit, setLastTransit] = useState<EventStreamContextValue["lastTransit"]>(null);
  const [chainValid, setChainValid] = useState(true);
  const [paused, setPaused] = useState(false);
  const [eventCount, setEventCount] = useState(0);

  const retryRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const unmountedRef = useRef(false);

  useEffect(() => {
    unmountedRef.current = false;

    const connect = () => {
      if (unmountedRef.current) return;
      let ws: WebSocket;
      try {
        ws = new WebSocket(WS_URL);
      } catch {
        scheduleReconnect();
        return;
      }

      ws.onopen = () => {
        if (unmountedRef.current) return;
        retryRef.current = 0;
        setConnected(true);
        setReconnecting(false);
        queryClient.invalidateQueries({ queryKey: ["overview"] });
        queryClient.invalidateQueries({ queryKey: ["agents"] });
        queryClient.invalidateQueries({ queryKey: ["tasks"] });
      };

      ws.onmessage = (msg) => {
        try {
          const data = JSON.parse(msg.data) as Record<string, unknown>;
          if (data.type === "hello") {
            setPaused(Boolean(data.paused));
            setChainValid(Boolean(data.chain_valid ?? true));
            setEventCount(Number(data.count ?? 0));
            return;
          }

          const ev = data as unknown as LedgerEvent;
          setLatestEvent(ev);
          setEventCount((prev) => Math.max(prev + 1, ev.seq || 0));
          setEvents((prev) => {
            if (prev.some((e) => e.seq === ev.seq)) return prev;
            return [ev, ...prev].slice(0, 200);
          });

          if (ev.event_type === "CONSOLE_ACTION") {
            const action = String(ev.payload?.action ?? "");
            if (action === "PAUSE_ALL") setPaused(true);
            if (action === "UNPAUSE_ALL") setPaused(false);
          }

          if (ev.event_type === "MESSAGE_RELAYED" || ev.event_type === "SIGNATURE_INVALID") {
            const from = String(ev.payload?.from ?? ev.payload?.claimed_from ?? "");
            const to = String(ev.payload?.to ?? "");
            const verified = ev.event_type !== "SIGNATURE_INVALID" && ev.payload?.verified !== false;
            if (from && to && to !== "registry") {
              setLastTransit({
                id: `${ev.seq}-${Date.now()}`,
                from,
                to,
                verified,
                eventType: ev.event_type,
                timestamp: Date.now(),
              });
            }
          }

          // Keep queries synchronized cleanly on real state transitions
          queryClient.invalidateQueries({ queryKey: ["overview"] });
          queryClient.invalidateQueries({ queryKey: ["agents"] });
          if (
            ev.event_type === "TRUST_UPDATED" ||
            ev.event_type === "MESSAGE_RELAYED" ||
            ev.event_type === "SIGNATURE_INVALID"
          ) {
            queryClient.invalidateQueries({ queryKey: ["tasks"] });
            const tid = ev.payload?.task_id;
            if (tid) queryClient.invalidateQueries({ queryKey: ["task-trace", String(tid)] });
          }
          if (ev.event_type === "ATTACK_STARTED" || ev.event_type === "ATTACK_COMPLETED") {
            queryClient.invalidateQueries({ queryKey: ["attack-results"] });
          }
          if (ev.event_type === "TRUST_UPDATED" || ev.event_type === "CONSOLE_ACTION") {
            queryClient.invalidateQueries({ queryKey: ["agent-detail"] });
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        if (unmountedRef.current) return;
        setConnected(false);
        scheduleReconnect();
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    const scheduleReconnect = () => {
      if (unmountedRef.current) return;
      setReconnecting(true);
      const delay = Math.min(4000, 500 * Math.pow(1.5, retryRef.current));
      retryRef.current += 1;
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(connect, delay);
    };

    connect();

    return () => {
      unmountedRef.current = true;
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [queryClient]);

  return React.createElement(
    EventStreamContext.Provider,
    {
      value: {
        connected,
        reconnecting,
        events,
        latestEvent,
        lastTransit,
        chainValid,
        paused,
        eventCount,
      },
    },
    children
  );
}

export function useEventStream() {
  return useContext(EventStreamContext);
}

import { useEffect, useState } from 'react';
import { getApiBaseUrl } from '../services/api';
import { usePlatformStore } from '../stores/platformStore';

export interface LiveSimulationFrameMeta {
  timestep: number;
  revision: number;
  status: string;
}

export function useSimulationSocket(): LiveSimulationFrameMeta | null {
  const offlineMode = usePlatformStore((s) => s.offlineMode);
  const setWsConnected = usePlatformStore((s) => s.setWsConnected);
  const [latestSnapshot, setLatestSnapshot] = useState<LiveSimulationFrameMeta | null>(null);

  useEffect(() => {
    if (
      import.meta.env.VITEST ||
      offlineMode ||
      typeof window === 'undefined' ||
      typeof WebSocket === 'undefined'
    ) {
      setWsConnected(false);
      return;
    }

    const base = getApiBaseUrl();
    if (base === undefined) {
      setWsConnected(false);
      return;
    }

    let wsUrl = '';
    if (base === '') {
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      wsUrl = `${proto}//${window.location.host}/ws/simulation`;
    } else {
      wsUrl = `${base.replace(/^http/i, 'ws').replace(/\/+$/, '')}/ws/simulation`;
    }

    // Do not try opening insecure ws:// on non-localhost HTTPS serverless pages
    if (window.location.protocol === 'https:' && wsUrl.startsWith('ws://')) {
      setWsConnected(false);
      return;
    }

    let closedByUser = false;
    let reconnectTimer: number | undefined;
    let ws: WebSocket | null = null;

    const connect = () => {
      if (closedByUser) return;
      try {
        ws = new WebSocket(wsUrl);
      } catch {
        setWsConnected(false);
        return;
      }

      ws.onopen = () => {
        if (!closedByUser) setWsConnected(true);
      };

      ws.onmessage = (evt) => {
        try {
          const data = JSON.parse(String(evt.data)) as {
            type?: string;
            timestep?: number;
            revision?: number;
            status?: string;
          };
          if (data.type === 'snapshot' && typeof data.timestep === 'number') {
            setLatestSnapshot({
              timestep: data.timestep,
              revision: data.revision ?? 0,
              status: data.status ?? 'idle',
            });
          }
        } catch {
          // Ignore malformed frames
        }
      };

      ws.onerror = () => {
        setWsConnected(false);
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (!closedByUser) {
          reconnectTimer = window.setTimeout(connect, 10000);
        }
      };
    };

    connect();

    return () => {
      closedByUser = true;
      setWsConnected(false);
      if (reconnectTimer !== undefined) {
        window.clearTimeout(reconnectTimer);
      }
      if (ws && ws.readyState < WebSocket.CLOSING) {
        ws.close();
      }
    };
  }, [offlineMode, setWsConnected]);

  return latestSnapshot;
}

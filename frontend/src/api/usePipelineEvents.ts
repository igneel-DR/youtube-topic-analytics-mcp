import { useEffect, useState } from 'react';
import type { PipelineEvent, PipelineStatus } from '../types/api';

interface StreamState {
  connected: boolean;
  status: PipelineStatus | null;
  latestEvent: PipelineEvent | null;
  revision: number;
}

/**
 * Subscribes to FastAPI's WAL-backed SSE stream so writes performed by the
 * standalone FastMCP server process update the dashboard in real time.
 */
export function usePipelineEvents(channelId?: string): StreamState {
  const [connected, setConnected] = useState(false);
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [latestEvent, setLatestEvent] = useState<PipelineEvent | null>(null);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const url = `/api/pipeline/events${channelId ? `?channel_id=${encodeURIComponent(channelId)}` : ''}`;
    const es = new EventSource(url);

    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false);

    es.addEventListener('status_update', (evt) => {
      try {
        const data = JSON.parse((evt as MessageEvent).data) as PipelineStatus;
        setStatus(data);
        setRevision((r) => r + 1);
      } catch {
        // ignore malformed frame
      }
    });

    es.addEventListener('pipeline_event', (evt) => {
      try {
        const data = JSON.parse((evt as MessageEvent).data) as PipelineEvent;
        setLatestEvent(data);
      } catch {
        // ignore malformed frame
      }
    });

    return () => {
      es.close();
      setConnected(false);
    };
  }, [channelId]);

  return { connected, status, latestEvent, revision };
}

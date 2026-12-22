import { useState } from 'react';
import { Layers, Play, Radio, Youtube } from 'lucide-react';
import type { ChannelSummary } from '../types/api';

interface Props {
  channels: ChannelSummary[];
  activeChannelId: string | null;
  sseConnected: boolean;
  onSelectChannel: (id: string) => void;
  onIngest: (url: string) => Promise<void>;
  onOpenTaxonomy: () => void;
  taxonomyTopicCount: number;
}

export function ChannelControlBar({
  channels,
  activeChannelId,
  sseConnected,
  onSelectChannel,
  onIngest,
  onOpenTaxonomy,
  taxonomyTopicCount,
}: Props) {
  const [urlInput, setUrlInput] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!urlInput.trim()) return;
    setSubmitting(true);
    try {
      await onIngest(urlInput.trim());
      setUrlInput('');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <header className="sticky top-0 z-30 border-b border-surface-700/80 bg-surface-900/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-6 py-3.5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/15 text-indigo-400 ring-1 ring-indigo-500/30">
            <Youtube className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-white">
              YouTube Topic Analytics
            </h1>
            <div className="flex items-center gap-2 text-[11px] text-slate-400">
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 font-medium text-emerald-400">
                <Radio className={`h-3 w-3 ${sseConnected ? 'animate-pulse' : 'opacity-40'}`} />
                {sseConnected ? 'MCP Live (WAL)' : 'Reconnecting'}
              </span>
              <span>Zero-API-Key Mode</span>
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-1 items-center gap-2 max-w-xl">
          <input
            type="url"
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            placeholder="https://www.youtube.com/@ChannelHandle"
            className="w-full rounded-lg border border-surface-700 bg-surface-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          />
          <button
            type="submit"
            disabled={submitting || !urlInput.trim()}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white transition hover:bg-indigo-500 disabled:opacity-40"
          >
            <Play className="h-3.5 w-3.5" />
            {submitting ? 'Starting...' : 'Ingest'}
          </button>
        </form>

        <div className="flex items-center gap-2">
          {channels.length > 0 && (
            <select
              value={activeChannelId ?? ''}
              onChange={(e) => onSelectChannel(e.target.value)}
              className="rounded-lg border border-surface-700 bg-surface-950 px-2.5 py-2 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
            >
              {channels.map((ch) => (
                <option key={ch.id} value={ch.id}>
                  {ch.name || ch.handle || ch.id}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={onOpenTaxonomy}
            className="inline-flex items-center gap-1.5 rounded-lg border border-surface-700 bg-surface-800 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-indigo-500/50 hover:text-white"
          >
            <Layers className="h-3.5 w-3.5 text-indigo-400" />
            Taxonomy {taxonomyTopicCount > 0 ? `(${taxonomyTopicCount})` : ''}
          </button>
        </div>
      </div>
    </header>
  );
}

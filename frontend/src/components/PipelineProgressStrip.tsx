import { Activity, CheckCircle2, Clock, Sparkles } from 'lucide-react';
import type { PipelineEvent, PipelineStatus } from '../types/api';

interface Props {
  status: PipelineStatus | null;
  latestEvent: PipelineEvent | null;
}

export function PipelineProgressStrip({ status, latestEvent }: Props) {
  if (!status || !status.channel_id) return null;

  const cPending = status.chunks.pending ?? 0;
  const cPass1 = status.chunks.pass1_done ?? 0;
  const cPass2 = status.chunks.pass2_done ?? 0;
  const cFailed = status.chunks.failed ?? 0;
  const totalChunks = cPending + cPass1 + cPass2 + cFailed;
  const pctPass1 = totalChunks > 0 ? Math.round(((cPass1 + cPass2) / totalChunks) * 100) : 0;
  const pctPass2 = totalChunks > 0 ? Math.round((cPass2 / totalChunks) * 100) : 0;

  return (
    <section className="rounded-2xl border border-surface-700/70 bg-surface-900 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-500/15 px-2.5 py-1 font-medium text-indigo-300">
            <Activity className="h-3.5 w-3.5" />
            {status.pipeline_status.replace(/_/g, ' ')}
          </span>
          <span className="text-slate-400">
            Videos: <strong className="text-slate-200">{status.videos.chunked + status.videos.pass1_done + status.videos.pass2_done}</strong> ready
            {' · '}
            Pass 2 done: <strong className="text-emerald-400">{status.videos.pass2_done ?? 0}</strong>
          </span>
          <span className="text-slate-400">
            Taxonomy: <strong className="text-slate-200">{status.taxonomy_status}</strong>
            {status.taxonomy_topic_count > 0 ? ` (${status.taxonomy_topic_count} topics)` : ''}
          </span>
        </div>

        <div className="flex items-center gap-4 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1">
            <Clock className="h-3 w-3 text-amber-400" />
            Pending: <strong className="text-slate-200">{cPending}</strong>
          </span>
          <span className="inline-flex items-center gap-1">
            <Sparkles className="h-3 w-3 text-indigo-400" />
            Pass 1: <strong className="text-slate-200">{cPass1}</strong>
          </span>
          <span className="inline-flex items-center gap-1">
            <CheckCircle2 className="h-3 w-3 text-emerald-400" />
            Pass 2: <strong className="text-emerald-400">{cPass2}</strong>
          </span>
          {cFailed > 0 && <span className="text-rose-400">Failed: {cFailed}</span>}
        </div>
      </div>

      {totalChunks > 0 && (
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <div className="mb-1 flex justify-between text-[11px] text-slate-400">
              <span>Pass 1 Discovery Progress</span>
              <span>{pctPass1}%</span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-surface-800">
              <div
                className="h-full rounded-full bg-indigo-500 transition-all duration-500"
                style={{ width: `${pctPass1}%` }}
              />
            </div>
          </div>
          <div>
            <div className="mb-1 flex justify-between text-[11px] text-slate-400">
              <span>Pass 2 Strict Classification</span>
              <span>{pctPass2}%</span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-surface-800">
              <div
                className="h-full rounded-full bg-emerald-500 transition-all duration-500"
                style={{ width: `${pctPass2}%` }}
              />
            </div>
          </div>
        </div>
      )}

      <p className="mt-2.5 truncate text-[11px] text-slate-400">
        {latestEvent ? (
          <>
            <span className="text-slate-500">Latest:</span> {latestEvent.message}
          </>
        ) : (
          status.next_recommended_action
        )}
      </p>
    </section>
  );
}

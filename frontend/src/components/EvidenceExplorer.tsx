import { ExternalLink, Search } from 'lucide-react';
import type { EvidencePage } from '../types/api';
import { formatDuration, formatTimestamp } from '../utils/format';

interface Props {
  evidence: EvidencePage | null;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  onPageChange: (page: number) => void;
  selectedTopicName: string | null;
  selectedSubtopic: string | null;
  onClearFilters: () => void;
}

export function EvidenceExplorer({
  evidence,
  searchQuery,
  onSearchChange,
  onPageChange,
  selectedTopicName,
  selectedSubtopic,
  onClearFilters,
}: Props) {
  const totalPages = evidence ? Math.max(1, Math.ceil(evidence.total / evidence.page_size)) : 1;

  return (
    <section className="rounded-2xl border border-surface-700/70 bg-surface-900 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-white">Evidence & Timestamp Explorer</h2>
          <p className="text-xs text-slate-400">
            Audit classified segments directly on YouTube at their exact start second
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(selectedTopicName || selectedSubtopic) && (
            <button
              type="button"
              onClick={onClearFilters}
              className="rounded-lg border border-indigo-500/40 bg-indigo-500/10 px-2.5 py-1.5 text-[11px] text-indigo-300 hover:bg-indigo-500/20"
            >
              Filter: {selectedTopicName}
              {selectedSubtopic ? ` › ${selectedSubtopic}` : ''} ×
            </button>
          )}
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search titles, transcripts, summaries..."
              className="w-64 rounded-lg border border-surface-700 bg-surface-950 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[780px] border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-surface-700 text-[11px] uppercase tracking-wider text-slate-400">
              <th className="py-2.5 pr-3">Video & Timestamp</th>
              <th className="px-3 py-2.5">Topic / Sub-Topic</th>
              <th className="px-3 py-2.5">Duration</th>
              <th className="px-3 py-2.5">Conf.</th>
              <th className="py-2.5 pl-3">Summary / Excerpt</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-surface-800/80">
            {evidence && evidence.items.length > 0 ? (
              evidence.items.map((item) => (
                <tr key={item.chunk_id} className="hover:bg-surface-800/40">
                  <td className="max-w-[230px] py-3 pr-3 align-top">
                    <div className="line-clamp-2 font-medium text-slate-200">
                      {item.video_title}
                    </div>
                    <a
                      href={item.youtube_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1 inline-flex items-center gap-1 text-[11px] font-medium text-indigo-400 hover:text-indigo-300"
                    >
                      {formatTimestamp(item.start_sec)} – {formatTimestamp(item.end_sec)}
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </td>
                  <td className="px-3 py-3 align-top">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-surface-800 px-2 py-0.5 text-[11px] font-medium text-slate-200">
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: item.topic_color }}
                      />
                      {item.master_topic_name}
                    </span>
                    <div className="mt-1 text-[11px] text-slate-400">{item.sub_topic}</div>
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 align-top text-slate-300">
                    {formatDuration(item.duration_sec)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 align-top text-slate-300">
                    {Math.round(item.confidence * 100)}%
                  </td>
                  <td className="max-w-[360px] py-3 pl-3 align-top text-slate-400">
                    {item.summary || item.excerpt}
                  </td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={5} className="py-10 text-center text-slate-500">
                  No matching segments found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {evidence && evidence.total > evidence.page_size && (
        <div className="mt-4 flex items-center justify-between text-xs text-slate-400">
          <span>
            Showing {(evidence.page - 1) * evidence.page_size + 1}–
            {Math.min(evidence.page * evidence.page_size, evidence.total)} of {evidence.total}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={evidence.page <= 1}
              onClick={() => onPageChange(evidence.page - 1)}
              className="rounded-lg border border-surface-700 px-3 py-1 disabled:opacity-40"
            >
              Prev
            </button>
            <span>
              Page {evidence.page} / {totalPages}
            </span>
            <button
              type="button"
              disabled={evidence.page >= totalPages}
              onClick={() => onPageChange(evidence.page + 1)}
              className="rounded-lg border border-surface-700 px-3 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

import { X } from 'lucide-react';
import type { SubTopicItem, TopicDistributionItem } from '../types/api';
import { formatDuration, formatPercent } from '../utils/format';

interface Props {
  topic: TopicDistributionItem | null;
  subtopics: SubTopicItem[];
  onClear: () => void;
  onSelectSubtopic: (subTopic: string) => void;
}

export function SubTopicDrillDown({ topic, subtopics, onClear, onSelectSubtopic }: Props) {
  if (!topic) return null;

  return (
    <section className="rounded-2xl border border-indigo-500/30 bg-surface-900 p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span
              className="h-3 w-3 rounded-full"
              style={{ backgroundColor: topic.color_hex }}
            />
            <h3 className="text-sm font-semibold text-white">{topic.display_name} — Sub-Topics</h3>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            {formatPercent(topic.percentage)} of channel · {formatDuration(topic.duration_sec)} ·{' '}
            {topic.chunk_count} segments across {topic.video_count} videos
          </p>
        </div>
        <button
          type="button"
          onClick={onClear}
          className="rounded-lg border border-surface-700 p-1.5 text-slate-400 transition hover:text-white"
          title="Clear topic filter"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
        {subtopics.map((st) => (
          <button
            key={st.sub_topic}
            type="button"
            onClick={() => onSelectSubtopic(st.sub_topic)}
            className="rounded-xl border border-surface-700/70 bg-surface-950 p-3 text-left transition hover:border-indigo-500/50"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="truncate text-xs font-medium text-slate-100">{st.sub_topic}</span>
              <span className="shrink-0 text-xs font-semibold text-indigo-400">
                {formatPercent(st.percentage_of_topic)}
              </span>
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-800">
              <div
                className="h-full rounded-full"
                style={{ width: `${st.percentage_of_topic}%`, backgroundColor: topic.color_hex }}
              />
            </div>
            <div className="mt-1.5 flex justify-between text-[11px] text-slate-500">
              <span>{formatDuration(st.duration_sec)}</span>
              <span>{st.chunk_count} segments</span>
            </div>
          </button>
        ))}
      </div>
    </section>
  );
}

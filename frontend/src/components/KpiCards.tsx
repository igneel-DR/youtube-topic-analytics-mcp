import { Award, Clock, Compass, Video } from 'lucide-react';
import type { OverviewAnalytics } from '../types/api';

interface Props {
  overview: OverviewAnalytics | null;
}

export function KpiCards({ overview }: Props) {
  const cards = [
    {
      label: 'Videos Analyzed',
      value: overview ? `${overview.total_videos_analyzed}` : '0',
      sub: overview?.total_videos_found
        ? `of ${overview.total_videos_found} discovered`
        : 'Pass 2 complete',
      icon: Video,
      accent: 'text-indigo-400 bg-indigo-500/10',
    },
    {
      label: 'Hours Processed',
      value: overview ? `${overview.total_hours_processed.toFixed(1)}h` : '0.0h',
      sub: overview ? `${overview.total_chunks_analyzed} chunks analyzed` : 'Exact seconds summed',
      icon: Clock,
      accent: 'text-cyan-400 bg-cyan-500/10',
    },
    {
      label: 'Dominant Topic',
      value: overview?.dominant_topic ? overview.dominant_topic.display_name : '—',
      sub: overview?.dominant_topic
        ? `${overview.dominant_topic.percentage.toFixed(1)}% air-time (${overview.dominant_topic.duration_hours.toFixed(1)}h)`
        : 'Awaiting Pass 2',
      icon: Award,
      accent: 'text-emerald-400 bg-emerald-500/10',
    },
    {
      label: 'Topic Diversity',
      value: overview ? `${overview.topic_diversity_score.toFixed(1)}` : '0.0',
      sub: 'Normalized Shannon entropy (0–100)',
      icon: Compass,
      accent: 'text-amber-400 bg-amber-500/10',
    },
  ];

  return (
    <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => (
        <div
          key={card.label}
          className="rounded-2xl border border-surface-700/70 bg-surface-900 p-5 transition hover:border-surface-700"
        >
          <div className="flex items-start justify-between">
            <span className="text-xs font-medium text-slate-400">{card.label}</span>
            <div className={`rounded-lg p-2 ${card.accent}`}>
              <card.icon className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-2 truncate text-2xl font-semibold tracking-tight text-white">
            {card.value}
          </div>
          <p className="mt-1 truncate text-xs text-slate-500">{card.sub}</p>
        </div>
      ))}
    </section>
  );
}

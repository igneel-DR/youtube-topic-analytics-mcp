import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { TimelinePoint, TopicDistributionItem } from '../types/api';

interface Props {
  timeline: TimelinePoint[];
  distribution: TopicDistributionItem[];
  granularity: 'month' | 'year';
  onChangeGranularity: (g: 'month' | 'year') => void;
}

export function TopicEvolutionChart({
  timeline,
  distribution,
  granularity,
  onChangeGranularity,
}: Props) {
  if (timeline.length === 0) return null;

  const topTopics = distribution.slice(0, 8);
  const chartData = timeline.map((pt) => {
    const row: Record<string, string | number> = { period: pt.period };
    for (const t of topTopics) {
      row[t.topic_key] = pt.topics[t.topic_key] ?? 0;
    }
    return row;
  });

  return (
    <section className="rounded-2xl border border-surface-700/70 bg-surface-900 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-white">Topic Evolution Over Time</h2>
          <p className="text-xs text-slate-400">
            Stacked percentage of air-time grouped by video publish date
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-surface-700 bg-surface-950 p-0.5 text-xs">
          {(['month', 'year'] as const).map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => onChangeGranularity(g)}
              className={`rounded-md px-2.5 py-1 font-medium capitalize transition ${
                granularity === g ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              {g}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-4 h-[280px]">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1f2636" />
            <XAxis dataKey="period" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <YAxis
              domain={[0, 100]}
              tickFormatter={(v) => `${v}%`}
              tick={{ fill: '#94a3b8', fontSize: 11 }}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: '#0f131b',
                border: '1px solid #1f2636',
                borderRadius: '10px',
                fontSize: '12px',
              }}
              formatter={(value: number, name: string) => {
                const match = topTopics.find((t) => t.topic_key === name);
                return [`${value.toFixed(1)}%`, match?.display_name ?? name];
              }}
            />
            {topTopics.map((t) => (
              <Area
                key={t.topic_key}
                type="monotone"
                dataKey={t.topic_key}
                stackId="1"
                stroke={t.color_hex}
                fill={t.color_hex}
                fillOpacity={0.65}
              />
            ))}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

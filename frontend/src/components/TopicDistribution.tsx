import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { TopicDistributionItem } from '../types/api';
import { formatDuration, formatPercent } from '../utils/format';

interface Props {
  distribution: TopicDistributionItem[];
  selectedTopicKey: string | null;
  onSelectTopic: (topicKey: string) => void;
}

export function TopicDistribution({ distribution, selectedTopicKey, onSelectTopic }: Props) {
  if (distribution.length === 0) {
    return (
      <div className="rounded-2xl border border-surface-700/70 bg-surface-900 p-8 text-center text-sm text-slate-400">
        No Pass 2 classifications yet. Once the MCP Agent completes Pass 2 batches, exact time-weighted
        percentages will appear here.
      </div>
    );
  }

  return (
    <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Donut Chart */}
      <div className="rounded-2xl border border-surface-700/70 bg-surface-900 p-5 lg:col-span-5">
        <h2 className="text-sm font-semibold text-white">Time-Weighted Topic Share</h2>
        <p className="text-xs text-slate-400">Click any slice to drill down into sub-topics</p>
        <div className="mt-3 h-[300px]">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={distribution}
                dataKey="percentage"
                nameKey="display_name"
                cx="50%"
                cy="50%"
                innerRadius={70}
                outerRadius={112}
                paddingAngle={2}
                onClick={(entry) => onSelectTopic(entry.topic_key)}
                className="cursor-pointer outline-none"
              >
                {distribution.map((item) => (
                  <Cell
                    key={item.topic_key}
                    fill={item.color_hex}
                    opacity={
                      selectedTopicKey && selectedTopicKey !== item.topic_key ? 0.35 : 1
                    }
                    stroke="#090b10"
                    strokeWidth={2}
                  />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f131b',
                  border: '1px solid #1f2636',
                  borderRadius: '10px',
                  fontSize: '12px',
                  color: '#f1f5f9',
                }}
                formatter={(val: number, _name: string, props: { payload?: TopicDistributionItem }) => [
                  `${formatPercent(val)} (${formatDuration(props.payload?.duration_sec ?? 0)})`,
                  props.payload?.display_name ?? '',
                ]}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Horizontal Bar Chart */}
      <div className="rounded-2xl border border-surface-700/70 bg-surface-900 p-5 lg:col-span-7">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-white">Air-Time Breakdown by Topic</h2>
            <p className="text-xs text-slate-400">
              Exact duration percentage across all analyzed segments
            </p>
          </div>
        </div>
        <div className="mt-3 h-[300px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={distribution.slice(0, 12)}
              layout="vertical"
              margin={{ top: 4, right: 24, bottom: 4, left: 10 }}
            >
              <XAxis
                type="number"
                tickFormatter={(v) => `${v}%`}
                tick={{ fill: '#94a3b8', fontSize: 11 }}
                axisLine={{ stroke: '#1f2636' }}
              />
              <YAxis
                type="category"
                dataKey="display_name"
                width={150}
                tick={{ fill: '#e2e8f0', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f131b',
                  border: '1px solid #1f2636',
                  borderRadius: '10px',
                  fontSize: '12px',
                  color: '#f1f5f9',
                }}
                formatter={(val: number, _name: string, props: { payload?: TopicDistributionItem }) => [
                  `${formatPercent(val)} · ${formatDuration(props.payload?.duration_sec ?? 0)} (${props.payload?.video_count ?? 0} videos)`,
                  'Share',
                ]}
              />
              <Bar
                dataKey="percentage"
                radius={[0, 6, 6, 0]}
                onClick={(entry) => onSelectTopic(entry.topic_key)}
                className="cursor-pointer"
              >
                {distribution.slice(0, 12).map((item) => (
                  <Cell
                    key={item.topic_key}
                    fill={item.color_hex}
                    opacity={
                      selectedTopicKey && selectedTopicKey !== item.topic_key ? 0.35 : 1
                    }
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </section>
  );
}

import type {
  ChannelSummary,
  EvidencePage,
  OverviewAnalytics,
  PipelineEvent,
  PipelineStatus,
  SubTopicItem,
  TaxonomyCategory,
  TaxonomyResponse,
  TimelinePoint,
} from '../types/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(body || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listChannels: () => request<ChannelSummary[]>('/api/channels'),
  ingestChannel: (channel_url: string, max_videos?: number) =>
    request<{ status: string; message: string }>('/api/channels/ingest', {
      method: 'POST',
      body: JSON.stringify({ channel_url, max_videos }),
    }),
  activateChannel: (channel_id: string) =>
    request<{ active_channel_id: string }>(`/api/channels/${channel_id}/activate`, {
      method: 'POST',
    }),
  getStatus: (channel_id?: string) =>
    request<PipelineStatus>(`/api/pipeline/status${channel_id ? `?channel_id=${channel_id}` : ''}`),
  getLogs: (channel_id?: string, limit = 30) =>
    request<PipelineEvent[]>(
      `/api/pipeline/logs?limit=${limit}${channel_id ? `&channel_id=${channel_id}` : ''}`
    ),
  getTaxonomy: (channel_id?: string) =>
    request<TaxonomyResponse>(`/api/taxonomy${channel_id ? `?channel_id=${channel_id}` : ''}`),
  saveTaxonomy: (categories: TaxonomyCategory[], notes: string, lock: boolean, channel_id?: string) =>
    request<Record<string, unknown>>(
      `/api/taxonomy${channel_id ? `?channel_id=${channel_id}` : ''}`,
      { method: 'PUT', body: JSON.stringify({ categories, notes, lock }) }
    ),
  mergeTopics: (source_topic_key: string, target_topic_key: string, channel_id?: string) =>
    request<TaxonomyResponse>(
      `/api/taxonomy/merge${channel_id ? `?channel_id=${channel_id}` : ''}`,
      { method: 'POST', body: JSON.stringify({ source_topic_key, target_topic_key }) }
    ),
  getOverview: (channel_id?: string) =>
    request<OverviewAnalytics>(
      `/api/analytics/overview${channel_id ? `?channel_id=${channel_id}` : ''}`
    ),
  getSubtopics: (topic_key: string, channel_id?: string) =>
    request<SubTopicItem[]>(
      `/api/analytics/topics/${encodeURIComponent(topic_key)}/subtopics${
        channel_id ? `?channel_id=${channel_id}` : ''
      }`
    ),
  getTimeline: (granularity: 'month' | 'year', channel_id?: string) =>
    request<TimelinePoint[]>(
      `/api/analytics/timeline?granularity=${granularity}${
        channel_id ? `&channel_id=${channel_id}` : ''
      }`
    ),
  getEvidence: (params: {
    channel_id?: string;
    topic_key?: string;
    sub_topic?: string;
    q?: string;
    page?: number;
    page_size?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.channel_id) qs.set('channel_id', params.channel_id);
    if (params.topic_key) qs.set('topic_key', params.topic_key);
    if (params.sub_topic) qs.set('sub_topic', params.sub_topic);
    if (params.q) qs.set('q', params.q);
    qs.set('page', String(params.page ?? 1));
    qs.set('page_size', String(params.page_size ?? 20));
    return request<EvidencePage>(`/api/analytics/evidence?${qs.toString()}`);
  },
};

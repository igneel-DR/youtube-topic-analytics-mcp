export interface ChannelSummary {
  id: string;
  url: string;
  name: string | null;
  handle: string | null;
  is_active: boolean;
  pipeline_status: string;
  active_taxonomy_id: number | null;
  total_videos_found: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface PipelineStatus {
  channel_id: string | null;
  channel_name: string | null;
  channel_url: string | null;
  pipeline_status: string;
  videos: Record<string, number>;
  chunks: Record<string, number>;
  taxonomy_status: string;
  taxonomy_topic_count: number;
  next_recommended_action: string;
}

export interface PipelineEvent {
  id: number;
  channel_id: string | null;
  level: string;
  event_type: string;
  message: string;
  created_at: string;
}

export interface TaxonomyCategory {
  topic_key: string;
  display_name: string;
  description: string;
  inclusion_criteria: string;
  exclusion_criteria: string;
  sub_topics: string[];
  raw_topic_aliases: string[];
  color_hex?: string;
}

export interface TaxonomyResponse {
  taxonomy_id: number | null;
  channel_id?: string;
  version?: number;
  status: string;
  notes?: string;
  categories: TaxonomyCategory[];
}

export interface TopicDistributionItem {
  topic_key: string;
  display_name: string;
  color_hex: string;
  duration_sec: number;
  duration_hours: number;
  percentage: number;
  chunk_count: number;
  video_count: number;
  avg_confidence: number;
}

export interface SubTopicItem {
  sub_topic: string;
  duration_sec: number;
  duration_hours: number;
  percentage_of_topic: number;
  percentage_of_channel: number;
  chunk_count: number;
}

export interface OverviewAnalytics {
  channel_id: string;
  total_videos_found: number;
  total_videos_analyzed: number;
  total_chunks_analyzed: number;
  total_duration_sec: number;
  total_hours_processed: number;
  dominant_topic: TopicDistributionItem | null;
  topic_diversity_score: number;
  distribution: TopicDistributionItem[];
}

export interface TimelinePoint {
  period: string;
  total_duration_sec: number;
  topics: Record<string, number>;
  topic_hours: Record<string, number>;
}

export interface EvidenceItem {
  chunk_id: number;
  video_id: string;
  video_title: string;
  published_at: string | null;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  master_topic_key: string;
  master_topic_name: string;
  topic_color: string;
  sub_topic: string;
  confidence: number;
  rationale: string | null;
  summary: string | null;
  youtube_url: string;
  excerpt: string;
}

export interface EvidencePage {
  total: number;
  page: number;
  page_size: number;
  items: EvidenceItem[];
}

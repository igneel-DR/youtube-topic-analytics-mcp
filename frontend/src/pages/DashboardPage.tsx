import { useCallback, useEffect, useState } from 'react';
import { api } from '../api/client';
import { usePipelineEvents } from '../api/usePipelineEvents';
import { ChannelControlBar } from '../components/ChannelControlBar';
import { EmptyState } from '../components/EmptyState';
import { EvidenceExplorer } from '../components/EvidenceExplorer';
import { KpiCards } from '../components/KpiCards';
import { PipelineProgressStrip } from '../components/PipelineProgressStrip';
import { SubTopicDrillDown } from '../components/SubTopicDrillDown';
import { TaxonomyReviewModal } from '../components/TaxonomyReviewModal';
import { TopicDistribution } from '../components/TopicDistribution';
import { TopicEvolutionChart } from '../components/TopicEvolutionChart';
import type {
  ChannelSummary,
  EvidencePage,
  OverviewAnalytics,
  SubTopicItem,
  TaxonomyCategory,
  TaxonomyResponse,
  TimelinePoint,
} from '../types/api';

export default function DashboardPage() {
  const [channels, setChannels] = useState<ChannelSummary[]>([]);
  const [activeChannelId, setActiveChannelId] = useState<string | null>(null);
  const [overview, setOverview] = useState<OverviewAnalytics | null>(null);
  const [taxonomy, setTaxonomy] = useState<TaxonomyResponse | null>(null);
  const [timeline, setTimeline] = useState<TimelinePoint[]>([]);
  const [granularity, setGranularity] = useState<'month' | 'year'>('month');
  const [selectedTopicKey, setSelectedTopicKey] = useState<string | null>(null);
  const [selectedSubtopic, setSelectedSubtopic] = useState<string | null>(null);
  const [subtopics, setSubtopics] = useState<SubTopicItem[]>([]);
  const [evidence, setEvidence] = useState<EvidencePage | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [evidencePage, setEvidencePage] = useState(1);
  const [taxonomyModalOpen, setTaxonomyModalOpen] = useState(false);

  const { connected, status, latestEvent, revision } = usePipelineEvents(
    activeChannelId ?? undefined
  );

  const loadChannels = useCallback(async () => {
    const list = await api.listChannels();
    setChannels(list);
    if (!activeChannelId && list.length > 0) {
      setActiveChannelId(list.find((c) => c.is_active)?.id ?? list[0].id);
    }
  }, [activeChannelId]);

  const loadAnalytics = useCallback(async () => {
    const cid = activeChannelId ?? undefined;
    const [ov, tax, tl] = await Promise.all([
      api.getOverview(cid),
      api.getTaxonomy(cid),
      api.getTimeline(granularity, cid),
    ]);
    setOverview(ov);
    setTaxonomy(tax);
    setTimeline(tl);
  }, [activeChannelId, granularity]);

  const loadEvidence = useCallback(async () => {
    const page = await api.getEvidence({
      channel_id: activeChannelId ?? undefined,
      topic_key: selectedTopicKey ?? undefined,
      sub_topic: selectedSubtopic ?? undefined,
      q: searchQuery || undefined,
      page: evidencePage,
      page_size: 15,
    });
    setEvidence(page);
  }, [activeChannelId, selectedTopicKey, selectedSubtopic, searchQuery, evidencePage]);

  // Only trigger analytics re-fetches when actual progress counters change,
  // preventing request storms during background ingestion.
  const progressSignature = status
    ? `${status.pipeline_status}:${status.chunks.pending ?? 0}:${status.chunks.pass1_done ?? 0}:${
        status.chunks.pass2_done ?? 0
      }:${status.taxonomy_status}:${status.taxonomy_topic_count}`
    : '';

  useEffect(() => {
    void loadChannels();
  }, [loadChannels, progressSignature]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics, progressSignature]);

  useEffect(() => {
    void loadEvidence();
  }, [loadEvidence, progressSignature]);

  useEffect(() => {
    if (!selectedTopicKey) {
      setSubtopics([]);
      return;
    }
    void api.getSubtopics(selectedTopicKey, activeChannelId ?? undefined).then(setSubtopics);
  }, [selectedTopicKey, activeChannelId, progressSignature]);

  const handleSelectChannel = async (id: string) => {
    await api.activateChannel(id);
    setActiveChannelId(id);
    setSelectedTopicKey(null);
    setSelectedSubtopic(null);
    setEvidencePage(1);
  };

  const handleIngest = async (url: string) => {
    await api.ingestChannel(url);
    await loadChannels();
  };

  const handleSaveTaxonomy = async (
    categories: TaxonomyCategory[],
    notes: string,
    lock: boolean
  ) => {
    await api.saveTaxonomy(categories, notes, lock, activeChannelId ?? undefined);
    await loadAnalytics();
  };

  const handleMergeTopics = async (src: string, tgt: string) => {
    await api.mergeTopics(src, tgt, activeChannelId ?? undefined);
    await loadAnalytics();
  };

  const selectedTopicObj =
    overview?.distribution.find((d) => d.topic_key === selectedTopicKey) ?? null;

  return (
    <div className="min-h-screen bg-surface-950 text-slate-100">
      <ChannelControlBar
        channels={channels}
        activeChannelId={activeChannelId}
        sseConnected={connected}
        onSelectChannel={handleSelectChannel}
        onIngest={handleIngest}
        onOpenTaxonomy={() => setTaxonomyModalOpen(true)}
        taxonomyTopicCount={taxonomy?.categories.length ?? 0}
      />

      <main className="mx-auto max-w-[1440px] space-y-5 px-6 py-6">
        <PipelineProgressStrip status={status} latestEvent={latestEvent} />

        {channels.length === 0 ? (
          <EmptyState />
        ) : (
          <>
            <KpiCards overview={overview} />
            <TopicDistribution
              distribution={overview?.distribution ?? []}
              selectedTopicKey={selectedTopicKey}
              onSelectTopic={(key) => {
                setSelectedTopicKey((prev) => (prev === key ? null : key));
                setSelectedSubtopic(null);
                setEvidencePage(1);
              }}
            />
            <SubTopicDrillDown
              topic={selectedTopicObj}
              subtopics={subtopics}
              onClear={() => {
                setSelectedTopicKey(null);
                setSelectedSubtopic(null);
              }}
              onSelectSubtopic={(st) => {
                setSelectedSubtopic(st);
                setEvidencePage(1);
              }}
            />
            <TopicEvolutionChart
              timeline={timeline}
              distribution={overview?.distribution ?? []}
              granularity={granularity}
              onChangeGranularity={setGranularity}
            />
            <EvidenceExplorer
              evidence={evidence}
              searchQuery={searchQuery}
              onSearchChange={(q) => {
                setSearchQuery(q);
                setEvidencePage(1);
              }}
              onPageChange={setEvidencePage}
              selectedTopicName={selectedTopicObj?.display_name ?? null}
              selectedSubtopic={selectedSubtopic}
              onClearFilters={() => {
                setSelectedTopicKey(null);
                setSelectedSubtopic(null);
                setEvidencePage(1);
              }}
            />
          </>
        )}
      </main>

      <TaxonomyReviewModal
        open={taxonomyModalOpen}
        taxonomy={taxonomy}
        onClose={() => setTaxonomyModalOpen(false)}
        onSave={handleSaveTaxonomy}
        onMerge={handleMergeTopics}
      />
    </div>
  );
}

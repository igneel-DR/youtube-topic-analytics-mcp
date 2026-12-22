import { Terminal } from 'lucide-react';

export function EmptyState() {
  return (
    <section className="mx-auto mt-10 max-w-2xl rounded-2xl border border-surface-700/70 bg-surface-900 p-8 text-center">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-500/15 text-indigo-400">
        <Terminal className="h-6 w-6" />
      </div>
      <h2 className="mt-4 text-lg font-semibold text-white">Ready for Zero-API-Key Analysis</h2>
      <p className="mt-2 text-sm text-slate-400">
        Connect <code className="text-indigo-300">backend/mcp_server.py</code> to Claude Desktop or
        Antigravity IDE, then ask your AI Agent to analyze any YouTube channel. Results stream live
        into this dashboard from the shared WAL-mode SQLite database.
      </p>
      <div className="mt-5 rounded-xl border border-surface-700 bg-surface-950 p-4 text-left font-mono text-xs text-slate-300">
        &ldquo;Analyze YouTube channel https://www.youtube.com/@ChannelHandle using the
        youtube-topic-analytics MCP tools. Run ingest_channel, complete Pass 1 batches, synthesize
        10–15 Master Topics, lock the taxonomy, and complete Pass 2.&rdquo;
      </div>
    </section>
  );
}

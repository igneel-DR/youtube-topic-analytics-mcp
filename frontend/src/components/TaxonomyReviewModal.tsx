import { useState } from 'react';
import { Lock, Merge, X } from 'lucide-react';
import type { TaxonomyCategory, TaxonomyResponse } from '../types/api';

interface Props {
  open: boolean;
  taxonomy: TaxonomyResponse | null;
  onClose: () => void;
  onSave: (categories: TaxonomyCategory[], notes: string, lock: boolean) => Promise<void>;
  onMerge: (sourceKey: string, targetKey: string) => Promise<void>;
}

export function TaxonomyReviewModal({ open, taxonomy, onClose, onSave, onMerge }: Props) {
  const [draft, setDraft] = useState<TaxonomyCategory[]>(taxonomy?.categories ?? []);
  const [mergeSrc, setMergeSrc] = useState('');
  const [mergeTgt, setMergeTgt] = useState('');
  const [saving, setSaving] = useState(false);

  if (!open) return null;

  const categories = draft.length > 0 ? draft : taxonomy?.categories ?? [];

  const updateName = (idx: number, display_name: string) => {
    const next = [...categories];
    next[idx] = { ...next[idx], display_name };
    setDraft(next);
  };

  const handleSave = async (lock: boolean) => {
    setSaving(true);
    try {
      await onSave(categories, taxonomy?.notes ?? '', lock);
      onClose();
    } finally {
      setSaving(false);
    }
  };

  const handleMerge = async () => {
    if (!mergeSrc || !mergeTgt || mergeSrc === mergeTgt) return;
    setSaving(true);
    try {
      await onMerge(mergeSrc, mergeTgt);
      setDraft([]);
      setMergeSrc('');
      setMergeTgt('');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-2xl border border-surface-700 bg-surface-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-surface-700 px-6 py-4">
          <div>
            <h2 className="text-base font-semibold text-white">Master Taxonomy Review</h2>
            <p className="text-xs text-slate-400">
              Status: <strong className="text-indigo-300">{taxonomy?.status ?? 'none'}</strong> ·{' '}
              {categories.length} categories
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-surface-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4">
          {categories.length === 0 ? (
            <p className="py-10 text-center text-sm text-slate-400">
              No Master Taxonomy has been generated yet. Ask your MCP Agent to run Pass 1 and call{' '}
              <code className="text-indigo-300">save_master_taxonomy</code>.
            </p>
          ) : (
            <div className="space-y-3">
              {categories.map((cat, idx) => (
                <div
                  key={cat.topic_key}
                  className="rounded-xl border border-surface-700/80 bg-surface-950 p-3.5"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className="h-3 w-3 shrink-0 rounded-full"
                      style={{ backgroundColor: cat.color_hex ?? '#6366f1' }}
                    />
                    <input
                      value={cat.display_name}
                      onChange={(e) => updateName(idx, e.target.value)}
                      className="flex-1 rounded-md border border-surface-700 bg-surface-900 px-2.5 py-1 text-xs font-medium text-white focus:border-indigo-500 focus:outline-none"
                    />
                    <code className="rounded bg-surface-800 px-2 py-0.5 text-[11px] text-indigo-300">
                      {cat.topic_key}
                    </code>
                  </div>
                  <p className="mt-2 text-xs text-slate-400">{cat.description}</p>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {cat.sub_topics.map((st) => (
                      <span
                        key={st}
                        className="rounded-full bg-surface-800 px-2 py-0.5 text-[10px] text-slate-300"
                      >
                        {st}
                      </span>
                    ))}
                  </div>
                </div>
              ))}

              {/* Merge Tool */}
              {categories.length >= 2 && (
                <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl border border-surface-700 bg-surface-800/40 p-3">
                  <Merge className="h-4 w-4 text-indigo-400" />
                  <select
                    value={mergeSrc}
                    onChange={(e) => setMergeSrc(e.target.value)}
                    className="rounded-md border border-surface-700 bg-surface-950 px-2 py-1 text-xs text-slate-200"
                  >
                    <option value="">Source topic...</option>
                    {categories.map((c) => (
                      <option key={c.topic_key} value={c.topic_key}>
                        {c.display_name}
                      </option>
                    ))}
                  </select>
                  <span className="text-xs text-slate-400">into</span>
                  <select
                    value={mergeTgt}
                    onChange={(e) => setMergeTgt(e.target.value)}
                    className="rounded-md border border-surface-700 bg-surface-950 px-2 py-1 text-xs text-slate-200"
                  >
                    <option value="">Target topic...</option>
                    {categories.map((c) => (
                      <option key={c.topic_key} value={c.topic_key}>
                        {c.display_name}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={!mergeSrc || !mergeTgt || mergeSrc === mergeTgt || saving}
                    onClick={handleMerge}
                    className="rounded-md bg-surface-700 px-3 py-1 text-xs font-medium text-white hover:bg-surface-600 disabled:opacity-40"
                  >
                    Merge
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-surface-700 px-6 py-3.5">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-surface-700 px-4 py-2 text-xs text-slate-300 hover:text-white"
          >
            Close
          </button>
          {categories.length >= 2 && (
            <button
              type="button"
              disabled={saving}
              onClick={() => handleSave(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              <Lock className="h-3.5 w-3.5" />
              Save & Lock Taxonomy
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

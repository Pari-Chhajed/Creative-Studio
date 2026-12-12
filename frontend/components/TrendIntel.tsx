"use client";
import { useCallback, useEffect, useState, FormEvent } from 'react';
import { ai, trends, Trend, AiStatus } from '../lib/api';

type Props = { brandId: string; onError: (m: string) => void; onNotice: (m: string) => void; onOpenTeam: () => void };
const KINDS = ['format', 'audio', 'hook', 'visual', 'competitor', 'market', 'other'];
const ageDays = (iso: string) => Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 86_400_000));

export default function TrendIntel({ brandId, onError, onNotice, onOpenTeam }: Props) {
  const [items, setItems] = useState<Trend[] | null>(null);
  const [status, setStatus] = useState<AiStatus | null>(null);
  const [liveOn, setLiveOn] = useState(true); const [notes, setNotes] = useState('');
  const [q, setQ] = useState('What jewellery / gifting reel formats, hooks and sounds are trending in India this week?');
  const [f, setF] = useState({ topic: '', kind: 'format', summary: '', source_url: '', confidence: 'low' });
  const load = useCallback(async () => {
    try { const [t, s] = await Promise.all([trends.list(brandId), ai.status()]); setItems(t); setStatus(s); }
    catch (e) { onError((e as Error).message); }
  }, [brandId, onError]);
  useEffect(() => { void load(); }, [load]);

  async function scan(e: FormEvent) {
    e.preventDefault();
    try { await ai.start(brandId, 'trend_scan', liveOn ? { live_search: 'true', question: q } : { live_search: '', pasted_notes: notes }); onNotice('Trend scan started. Review and approve the findings in AI Marketing Team.'); onOpenTeam(); }
    catch (err) { onError((err as Error).message); }
  }
  async function add(e: FormEvent) {
    e.preventDefault();
    try {
      await trends.add(brandId, { kind: f.kind, topic: f.topic, summary: f.summary || null, source_url: f.source_url || null, confidence: f.confidence });
      setF({ ...f, topic: '', summary: '', source_url: '' }); onNotice('Trend saved.'); await load();
    } catch (err) { onError((err as Error).message); }
  }
  const live = !!status && !status.mock && !!status.web_search;
  const aiReady = !!status && !status.mock;
  return (
    <div>
      <p className={`banner ${live ? 'ok' : 'warnb'}`}>
        {live ? `Live trend search is available (${status?.web_search}). Results are dated and sourced, but still verify before you rely on them.`
          : 'Live trend search needs a search key: add a free TAVILY_API_KEY (or BRAVE_API_KEY) to backend/.env. Meanwhile paste what you saw and the AI will organise it, or add trends yourself.'}
        {' '}Nothing here is claimed to be “every trending Instagram sound”: Instagram’s trending audio is not publicly available.</p>
      <div className="columns">
        <div className="brandlist">
          <label>OBSERVATIONS (NEWEST FIRST — OLDER THAN 21 DAYS ARE NOT SENT TO THE AI)</label>
          {items === null ? <article className="empty"><p>Loading…</p></article> : items.length === 0
            ? <article className="empty"><b>⌁</b><h3>No trends saved yet</h3><p>Run a live scan, or add what you saw today.</p></article>
            : items.map(t => {
              const age = ageDays(t.observed_at);
              return (
                <article className="brand" key={t.id}><div className="grow">
                  <h3>{t.topic} <em className="tag">{t.kind}</em> <em className={`tag conf-${t.confidence}`}>{t.confidence} confidence</em>
                    {age > 21 && <em className="tag stale">stale</em>}</h3>
                  <small>{age === 0 ? 'today' : `${age} day${age === 1 ? '' : 's'} old`} · {t.origin === 'ai_search' ? 'AI search' : 'added by you'}
                    {t.source_url && <> · <a href={t.source_url} target="_blank" rel="noopener noreferrer">{t.source_title || 'source'}</a></>}</small>
                  {t.summary && <p className="desc">{t.summary}</p>}</div>
                  <div className="rowbtns"><button className="mini danger" onClick={async () => { if (confirm('Delete this observation?')) { try { await trends.remove(brandId, t.id); await load(); } catch (e) { onError((e as Error).message); } } }}>Delete</button></div></article>);
            })}
        </div>
        <div>
          <form onSubmit={scan}>
            <label>LIVE TREND SCAN</label>
            <label className="check"><input type="checkbox" checked={liveOn} disabled={!live} onChange={e => setLiveOn(e.target.checked)} /> Search the web live</label>
            {liveOn && live ? <><span>What do you want to know?</span><textarea rows={4} value={q} onChange={e => setQ(e.target.value)} required /></>
              : <><span>Paste what you saw (links, reel descriptions, sounds, hooks)</span><textarea rows={5} value={notes} onChange={e => setNotes(e.target.value)} required /></>}
            <button disabled={!aiReady} title={aiReady ? '' : 'Needs a Gemini key'}>{aiReady ? (liveOn && live ? '🔎 Run live scan' : '🗂 Organise my notes') : 'Needs a Gemini key'}</button>
          </form>
          <form onSubmit={add} style={{ marginTop: 14 }}>
            <label>ADD A TREND YOU SPOTTED</label>
            <span>What is it?</span><input required value={f.topic} onChange={e => setF({ ...f, topic: e.target.value })} placeholder="e.g. mirror-selfie unboxing with sound-on hook" />
            <div className="grid2"><div><span>Type</span><select value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })}>{KINDS.map(k => <option key={k}>{k}</option>)}</select></div>
              <div><span>How sure are you?</span><select value={f.confidence} onChange={e => setF({ ...f, confidence: e.target.value })}><option>low</option><option>medium</option><option>high</option></select></div></div>
            <span>Link to an example (optional)</span><input value={f.source_url} onChange={e => setF({ ...f, source_url: e.target.value })} placeholder="https://" />
            <span>Notes</span><textarea rows={3} value={f.summary} onChange={e => setF({ ...f, summary: e.target.value })} />
            <button>＋ Save trend</button>
          </form>
        </div>
      </div>
    </div>
  );
}

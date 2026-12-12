"use client";
import { useCallback, useEffect, useState, FormEvent } from 'react';
import { ai, analytics, AnalyticsSummary, MetricKey, METRICS, PostStat } from '../lib/api';

type Props = { brandId: string; onError: (m: string) => void; onNotice: (m: string) => void; onOpenTeam: () => void };
const LABEL: Record<MetricKey, string> = { views: 'Views', reach: 'Reach', likes: 'Likes', comments: 'Comments', saves: 'Saves', shares: 'Shares', profile_visits: 'Profile visits', follows: 'New follows' };
const show = (v: number | null | undefined) => (v === null || v === undefined ? 'n/a' : v.toLocaleString());

export default function GrowthAnalytics({ brandId, onError, onNotice, onOpenTeam }: Props) {
  const [data, setData] = useState<AnalyticsSummary | null>(null); const [pick, setPick] = useState<PostStat | null>(null);
  const [vals, setVals] = useState<Record<string, string>>({}); const [igOn, setIgOn] = useState(false);
  const load = useCallback(async () => {
    try { const [d, s] = await Promise.all([analytics.get(brandId), fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://127.0.0.1:8000'}/api/instagram/status`).then(r => r.json())]); setData(d); setIgOn(!!s.configured); }
    catch (e) { onError((e as Error).message); }
  }, [brandId, onError]);
  useEffect(() => { void load(); }, [load]);

  async function save(e: FormEvent) {
    e.preventDefault(); if (!pick) return;
    const body: Record<string, number> = {};
    for (const k of METRICS) if (vals[k]?.trim()) body[k] = Number(vals[k]);
    try { await analytics.add(brandId, pick.item_id, body); onNotice('Numbers saved.'); setVals({}); setPick(null); await load(); } catch (err) { onError((err as Error).message); }
  }
  async function review() {
    try { await ai.start(brandId, 'growth_review', {}); onNotice('Growth review started. Approve it in AI Marketing Team.'); onOpenTeam(); } catch (e) { onError((e as Error).message); }
  }
  const measured = data?.posts.some(p => p.metrics) ?? false;
  return (
    <div>
      <p className="banner warnb">Only numbers you add (or fetch from Instagram) appear here. “n/a” means unknown, not zero. Comparisons need about {data?.min_sample ?? 5}+ posts per group before they mean much.</p>
      {data?.notes.map((n, i) => <p key={i} className="muted">• {n}</p>)}
      {data && measured && <div className="grid2" style={{ marginBottom: 12 }}>{METRICS.map(k => (
        <article className="agent" key={k}><h4>{LABEL[k]}</h4><b>{show(data.totals[k].sum)}</b><small> from {data.totals[k].posts_with_data} post(s)</small></article>))}</div>}
      <div className="columns">
        <div className="brandlist">
          <label>PUBLISHED POSTS</label>
          {data === null ? <article className="empty"><p>Loading…</p></article> : data.posts.length === 0
            ? <article className="empty"><b>▥</b><h3>No published posts yet</h3><p>Publish a post in the Publishing Centre (or mark it as posted), then add its numbers here.</p></article>
            : data.posts.map(p => (
              <article className="brand" key={p.item_id} style={{ flexDirection: 'column', alignItems: 'stretch' }}>
                <div className="stephead"><b>{p.title}</b><small>{p.content_type} · {p.published_at && new Date(p.published_at).toLocaleDateString()}</small>
                  {data.top.includes(p.item_id) && <span className="pill completed">top by engagement</span>}</div>
                {p.metrics ? <small>{METRICS.map(k => `${LABEL[k]} ${show(p.metrics![k])}`).join(' · ')}<br />Engagement rate: <b>{p.engagement_rate === null ? 'n/a (needs reach)' : `${p.engagement_rate}%`}</b> · {p.source} · {p.snapshot_at && new Date(p.snapshot_at).toLocaleString()}</small>
                  : <small className="muted">No numbers yet.</small>}
                <div className="rowbtns" style={{ justifyContent: 'flex-start' }}>
                  <button className="mini" onClick={() => { setPick(p); setVals({}); }}>{p.metrics ? 'Add newer numbers' : 'Add numbers'}</button>
                  {p.can_fetch && <button className="mini" disabled={!igOn} title={igOn ? '' : 'Instagram not connected'} onClick={async () => { try { await analytics.fetchIg(brandId, p.item_id); onNotice('Fetched from Instagram.'); await load(); } catch (e) { onError((e as Error).message); } }}>Fetch from Instagram</button>}
                  {p.post_url && <a className="mini" href={p.post_url} target="_blank" rel="noopener noreferrer">Open post ↗</a>}</div>
              </article>))}
        </div>
        <div>
          {pick && <form onSubmit={save}>
            <label>NUMBERS FOR “{pick.title}”</label>
            <p className="muted">Copy them from Instagram Insights. Leave a box empty if you don’t have it.</p>
            <div className="grid2">{METRICS.map(k => <div key={k}><span>{LABEL[k]}</span><input type="number" min={0} value={vals[k] ?? ''} onChange={e => setVals({ ...vals, [k]: e.target.value })} /></div>)}</div>
            <button>Save numbers</button><button type="button" className="ghost wide" onClick={() => setPick(null)}>Cancel</button></form>}
          {data && (data.by_type.length > 0 || data.by_weekday.length > 0) && <div style={{ marginTop: 14 }}><label>WHAT SEEMS TO WORK (AVG ENGAGEMENT RATE)</label>
            {[...data.by_type, ...data.by_weekday].map((g, i) => <p key={i}><b>{g.label}</b>: {g.avg_engagement_rate}% <small className={g.enough_data ? 'muted' : 'warn'}>({g.posts} post{g.posts === 1 ? '' : 's'}{g.enough_data ? '' : ' — too few to trust'})</small></p>)}</div>}
          <article className="agent" style={{ marginTop: 14 }}><h4>Growth Analyst</h4>
            <small>Reads only your recorded numbers, says what the data can and cannot show, and proposes small tests.</small>
            <button style={{ marginTop: 8 }} disabled={!measured} title={measured ? '' : 'Add numbers to a post first'} onClick={review}>▶ Run growth review</button></article>
        </div>
      </div>
    </div>
  );
}

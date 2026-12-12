"use client";
import { useCallback, useEffect, useState } from 'react';
import { publishing, CalItem, Preflight, Attempt } from '../lib/api';

type Props = { brandId: string; onError: (m: string) => void; onNotice: (m: string) => void };
type Ig = { configured: boolean; verified_against_live_account: boolean; note: string };

export default function PublishingCentre({ brandId, onError, onNotice }: Props) {
  const [items, setItems] = useState<CalItem[] | null>(null); const [ig, setIg] = useState<Ig | null>(null);
  const [pf, setPf] = useState<Record<string, Preflight>>({}); const [att, setAtt] = useState<Record<string, Attempt[]>>({});
  const [link, setLink] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      const [all, s] = await Promise.all([publishing.all(brandId), publishing.igStatus()]);
      const list = all.filter(i => i.status !== 'published' || i.published_at).sort((a, b) => (a.scheduled_for ?? 'z').localeCompare(b.scheduled_for ?? 'z'));
      setItems(list); setIg(s);
      const checks = await Promise.all(list.filter(i => i.status !== 'published').map(async i => [i.id, await publishing.preflight(brandId, i.id)] as const));
      setPf(Object.fromEntries(checks));
      const logs = await Promise.all(list.map(async i => [i.id, await publishing.attempts(brandId, i.id)] as const));
      setAtt(Object.fromEntries(logs));
    } catch (e) { onError((e as Error).message); }
  }, [brandId, onError]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {   // poll while a publish is running
    if (!Object.values(att).some(a => a[0]?.status === 'running')) return;
    const t = setTimeout(() => void load(), 3000); return () => clearTimeout(t);
  }, [att, load]);

  const act = async (fn: () => Promise<unknown>, ok: string) => { try { await fn(); onNotice(ok); await load(); } catch (e) { onError((e as Error).message); await load(); } };

  return (
    <div>
      <p className={`banner ${ig?.configured ? 'ok' : 'warnb'}`}>
        {ig?.configured ? 'Instagram is connected for Reels. ' : 'Instagram is not connected yet: you can still approve posts and publish manually. '}
        {ig?.note} Nothing is ever posted without your approval, and no messages are sent to anyone.
        {ig?.configured && <> <button className="mini" onClick={() => act(async () => { const r = await publishing.igTest(); onNotice(`Connected as @${r.account.username ?? 'unknown'}`); }, 'Connection test finished.')}>Test connection</button></>}
      </p>
      <label>POSTS READY TO CHECK, APPROVE AND PUBLISH</label>
      {items === null ? <article className="empty"><p>Loading…</p></article> : items.length === 0
        ? <article className="empty"><b>↗</b><h3>Nothing to publish</h3><p>Add posts in the Content Calendar and attach a finished reel.</p></article>
        : <div className="brandlist">{items.map(i => {
          const p = pf[i.id]; const last = att[i.id]?.[0];
          return (
            <article className="brand" key={i.id} style={{ flexDirection: 'column', alignItems: 'stretch' }}>
              <div className="stephead"><b>{i.title}</b><small>{i.content_type}{i.scheduled_for && ` · ${new Date(i.scheduled_for).toLocaleString()}`}</small>
                <span className={`pill ${i.status === 'published' ? 'completed' : i.status === 'approved' ? 'running' : ''}`}>{i.status}</span></div>
              {i.status === 'published' ? <small>Published {i.published_at && new Date(i.published_at).toLocaleString()}{i.post_url && <> · <a href={i.post_url} target="_blank" rel="noopener noreferrer">view post</a></>}</small> : <>
                {p?.problems.map((x, k) => <p key={k} className="error">✕ {x}</p>)}
                {p?.warnings.map((x, k) => <p key={k} className="warn">⚠ {x}</p>)}
                {p?.ok && <p className="ok">✓ Ready to approve</p>}
                <div className="rowbtns" style={{ justifyContent: 'flex-start' }}>
                  {i.status !== 'approved' && <button className="mini" disabled={!p?.ok} onClick={() => act(() => publishing.approve(brandId, i.id), 'Approved.')}>✓ Approve</button>}
                  {i.status === 'approved' && <>
                    <button className="mini" onClick={() => act(() => publishing.unapprove(brandId, i.id), 'Approval withdrawn.')}>Withdraw approval</button>
                    <button className="mini" disabled={!p?.api_ready || last?.status === 'running'} title={p?.api_ready ? '' : 'Needs a connected Instagram account and a Reel'}
                      onClick={() => confirm('Publish this Reel to Instagram now?') && act(() => publishing.publish(brandId, i.id), 'Publishing started…')}>↗ Publish to Instagram</button></>}
                </div>
                {i.status === 'approved' && <div className="grid2"><input placeholder="https://instagram.com/reel/… (optional)" value={link[i.id] ?? ''} onChange={e => setLink({ ...link, [i.id]: e.target.value })} />
                  <button className="mini" onClick={() => act(() => publishing.markPublished(brandId, i.id, link[i.id] || null), 'Marked as published.')}>I posted it manually</button></div>}
              </>}
              {last && <small className={last.status === 'failed' ? 'error' : 'muted'}>Last attempt ({last.method}): {last.status}{last.detail && ` — ${last.detail}`}</small>}
            </article>); })}</div>}
    </div>
  );
}

"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useRef, useState, FormEvent } from 'react';
import { ai, brain, AgentInfo, AiStatus, Artifact, Product, Run, RunDetail, Step, WorkflowInfo } from '../lib/api';

type Props = { brandId: string; onError: (m: string) => void; onNotice: (m: string) => void; initialWorkflow?: string; lab?: boolean };
const LIVE = new Set(['queued', 'running']);
const label = (k: string) => k.replace(/_/g, ' ');

/** Renders any JSON the agents return as readable sections. */
function Render({ v, depth = 0 }: { v: any; depth?: number }) {
  if (v === null || v === undefined || v === '') return <span className="muted">—</span>;
  if (typeof v !== 'object') return <span>{String(v)}</span>;
  if (Array.isArray(v)) {
    if (v.every(x => typeof x !== 'object')) return <ul className="plain">{v.map((x, i) => <li key={i}>{String(x)}</li>)}</ul>;
    return <div className="stack">{v.map((x, i) => <div className="nest" key={i}><Render v={x} depth={depth + 1} /></div>)}</div>;
  }
  return <dl className="kv">{Object.entries(v).map(([k, x]) => <div key={k}><dt>{label(k)}</dt><dd><Render v={x} depth={depth + 1} /></dd></div>)}</dl>;
}

export default function AiTeam({ brandId, onError, onNotice, initialWorkflow, lab }: Props) {
  const [status, setStatus] = useState<AiStatus | null>(null);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [wfs, setWfs] = useState<WorkflowInfo[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [arts, setArts] = useState<Artifact[]>([]);
  const [open, setOpen] = useState<RunDetail | null>(null);
  const [wfKey, setWfKey] = useState(initialWorkflow ?? 'reel_script');
  const [form, setForm] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const guard = useCallback(async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    try { return await fn(); } catch (e) { onError((e as Error).message); }
  }, [onError]);

  const refresh = useCallback(async (openId?: string) => {
    const [r, a, st] = await Promise.all([guard(() => ai.runs(brandId)), guard(() => ai.artifacts(brandId)), guard(() => ai.status())]);
    if (r) setRuns(r); if (a) setArts(a); if (st) setStatus(st);
    const id = openId ?? open?.id;
    if (id) { const d = await guard(() => ai.run(id)); if (d) setOpen(d); }
    return r;
  }, [brandId, guard, open?.id]);

  useEffect(() => { void (async () => {
    const [ag, w, p] = await Promise.all([guard(ai.agents), guard(ai.workflows), guard(() => brain.products(brandId))]);
    if (ag) setAgents(ag); if (w) setWfs(w); if (p) setProducts(p);
    await refresh();
  })(); }, [brandId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Poll only while something is actually running.
  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    if (open && LIVE.has(open.status)) timer.current = setTimeout(() => void refresh(), 1500);
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [open, refresh]);

  const wf = wfs.find(w => w.key === wfKey);
  useEffect(() => { if (wf) setForm(Object.fromEntries(wf.fields.map(f => [f.key, f.default || (f.type === 'date' ? new Date().toISOString().slice(0, 10) : '')]))); }, [wfKey, wfs]); // eslint-disable-line

  async function start(e: FormEvent) {
    e.preventDefault(); setBusy(true);
    const r = await guard(() => ai.start(brandId, wfKey, form));
    setBusy(false);
    if (r) { onNotice('Run started.'); await refresh(r.id); }
  }
  async function decide(step: Step, action: 'approve' | 'reject' | 'revise', choice: number | null, note?: string) {
    const r = await guard(() => ai.decide(open!.id, step.id, { action, choice, note }));
    if (r) await refresh(r.id);
  }
  const act = async (fn: () => Promise<unknown>, ok: string) => { await guard(fn); onNotice(ok); await refresh(); };

  return (
    <div>
      {status && <p className={`banner ${status.mock ? 'warnb' : 'ok'}`}>
        <b>{status.mock ? 'Mock AI (placeholder text)' : `Gemini · ${status.model}`}</b> — {status.note}
        {' '}Tokens this month: {status.tokens_used_this_month.toLocaleString()} / {status.monthly_token_budget.toLocaleString()}.
        {status.error && <> <b>{status.error}</b></>}</p>}

      <label>{lab ? 'CREATIVE TREND LAB — ORIGINAL, CURRENT REEL CONCEPTS. YOU STEER EVERY ROUND.' : 'YOUR AI TEAM'}</label>
      <div className="agentgrid">{agents.map(a => (
        <article key={a.key} className={`agent ${a.active ? '' : 'off'}`}>
          <h4>{a.name} <em className="tag">{a.active ? 'Active' : 'Planned'}</em></h4><small>{a.role}</small></article>))}</div>

      <div className="columns" style={{ marginTop: 26 }}>
        <div className="brandlist">
          <label>RUNS</label>
          {runs.length === 0 ? <article className="empty"><b>✳</b><h3>No runs yet</h3><p>Start a workflow on the right. You approve every important step.</p></article>
            : runs.map(r => (
              <article className={`brand clickable${open?.id === r.id ? ' active' : ''}`} key={r.id} onClick={() => void refresh(r.id)}>
                <div className="grow"><h3>{r.title}</h3><small>{new Date(r.created_at).toLocaleString()} · {r.provider}</small></div>
                <span className={`pill ${r.status}`}>{label(r.status)}</span></article>))}
        </div>
        <form onSubmit={start}>
          <label>START A WORKFLOW</label>
          <span>Workflow</span>
          <select value={wfKey} onChange={e => setWfKey(e.target.value)}>{wfs.map(w => <option key={w.key} value={w.key}>{w.title}</option>)}</select>
          {wf && <p className="muted">{wf.description}</p>}
          {wf?.fields.map(f => (
            <div key={f.key}><span>{f.label}{f.required ? ' *' : ''}</span>
              {f.type === 'textarea' ? <textarea rows={3} required={f.required} value={form[f.key] ?? ''} onChange={e => setForm({ ...form, [f.key]: e.target.value })} />
                : f.type === 'checkbox' ? <label className="check"><input type="checkbox" checked={form[f.key] === 'true'} onChange={e => setForm({ ...form, [f.key]: e.target.checked ? 'true' : '' })} /> Yes</label>
                : f.type === 'product' ? <select value={form[f.key] ?? ''} onChange={e => setForm({ ...form, [f.key]: e.target.value })}>
                  <option value="">— none —</option>{products.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
                  : <input type={f.type === 'number' ? 'number' : f.type === 'date' ? 'date' : 'text'} required={f.required} value={form[f.key] ?? ''} onChange={e => setForm({ ...form, [f.key]: e.target.value })} />}
            </div>))}
          <button disabled={busy}>{busy ? 'Starting…' : '▶ Start'}</button>
        </form>
      </div>

      {open && (
        <section className="rundetail">
          <div className="rundhead"><div><label>RUN</label><h2>{open.title}</h2>
            <span className={`pill ${open.status}`}>{label(open.status)}</span>{open.outcome && <span className="muted"> · {open.outcome}</span>}</div>
            <div className="rowbtns">
              {open.status === 'failed' && <button className="mini" onClick={() => act(() => ai.resume(open.id), 'Resumed.')}>Resume</button>}
              {!['completed', 'cancelled'].includes(open.status) && <button className="mini" onClick={() => act(() => ai.cancel(open.id), 'Cancelled.')}>Cancel</button>}
              {open.status !== 'running' && <button className="mini danger" onClick={async () => { if (confirm('Delete this run and its log?')) { await guard(() => ai.deleteRun(open.id)); setOpen(null); onNotice('Run deleted.'); await refresh(); } }}>Delete</button>}
            </div></div>
          {open.error && <p className="banner error">{open.error}</p>}
          {open.steps.map(s => (
            <article className="step" key={s.id}>
              <header className="stephead"><b>{s.key}</b><span className="muted">{label(s.agent)}</span>
                <span className={`pill ${s.status}`}>{label(s.status)}</span>
                {s.tokens_in + s.tokens_out > 0 && <small>{(s.tokens_in + s.tokens_out).toLocaleString()} tokens</small>}</header>
              {s.kind === 'approval' ? <Approval step={s} onDecide={decide} /> : s.output && <details open={s.key === 'script' || s.key.startsWith('revise')}><summary>View output</summary><Render v={s.output} /></details>}
              {s.prompt && <details><summary className="muted">Audit: what the AI was asked</summary><pre className="ctx small">{s.prompt}</pre></details>}
              {s.error && <p className="error">{s.error}</p>}
            </article>))}
          {LIVE.has(open.status) && <p className="muted">Working…</p>}
        </section>)}

      <label style={{ display: 'block', marginTop: 30 }}>SAVED OUTPUTS</label>
      <div className="brandlist">{arts.length === 0 ? <p className="muted">Approved scripts and strategies are kept here.</p> : arts.map(a => (
        <article className="brand" key={a.id}><div className="grow"><h3>{a.title} <em className="tag">{a.kind}</em></h3>
          <details><summary>View</summary><Render v={a.content} /></details></div>
          <div className="rowbtns">
            {a.kind === 'script' && <button className="mini" onClick={() => act(() => ai.toCalendar(brandId, a.id), 'Added to calendar as a draft.')}>→ Calendar</button>}
            <button className="mini danger" onClick={async () => { if (confirm('Delete this saved output?')) await act(() => ai.deleteArtifact(brandId, a.id), 'Deleted.'); }}>Delete</button></div></article>))}</div>
    </div>
  );
}

function Approval({ step, onDecide }: { step: Step; onDecide: (s: Step, a: 'approve' | 'reject' | 'revise', c: number | null, note?: string) => void }) {
  const o = step.output ?? {}; const opts: any[] = o.options ?? [];
  const [choice, setChoice] = useState<number | null>(o.allow_choice ? 0 : null);
  const [note, setNote] = useState('');
  if (step.status === 'done') return <p className="muted">You {step.decision?.action === 'approve' ? 'approved' : step.decision?.action === 'revise' ? 'asked for changes' : 'rejected'}{step.decision?.choice != null && opts[step.decision.choice] ? `: “${opts[step.decision.choice].label}”` : ''}.</p>;
  return (
    <div className="approval"><p><b>⏸ {o.title}</b></p>
      {o.review?.issues?.length > 0 && <div className="banner warnb"><b>Guardian notes:</b><Render v={o.review.issues} /></div>}
      {opts.map((op, i) => (
        <label key={i} className="opt">
          {o.allow_choice && <input type="radio" name={step.id} checked={choice === i} onChange={() => setChoice(i)} />}
          <div><b>{op.label}</b><details open={!o.allow_choice}><summary>Details</summary><Render v={op.data} /></details></div></label>))}
      {o.sources?.length > 0 && <details><summary>Web sources used ({o.sources.length})</summary><ul className="plain">{o.sources.map((x: any) => <li key={x.uri}><a href={x.uri} target="_blank" rel="noopener noreferrer">{x.title || x.uri}</a></li>)}</ul></details>}
      {o.allow_revise && <div className="revise"><span>Not happy? Tell the team what to change — it regenerates and won’t repeat what it already showed{o.round ? ` (round ${o.round})` : ''}.</span>
        <textarea rows={2} value={note} onChange={e => setNote(e.target.value)} placeholder={o.allow_choice ? 'e.g. all three feel boring/common — go bolder, more like option 2 but with a festive twist' : 'e.g. shorter hook, mention free delivery, less formal'} />
        <button className="mini" disabled={!note.trim()} onClick={() => onDecide(step, 'revise', o.allow_choice ? choice : null, note.trim())}>↻ Revise with my notes</button></div>}
      <div className="rowbtns"><button className="mini" onClick={() => onDecide(step, 'approve', choice)}>✓ Approve</button>
        <button className="mini danger" onClick={() => onDecide(step, 'reject', null)}>✕ Reject</button></div></div>
  );
}

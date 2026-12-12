"use client";
import { useCallback, useEffect, useState, FormEvent } from 'react';
import { brain, calendar, CalInput, CalItem, Asset } from '../lib/api';

type Props = { brandId: string; onError: (m: string) => void; onNotice: (m: string) => void };
const TYPES = ['reel', 'post', 'carousel', 'story'] as const;
const STATUSES = ['draft', 'scheduled'] as const;   // approved/published only through the Publishing Centre
const pad = (n: number) => String(n).padStart(2, '0');
const toLocalInput = (iso: string | null) => { if (!iso) return ''; const d = new Date(iso); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const blank = { title: '', content_type: 'reel' as CalItem['content_type'], status: 'draft' as CalItem['status'], when: '', caption: '', hashtags: '', notes: '', media: '' };

export default function CalendarView({ brandId, onError, onNotice }: Props) {
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const [items, setItems] = useState<CalItem[]>([]); const [undated, setUndated] = useState<CalItem[]>([]);
  const [videos, setVideos] = useState<Asset[]>([]);
  useEffect(() => { brain.assets(brandId, 'video').then(setVideos).catch(() => undefined); }, [brandId]);
  const [f, setF] = useState(blank); const [editing, setEditing] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const end = new Date(month.getFullYear(), month.getMonth() + 1, 1);
      const [a, b] = await Promise.all([calendar.list(brandId, month.toISOString(), end.toISOString()), calendar.undated(brandId)]);
      setItems(a); setUndated(b);
    } catch (e) { onError((e as Error).message); }
  }, [brandId, month, onError]);
  useEffect(() => { void load(); }, [load]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body: CalInput = { title: f.title, content_type: f.content_type, status: f.status, caption: f.caption || null, notes: f.notes || null,
      media_asset_id: f.media || null, scheduled_for: f.when ? new Date(f.when).toISOString() : null, hashtags: f.hashtags.split(/[\s,]+/).filter(Boolean) };
    try {
      if (editing) await calendar.update(brandId, editing, body); else await calendar.create(brandId, body);
      onNotice('Calendar saved.'); setF(blank); setEditing(null); await load();
    } catch (err) { onError((err as Error).message); }
  }
  const edit = (i: CalItem) => { setEditing(i.id); setF({ title: i.title, content_type: i.content_type, status: i.status, when: toLocalInput(i.scheduled_for), caption: i.caption ?? '', hashtags: i.hashtags.join(' '), notes: i.notes ?? '', media: i.media_asset_id ?? '' }); };
  async function remove(i: CalItem) { if (!confirm(`Delete "${i.title}"?`)) return; try { await calendar.remove(brandId, i.id); onNotice('Deleted.'); await load(); } catch (e) { onError((e as Error).message); } }

  const first = (month.getDay() + 6) % 7; // Monday-first
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  const cells = Array.from({ length: Math.ceil((first + days) / 7) * 7 }, (_, i) => i - first + 1);
  const on = (d: number) => items.filter(it => { const x = new Date(it.scheduled_for!); return x.getDate() === d && x.getMonth() === month.getMonth(); });

  return (
    <div className="columns">
      <div>
        <div className="calhead"><button className="ghost" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}>‹</button>
          <h3>{month.toLocaleString(undefined, { month: 'long', year: 'numeric' })}</h3>
          <button className="ghost" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}>›</button></div>
        <div className="calgrid">{['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(d => <b key={d} className="dow">{d}</b>)}
          {cells.map((d, i) => <div key={i} className={`cell${d < 1 || d > days ? ' out' : ''}`}>{d >= 1 && d <= days && <><small>{d}</small>
            {on(d).map(it => <button key={it.id} className={`chipitem ${it.status}`} onClick={() => edit(it)} title={`${it.title} · ${it.status}`}>{it.content_type[0].toUpperCase()} {it.title}</button>)}</>}</div>)}</div>
        <p className="muted legend"><span className="chipitem draft">draft</span> <span className="chipitem approved">approved</span> <span className="chipitem scheduled">scheduled</span> <span className="chipitem published">published</span> · Scheduling here is planning only. Approve and publish in the Publishing Centre. Editing an approved post sends it back to draft.</p>
        <label>UNDATED DRAFTS</label>
        {undated.length === 0 ? <p className="muted">None.</p> : undated.map(i => <article className="brand" key={i.id}><div className="grow"><h3>{i.title}</h3><small>{i.content_type} · {i.status}</small></div>
          <div className="rowbtns"><button className="mini" onClick={() => edit(i)}>Edit</button><button className="mini danger" onClick={() => remove(i)}>Delete</button></div></article>)}
      </div>
      <form onSubmit={submit}>
        <label>{editing ? 'EDIT ITEM' : 'NEW ITEM'}</label>
        <span>Title</span><input required maxLength={200} value={f.title} onChange={e => setF({ ...f, title: e.target.value })} />
        <div className="grid2"><div><span>Type</span><select value={f.content_type} onChange={e => setF({ ...f, content_type: e.target.value as CalItem['content_type'] })}>{TYPES.map(t => <option key={t}>{t}</option>)}</select></div>
          <div><span>Status</span><select value={f.status} disabled={f.status === 'approved' || f.status === 'published'} onChange={e => setF({ ...f, status: e.target.value as CalItem['status'] })}>{Array.from(new Set<string>([f.status, ...STATUSES])).map(t => <option key={t}>{t}</option>)}</select></div></div>
        <span>Date & time</span><input type="datetime-local" value={f.when} onChange={e => setF({ ...f, when: e.target.value })} />
        <span>Caption</span><textarea rows={3} value={f.caption} onChange={e => setF({ ...f, caption: e.target.value })} />
        <span>Hashtags</span><input value={f.hashtags} placeholder="#silver #handmade" onChange={e => setF({ ...f, hashtags: e.target.value })} />
        <span>Finished video (for publishing)</span><select value={f.media} onChange={e => setF({ ...f, media: e.target.value })}><option value="">— none yet —</option>{videos.map(v => <option key={v.id} value={v.id}>{v.original_name}</option>)}</select>
        <span>Notes</span><textarea rows={2} value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })} />
        <button>{editing ? 'Save changes' : '＋ Add to calendar'}</button>
        {editing && <><button type="button" className="ghost wide" onClick={() => { setEditing(null); setF(blank); }}>Cancel</button>
          <button type="button" className="mini danger" style={{ marginTop: 8 }} onClick={async () => { const it = [...items, ...undated].find(x => x.id === editing); if (it) { await remove(it); setEditing(null); setF(blank); } }}>Delete item</button></>}
      </form>
    </div>
  );
}

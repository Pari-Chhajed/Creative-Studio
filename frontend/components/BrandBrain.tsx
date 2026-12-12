"use client";
import { useCallback, useEffect, useState, FormEvent } from 'react';
import { brain, Asset, Hit, Knowledge, KINDS, Kind, Product, Profile, Rights } from '../lib/api';

type Props = { brandId: string; brandName: string; onError: (m: string) => void; onNotice: (m: string) => void };
type Tab = 'profile' | 'products' | 'knowledge' | 'assets' | 'ai';

const PROFILE_FIELDS: [keyof Profile, string, string][] = [
  ['story', 'Brand story', 'Where the brand came from and why it exists.'],
  ['mission', 'Mission', ''], ['positioning', 'Positioning', 'How you are different from alternatives.'],
  ['audience', 'Target audience', 'Who buys, age, city, occasions.'], ['customer_problems', 'Customer problems', 'What pain or desire the brand solves.'],
  ['tone_of_voice', 'Tone of voice', 'e.g. warm, premium, never pushy.'], ['visual_identity', 'Visual identity', 'Look, lighting, props, mood.'],
  ['pricing_offers', 'Pricing & offers', ''], ['claims_allowed', 'Claims you may make', 'e.g. 925 hallmarked silver.'],
  ['claims_restricted', 'Claims you must NEVER make', 'The AI is told these are forbidden.'],
  ['creative_rules', 'Creative rules for THIS brand (editable any time)', 'Added to the global rules in Settings. e.g. "lead with a trend", "festive tone", "avoid close-up hands this month".'],
];
const RIGHTS: Rights[] = ['unknown', 'owned', 'licensed', 'influencer_permitted'];
const lines = (s: string) => s.split('\n').map(x => x.trim()).filter(Boolean);
const mb = (n: number) => (n / 1_000_000).toFixed(n > 1e7 ? 0 : 1) + ' MB';

export default function BrandBrain({ brandId, brandName, onError, onNotice }: Props) {
  const [tab, setTab] = useState<Tab>('profile');
  const wrap = useCallback(async <T,>(fn: () => Promise<T>, ok?: string): Promise<T | undefined> => {
    try { const r = await fn(); if (ok) onNotice(ok); return r; } catch (e) { onError((e as Error).message); }
  }, [onError, onNotice]);

  return (
    <div className="brain">
      <div className="tabs" role="tablist">
        {([['profile', 'Profile'], ['products', 'Products'], ['knowledge', 'Competitors & references'], ['assets', 'Media library'], ['ai', 'What the AI knows']] as [Tab, string][])
          .map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'tab on' : 'tab'} onClick={() => setTab(k)}>{l}</button>)}
      </div>
      {tab === 'profile' && <ProfileTab key={brandId} brandId={brandId} wrap={wrap} />}
      {tab === 'products' && <ProductsTab key={brandId} brandId={brandId} wrap={wrap} />}
      {tab === 'knowledge' && <KnowledgeTab key={brandId} brandId={brandId} wrap={wrap} />}
      {tab === 'assets' && <AssetsTab key={brandId} brandId={brandId} wrap={wrap} />}
      {tab === 'ai' && <AiTab key={brandId} brandId={brandId} brandName={brandName} wrap={wrap} />}
    </div>
  );
}
type Wrap = <T>(fn: () => Promise<T>, ok?: string) => Promise<T | undefined>;

function ProfileTab({ brandId, wrap }: { brandId: string; wrap: Wrap }) {
  const [p, setP] = useState<Profile | null>(null);
  const [colors, setColors] = useState(''); const [fonts, setFonts] = useState(''); const [socials, setSocials] = useState('');
  useEffect(() => { void wrap(() => brain.profile(brandId)).then(r => {
    if (!r) return; setP(r); setColors(r.colors.join(', ')); setFonts(r.fonts.join(', '));
    setSocials(Object.entries(r.socials).map(([k, v]) => `${k}: ${v}`).join('\n'));
  }); }, [brandId, wrap]);
  if (!p) return <p className="muted">Loading…</p>;
  async function save(e: FormEvent) {
    e.preventDefault();
    const soc: Record<string, string> = {};
    lines(socials).forEach(l => { const i = l.indexOf(':'); if (i > 0) soc[l.slice(0, i).trim()] = l.slice(i + 1).trim(); });
    const next = { ...p!, colors: colors.split(',').map(s => s.trim()).filter(Boolean), fonts: fonts.split(',').map(s => s.trim()).filter(Boolean), socials: soc };
    const r = await wrap(() => brain.saveProfile(brandId, next), 'Brand profile saved.'); if (r) setP(r);
  }
  return (
    <form className="wide" onSubmit={save}>
      {PROFILE_FIELDS.map(([k, label, hint]) => (
        <div key={k}><span>{label}</span>{hint && <small className="hint">{hint}</small>}
          <textarea rows={3} value={(p[k] as string | null) ?? ''} maxLength={20000} onChange={e => setP({ ...p, [k]: e.target.value || null })} /></div>
      ))}
      <div className="grid2">
        <div><span>Brand colours (comma separated)</span><input value={colors} onChange={e => setColors(e.target.value)} placeholder="#1b3a2f, #d4af37" /></div>
        <div><span>Fonts</span><input value={fonts} onChange={e => setFonts(e.target.value)} placeholder="Playfair Display, Inter" /></div>
      </div>
      <span>Social links (one per line, “name: url”)</span>
      <textarea rows={3} value={socials} onChange={e => setSocials(e.target.value)} placeholder={'instagram: https://instagram.com/…\nwebsite: https://…'} />
      <button>Save profile</button>
    </form>
  );
}

const blankProduct = { name: '', sku: '', category: '', price_text: '', description: '', features: '', restrictions: '' };
function ProductsTab({ brandId, wrap }: { brandId: string; wrap: Wrap }) {
  const [items, setItems] = useState<Product[] | null>(null);
  const [f, setF] = useState(blankProduct); const [editing, setEditing] = useState<string | null>(null);
  const load = useCallback(async () => { const r = await wrap(() => brain.products(brandId)); if (r) setItems(r); }, [brandId, wrap]);
  useEffect(() => { void load(); }, [load]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { name: f.name, sku: f.sku || null, category: f.category || null, price_text: f.price_text || null,
      description: f.description || null, features: lines(f.features), restrictions: f.restrictions || null };
    const r = await wrap(() => editing ? brain.updateProduct(brandId, editing, body) : brain.addProduct(brandId, body), editing ? 'Product updated.' : 'Product added.');
    if (r) { setF(blankProduct); setEditing(null); void load(); }
  }
  return (
    <div className="columns">
      <div className="brandlist">
        {items === null ? <article className="empty"><p>Loading…</p></article> : items.length === 0
          ? <article className="empty"><b>◈</b><h3>No products yet</h3><p>Add your catalogue so the AI only talks about real products.</p></article>
          : items.map(p => (
            <article className="brand" key={p.id}><div className="grow"><h3>{p.name}</h3>
              <small>{[p.category, p.price_text, p.sku].filter(Boolean).join(' · ')}</small>
              {p.description && <p className="desc">{p.description}</p>}
              {p.restrictions && <p className="desc warn">⚠ {p.restrictions}</p>}</div>
              <div className="rowbtns">
                <button className="mini" onClick={() => { setEditing(p.id); setF({ name: p.name, sku: p.sku ?? '', category: p.category ?? '', price_text: p.price_text ?? '', description: p.description ?? '', features: p.features.join('\n'), restrictions: p.restrictions ?? '' }); }}>Edit</button>
                <button className="mini danger" onClick={async () => { if (confirm(`Delete product "${p.name}"?`)) { await wrap(() => brain.deleteProduct(brandId, p.id), 'Product deleted.'); void load(); } }}>Delete</button></div></article>))}
      </div>
      <form onSubmit={submit}>
        <label>{editing ? 'EDIT PRODUCT' : 'NEW PRODUCT'}</label>
        <span>Name</span><input required value={f.name} maxLength={200} onChange={e => setF({ ...f, name: e.target.value })} />
        <div className="grid2"><div><span>Category</span><input value={f.category} onChange={e => setF({ ...f, category: e.target.value })} /></div>
          <div><span>Price</span><input value={f.price_text} placeholder="₹1,499" onChange={e => setF({ ...f, price_text: e.target.value })} /></div></div>
        <span>SKU</span><input value={f.sku} onChange={e => setF({ ...f, sku: e.target.value })} />
        <span>Description</span><textarea rows={3} value={f.description} onChange={e => setF({ ...f, description: e.target.value })} />
        <span>Features (one per line)</span><textarea rows={3} value={f.features} onChange={e => setF({ ...f, features: e.target.value })} />
        <span>Must-not-change / restrictions</span><textarea rows={2} value={f.restrictions} placeholder="e.g. never alter stone count or setting" onChange={e => setF({ ...f, restrictions: e.target.value })} />
        <button>{editing ? 'Save product' : '＋ Add product'}</button>
        {editing && <button type="button" className="ghost wide" onClick={() => { setEditing(null); setF(blankProduct); }}>Cancel</button>}
      </form>
    </div>
  );
}

const KIND_LABEL: Record<Kind, string> = { competitor: 'Competitor', reference_ad: 'Reference ad', influencer: 'Influencer', offer: 'Offer', note: 'Note' };
const blankK = { kind: 'competitor' as Kind, title: '', url: '', body: '', consent: '' };
function KnowledgeTab({ brandId, wrap }: { brandId: string; wrap: Wrap }) {
  const [items, setItems] = useState<Knowledge[] | null>(null);
  const [f, setF] = useState(blankK); const [editing, setEditing] = useState<string | null>(null); const [filter, setFilter] = useState<Kind | 'all'>('all');
  const load = useCallback(async () => { const r = await wrap(() => brain.knowledge(brandId)); if (r) setItems(r); }, [brandId, wrap]);
  useEffect(() => { void load(); }, [load]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { kind: f.kind, title: f.title, url: f.url || null, body: f.body || null, meta: (f.kind === 'influencer' && f.consent ? { consent_and_rights: f.consent } : {}) as Record<string, string> };
    const r = await wrap(() => editing ? brain.updateKnowledge(brandId, editing, body) : brain.addKnowledge(brandId, body), 'Saved.');
    if (r) { setF(blankK); setEditing(null); void load(); }
  }
  const shown = (items ?? []).filter(i => filter === 'all' || i.kind === filter);
  return (
    <div className="columns">
      <div className="brandlist">
        <div className="chips">{(['all', ...KINDS] as const).map(k => <button key={k} className={filter === k ? 'chip on' : 'chip'} onClick={() => setFilter(k)}>{k === 'all' ? 'All' : KIND_LABEL[k]}</button>)}</div>
        {items === null ? <article className="empty"><p>Loading…</p></article> : shown.length === 0
          ? <article className="empty"><b>◈</b><h3>Nothing here yet</h3><p>Add competitors, reference ads you admire, influencer profiles, offers or notes.</p></article>
          : shown.map(k => (
            <article className="brand" key={k.id}><div className="grow"><h3>{k.title} <em className="tag">{KIND_LABEL[k.kind]}</em></h3>
              {k.url && <small><a href={k.url} target="_blank" rel="noopener noreferrer">{k.url}</a></small>}
              {k.body && <p className="desc">{k.body}</p>}
              {k.meta.consent_and_rights && <p className="desc">Rights: {k.meta.consent_and_rights}</p>}</div>
              <div className="rowbtns">
                <button className="mini" onClick={() => { setEditing(k.id); setF({ kind: k.kind, title: k.title, url: k.url ?? '', body: k.body ?? '', consent: k.meta.consent_and_rights ?? '' }); }}>Edit</button>
                <button className="mini danger" onClick={async () => { if (confirm(`Delete "${k.title}"?`)) { await wrap(() => brain.deleteKnowledge(brandId, k.id), 'Deleted.'); void load(); } }}>Delete</button></div></article>))}
      </div>
      <form onSubmit={submit}>
        <label>{editing ? 'EDIT ITEM' : 'NEW ITEM'}</label>
        <span>Type</span><select value={f.kind} onChange={e => setF({ ...f, kind: e.target.value as Kind })}>{KINDS.map(k => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}</select>
        <span>Title / name</span><input required value={f.title} maxLength={200} onChange={e => setF({ ...f, title: e.target.value })} />
        <span>Link (optional)</span><input value={f.url} placeholder="https://" onChange={e => setF({ ...f, url: e.target.value })} />
        <span>Notes — what to learn from it</span><textarea rows={4} value={f.body} onChange={e => setF({ ...f, body: e.target.value })} />
        {f.kind === 'influencer' && <><span>Consent & usage rights</span><textarea rows={2} value={f.consent} placeholder="e.g. written consent, 6 months, Instagram only" onChange={e => setF({ ...f, consent: e.target.value })} /></>}
        <button>{editing ? 'Save item' : '＋ Add item'}</button>
        {editing && <button type="button" className="ghost wide" onClick={() => { setEditing(null); setF(blankK); }}>Cancel</button>}
      </form>
    </div>
  );
}

function AssetsTab({ brandId, wrap }: { brandId: string; wrap: Wrap }) {
  const [items, setItems] = useState<Asset[] | null>(null);
  const [rights, setRights] = useState<Rights>('owned'); const [notes, setNotes] = useState(''); const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { const r = await wrap(() => brain.assets(brandId)); if (r) setItems(r); }, [brandId, wrap]);
  useEffect(() => { void load(); }, [load]);
  async function upload(files: FileList | null) {
    if (!files?.length) return; setBusy(true);
    for (const file of Array.from(files)) {
      const form = new FormData(); form.append('file', file); form.append('rights', rights); if (notes) form.append('notes', notes);
      await wrap(() => brain.upload(brandId, form), `Uploaded ${file.name}.`);
    }
    setBusy(false); void load();
  }
  return (
    <div>
      <form className="wide inline" onSubmit={e => e.preventDefault()}>
        <div><span>Who has the rights to what you upload?</span>
          <select value={rights} onChange={e => setRights(e.target.value as Rights)}>{RIGHTS.map(r => <option key={r} value={r}>{r.replace('_', ' ')}</option>)}</select></div>
        <div><span>Note (optional)</span><input value={notes} onChange={e => setNotes(e.target.value)} placeholder="e.g. hero shot, Diwali shoot" /></div>
        <div><span>Files (images, video, audio, PDF)</span>
          <input type="file" multiple disabled={busy} onChange={e => { void upload(e.target.files); e.target.value = ''; }} /></div>
      </form>
      {busy && <p className="muted">Uploading…</p>}
      <div className="assetgrid">
        {items === null ? <p className="muted">Loading…</p> : items.length === 0 ? <article className="empty"><b>▣</b><h3>No media yet</h3><p>Real product photos and videos are the source of truth for every ad.</p></article>
          : items.map(a => (
            <article className="asset" key={a.id}>
              {a.kind === 'image' ? /* eslint-disable-next-line @next/next/no-img-element */ <img src={brain.fileUrl(a.id)} alt={a.original_name} loading="lazy" />
                : a.kind === 'video' ? <video src={brain.fileUrl(a.id)} controls preload="metadata" />
                : a.kind === 'audio' ? <audio src={brain.fileUrl(a.id)} controls /> : <a href={brain.fileUrl(a.id)} target="_blank" rel="noopener noreferrer">Open document ↗</a>}
              <h4 title={a.original_name}>{a.original_name}</h4>
              <small>{a.kind} · {mb(a.size_bytes)}</small>
              <select value={a.rights} aria-label="Rights" onChange={async e => { await wrap(() => brain.patchAsset(brandId, a.id, { rights: e.target.value as Rights })); void load(); }}>
                {RIGHTS.map(r => <option key={r} value={r}>{r.replace('_', ' ')}</option>)}</select>
              {a.rights === 'unknown' && <small className="warn">Rights unknown — won’t be cleared for ads</small>}
              {a.notes && <small>{a.notes}</small>}
              <button className="mini danger" onClick={async () => { if (confirm(`Delete "${a.original_name}" permanently?`)) { await wrap(() => brain.deleteAsset(brandId, a.id), 'Deleted.'); void load(); } }}>Delete</button>
            </article>))}
      </div>
    </div>
  );
}

function AiTab({ brandId, brandName, wrap }: { brandId: string; brandName: string; wrap: Wrap }) {
  const [text, setText] = useState<string | null>(null); const [q, setQ] = useState(''); const [hits, setHits] = useState<Hit[] | null>(null);
  useEffect(() => { void wrap(() => brain.context(brandId)).then(r => r && setText(r.text)); }, [brandId, wrap]);
  async function search(e: FormEvent) { e.preventDefault(); const r = await wrap(() => brain.search(brandId, q)); if (r) setHits(r); }
  return (
    <div className="columns">
      <div><label>EXACTLY WHAT AGENTS RECEIVE FOR {brandName.toUpperCase()}</label>
        <p className="muted">This digest is prepended to every AI task. If something is wrong or missing here, fix it in the other tabs.</p>
        <pre className="ctx">{text ?? 'Loading…'}</pre></div>
      <form onSubmit={search}><label>SEARCH THIS BRAND’S KNOWLEDGE</label>
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="e.g. anklet, Diwali, competitor" />
        <button>Search</button>
        {hits && (hits.length === 0 ? <p className="muted">No matches.</p> : <ul className="hits">{hits.map(h => <li key={h.type + h.id}><b>{h.title}</b> <em className="tag">{h.type}</em><br /><small>{h.snippet}</small></li>)}</ul>)}
      </form>
    </div>
  );
}

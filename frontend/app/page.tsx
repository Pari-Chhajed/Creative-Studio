"use client";
import { useCallback, useEffect, useRef, useState, FormEvent } from 'react';
import { api, Brand } from '../lib/api';
import BrandBrain from '../components/BrandBrain';
import AiTeam from '../components/AiTeam';
import CalendarView from '../components/CalendarView';
import TrendIntel from '../components/TrendIntel';
import ReelFactory from '../components/ReelFactory';
import AudioStudio from '../components/AudioStudio';
import PublishingCentre from '../components/PublishingCentre';
import GrowthAnalytics from '../components/GrowthAnalytics';
import SettingsView from '../components/SettingsView';

const CATEGORIES = ['Silver jewellery', 'Planner app / Software', 'Retail', 'Other'];

// Only modules marked live are implemented. Everything else is honestly labelled.
const NAV: { label: string; icon: string; live?: 'overview' | 'brands' | 'brain' | 'team' | 'calendar' | 'trends' | 'lab' | 'reel' | 'audio' | 'publishing' | 'analytics' | 'settings' }[] = [
  { label: 'Overview', icon: '◫', live: 'overview' },
  { label: 'My Brands', icon: '◇', live: 'brands' },
  { label: 'Brand Brain', icon: '◈', live: 'brain' },
  { label: 'AI Marketing Team', icon: '✳', live: 'team' },
  { label: 'Trend Intelligence', icon: '⌁', live: 'trends' },
  { label: 'Creative Trend Lab', icon: '✦', live: 'lab' },
  { label: 'Reel Factory', icon: '▶', live: 'reel' },
  { label: 'Content Calendar', icon: '▦', live: 'calendar' },
  { label: 'Audio Studio', icon: '♫', live: 'audio' },
  { label: 'Publishing Centre', icon: '↗', live: 'publishing' },
  { label: 'Growth Analytics', icon: '▥', live: 'analytics' },
  { label: 'Settings', icon: '⚙', live: 'settings' },
];

type Draft = { name: string; category: string; website: string; description: string };
const blank: Draft = { name: '', category: CATEGORIES[0], website: '', description: '' };

export default function Home() {
  const [view, setView] = useState<'overview' | 'brands' | 'brain' | 'team' | 'calendar' | 'trends' | 'lab' | 'reel' | 'audio' | 'publishing' | 'analytics' | 'settings'>('overview');
  const [brands, setBrands] = useState<Brand[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>(blank);
  const [saving, setSaving] = useState(false);
  const [db, setDb] = useState<string>('');
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      const [list, health] = await Promise.all([api.listBrands(), api.health()]);
      setBrands(list); setDb(health.database); setError('');
    } catch (e) { setError((e as Error).message); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void refresh(); setSelectedId(localStorage.getItem('bgs.selectedBrand')); }, [refresh]);
  useEffect(() => {
    if (selectedId) localStorage.setItem('bgs.selectedBrand', selectedId);
  }, [selectedId]);
  const selected = brands.find(b => b.id === selectedId) ?? null;

  async function submit(e: FormEvent) {
    e.preventDefault(); setSaving(true); setNotice('');
    const body = { name: draft.name, category: draft.category, website: draft.website || null, description: draft.description || null };
    try {
      if (editingId) { await api.updateBrand(editingId, body); setNotice('Brand updated.'); }
      else { const b = await api.createBrand(body); setSelectedId(b.id); setNotice('Brand added.'); }
      setDraft(blank); setEditingId(null); setError(''); await refresh();
    } catch (err) { setError((err as Error).message); }
    finally { setSaving(false); }
  }

  async function remove(b: Brand) {
    if (!confirm(`Delete "${b.name}"? This cannot be undone. Download a backup first if unsure.`)) return;
    try {
      await api.deleteBrand(b.id);
      if (selectedId === b.id) setSelectedId(null);
      if (editingId === b.id) { setEditingId(null); setDraft(blank); }
      setNotice('Brand deleted.'); await refresh();
    } catch (err) { setError((err as Error).message); }
  }

  function edit(b: Brand) {
    setEditingId(b.id); setNotice('');
    setDraft({ name: b.name, category: b.category, website: b.website ?? '', description: b.description ?? '' });
  }

  async function downloadBackup() {
    try {
      const data = await api.exportBackup();
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
      const a = document.createElement('a');
      a.href = url; a.download = `brand-growth-studio-backup-${new Date().toISOString().slice(0, 10)}.json`; a.click();
      URL.revokeObjectURL(url); setNotice('Backup downloaded.');
    } catch (err) { setError((err as Error).message); }
  }

  async function restore(file: File | undefined) {
    if (!file) return;
    try {
      const r = await api.importBackup(await file.text());
      setNotice(`Imported ${r.imported} brand(s); ${r.skipped_existing} already existed and were left untouched.`);
      setError(''); await refresh();
    } catch (err) { setError((err as Error).message); }
    if (fileRef.current) fileRef.current.value = '';
  }

  return (
    <main className="layout">
      <aside>
        <div className="mark">BG</div>
        <h2>Brand Growth<br />Studio</h2>
        <nav aria-label="Main">
          {NAV.map(n => n.live ? (
            <button key={n.label} className={view === n.live ? 'navitem selected' : 'navitem'} onClick={() => setView(n.live!)}>
              <span>{n.icon}　{n.label}</span>
            </button>
          ) : (
            <div key={n.label} className="navitem planned" aria-disabled="true">
              <span>{n.icon}　{n.label}</span><em>Planned</em>
            </div>
          ))}
        </nav>
        <small>● {db ? `DATABASE: ${db.toUpperCase()}` : 'CONNECTING…'}</small>
      </aside>

      <section className="content">
        <header>
          <div>
            <label>YOUR PRIVATE MARKETING WORKSPACE</label>
            <h1>{view === 'overview' ? 'Good ideas deserve great execution.' : view === 'brands' ? 'My Brands' : ({ brain: 'Brand Brain', team: 'AI Marketing Team', calendar: 'Content Calendar', trends: 'Trend Intelligence', lab: 'Creative Trend Lab', reel: 'Reel Factory', audio: 'Audio Studio', publishing: 'Publishing Centre', analytics: 'Growth Analytics', settings: 'Settings' } as Record<string, string>)[view]}</h1>
            <p>{selected ? <>Working on <b>{selected.name}</b></> : 'One studio. Every brand. A smarter creative process.'}</p>
          </div>
          <div className="actions">
            <button className="ghost" onClick={downloadBackup}>↓ Backup</button>
            <button className="ghost" onClick={() => fileRef.current?.click()}>↑ Restore</button>
            <input ref={fileRef} type="file" accept="application/json,.json" hidden onChange={e => restore(e.target.files?.[0])} />
          </div>
        </header>

        {error && <p className="banner error" role="alert">{error}</p>}
        {notice && <p className="banner ok" role="status">{notice}</p>}

        {view === 'overview' && (
          <div className="stats">
            <article><label>ACTIVE BRANDS</label><b>{loading ? '…' : brands.length}</b><small>Your brand portfolio</small></article>
            <article><label>SELECTED BRAND</label><b className="sm">{selected?.name ?? '—'}</b><small>{selected ? selected.category : 'Choose one under My Brands'}</small></article>
            <article><label>CONTENT PIPELINE</label><b>—</b><small>Planned · arrives with the AI team</small></article>
          </div>
        )}

        {view === 'settings' && <SettingsView onError={setError} onNotice={m => { setError(''); setNotice(m); }} />}

        {!['overview', 'brands', 'settings'].includes(view) && (selected ? (() => {
          const common = { onError: setError, onNotice: (m: string) => { setError(''); setNotice(m); } };
          switch (view) {
            case 'brain': return <BrandBrain key={selected.id} brandId={selected.id} brandName={selected.name} {...common} />;
            case 'team': return <AiTeam key={selected.id} brandId={selected.id} {...common} />;
            case 'lab': return <AiTeam key={'lab' + selected.id} brandId={selected.id} initialWorkflow="reel_script" lab {...common} />;
            case 'calendar': return <CalendarView key={selected.id} brandId={selected.id} {...common} />;
            case 'trends': return <TrendIntel key={selected.id} brandId={selected.id} onOpenTeam={() => setView('team')} {...common} />;
            case 'reel': return <ReelFactory key={selected.id} brandId={selected.id} {...common} />;
            case 'analytics': return <GrowthAnalytics key={selected.id} brandId={selected.id} onOpenTeam={() => setView('team')} {...common} />;
            case 'publishing': return <PublishingCentre key={selected.id} brandId={selected.id} {...common} />;
            case 'audio': return <AudioStudio key={selected.id} brandId={selected.id} {...common} />;
          }
        })() : <article className="empty"><b>◈</b><h3>Select a brand first</h3><p>Open My Brands and press “Select” on the brand you want to work on.</p></article>)}

        {(view === 'overview' || view === 'brands') && <>
        <label>PORTFOLIO</label>
        <h2>Your brands</h2>
        <p className="muted">Each brand gets its own knowledge space. Select one to work on it.</p>
        <div className="columns">
          <div className="brandlist">
            {loading ? <article className="empty"><p>Loading brands…</p></article>
              : brands.length === 0 ? (
                <article className="empty"><b>◇</b><h3>Your brand portfolio starts here</h3><p>Add your first brand to begin building its Brand Brain.</p></article>
              ) : brands.map(b => (
                <article className={`brand${b.id === selectedId ? ' active' : ''}`} key={b.id}>
                  <strong>{b.name.slice(0, 1).toUpperCase()}</strong>
                  <div className="grow">
                    <h3>{b.name}</h3>
                    <small>{b.category}{b.website ? ` · ${b.website}` : ''}</small>
                    {b.description && <p className="desc">{b.description}</p>}
                  </div>
                  <div className="rowbtns">
                    <button className="mini" onClick={() => setSelectedId(b.id)} disabled={b.id === selectedId}>{b.id === selectedId ? 'Selected' : 'Select'}</button>
                    <button className="mini" onClick={() => edit(b)}>Edit</button>
                    <button className="mini danger" onClick={() => remove(b)}>Delete</button>
                  </div>
                </article>
              ))}
          </div>

          <form onSubmit={submit}>
            <label>{editingId ? 'EDIT BRAND' : 'NEW BRAND'}</label>
            <h3>{editingId ? 'Edit brand' : 'Add a brand'}</h3>
            <p className="muted">{editingId ? 'Update this brand’s details.' : 'Start building your portfolio.'}</p>
            <span>Brand name</span>
            <input value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} placeholder="e.g. Chhajed Silver Palace" required maxLength={160} />
            <span>Category</span>
            <select value={draft.category} onChange={e => setDraft({ ...draft, category: e.target.value })}>
              {[...new Set([...CATEGORIES, draft.category])].map(c => <option key={c}>{c}</option>)}
            </select>
            <span>Website (optional)</span>
            <input value={draft.website} onChange={e => setDraft({ ...draft, website: e.target.value })} placeholder="https://" maxLength={500} />
            <span>Description (optional)</span>
            <textarea value={draft.description} onChange={e => setDraft({ ...draft, description: e.target.value })} rows={3} maxLength={5000} />
            <button disabled={saving}>{saving ? 'Saving…' : editingId ? 'Save changes' : '＋ Add brand'}</button>
            {editingId && <button type="button" className="ghost wide" onClick={() => { setEditingId(null); setDraft(blank); }}>Cancel</button>}
          </form>
        </div>
        </>}

        <footer>BRAND GROWTH STUDIO <span>PRIVATE BY DESIGN</span></footer>
      </section>
    </main>
  );
}

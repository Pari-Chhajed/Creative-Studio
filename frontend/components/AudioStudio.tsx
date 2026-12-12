"use client";
import { useCallback, useEffect, useState, FormEvent } from 'react';
import { brain, reel, Asset, Rights, VoiceEngines } from '../lib/api';
import HandoffPanel from './HandoffPanel';

type Props = { brandId: string; onError: (m: string) => void; onNotice: (m: string) => void };
const RIGHTS: Rights[] = ['unknown', 'owned', 'licensed', 'influencer_permitted'];
const mb = (n: number) => (n / 1_000_000).toFixed(1) + ' MB';

export default function AudioStudio({ brandId, onError, onNotice }: Props) {
  const [items, setItems] = useState<Asset[] | null>(null);
  const [f, setF] = useState({ rights: 'licensed' as Rights, source: '', use: '', note: '' });
  const [busy, setBusy] = useState(false);
  const [vtext, setVtext] = useState('');
  const [engines, setEngines] = useState<VoiceEngines | null>(null); const [engine, setEngine] = useState<keyof VoiceEngines>('windows');
  useEffect(() => { reel.status().then(s => { setEngines(s.voice_engines); if (s.voice_engines.gemini.ready) setEngine('gemini'); }).catch(() => undefined); }, []);
  const load = useCallback(async () => { try { setItems(await brain.assets(brandId, 'audio')); } catch (e) { onError((e as Error).message); } }, [brandId, onError]);
  useEffect(() => { void load(); }, [load]);

  async function upload(files: FileList | null) {
    if (!files?.length) return; setBusy(true);
    for (const file of Array.from(files)) {
      const form = new FormData(); form.append('file', file); form.append('rights', f.rights);
      if (f.source) form.append('license_source', f.source); if (f.use) form.append('permitted_use', f.use); if (f.note) form.append('notes', f.note);
      try { await brain.upload(brandId, form); onNotice(`Uploaded ${file.name}.`); } catch (e) { onError((e as Error).message); }
    }
    setBusy(false); await load();
  }
  async function patch(a: Asset, p: Partial<Asset>) { try { await brain.patchAsset(brandId, a.id, p); await load(); } catch (e) { onError((e as Error).message); } }
  async function voice(e: FormEvent) { e.preventDefault(); try { await reel.voiceover(brandId, vtext, undefined, engine); setVtext(''); onNotice('Voiceover saved (rights unknown until you set them).'); await load(); } catch (err) { onError((err as Error).message); } }

  return (
    <div className="columns">
      <div>
        <label>YOUR AUDIO LIBRARY & LICENCES</label>
        <p className="muted">Record where each track comes from and what you may do with it. Reel Factory refuses audio with unknown rights unless you confirm.</p>
        <div className="brandlist">
          {items === null ? <article className="empty"><p>Loading…</p></article> : items.length === 0
            ? <article className="empty"><b>♫</b><h3>No audio yet</h3><p>Upload original sound, a licensed track, or a voiceover.</p></article>
            : items.map(a => (
              <article className="brand" key={a.id} style={{ flexDirection: 'column', alignItems: 'stretch' }}>
                <div className="stephead"><b>{a.original_name}</b><small>{mb(a.size_bytes)}</small>
                  <span className={`pill ${a.rights === 'unknown' ? 'failed' : 'completed'}`}>{a.rights.replace('_', ' ')}</span></div>
                <audio src={brain.fileUrl(a.id)} controls style={{ width: '100%' }} />
                <div className="grid2">
                  <div><span>Rights</span><select value={a.rights} onChange={e => patch(a, { rights: e.target.value as Rights })}>{RIGHTS.map(r => <option key={r} value={r}>{r.replace('_', ' ')}</option>)}</select></div>
                  <div><span>Licence source</span><input defaultValue={a.license_source ?? ''} placeholder="e.g. Pixabay, Epidemic, own recording" onBlur={e => e.target.value !== (a.license_source ?? '') && patch(a, { license_source: e.target.value || null })} /></div></div>
                <span>Permitted use</span><input defaultValue={a.permitted_use ?? ''} placeholder="e.g. commercial ads, Instagram, 12 months" onBlur={e => e.target.value !== (a.permitted_use ?? '') && patch(a, { permitted_use: e.target.value || null })} />
                {a.license_note && <small className="warn">{a.license_note}</small>}
                <button className="mini danger" style={{ width: 'auto', alignSelf: 'flex-start' }} onClick={async () => { if (confirm(`Delete "${a.original_name}" permanently?`)) { try { await brain.deleteAsset(brandId, a.id); await load(); } catch (e) { onError((e as Error).message); } } }}>Delete</button>
              </article>))}
        </div>
      </div>
      <div>
        <form onSubmit={e => e.preventDefault()}>
          <label>ADD AUDIO</label>
          <span>Rights</span><select value={f.rights} onChange={e => setF({ ...f, rights: e.target.value as Rights })}>{RIGHTS.map(r => <option key={r} value={r}>{r.replace('_', ' ')}</option>)}</select>
          <span>Licence source</span><input value={f.source} onChange={e => setF({ ...f, source: e.target.value })} placeholder="Where does it come from?" />
          <span>Permitted use</span><input value={f.use} onChange={e => setF({ ...f, use: e.target.value })} placeholder="Commercial ads? Duration?" />
          <span>File (mp3, wav, m4a)</span><input type="file" accept=".mp3,.wav,.m4a,audio/*" multiple disabled={busy} onChange={e => { void upload(e.target.files); e.target.value = ''; }} />
        </form>
        <form style={{ marginTop: 14 }} onSubmit={voice}>
          <label>VOICEOVER</label>
          <span>Voice</span><select value={engine} onChange={e => setEngine(e.target.value as keyof VoiceEngines)}>{engines && (Object.keys(engines) as (keyof VoiceEngines)[]).map(k => <option key={k} value={k} disabled={!engines[k].ready}>{engines[k].label}{engines[k].ready ? '' : ' — not set up'}</option>)}</select>
          <textarea rows={3} value={vtext} onChange={e => setVtext(e.target.value)} placeholder="Voiceover lines…" maxLength={3000} />
          <button disabled={!vtext.trim() || !engines?.[engine].ready}>Create voiceover</button>
        </form>
        <HandoffPanel brandId={brandId} purposes={['voiceover', 'music']} onError={onError} onNotice={onNotice} onReturned={load} />
        <article className="agent" style={{ marginTop: 14 }}>
          <h4>Trending sound ≠ licensed sound</h4>
          <small>Sounds trending on Instagram are usually licensed for <b>personal</b> accounts only. Business accounts get a restricted library, and using a popular track in a brand ad can get the post muted or removed. This app can’t see Instagram’s trending list.</small>
        </article>
        <article className="agent" style={{ marginTop: 10 }}>
          <h4>To use a trending sound anyway</h4>
          <small>Post the reel with <b>no music</b> from here, then in Instagram’s editor tap <i>Audio</i> and pick the sound from the library available to your account type. Or use original audio / a licensed track you record above.</small>
        </article>
      </div>
    </div>
  );
}

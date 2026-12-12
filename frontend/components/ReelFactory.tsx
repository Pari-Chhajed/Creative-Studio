"use client";
import { useCallback, useEffect, useRef, useState, FormEvent } from 'react';
import HandoffPanel from './HandoffPanel';
import { ai, brain, reel, Artifact, Asset, ReelStatus, RenderJob } from '../lib/api';

type Props = { brandId: string; onError: (m: string) => void; onNotice: (m: string) => void };
type Mode = 'photos_to_reel' | 'video_to_vertical';

export default function ReelFactory({ brandId, onError, onNotice }: Props) {
  const [st, setSt] = useState<ReelStatus | null>(null);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [scripts, setScripts] = useState<Artifact[]>([]);
  const [jobs, setJobs] = useState<RenderJob[]>([]);
  const [mode, setMode] = useState<Mode>('photos_to_reel');
  const [picked, setPicked] = useState<string[]>([]);
  const [captions, setCaptions] = useState('');
  const [secs, setSecs] = useState(3);
  const [motion, setMotion] = useState<'zoom' | 'none'>('zoom');
  const [video, setVideo] = useState(''); const [start, setStart] = useState('0'); const [dur, setDur] = useState('');
  const [fit, setFit] = useState<'blur_pad' | 'crop'>('blur_pad'); const [cap, setCap] = useState(''); const [keepAudio, setKeepAudio] = useState(true);
  const [music, setMusic] = useState(''); const [voice, setVoice] = useState(''); const [mv, setMv] = useState(0.25); const [vv, setVv] = useState(1);
  const [confirm, setConfirm] = useState(false); const [title, setTitle] = useState('');
  const [vtext, setVtext] = useState(''); const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const load = useCallback(async () => {
    try {
      const [a, j] = await Promise.all([brain.assets(brandId), reel.list(brandId)]);
      setAssets(a); setJobs(j);
    } catch (e) { onError((e as Error).message); }
  }, [brandId, onError]);
  useEffect(() => { void load(); reel.status().then(setSt).catch(() => {}); ai.artifacts(brandId).then(a => setScripts(a.filter(x => x.kind === 'script'))).catch(() => {}); }, [brandId, load]);
  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    if (jobs.some(j => j.status === 'queued' || j.status === 'running')) timer.current = setTimeout(() => void load(), 2000);
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [jobs, load]);

  const images = assets.filter(a => a.kind === 'image'); const videos = assets.filter(a => a.kind === 'video'); const audios = assets.filter(a => a.kind === 'audio');
  const chosenAudio = [music, voice].filter(Boolean).map(id => audios.find(a => a.id === id)).filter(Boolean) as Asset[];
  const needsConfirm = chosenAudio.some(a => a.rights === 'unknown');
  const toggle = (id: string) => setPicked(p => p.includes(id) ? p.filter(x => x !== id) : [...p, id]);

  function fromScript(id: string) {
    const a = scripts.find(s => s.id === id); if (!a) return;
    const scenes: { on_screen_text?: string }[] = a.content?.script?.scenes ?? [];
    setCaptions(scenes.map(s => s.on_screen_text ?? '').join('\n'));
    if (!title) setTitle(a.title.replace('Script: ', ''));
    onNotice('Captions filled from the script (one line per image, in order).');
  }

  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true);
    const audio = { music_asset_id: music || null, voice_asset_id: voice || null, music_volume: mv, voice_volume: vv, confirm_audio_rights: confirm };
    const params = mode === 'photos_to_reel'
      ? { image_asset_ids: picked, seconds_per_image: secs, motion, captions: captions.split('\n').slice(0, picked.length), ...audio }
      : { video_asset_id: video, start_s: Number(start) || 0, duration_s: dur ? Number(dur) : null, fit, caption: cap || null, keep_original_audio: keepAudio, ...audio };
    try { await reel.start(brandId, mode, title || 'Reel', params); onNotice('Render started — it runs in the background.'); await load(); }
    catch (err) { onError((err as Error).message); }
    setBusy(false);
  }
  async function makeVoice() {
    try { const a = await reel.voiceover(brandId, vtext, title || undefined); onNotice('Draft voiceover saved to your media library (rights: unknown — draft only).'); setVoice(a.id); setVtext(''); await load(); }
    catch (e) { onError((e as Error).message); }
  }

  return (
    <div>
      {st && !st.ffmpeg && <p className="banner error">{st.ffmpeg_error}</p>}
      <p className="banner warnb">Reel Factory edits <b>your own</b> photos and footage: it scales, pads, adds captions and audio — it never recolours, redraws or distorts the product. Output is 1080×1920 (9:16). Only one render runs at a time to keep your PC responsive.</p>
      <div className="columns">
        <form onSubmit={submit}>
          <label>NEW REEL</label>
          <div className="chips"><button type="button" className={mode === 'photos_to_reel' ? 'chip on' : 'chip'} onClick={() => setMode('photos_to_reel')}>Photos → reel</button>
            <button type="button" className={mode === 'video_to_vertical' ? 'chip on' : 'chip'} onClick={() => setMode('video_to_vertical')}>Video → vertical 9:16</button></div>
          <span>Title</span><input value={title} maxLength={200} onChange={e => setTitle(e.target.value)} placeholder="e.g. Diwali anklet teaser" />

          {mode === 'photos_to_reel' ? <>
            <span>Pick photos in order ({picked.length} selected) — upload them in Brand Brain → Media library</span>
            <div className="thumbs">{images.length === 0 ? <small className="muted">No images yet.</small> : images.map(a => (
              <button type="button" key={a.id} className={`thumb${picked.includes(a.id) ? ' on' : ''}`} onClick={() => toggle(a.id)} title={a.original_name}>
                {/* eslint-disable-next-line @next/next/no-img-element */}<img src={brain.fileUrl(a.id)} alt={a.original_name} loading="lazy" />
                {picked.includes(a.id) && <b>{picked.indexOf(a.id) + 1}</b>}</button>))}</div>
            <div className="grid2"><div><span>Seconds per photo</span><input type="number" min={1} max={8} step={0.5} value={secs} onChange={e => setSecs(Number(e.target.value))} /></div>
              <div><span>Motion</span><select value={motion} onChange={e => setMotion(e.target.value as 'zoom' | 'none')}><option value="zoom">Slow zoom</option><option value="none">Still</option></select></div></div>
            <span>Captions (one line per photo, optional)</span>
            {scripts.length > 0 && <select onChange={e => e.target.value && fromScript(e.target.value)} defaultValue=""><option value="">Fill from an approved script…</option>{scripts.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}</select>}
            <textarea rows={4} value={captions} onChange={e => setCaptions(e.target.value)} placeholder={'Handmade silver anklet\nFree delivery this Diwali'} />
          </> : <>
            <span>Video</span><select required value={video} onChange={e => setVideo(e.target.value)}><option value="">— choose —</option>{videos.map(v => <option key={v.id} value={v.id}>{v.original_name} ({v.rights.replace('_', ' ')})</option>)}</select>
            <div className="grid2"><div><span>Start at (seconds)</span><input type="number" min={0} step={0.5} value={start} onChange={e => setStart(e.target.value)} /></div>
              <div><span>Length (blank = to the end, max 90)</span><input type="number" min={1} max={90} value={dur} onChange={e => setDur(e.target.value)} /></div></div>
            <span>Fit to 9:16</span><select value={fit} onChange={e => setFit(e.target.value as 'blur_pad' | 'crop')}><option value="blur_pad">Keep the whole frame (blurred background) — safest for products</option><option value="crop">Crop to fill (may cut the edges)</option></select>
            <span>On-screen text (optional)</span><input value={cap} maxLength={140} onChange={e => setCap(e.target.value)} />
            <label className="check"><input type="checkbox" checked={keepAudio} onChange={e => setKeepAudio(e.target.checked)} /> Keep the video’s own audio</label>
          </>}

          <span>Music (optional)</span><select value={music} onChange={e => setMusic(e.target.value)}><option value="">— none —</option>{audios.map(a => <option key={a.id} value={a.id}>{a.original_name} · {a.rights.replace('_', ' ')}</option>)}</select>
          <span>Voiceover (optional)</span><select value={voice} onChange={e => setVoice(e.target.value)}><option value="">— none —</option>{audios.map(a => <option key={a.id} value={a.id}>{a.original_name} · {a.rights.replace('_', ' ')}</option>)}</select>
          {(music && voice) && <small className="hint">Music automatically dips under the voice.</small>}
          <div className="grid2"><div><span>Music volume {Math.round(mv * 100)}%</span><input type="range" min={0} max={1} step={0.05} value={mv} onChange={e => setMv(Number(e.target.value))} /></div>
            <div><span>Voice volume {Math.round(vv * 100)}%</span><input type="range" min={0} max={2} step={0.05} value={vv} onChange={e => setVv(Number(e.target.value))} /></div></div>
          {needsConfirm && <label className="check warn"><input type="checkbox" checked={confirm} onChange={e => setConfirm(e.target.checked)} /> The selected audio has no recorded licence. I confirm I have the right to use it in this ad.</label>}
          <button disabled={busy || (mode === 'photos_to_reel' ? picked.length === 0 : !video) || (needsConfirm && !confirm)}>{busy ? 'Starting…' : '🎬 Render reel'}</button>
        </form>

        <div>
          <label>RENDERS</label>
          {jobs.length === 0 ? <article className="empty"><b>▶</b><h3>No renders yet</h3><p>Your finished reels appear here and in the media library.</p></article> : (
            <div className="brandlist">{jobs.map(j => (
              <article className="brand" key={j.id} style={{ flexDirection: 'column', alignItems: 'stretch' }}>
                <div className="stephead"><b>{j.title}</b><span className={`pill ${j.status === 'done' ? 'completed' : j.status}`}>{j.status}</span><small>{new Date(j.created_at).toLocaleString()}</small></div>
                {(j.status === 'queued' || j.status === 'running') && <p className="muted">Rendering… this usually takes under a minute.</p>}
                {j.error && <p className="error">{j.error}</p>}
                {j.warnings.map((w, i) => <p key={i} className="warn">⚠ {w}</p>)}
                {j.output_asset_id && <><video className="player" src={brain.fileUrl(j.output_asset_id)} controls preload="metadata" />
                  <div className="rowbtns" style={{ justifyContent: 'flex-start' }}><a className="mini linkbtn" href={brain.fileUrl(j.output_asset_id)} download>⬇ Download</a></div></>}
                {j.status !== 'running' && <button className="mini danger" style={{ width: 'auto', alignSelf: 'flex-start' }} onClick={async () => { try { await reel.remove(j.id); await load(); } catch (e) { onError((e as Error).message); } }}>Remove from list</button>}
              </article>))}</div>)}

          <form style={{ marginTop: 16 }} onSubmit={e => { e.preventDefault(); void makeVoice(); }}>
            <label>DRAFT VOICEOVER</label>
            <p className="muted">Uses the Windows built-in voice, offline. Good for timing and drafts; the sound is robotic and its commercial licence can’t be verified, so it’s saved as “rights unknown”. Record a real voice (or use a licensed one) for the final ad.</p>
            <textarea rows={3} value={vtext} onChange={e => setVtext(e.target.value)} placeholder="Paste your voiceover lines…" maxLength={3000} />
            <button disabled={!vtext.trim() || !st?.draft_voiceover}>Create draft voiceover</button>
          </form>
          <HandoffPanel brandId={brandId} purposes={['video_clip', 'edit', 'captions', 'design']} onError={onError} onNotice={onNotice} onReturned={load} />
          {scripts.length > 0 && <div style={{ marginTop: 16 }}><label>SUBTITLES (.SRT) FROM A SCRIPT</label>
            {scripts.slice(0, 5).map(s => <p key={s.id}><a href={reel.srtUrl(brandId, s.id)} download>⬇ {s.title}</a></p>)}
            <small className="muted">Import the .srt into Instagram/CapCut, or burn captions via the caption box on the left.</small></div>}
        </div>
      </div>
    </div>
  );
}

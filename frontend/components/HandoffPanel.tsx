"use client";
import { useCallback, useEffect, useState, FormEvent } from 'react';
import { ai, handoffs, Artifact, Handoff, HandoffTool, Rights } from '../lib/api';

type Props = { brandId: string; purposes: string[]; defaultPurpose?: string; onError: (m: string) => void; onNotice: (m: string) => void; onReturned?: () => void };
const LABEL: Record<string, string> = { video_clip: 'Video clip', voiceover: 'Voiceover', edit: 'Edit', design: 'Design', captions: 'Captions', music: 'Music', other: 'Other' };

/** Send a task to an outside tool (Veo, ElevenLabs, CapCut...), then bring the finished file back. */
export default function HandoffPanel({ brandId, purposes, defaultPurpose, onError, onNotice, onReturned }: Props) {
  const [tools, setTools] = useState<HandoffTool[]>([]); const [items, setItems] = useState<Handoff[]>([]); const [scripts, setScripts] = useState<Artifact[]>([]);
  const [purpose, setPurpose] = useState(defaultPurpose ?? purposes[0]); const [toolKey, setToolKey] = useState('');
  const [aid, setAid] = useState(''); const [scene, setScene] = useState(''); const [notes, setNotes] = useState('');
  const [rights, setRights] = useState<Rights>('unknown');
  const options = tools.filter(t => t.purposes.includes(purpose));
  const tool = options.find(t => t.key === toolKey) ?? options[0];

  const load = useCallback(async () => {
    try { const [t, h, a] = await Promise.all([handoffs.tools(), handoffs.list(brandId), ai.artifacts(brandId)]); setTools(t); setItems(h); setScripts(a.filter(x => x.kind === 'script')); }
    catch (e) { onError((e as Error).message); }
  }, [brandId, onError]);
  useEffect(() => { void load(); }, [load]);

  async function create(e: FormEvent) {
    e.preventDefault(); if (!tool) return;
    try {
      const h = await handoffs.create(brandId, { tool_key: tool.key, purpose, artifact_id: aid || null, scene: scene ? Number(scene) : null, notes });
      await navigator.clipboard?.writeText(h.brief).catch(() => undefined);
      onNotice(`Brief ready${tool.url ? ' and copied' : ''}. Open ${tool.name}, do the work, then upload the result below.`); setNotes(''); await load();
    } catch (err) { onError((err as Error).message); }
  }
  async function giveBack(h: Handoff, file: File | undefined) {
    if (!file) return;
    const form = new FormData(); form.append('file', file); form.append('rights', rights);
    try { await handoffs.giveBack(h.id, form); onNotice('Result added to your media library.'); await load(); onReturned?.(); } catch (e) { onError((e as Error).message); }
  }
  const shown = items.filter(h => purposes.includes(h.purpose));
  return (
    <div style={{ marginTop: 18 }}>
      <label>WORK IN ANOTHER TOOL, THEN COME BACK</label>
      <p className="muted">The studio prepares a ready-to-paste brief. You do the step in the other tool with your own account, then upload the file here and carry on.</p>
      <form onSubmit={create}>
        <div className="grid2">
          <div><span>Task</span><select value={purpose} onChange={e => { setPurpose(e.target.value); setToolKey(''); }}>{purposes.map(p => <option key={p} value={p}>{LABEL[p] ?? p}</option>)}</select></div>
          <div><span>Tool</span><select value={tool?.key ?? ''} onChange={e => setToolKey(e.target.value)}>{options.map(t => <option key={t.key} value={t.key}>{t.name}</option>)}</select></div></div>
        <span>Use a saved script (optional)</span>
        <select value={aid} onChange={e => setAid(e.target.value)}><option value="">— none —</option>{scripts.map(a => <option key={a.id} value={a.id}>{a.title}</option>)}</select>
        {aid && purpose !== 'voiceover' && <><span>Only scene number (optional)</span><input type="number" min={1} value={scene} onChange={e => setScene(e.target.value)} /></>}
        <span>Extra notes</span><textarea rows={2} value={notes} onChange={e => setNotes(e.target.value)} />
        {tool && <small className="warn">{tool.terms}</small>}
        <button disabled={!tool}>Prepare brief</button>
      </form>
      {shown.length > 0 && <div className="brandlist" style={{ marginTop: 10 }}>
        <span>Rights of the file you bring back</span>
        <select value={rights} onChange={e => setRights(e.target.value as Rights)}><option value="unknown">unknown (decide later)</option><option value="owned">owned</option><option value="licensed">licensed</option></select>
        {shown.map(h => (
          <article className="brand" key={h.id} style={{ flexDirection: 'column', alignItems: 'stretch' }}>
            <div className="stephead"><b>{h.title}</b><span className={`pill ${h.status === 'returned' ? 'completed' : h.status === 'cancelled' ? 'failed' : 'running'}`}>{h.status}</span></div>
            <pre className="prompt" style={{ whiteSpace: 'pre-wrap', maxHeight: 160, overflow: 'auto' }}>{h.brief}</pre>
            <div className="rowbtns">
              <button type="button" className="mini" onClick={() => navigator.clipboard?.writeText(h.brief).then(() => onNotice('Brief copied.'))}>Copy brief</button>
              {h.tool_url && <a className="mini" href={h.tool_url} target="_blank" rel="noopener noreferrer">Open {h.tool_name} ↗</a>}
              {h.status === 'waiting' && <><label className="mini filebtn">Upload result<input type="file" hidden onChange={e => { void giveBack(h, e.target.files?.[0]); e.target.value = ''; }} /></label>
                <button type="button" className="mini" onClick={async () => { try { await handoffs.cancel(h.id); await load(); } catch (e) { onError((e as Error).message); } }}>Cancel</button></>}
              <button type="button" className="mini danger" onClick={async () => { if (confirm('Delete this hand-off? The returned file stays in your library.')) { try { await handoffs.remove(h.id); await load(); } catch (e) { onError((e as Error).message); } } }}>Delete</button>
            </div></article>))}
      </div>}
    </div>
  );
}

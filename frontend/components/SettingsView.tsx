"use client";
import { useCallback, useEffect, useState } from 'react';
import { ai, api, reel, rules, AiStatus, ReelStatus, RulesInfo } from '../lib/api';

type Props = { onError: (m: string) => void; onNotice: (m: string) => void };

export default function SettingsView({ onError, onNotice }: Props) {
  const [r, setR] = useState<RulesInfo | null>(null);
  const [text, setText] = useState('');
  const [status, setStatus] = useState<AiStatus | null>(null);
  const [rs, setRs] = useState<ReelStatus | null>(null);
  const [db, setDb] = useState('');
  const load = useCallback(async () => {
    try {
      const [ru, st, rl, h] = await Promise.all([rules.get(), ai.status(), reel.status(), api.health()]);
      setR(ru); setText(ru.text); setStatus(st); setRs(rl); setDb(h.database);
    } catch (e) { onError((e as Error).message); }
  }, [onError]);
  useEffect(() => { void load(); }, [load]);

  async function save() { try { const x = await rules.save(text); setR(x); setText(x.text); onNotice('Content rules saved. New AI runs use them immediately.'); } catch (e) { onError((e as Error).message); } }
  async function reset() { if (!confirm('Replace your rules with the built-in defaults?')) return; try { const x = await rules.reset(); setR(x); setText(x.text); onNotice('Rules reset to defaults.'); } catch (e) { onError((e as Error).message); } }

  return (
    <div className="columns">
      <div>
        <label>GLOBAL CONTENT RULES {r?.is_default ? '(DEFAULTS)' : '(YOURS)'}</label>
        <p className="muted">Trends and platform rules change by the hour, so these are fully editable. They apply to every brand and every agent on the <b>next</b> run.
          Per-brand rules live in Brand Brain → Profile. Edit freely: add “lead with a trend”, remove a rule that no longer fits, change the tone.</p>
        <textarea className="rules" rows={20} value={text} onChange={e => setText(e.target.value)} />
        <div className="rowbtns" style={{ justifyContent: 'flex-start', marginTop: 10 }}>
          <button className="mini" onClick={save} disabled={!r || text === r.text}>Save rules</button>
          <button className="mini" onClick={reset} disabled={!r || r.is_default}>Reset to defaults</button></div>
        <details style={{ marginTop: 18 }}><summary>Fixed rules (cannot be edited — technical and honesty basics)</summary><pre className="ctx small">{r?.fixed_rules}</pre></details>
      </div>
      <div>
        <label>SYSTEM STATUS</label>
        <article className="brand"><div className="grow"><h3>AI provider</h3>
          <small>{status ? (status.mock ? 'Mock (placeholder text) — add GEMINI_API_KEY to backend/.env' : `Gemini · ${status.model}`) : '…'}</small>
          {status && <p className="desc">Tokens this month: {status.tokens_used_this_month.toLocaleString()} / {status.monthly_token_budget.toLocaleString()} · per-run cap {status.run_token_cap.toLocaleString()}</p>}
          {status?.error && <p className="error">{status.error}</p>}</div></article>
        <article className="brand"><div className="grow"><h3>Database</h3><small>{db || '…'}{db === 'sqlite' ? ' — temporary local file; set DATABASE_URL for Supabase/Postgres' : ''}</small></div></article>
        <article className="brand"><div className="grow"><h3>Video engine (FFmpeg)</h3><small>{rs ? (rs.ffmpeg ? 'Ready' : rs.ffmpeg_error) : '…'}</small>
          {rs && <p className="desc">Caption font: {rs.font ? 'found' : 'not found (captions skipped)'} · Draft voiceover: {rs.draft_voiceover ? 'available (Windows voice)' : 'Windows only'}</p>}</div></article>
        <article className="brand"><div className="grow"><h3>Instagram publishing</h3><small>Planned — official API only, always with your approval. No mass DMs.</small></div></article>
      </div>
    </div>
  );
}

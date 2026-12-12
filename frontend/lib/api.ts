export type Brand = {
  id: string; name: string; category: string;
  website: string | null; description: string | null;
  created_at: string; updated_at: string;
};
export type BrandInput = { name: string; category: string; website?: string | null; description?: string | null };
export type ImportResult = { imported: number; skipped_existing: number; skipped_ids: string[] };

export const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://127.0.0.1:8000';

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, init);
  } catch {
    throw new Error('Cannot reach the backend. Is it running on ' + API + '?');
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === 'string') detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join('; ');
    } catch { /* keep default */ }
    throw new Error(detail);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const json = (method: string, body: unknown): RequestInit => ({
  method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
});

export const api = {
  health: () => call<{ status: string; database: string; database_ok: boolean }>('/health'),
  listBrands: () => call<Brand[]>('/api/brands'),
  createBrand: (b: BrandInput) => call<Brand>('/api/brands', json('POST', b)),
  updateBrand: (id: string, b: Partial<BrandInput>) => call<Brand>(`/api/brands/${id}`, json('PATCH', b)),
  deleteBrand: (id: string) => call<void>(`/api/brands/${id}`, { method: 'DELETE' }),
  exportBackup: () => call<unknown>('/api/backup/export'),
  importBackup: (text: string) => call<ImportResult>('/api/backup/import', { method: 'POST', body: text }),
};

// ---------------- Brand Brain ----------------
export type Profile = {
  story: string | null; mission: string | null; positioning: string | null; audience: string | null;
  customer_problems: string | null; tone_of_voice: string | null; visual_identity: string | null;
  pricing_offers: string | null; claims_allowed: string | null; claims_restricted: string | null; creative_rules: string | null;
  colors: string[]; fonts: string[]; socials: Record<string, string>;
};
export type Product = {
  id: string; name: string; sku: string | null; category: string | null; price_text: string | null;
  description: string | null; features: string[]; restrictions: string | null;
};
export type ProductInput = Omit<Product, 'id'>;
export const KINDS = ['competitor', 'reference_ad', 'influencer', 'offer', 'note'] as const;
export type Kind = (typeof KINDS)[number];
export type Knowledge = { id: string; kind: Kind; title: string; url: string | null; body: string | null; meta: Record<string, string> };
export type KnowledgeInput = Omit<Knowledge, 'id'>;
export type Rights = 'owned' | 'licensed' | 'influencer_permitted' | 'unknown';
export type Asset = {
  id: string; kind: string; original_name: string; mime_type: string; size_bytes: number;
  rights: Rights; license_note: string | null; license_source: string | null; permitted_use: string | null;
  notes: string | null; product_id: string | null; created_at: string;
};
export type Hit = { type: string; id: string; title: string; snippet: string };

export const brain = {
  profile: (b: string) => call<Profile>(`/api/brands/${b}/profile`),
  saveProfile: (b: string, p: Profile) => call<Profile>(`/api/brands/${b}/profile`, json('PUT', p)),
  products: (b: string) => call<Product[]>(`/api/brands/${b}/products`),
  addProduct: (b: string, p: ProductInput) => call<Product>(`/api/brands/${b}/products`, json('POST', p)),
  updateProduct: (b: string, id: string, p: ProductInput) => call<Product>(`/api/brands/${b}/products/${id}`, json('PUT', p)),
  deleteProduct: (b: string, id: string) => call<void>(`/api/brands/${b}/products/${id}`, { method: 'DELETE' }),
  knowledge: (b: string) => call<Knowledge[]>(`/api/brands/${b}/knowledge`),
  addKnowledge: (b: string, k: KnowledgeInput) => call<Knowledge>(`/api/brands/${b}/knowledge`, json('POST', k)),
  updateKnowledge: (b: string, id: string, k: KnowledgeInput) => call<Knowledge>(`/api/brands/${b}/knowledge/${id}`, json('PUT', k)),
  deleteKnowledge: (b: string, id: string) => call<void>(`/api/brands/${b}/knowledge/${id}`, { method: 'DELETE' }),
  assets: (b: string, kind?: string) => call<Asset[]>(`/api/brands/${b}/assets${kind ? `?kind=${kind}` : ''}`),
  upload: (b: string, form: FormData) => call<Asset>(`/api/brands/${b}/assets`, { method: 'POST', body: form }),
  patchAsset: (b: string, id: string, p: Partial<Pick<Asset, 'rights' | 'license_note' | 'license_source' | 'permitted_use' | 'notes'>>) =>
    call<Asset>(`/api/brands/${b}/assets/${id}`, json('PATCH', p)),
  deleteAsset: (b: string, id: string) => call<void>(`/api/brands/${b}/assets/${id}`, { method: 'DELETE' }),
  fileUrl: (id: string) => `${API}/api/assets/${id}/file`,
  search: (b: string, q: string) => call<Hit[]>(`/api/brands/${b}/search?q=${encodeURIComponent(q)}`),
  context: (b: string) => call<{ text: string }>(`/api/brands/${b}/context`),
};

// ---------------- AI team & calendar ----------------
export type AiStatus = { provider: string | null; mock: boolean; model: string | null; error: string | null;
  web_search: string | null; tokens_used_this_month: number; monthly_token_budget: number; run_token_cap: number; note: string };
export type AgentInfo = { key: string; name: string; role: string; active: boolean; workflows: string[] };
export type WorkflowField = { key: string; label: string; type: 'text' | 'textarea' | 'number' | 'date' | 'product' | 'checkbox'; required: boolean; default: string };
export type WorkflowInfo = { key: string; title: string; description: string; agents: string[]; fields: WorkflowField[] };
export type Step = { id: string; idx: number; key: string; kind: 'llm' | 'approval'; agent: string; status: string; prompt: string | null;
  output: any; decision: { action: string; choice: number | null } | null; tokens_in: number; tokens_out: number; error: string | null };
export type Run = { id: string; workflow_key: string; title: string; status: string; provider: string; outcome: string | null; error: string | null; created_at: string };
export type RunDetail = Run & { input: Record<string, string>; steps: Step[] };
export type Artifact = { id: string; run_id: string | null; kind: string; title: string; content: any; created_at: string };
export type CalItem = { id: string; title: string; content_type: 'reel' | 'post' | 'carousel' | 'story';
  status: 'draft' | 'approved' | 'scheduled' | 'published'; scheduled_for: string | null; caption: string | null; hashtags: string[]; notes: string | null;
  media_asset_id: string | null; platform: string; approved_at: string | null; published_at: string | null; post_url: string | null };
export type CalInput = Omit<CalItem, 'id' | 'platform' | 'approved_at' | 'published_at' | 'post_url'>;

export const ai = {
  status: () => call<AiStatus>('/api/ai/status'),
  agents: () => call<AgentInfo[]>('/api/agents'),
  workflows: () => call<WorkflowInfo[]>('/api/workflows'),
  runs: (b: string) => call<Run[]>(`/api/brands/${b}/runs`),
  run: (id: string) => call<RunDetail>(`/api/runs/${id}`),
  start: (b: string, workflow_key: string, input: Record<string, string>) => call<Run>(`/api/brands/${b}/runs`, json('POST', { workflow_key, input })),
  decide: (rid: string, sid: string, d: { action: 'approve' | 'reject' | 'revise'; choice?: number | null; note?: string }) =>
    call<Run>(`/api/runs/${rid}/steps/${sid}/decision`, json('POST', d)),
  resume: (id: string) => call<Run>(`/api/runs/${id}/resume`, { method: 'POST' }),
  cancel: (id: string) => call<Run>(`/api/runs/${id}/cancel`, { method: 'POST' }),
  deleteRun: (id: string) => call<void>(`/api/runs/${id}`, { method: 'DELETE' }),
  artifacts: (b: string) => call<Artifact[]>(`/api/brands/${b}/artifacts`),
  deleteArtifact: (b: string, id: string) => call<void>(`/api/brands/${b}/artifacts/${id}`, { method: 'DELETE' }),
  toCalendar: (b: string, id: string) => call<{ id: string }>(`/api/brands/${b}/artifacts/${id}/to-calendar`, { method: 'POST' }),
};
export const calendar = {
  list: (b: string, start: string, end: string) => call<CalItem[]>(`/api/brands/${b}/calendar?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`),
  undated: async (b: string) => (await call<CalItem[]>(`/api/brands/${b}/calendar`)).filter(i => !i.scheduled_for),
  create: (b: string, i: CalInput) => call<CalItem>(`/api/brands/${b}/calendar`, json('POST', i)),
  update: (b: string, id: string, i: CalInput) => call<CalItem>(`/api/brands/${b}/calendar/${id}`, json('PUT', i)),
  remove: (b: string, id: string) => call<void>(`/api/brands/${b}/calendar/${id}`, { method: 'DELETE' }),
};

// ---------------- Rules, trends, reel factory ----------------
export type RulesInfo = { text: string; is_default: boolean; default_text: string; fixed_rules: string };
export const rules = {
  get: () => call<RulesInfo>('/api/rules'),
  save: (text: string) => call<RulesInfo>('/api/rules', json('PUT', { text })),
  reset: () => call<RulesInfo>('/api/rules', { method: 'DELETE' }),
};
export type Trend = { id: string; kind: string; topic: string; summary: string | null; source_url: string | null; source_title: string | null;
  observed_at: string; confidence: 'low' | 'medium' | 'high'; origin: string };
export type TrendInput = { kind: string; topic: string; summary?: string | null; source_url?: string | null; confidence: string; observed_at?: string | null };
export const trends = {
  list: (b: string) => call<Trend[]>(`/api/brands/${b}/trends`),
  add: (b: string, t: TrendInput) => call<Trend>(`/api/brands/${b}/trends`, json('POST', t)),
  remove: (b: string, id: string) => call<void>(`/api/brands/${b}/trends/${id}`, { method: 'DELETE' }),
};
export type VoiceEngines = Record<'windows' | 'gemini' | 'elevenlabs', { ready: boolean; label: string }>;
export type ReelStatus = { ffmpeg: boolean; ffmpeg_error: string | null; font: boolean; draft_voiceover: boolean; voice_engines: VoiceEngines; kinds: string[] };
export type RenderJob = { id: string; kind: string; title: string; status: 'queued' | 'running' | 'done' | 'failed'; output_asset_id: string | null;
  warnings: string[]; error: string | null; created_at: string };
export const reel = {
  status: () => call<ReelStatus>('/api/reel/status'),
  list: (b: string) => call<RenderJob[]>(`/api/brands/${b}/renders`),
  start: (b: string, kind: string, title: string, params: Record<string, unknown>) =>
    call<RenderJob>(`/api/brands/${b}/renders`, json('POST', { kind, title, params })),
  remove: (id: string) => call<void>(`/api/renders/${id}`, { method: 'DELETE' }),
  voiceover: (b: string, text: string, title?: string, engine = 'windows') => call<Asset>(`/api/brands/${b}/voiceover`, json('POST', { text, title, engine })),
  srtUrl: (b: string, artifactId: string) => `${API}/api/brands/${b}/artifacts/${artifactId}/srt`,
};

// ---------------- Hand-offs & publishing ----------------
export type HandoffTool = { key: string; name: string; url: string | null; purposes: string[]; terms: string };
export type Handoff = { id: string; tool_key: string; tool_name: string; tool_url: string | null; purpose: string; title: string; brief: string;
  artifact_id: string | null; status: 'waiting' | 'returned' | 'cancelled'; returned_asset_id: string | null; created_at: string };
export const handoffs = {
  tools: () => call<HandoffTool[]>('/api/handoff-tools'),
  list: (b: string) => call<Handoff[]>(`/api/brands/${b}/handoffs`),
  create: (b: string, d: { tool_key: string; purpose: string; title?: string; artifact_id?: string | null; scene?: number | null; notes?: string; brief?: string }) =>
    call<Handoff>(`/api/brands/${b}/handoffs`, json('POST', d)),
  giveBack: (id: string, form: FormData) => call<Asset>(`/api/handoffs/${id}/return`, { method: 'POST', body: form }),
  cancel: (id: string) => call<Handoff>(`/api/handoffs/${id}/cancel`, { method: 'POST' }),
  remove: (id: string) => call<void>(`/api/handoffs/${id}`, { method: 'DELETE' }),
};
export type Preflight = { ok: boolean; problems: string[]; warnings: string[]; api_ready: boolean };
export type Attempt = { id: string; method: 'api' | 'manual'; status: 'running' | 'success' | 'failed'; detail: string | null; created_at: string };
export const publishing = {
  igStatus: () => call<{ configured: boolean; verified_against_live_account: boolean; note: string }>('/api/instagram/status'),
  igTest: () => call<{ ok: boolean; account: { username?: string } }>('/api/instagram/test', { method: 'POST' }),
  preflight: (b: string, id: string) => call<Preflight>(`/api/brands/${b}/calendar/${id}/preflight`),
  approve: (b: string, id: string) => call<CalItem>(`/api/brands/${b}/calendar/${id}/approve`, { method: 'POST' }),
  unapprove: (b: string, id: string) => call<CalItem>(`/api/brands/${b}/calendar/${id}/unapprove`, { method: 'POST' }),
  publish: (b: string, id: string) => call<Attempt>(`/api/brands/${b}/calendar/${id}/publish`, { method: 'POST' }),
  markPublished: (b: string, id: string, post_url: string | null) => call<CalItem>(`/api/brands/${b}/calendar/${id}/mark-published`, json('POST', { post_url })),
  attempts: (b: string, id: string) => call<Attempt[]>(`/api/brands/${b}/calendar/${id}/attempts`),
  all: (b: string) => call<CalItem[]>(`/api/brands/${b}/calendar`),
};

// ---------------- Growth analytics ----------------
export const METRICS = ['views', 'reach', 'likes', 'comments', 'saves', 'shares', 'profile_visits', 'follows'] as const;
export type MetricKey = (typeof METRICS)[number];
export type MetricValues = Record<MetricKey, number | null>;
export type PostStat = { item_id: string; title: string; content_type: string; published_at: string | null; post_url: string | null; can_fetch: boolean;
  snapshot_at: string | null; source: string | null; metrics: MetricValues | null; engagement_rate: number | null };
export type Group = { label: string; posts: number; avg_engagement_rate: number | null; enough_data: boolean };
export type AnalyticsSummary = { posts: PostStat[]; totals: Record<MetricKey, { sum: number | null; posts_with_data: number }>;
  by_type: Group[]; by_weekday: Group[]; top: string[]; notes: string[]; min_sample: number };
export const analytics = {
  get: (b: string) => call<AnalyticsSummary>(`/api/brands/${b}/analytics`),
  add: (b: string, id: string, v: Partial<Record<MetricKey, number>> & { note?: string }) => call<unknown>(`/api/brands/${b}/calendar/${id}/metrics`, json('POST', v)),
  fetchIg: (b: string, id: string) => call<unknown>(`/api/brands/${b}/calendar/${id}/metrics/fetch`, { method: 'POST' }),
};

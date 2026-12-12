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
  pricing_offers: string | null; claims_allowed: string | null; claims_restricted: string | null;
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
  rights: Rights; license_note: string | null; notes: string | null; product_id: string | null; created_at: string;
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
  assets: (b: string) => call<Asset[]>(`/api/brands/${b}/assets`),
  upload: (b: string, form: FormData) => call<Asset>(`/api/brands/${b}/assets`, { method: 'POST', body: form }),
  patchAsset: (b: string, id: string, p: Partial<Pick<Asset, 'rights' | 'license_note' | 'notes'>>) =>
    call<Asset>(`/api/brands/${b}/assets/${id}`, json('PATCH', p)),
  deleteAsset: (b: string, id: string) => call<void>(`/api/brands/${b}/assets/${id}`, { method: 'DELETE' }),
  fileUrl: (id: string) => `${API}/api/assets/${id}/file`,
  search: (b: string, q: string) => call<Hit[]>(`/api/brands/${b}/search?q=${encodeURIComponent(q)}`),
  context: (b: string) => call<{ text: string }>(`/api/brands/${b}/context`),
};

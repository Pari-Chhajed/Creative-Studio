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

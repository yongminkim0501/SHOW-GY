const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL || 'http://localhost:7001';
const ADMIN_TOKEN = process.env.NEXT_PUBLIC_ADMIN_TOKEN || '';

export class AdminApiError extends Error {
  status: number;
  body: string;
  constructor(status: number, body: string) {
    super(`Admin API ${status}: ${body.slice(0, 200)}`);
    this.status = status;
    this.body = body;
  }
}

export async function adminFetch<T>(path: string): Promise<T> {
  const url = path.startsWith('http') ? path : `${BACKEND_URL}${path}`;
  const res = await fetch(url, {
    headers: { 'X-Admin-Token': ADMIN_TOKEN },
    cache: 'no-store',
  });
  if (!res.ok) {
    const body = await res.text();
    throw new AdminApiError(res.status, body);
  }
  return res.json();
}

export async function fetchMetricsText(): Promise<string> {
  const url = process.env.NEXT_PUBLIC_BACKEND_METRICS_URL || `${BACKEND_URL}/metrics`;
  const res = await fetch(url, { cache: 'no-store' });
  if (!res.ok) throw new AdminApiError(res.status, await res.text());
  return res.text();
}

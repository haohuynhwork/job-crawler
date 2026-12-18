// Typed client for the FastAPI backend (proxied at /api by Vite in dev).

export type Job = {
  id: string;
  title: string;
  company: string;
  description: string;
  skills: string[];
  city: string | null;
  remote: boolean;
  employment_type: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_negotiable: boolean;
  source_id: string;
  url: string;
  posted_at: string | null;
  first_seen_at: string;
  highlight?: { title?: string[]; description?: string[] };
};

export type Facet = { value: string; count: number };
export type SearchResult = {
  total: number;
  results: Job[];
  facets: { skills: Facet[]; cities: Facet[]; remote: number };
};

export type MatchedJob = Job & { match: number; matched_skills: string[]; missing_skills: string[] };
export type MatchResult = { cv_skills: string[]; results: MatchedJob[] };

export type Run = {
  id: string;
  source_id: string;
  status: "running" | "done" | "failed";
  pending: number;
  pages_fetched: number;
  pages_blocked: number;
  jobs_found: number;
  jobs_new: number;
  errors: number;
  started_at: string;
  finished_at: string | null;
};

export type Source = {
  id: string;
  name: string;
  start_url: string;
  enabled: boolean;
  job_link_pattern: string;
  listing_link_pattern: string | null;
  last_run: Run | null;
};

export type SearchParams = {
  q?: string;
  city?: string;
  skills?: string[];
  remote?: boolean;
  min_salary?: number;
  sort?: "relevance" | "newest" | "salary";
  page?: number;
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {}
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  search(p: SearchParams) {
    const qs = new URLSearchParams();
    if (p.q) qs.set("q", p.q);
    if (p.city) qs.set("city", p.city);
    for (const s of p.skills ?? []) qs.append("skills", s);
    if (p.remote !== undefined) qs.set("remote", String(p.remote));
    if (p.min_salary) qs.set("min_salary", String(p.min_salary));
    if (p.sort) qs.set("sort", p.sort);
    if (p.page) qs.set("page", String(p.page));
    return request<SearchResult>(`/api/jobs?${qs}`);
  },
  job: (id: string) => request<Job & { valid_through: string | null }>(`/api/jobs/${id}`),
  match(input: { text?: string; file?: File }) {
    const fd = new FormData();
    if (input.text) fd.set("text", input.text);
    if (input.file) fd.set("file", input.file);
    return request<MatchResult>("/api/match", { method: "POST", body: fd });
  },
  sources: () => request<Source[]>("/api/sources"),
  runs: () => request<Run[]>("/api/runs"),
  crawl: (id: string) => request<Run>(`/api/sources/${id}/crawl`, { method: "POST" }),
  addSource: (body: Omit<Source, "enabled" | "last_run">) =>
    request<{ id: string }>("/api/sources", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};

// ---- formatting ----

const M = 1_000_000;
export function formatSalary(j: Pick<Job, "salary_min" | "salary_max" | "salary_negotiable">): string | null {
  const m = (v: number) => `${Math.round(v / M)}M`;
  const { salary_min: lo, salary_max: hi } = j;
  if (lo && hi) return lo === hi ? `${m(lo)} ₫` : `${m(lo)}–${m(hi)} ₫`;
  if (hi) return `Up to ${m(hi)} ₫`;
  if (lo) return `From ${m(lo)} ₫`;
  return j.salary_negotiable ? "Negotiable" : null;
}

export function timeAgo(iso: string | null): string | null {
  if (!iso) return null;
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 30) return `${days} days ago`;
  return new Date(iso).toLocaleDateString();
}

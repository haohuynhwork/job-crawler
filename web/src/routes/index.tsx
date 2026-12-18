import { keepPreviousData, queryOptions, useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { ChevronLeft, ChevronRight, Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { z } from "zod";
import { JobCard } from "@/components/job-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api, type SearchParams } from "@/lib/api";
import { cn } from "@/lib/utils";

// All filters live in the URL: shareable, bookmarkable, back-button friendly.
const searchSchema = z.object({
  q: z.string().optional().catch(undefined),
  city: z.string().optional().catch(undefined),
  skills: z.array(z.string()).optional().catch(undefined),
  remote: z.boolean().optional().catch(undefined),
  min_salary: z.number().int().positive().optional().catch(undefined),
  sort: z.enum(["relevance", "newest", "salary"]).optional().catch(undefined),
  page: z.number().int().min(1).optional().catch(undefined),
});

const searchQuery = (p: SearchParams) =>
  queryOptions({ queryKey: ["jobs", p], queryFn: () => api.search(p), placeholderData: keepPreviousData });

export const Route = createFileRoute("/")({
  validateSearch: searchSchema,
  loaderDeps: ({ search }) => search,
  loader: ({ context, deps }) => context.queryClient.ensureQueryData(searchQuery(deps)),
  component: SearchPage,
});

const SALARIES = [
  { label: "Any salary", value: undefined },
  { label: "15M+ ₫", value: 15_000_000 },
  { label: "25M+ ₫", value: 25_000_000 },
  { label: "40M+ ₫", value: 40_000_000 },
  { label: "60M+ ₫", value: 60_000_000 },
];
const SORTS = [
  { label: "Best match", value: "relevance" },
  { label: "Newest", value: "newest" },
  { label: "Highest salary", value: "salary" },
] as const;
const PAGE_SIZE = 20;

function SearchPage() {
  const params = Route.useSearch();
  const navigate = useNavigate({ from: "/" });
  const { data, isFetching, isError, error } = useQuery(searchQuery(params));
  const set = (patch: Partial<SearchParams>) =>
    navigate({ search: (prev) => ({ ...prev, page: undefined, ...patch }), replace: true });

  // debounce the text box into the URL
  const [text, setText] = useState(params.q ?? "");
  useEffect(() => setText(params.q ?? ""), [params.q]);
  useEffect(() => {
    if (text === (params.q ?? "")) return;
    const t = setTimeout(() => set({ q: text || undefined }), 300);
    return () => clearTimeout(t);
  }, [text]); // eslint-disable-line react-hooks/exhaustive-deps

  const skills = params.skills ?? [];
  const toggleSkill = (s: string) => {
    const next = skills.includes(s) ? skills.filter((x) => x !== s) : [...skills, s];
    set({ skills: next.length ? next : undefined });
  };
  const pages = data ? Math.ceil(data.total / PAGE_SIZE) : 0;
  const page = params.page ?? 1;
  const active = Boolean(params.city || skills.length || params.remote !== undefined || params.min_salary);

  return (
    <div>
      <h1 className="font-serif text-4xl tracking-tight sm:text-5xl">
        Find your next <em className="text-primary">job</em>
      </h1>
      <p className="mt-2 text-muted-foreground">
        Search crawled job posts — accents optional: “ky su” finds “kỹ sư”.
      </p>

      <div className="relative mt-6">
        <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Title, skill or company — e.g. golang, kỹ sư java, React"
          className="h-12 pl-10 text-base"
          autoFocus
          aria-label="Search jobs"
        />
      </div>

      <div className="mt-6 grid gap-8 lg:grid-cols-[240px_1fr]">
        {/* ---- filters ---- */}
        <aside className="space-y-6">
          <Filter title="City">
            {data?.facets.cities.map((c) => (
              <FacetButton
                key={c.value}
                active={params.city === c.value}
                onClick={() => set({ city: params.city === c.value ? undefined : c.value })}
                label={c.value}
                count={c.count}
              />
            ))}
            <FacetButton
              active={params.remote === true}
              onClick={() => set({ remote: params.remote ? undefined : true })}
              label="Remote"
              count={data?.facets.remote ?? 0}
            />
          </Filter>

          <Filter title="Salary">
            {SALARIES.map((s) => (
              <FacetButton
                key={s.label}
                active={params.min_salary === s.value}
                onClick={() => set({ min_salary: s.value })}
                label={s.label}
              />
            ))}
          </Filter>

          <Filter title="Skills">
            <div className="flex flex-wrap gap-1.5">
              {data?.facets.skills.map((s) => (
                <button key={s.value} type="button" onClick={() => toggleSkill(s.value)}>
                  <Badge
                    variant={skills.includes(s.value) ? "default" : "outline"}
                    className="cursor-pointer font-normal"
                  >
                    {s.value} <span className="opacity-60">{s.count}</span>
                  </Badge>
                </button>
              ))}
            </div>
          </Filter>

          {active && (
            <Button
              variant="ghost"
              size="sm"
              className="-ml-2"
              onClick={() => navigate({ search: { q: params.q }, replace: true })}
            >
              <X /> Clear filters
            </Button>
          )}
        </aside>

        {/* ---- results ---- */}
        <section aria-busy={isFetching}>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-muted-foreground">
              {data ? `${data.total} job${data.total === 1 ? "" : "s"}` : "Searching…"}
            </p>
            <div className="flex gap-1">
              {SORTS.map((s) => (
                <Button
                  key={s.value}
                  size="sm"
                  variant={(params.sort ?? "relevance") === s.value ? "secondary" : "ghost"}
                  onClick={() => set({ sort: s.value === "relevance" ? undefined : s.value })}
                >
                  {s.label}
                </Button>
              ))}
            </div>
          </div>

          {isError ? (
            <div className="rounded-lg border border-destructive/40 p-6 text-sm">
              Search is unavailable: {String((error as Error).message)}. Is the API running (
              <code>make api</code>)?
            </div>
          ) : !data ? (
            <div className="space-y-3">
              {Array.from({ length: 4 }, (_, i) => (
                <Skeleton key={i} className="h-32 w-full" />
              ))}
            </div>
          ) : data.results.length === 0 ? (
            <div className="rounded-lg border border-dashed p-10 text-center text-muted-foreground">
              No jobs match. Try fewer filters — or crawl a source on the{" "}
              <Link to="/sources" className="text-primary underline">
                Sources
              </Link>{" "}
              page.
            </div>
          ) : (
            <div className={cn("space-y-3 transition-opacity", isFetching && "opacity-60")}>
              {data.results.map((j) => (
                <JobCard key={j.id} job={j} highlightSkills={skills} />
              ))}
            </div>
          )}

          {pages > 1 && (
            <div className="mt-6 flex items-center justify-center gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => navigate({ search: (p) => ({ ...p, page: page - 1 }) })}
              >
                <ChevronLeft /> Prev
              </Button>
              <span className="text-sm text-muted-foreground">
                Page {page} of {pages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= pages}
                onClick={() => navigate({ search: (p) => ({ ...p, page: page + 1 }) })}
              >
                Next <ChevronRight />
              </Button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function Filter({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">{title}</h2>
      <div className="flex flex-col items-start gap-0.5">{children}</div>
    </div>
  );
}

function FacetButton({
  active,
  onClick,
  label,
  count,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
  count?: number;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "flex w-full items-center justify-between rounded-md px-2 py-1 text-left text-sm transition-colors hover:bg-accent",
        active && "bg-accent font-medium text-primary",
      )}
    >
      {label}
      {count !== undefined && <span className="text-xs text-muted-foreground">{count}</span>}
    </button>
  );
}

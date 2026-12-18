import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { CheckCircle2, Globe, Loader2, Play, Plus, ShieldAlert, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, type Run, type Source, timeAgo } from "@/lib/api";

// Poll every second while any crawl is running, otherwise not at all.
const sourcesQuery = queryOptions({
  queryKey: ["sources"],
  queryFn: api.sources,
  refetchInterval: (q) => (q.state.data?.some((s) => s.last_run?.status === "running") ? 1000 : false),
});

export const Route = createFileRoute("/sources")({
  loader: ({ context }) => context.queryClient.ensureQueryData(sourcesQuery),
  component: SourcesPage,
});

function SourcesPage() {
  const { data: sources = [] } = useQuery(sourcesQuery);
  const [adding, setAdding] = useState(false);

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-4xl tracking-tight sm:text-5xl">Sources</h1>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            Sites the crawler visits. It reads schema.org <code>JobPosting</code> data, follows only links
            matching your patterns, honours robots.txt and waits between requests to each host.
          </p>
        </div>
        <Button variant="outline" onClick={() => setAdding((a) => !a)}>
          <Plus /> Add source
        </Button>
      </div>

      {adding && <AddSource onDone={() => setAdding(false)} />}

      <div className="mt-8 grid gap-4 md:grid-cols-2">
        {sources.map((s) => (
          <SourceCard key={s.id} source={s} />
        ))}
      </div>
    </div>
  );
}

function SourceCard({ source }: { source: Source }) {
  const qc = useQueryClient();
  const crawl = useMutation({
    mutationFn: () => api.crawl(source.id),
    onSettled: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });
  const run = source.last_run;
  const running = run?.status === "running";

  return (
    <Card>
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <CardTitle className="font-serif text-xl font-normal">{source.name}</CardTitle>
            <CardDescription className="mt-1 flex items-center gap-1 truncate">
              <Globe className="size-3.5 shrink-0" />
              <a href={source.start_url} target="_blank" rel="noreferrer" className="truncate hover:underline">
                {source.start_url}
              </a>
            </CardDescription>
          </div>
          <Button size="sm" onClick={() => crawl.mutate()} disabled={running || crawl.isPending}>
            {running || crawl.isPending ? <Loader2 className="animate-spin" /> : <Play />}
            {running ? "Crawling…" : "Crawl now"}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="grid gap-1 font-mono text-xs text-muted-foreground">
          <span>jobs: {source.job_link_pattern}</span>
          {source.listing_link_pattern && <span>pages: {source.listing_link_pattern}</span>}
        </div>
        {crawl.isError && <p className="text-destructive">{(crawl.error as Error).message}</p>}
        {run ? <RunStats run={run} /> : <p className="text-muted-foreground">Never crawled.</p>}
      </CardContent>
    </Card>
  );
}

function RunStats({ run }: { run: Run }) {
  const stats = [
    ["pages", run.pages_fetched],
    ["jobs found", run.jobs_found],
    ["new", run.jobs_new],
    ["queued", run.pending],
  ] as const;
  return (
    <div className="rounded-md bg-muted/60 p-3">
      <div className="mb-2 flex items-center gap-2">
        {run.status === "running" ? (
          <Badge variant="secondary" className="gap-1">
            <Loader2 className="size-3 animate-spin" /> running
          </Badge>
        ) : (
          <Badge variant="secondary" className="gap-1">
            <CheckCircle2 className="size-3 text-success" /> {run.status}
          </Badge>
        )}
        <span className="text-xs text-muted-foreground">
          started {timeAgo(run.started_at)}
          {run.finished_at &&
            ` · took ${Math.max(1, Math.round((+new Date(run.finished_at) - +new Date(run.started_at)) / 1000))}s`}
        </span>
      </div>
      <div className="grid grid-cols-4 gap-2 text-center">
        {stats.map(([label, n]) => (
          <div key={label}>
            <div className="font-serif text-xl tabular-nums">{n}</div>
            <div className="text-xs text-muted-foreground">{label}</div>
          </div>
        ))}
      </div>
      {(run.pages_blocked > 0 || run.errors > 0) && (
        <div className="mt-2 flex gap-3 text-xs">
          {run.pages_blocked > 0 && (
            <span className="inline-flex items-center gap-1 text-muted-foreground">
              <ShieldAlert className="size-3.5" /> {run.pages_blocked} blocked by robots.txt
            </span>
          )}
          {run.errors > 0 && (
            <span className="inline-flex items-center gap-1 text-destructive">
              <TriangleAlert className="size-3.5" /> {run.errors} errors
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function AddSource({ onDone }: { onDone: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    id: "",
    name: "",
    start_url: "",
    job_link_pattern: "",
    listing_link_pattern: "",
  });
  const add = useMutation({
    mutationFn: () => api.addSource({ ...form, listing_link_pattern: form.listing_link_pattern || null }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sources"] });
      onDone();
    },
  });
  const field = (key: keyof typeof form, label: string, placeholder: string, hint?: string) => (
    <div className="space-y-1.5">
      <Label htmlFor={key}>{label}</Label>
      <Input
        id={key}
        value={form[key]}
        placeholder={placeholder}
        onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
        className={key.endsWith("pattern") ? "font-mono text-sm" : undefined}
      />
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );

  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle className="font-serif text-xl font-normal">New source</CardTitle>
        <CardDescription>
          Only add sites whose terms allow crawling. The crawler checks robots.txt before every page.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="grid gap-4 md:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate();
          }}
        >
          {field("id", "ID", "my-board", "lowercase slug")}
          {field("name", "Name", "My job board")}
          {field("start_url", "Start URL", "https://example.com/jobs")}
          {field("job_link_pattern", "Job link pattern", String.raw`/jobs/\d+`, "regex on the URL path of job pages")}
          {field(
            "listing_link_pattern",
            "Next-page pattern (optional)",
            String.raw`/jobs\?page=\d+`,
            "regex on the URL path of more listing pages",
          )}
          <div className="flex items-end justify-end gap-2">
            {add.isError && <p className="mr-auto text-sm text-destructive">{(add.error as Error).message}</p>}
            <Button type="button" variant="ghost" onClick={onDone}>
              Cancel
            </Button>
            <Button type="submit" disabled={add.isPending}>
              Save source
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

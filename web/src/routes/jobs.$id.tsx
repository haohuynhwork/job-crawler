import { queryOptions, useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { JobMeta } from "@/components/job-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, api, formatSalary, timeAgo } from "@/lib/api";

const jobQuery = (id: string) => queryOptions({ queryKey: ["job", id], queryFn: () => api.job(id) });

export const Route = createFileRoute("/jobs/$id")({
  loader: ({ context, params }) => context.queryClient.ensureQueryData(jobQuery(params.id)),
  component: JobPage,
  errorComponent: ({ error }) => (
    <div className="py-20 text-center">
      <h1 className="font-serif text-3xl">
        {error instanceof ApiError && error.status === 404 ? "Job not found" : "Couldn’t load this job"}
      </h1>
      <Button className="mt-6" asChild>
        <Link to="/">Back to search</Link>
      </Button>
    </div>
  ),
});

function JobPage() {
  const { id } = Route.useParams();
  const { data: job } = useSuspenseQuery(jobQuery(id));
  const salary = formatSalary(job);

  return (
    <article className="grid gap-8 lg:grid-cols-[1fr_300px]">
      <div>
        <Button variant="ghost" size="sm" className="-ml-3 mb-4" onClick={() => history.back()}>
          <ArrowLeft /> Back
        </Button>
        <h1 className="font-serif text-3xl tracking-tight sm:text-4xl">{job.title}</h1>
        <JobMeta job={job} className="mt-3" />
        <div className="mt-4 flex flex-wrap gap-1.5">
          {job.skills.map((s) => (
            <Link key={s} to="/" search={{ skills: [s] }}>
              <Badge variant="secondary" className="font-normal hover:bg-accent">
                {s}
              </Badge>
            </Link>
          ))}
        </div>
        <div className="mt-8 whitespace-pre-line leading-relaxed">{job.description}</div>
      </div>

      <aside>
        <Card className="lg:sticky lg:top-20">
          <CardHeader>
            <CardTitle className="font-serif text-xl font-normal">{job.company}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <Row label="Salary" value={salary ?? "Not listed"} />
            <Row label="Location" value={job.remote ? "Remote" : (job.city ?? "—")} />
            <Row label="Type" value={job.employment_type?.replace("_", " ").toLowerCase() ?? "—"} />
            <Row label="Posted" value={timeAgo(job.posted_at) ?? "—"} />
            {job.valid_through && <Row label="Apply by" value={new Date(job.valid_through).toLocaleDateString()} />}
            <Row label="Source" value={job.source_id} />
            <Button className="mt-2 w-full" asChild>
              <a href={job.url} target="_blank" rel="noreferrer noopener">
                View original post <ExternalLink />
              </a>
            </Button>
          </CardContent>
        </Card>
      </aside>
    </article>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4">
      <span className="text-muted-foreground">{label}</span>
      <span className="text-right font-medium first-letter:uppercase">{value}</span>
    </div>
  );
}

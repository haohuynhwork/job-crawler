import { Link } from "@tanstack/react-router";
import { Banknote, Building2, Clock, MapPin, Wifi } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { formatSalary, type Job, timeAgo } from "@/lib/api";
import { cn } from "@/lib/utils";

const ENTITIES: Record<string, string> = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#x27;": "'", "&#x2F;": "/" };
const decode = (s: string) => s.replace(/&(amp|lt|gt|quot|#x27|#x2F);/g, (e) => ENTITIES[e] ?? e);

/** OpenSearch highlights are HTML-escaped text + our <mark> tags (encoder: html).
 *  Split on the marks and render everything as React text — never as HTML. */
function Highlighted({ html, fallback }: { html?: string; fallback: string }) {
  if (!html) return <>{fallback}</>;
  const parts = html.split(/(<mark>.*?<\/mark>)/g);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("<mark>") ? <mark key={i}>{decode(p.slice(6, -7))}</mark> : <span key={i}>{decode(p)}</span>,
      )}
    </>
  );
}

export function JobMeta({ job, className }: { job: Job; className?: string }) {
  const salary = formatSalary(job);
  return (
    <div className={cn("flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground", className)}>
      <span className="inline-flex items-center gap-1">
        <Building2 className="size-3.5" /> {job.company}
      </span>
      {job.remote ? (
        <span className="inline-flex items-center gap-1">
          <Wifi className="size-3.5" /> Remote
        </span>
      ) : job.city ? (
        <span className="inline-flex items-center gap-1">
          <MapPin className="size-3.5" /> {job.city}
        </span>
      ) : null}
      {salary && (
        <span className="inline-flex items-center gap-1 font-medium text-foreground">
          <Banknote className="size-3.5 text-success" /> {salary}
        </span>
      )}
      {job.posted_at && (
        <span className="inline-flex items-center gap-1">
          <Clock className="size-3.5" /> {timeAgo(job.posted_at)}
        </span>
      )}
    </div>
  );
}

export function JobCard({
  job,
  highlightSkills = [],
  aside,
}: {
  job: Job;
  highlightSkills?: string[];
  aside?: React.ReactNode;
}) {
  return (
    <Link
      to="/jobs/$id"
      params={{ id: job.id }}
      className="group block rounded-lg border bg-card p-4 transition-colors hover:border-primary/50 hover:bg-accent/30"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h3 className="font-serif text-lg leading-snug group-hover:text-primary">
            <Highlighted html={job.highlight?.title?.[0]} fallback={job.title} />
          </h3>
          <JobMeta job={job} className="mt-1" />
        </div>
        {aside}
      </div>
      {job.highlight?.description?.[0] && (
        <p className="mt-3 line-clamp-2 text-sm text-muted-foreground">
          …<Highlighted html={job.highlight.description[0]} fallback="" />…
        </p>
      )}
      <div className="mt-3 flex flex-wrap gap-1.5">
        {job.skills.map((s) => (
          <Badge
            key={s}
            variant={highlightSkills.includes(s) ? "default" : "secondary"}
            className="font-normal"
          >
            {s}
          </Badge>
        ))}
      </div>
    </Link>
  );
}

import { useMutation } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { FileText, Loader2, Sparkles, Upload, X } from "lucide-react";
import { useRef, useState } from "react";
import { JobCard } from "@/components/job-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/match")({ component: MatchPage });

const EXAMPLE = `Backend engineer, 4 years.
Go, Kafka and PostgreSQL in production; Docker and Kubernetes on AWS.
Some Python and FastAPI for internal tools.`;

function MatchPage() {
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const m = useMutation({ mutationFn: api.match });

  return (
    <div>
      <h1 className="font-serif text-4xl tracking-tight sm:text-5xl">
        Match my <em className="text-primary">CV</em>
      </h1>
      <p className="mt-2 text-muted-foreground">
        Paste your CV or upload a PDF. Jobs are ranked by skill overlap and text similarity. Nothing is
        stored.
      </p>

      <form
        className="mt-6 space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          m.mutate({ text, file: file ?? undefined });
        }}
      >
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Paste your CV text here…"
          className="min-h-40"
          aria-label="CV text"
        />
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={input}
            type="file"
            accept=".pdf,.txt,application/pdf,text/plain"
            className="hidden"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          {file ? (
            <Badge variant="secondary" className="gap-1.5 py-1 font-normal">
              <FileText className="size-3.5" /> {file.name}
              <button type="button" aria-label="Remove file" onClick={() => setFile(null)}>
                <X className="size-3.5" />
              </button>
            </Badge>
          ) : (
            <Button type="button" variant="outline" onClick={() => input.current?.click()}>
              <Upload /> Upload PDF
            </Button>
          )}
          <Button type="button" variant="ghost" onClick={() => setText(EXAMPLE)}>
            Try an example
          </Button>
          <Button type="submit" className="ml-auto" disabled={m.isPending || (!text.trim() && !file)}>
            {m.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />} Find matching jobs
          </Button>
        </div>
      </form>

      {m.isError && (
        <p className="mt-4 rounded-md border border-destructive/40 p-3 text-sm">{(m.error as Error).message}</p>
      )}

      {m.data && (
        <section className="mt-10">
          <div className="mb-4 flex flex-wrap items-center gap-1.5 text-sm">
            <span className="mr-1 text-muted-foreground">Skills found in your CV:</span>
            {m.data.cv_skills.length ? (
              m.data.cv_skills.map((s) => (
                <Badge key={s} className="font-normal">
                  {s}
                </Badge>
              ))
            ) : (
              <span className="text-muted-foreground">none recognised — try listing them explicitly</span>
            )}
          </div>
          {m.data.results.length === 0 ? (
            <p className="rounded-lg border border-dashed p-10 text-center text-muted-foreground">
              No matching jobs yet.
            </p>
          ) : (
            <div className="space-y-3">
              {m.data.results.map((j) => (
                <JobCard
                  key={j.id}
                  job={j}
                  highlightSkills={j.matched_skills}
                  aside={<MatchScore value={j.match} missing={j.missing_skills} />}
                />
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function MatchScore({ value, missing }: { value: number; missing: string[] }) {
  return (
    <div className="shrink-0 text-right" title={missing.length ? `To learn: ${missing.join(", ")}` : undefined}>
      <div
        className={cn(
          "font-serif text-2xl",
          value >= 70 ? "text-success" : value >= 40 ? "text-primary" : "text-muted-foreground",
        )}
      >
        {value}%
      </div>
      <div className="text-xs text-muted-foreground">match</div>
    </div>
  );
}

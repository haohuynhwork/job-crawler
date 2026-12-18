import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Link, Outlet } from "@tanstack/react-router";
import { Briefcase, Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: Layout,
});

function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try {
      localStorage.setItem("theme", dark ? "dark" : "light");
    } catch {}
  }, [dark]);
  return (
    <Button variant="ghost" size="icon" aria-label="Toggle dark mode" onClick={() => setDark((d) => !d)}>
      {dark ? <Sun /> : <Moon />}
    </Button>
  );
}

const nav = [
  { to: "/", label: "Jobs" },
  { to: "/match", label: "Match my CV" },
  { to: "/sources", label: "Sources" },
] as const;

function Layout() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 border-b bg-background/85 backdrop-blur">
        <nav className="mx-auto flex h-14 max-w-6xl items-center gap-1 px-4">
          <Link to="/" className="mr-auto flex items-center gap-2 font-serif text-xl">
            <Briefcase className="size-5 text-primary" /> Job Crawler
          </Link>
          {nav.map((n) => (
            <Button key={n.to} variant="ghost" size="sm" asChild>
              <Link
                to={n.to}
                activeOptions={{ exact: n.to === "/", includeSearch: false }}
                activeProps={{ className: "text-primary" }}
              >
                {n.label}
              </Link>
            </Button>
          ))}
          <ThemeToggle />
        </nav>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <footer className="border-t py-6 text-center text-sm text-muted-foreground">
        Crawls schema.org JobPosting data · respects robots.txt · FastAPI + RabbitMQ + OpenSearch
      </footer>
    </div>
  );
}

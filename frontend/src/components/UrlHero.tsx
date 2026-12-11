import { useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Globe,
  Loader2,
  Sparkles,
} from "lucide-react";
import type { AnalyzeProgressEvent } from "../types/brand";

interface UrlHeroProps {
  onAnalyze: (url: string) => void;
  isAnalyzing: boolean;
  progress: AnalyzeProgressEvent | null;
  error: string | null;
  hasProfile: boolean;
}

const STAGES: { key: AnalyzeProgressEvent["stage"]; label: string }[] = [
  { key: "scraping", label: "Scraping site, logo, colors & fonts" },
  { key: "analyzing", label: "Extracting brand identity & offerings" },
  { key: "competitors", label: "Discovering market competitors" },
];

const QUICK_EXAMPLES = ["canva.com", "stripe.com", "notion.so", "linear.app"];

export function UrlHero({
  onAnalyze,
  isAnalyzing,
  progress,
  error,
  hasProfile,
}: UrlHeroProps) {
  const [url, setUrl] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim() || isAnalyzing) return;
    onAnalyze(url.trim());
  };

  const handleQuickTry = (domain: string) => {
    if (isAnalyzing) return;
    setUrl(domain);
    onAnalyze(domain);
  };

  const activeStageIndex = progress
    ? STAGES.findIndex((s) => s.key === progress.stage)
    : -1;

  return (
    <section
      className={`relative overflow-hidden transition-all ${
        hasProfile ? "pb-6 pt-6" : "py-14 sm:py-20"
      }`}
    >
      <div className="mx-auto max-w-4xl text-center">
        {!hasProfile && (
          <>
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3.5 py-1.5 text-xs font-semibold text-indigo-300">
              <Sparkles className="h-3.5 w-3.5" />
              Live Website Intelligence + AI Brand Post Studio
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
              Extract any brand&apos;s DNA &amp; create{" "}
              <span className="bg-gradient-to-r from-indigo-400 via-sky-300 to-emerald-300 bg-clip-text text-transparent">
                on-brand social posts
              </span>
            </h1>
            <p className="mx-auto mt-4 max-w-2xl text-sm leading-relaxed text-slate-400 sm:text-base">
              Enter any business website URL. We dynamically inspect live DOM styles, logos,
              color palettes, typography, offerings, audience, and competitors — then turn prompts
              into ready-to-download social media graphics.
            </p>
          </>
        )}

        <form
          onSubmit={handleSubmit}
          className={`mx-auto ${hasProfile ? "max-w-3xl" : "mt-8 max-w-2xl"}`}
        >
          <div className="flex flex-col gap-2.5 rounded-2xl border border-slate-800 bg-slate-900/90 p-2 shadow-2xl shadow-indigo-950/20 sm:flex-row sm:items-center">
            <div className="flex flex-1 items-center gap-2.5 px-3">
              <Globe className="h-5 w-5 shrink-0 text-slate-400" />
              <input
                type="text"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="Enter business website URL (e.g. stripe.com, linear.app, notion.so)"
                disabled={isAnalyzing}
                className="w-full bg-transparent py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none sm:text-base"
              />
            </div>
            <button
              type="submit"
              disabled={isAnalyzing || !url.trim()}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-600/25 transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isAnalyzing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  Analyze Brand
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </div>

          {!hasProfile && !isAnalyzing && (
            <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-xs text-slate-400">
              <span>Try an example:</span>
              {QUICK_EXAMPLES.map((domain) => (
                <button
                  key={domain}
                  type="button"
                  onClick={() => handleQuickTry(domain)}
                  className="rounded-full border border-slate-800 bg-slate-900/90 px-3 py-1 font-medium text-slate-300 transition hover:border-indigo-500/50 hover:bg-slate-800 hover:text-white"
                >
                  {domain}
                </button>
              ))}
            </div>
          )}
        </form>

        {isAnalyzing && (
          <div className="mx-auto mt-6 max-w-2xl rounded-2xl border border-slate-800 bg-slate-900/80 p-4 text-left">
            <div className="space-y-2.5">
              {STAGES.map((stage, idx) => {
                const isDone = activeStageIndex > idx;
                const isCurrent = activeStageIndex === idx;
                return (
                  <div key={stage.key} className="flex items-center gap-3 text-sm">
                    {isDone ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                    ) : isCurrent ? (
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin text-indigo-400" />
                    ) : (
                      <div className="h-4 w-4 shrink-0 rounded-full border border-slate-700" />
                    )}
                    <span
                      className={
                        isCurrent
                          ? "font-medium text-white"
                          : isDone
                          ? "text-emerald-300"
                          : "text-slate-500"
                      }
                    >
                      {isCurrent && progress?.message ? progress.message : stage.label}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {error && (
          <div className="mx-auto mt-5 flex max-w-2xl items-start gap-3 rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-left text-sm text-rose-200">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <div>
              <p className="font-semibold text-rose-100">Analysis Error</p>
              <p className="mt-0.5 text-rose-200/90">{error}</p>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

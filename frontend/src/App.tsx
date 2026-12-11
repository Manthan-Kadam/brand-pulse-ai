import { useEffect, useState } from "react";
import { KeyRound, Layers3, Settings2, Sparkles } from "lucide-react";
import { analyzeBrandStream, fetchHealth } from "./api/client";
import { ApiSettingsModal } from "./components/ApiSettingsModal";
import { BrandDashboard } from "./components/BrandDashboard";
import { PostStudio } from "./components/PostStudio";
import { UrlHero } from "./components/UrlHero";
import type {
  AnalyzeProgressEvent,
  ApiSettingsConfig,
  BrandProfile,
  HealthStatus,
} from "./types/brand";

export function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [apiConfig, setApiConfig] = useState<ApiSettingsConfig>(() => {
    try {
      const saved = sessionStorage.getItem("brandpulse_api_config");
      if (saved) return JSON.parse(saved);
    } catch {
      // ignore storage errors
    }
    return { provider: "auto", apiKey: "" };
  });

  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [progress, setProgress] = useState<AnalyzeProgressEvent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [profile, setProfile] = useState<BrandProfile | null>(null);
  const [activeTab, setActiveTab] = useState<"dashboard" | "studio">("dashboard");

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const handleSaveConfig = (next: ApiSettingsConfig) => {
    setApiConfig(next);
    try {
      sessionStorage.setItem("brandpulse_api_config", JSON.stringify(next));
    } catch {
      // ignore
    }
  };

  const handleAnalyze = async (url: string) => {
    setIsAnalyzing(true);
    setError(null);
    setProgress({ stage: "scraping", message: "Connecting to website..." });

    try {
      const result = await analyzeBrandStream(url, apiConfig, (ev) => {
        setProgress(ev);
      });
      setProfile(result);
      setActiveTab("dashboard");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to analyze website.";
      setError(msg);
    } finally {
      setIsAnalyzing(false);
    }
  };

  const hasKeyAvailable = Boolean(health?.ai_configured || apiConfig.apiKey.trim());

  return (
    <div className="min-h-screen bg-slate-950 bg-grid-subtle text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-slate-950/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-lg shadow-indigo-600/20">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <span className="text-base font-bold tracking-tight text-white">
                BrandPulse <span className="text-indigo-400">AI</span>
              </span>
              <p className="hidden text-[11px] text-slate-400 sm:block">
                Dynamic Brand Intelligence &amp; Post Studio
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {profile && (
              <div className="hidden items-center rounded-xl border border-slate-800 bg-slate-900 p-1 sm:flex">
                <button
                  type="button"
                  onClick={() => setActiveTab("dashboard")}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    activeTab === "dashboard"
                      ? "bg-indigo-600 text-white"
                      : "text-slate-400 hover:text-white"
                  }`}
                >
                  Brand Dashboard
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab("studio")}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    activeTab === "studio"
                      ? "bg-indigo-600 text-white"
                      : "text-slate-400 hover:text-white"
                  }`}
                >
                  AI Post Studio
                </button>
              </div>
            )}

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              title="AI Provider Settings"
              className={`inline-flex items-center gap-2 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                hasKeyAvailable
                  ? "border-slate-800/80 bg-slate-900/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                  : "border-amber-500/40 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20"
              }`}
            >
              {hasKeyAvailable ? (
                <Settings2 className="h-3.5 w-3.5" />
              ) : (
                <KeyRound className="h-3.5 w-3.5" />
              )}
              <span className="hidden sm:inline">
                {hasKeyAvailable ? "Settings" : "Configure AI Key"}
              </span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
        <UrlHero
          onAnalyze={handleAnalyze}
          isAnalyzing={isAnalyzing}
          progress={progress}
          error={error}
          hasProfile={Boolean(profile)}
        />

        {profile ? (
          <div className="space-y-8">
            {/* Mobile Tab Switcher */}
            <div className="flex items-center justify-center gap-2 sm:hidden">
              <button
                type="button"
                onClick={() => setActiveTab("dashboard")}
                className={`flex-1 rounded-xl border px-3 py-2 text-xs font-semibold ${
                  activeTab === "dashboard"
                    ? "border-indigo-500 bg-indigo-600 text-white"
                    : "border-slate-800 bg-slate-900 text-slate-300"
                }`}
              >
                Brand Dashboard
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("studio")}
                className={`flex-1 rounded-xl border px-3 py-2 text-xs font-semibold ${
                  activeTab === "studio"
                    ? "border-indigo-500 bg-indigo-600 text-white"
                    : "border-slate-800 bg-slate-900 text-slate-300"
                }`}
              >
                AI Post Studio
              </button>
            </div>

            {activeTab === "dashboard" ? (
              <BrandDashboard
                profile={profile}
                onUpdateProfile={setProfile}
                onOpenStudio={() => setActiveTab("studio")}
              />
            ) : (
              <PostStudio profile={profile} apiConfig={apiConfig} />
            )}
          </div>
        ) : (
          !isAnalyzing && (
            <div className="mx-auto mt-4 grid max-w-4xl grid-cols-1 gap-4 sm:grid-cols-3">
              {[
                {
                  title: "Real DOM & Style Extraction",
                  desc: "Inspects live computed CSS colors, typography, and header logos via headless Chromium.",
                },
                {
                  title: "AI Brand & Competitor Intel",
                  desc: "Synthesizes products, audience, visual theme, and live market competitors automatically.",
                },
                {
                  title: "Pixel-Crisp Social Graphics",
                  desc: "Chat to generate brand-aligned posts embedding your actual logo, fonts, and palette.",
                },
              ].map((feat) => (
                <div
                  key={feat.title}
                  className="rounded-2xl border border-slate-800/90 bg-slate-900/50 p-4"
                >
                  <Layers3 className="h-4 w-4 text-indigo-400" />
                  <h3 className="mt-2.5 text-sm font-semibold text-white">{feat.title}</h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">{feat.desc}</p>
                </div>
              ))}
            </div>
          )
        )}
      </main>

      <ApiSettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        config={apiConfig}
        onSave={handleSaveConfig}
        health={health}
      />
    </div>
  );
}

export default App;

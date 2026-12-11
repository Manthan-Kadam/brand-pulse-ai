import { useState } from "react";
import { KeyRound, ShieldCheck, X } from "lucide-react";
import type { ApiSettingsConfig, HealthStatus } from "../types/brand";

interface ApiSettingsModalProps {
  open: boolean;
  onClose: () => void;
  config: ApiSettingsConfig;
  onSave: (next: ApiSettingsConfig) => void;
  health: HealthStatus | null;
}

export function ApiSettingsModal({
  open,
  onClose,
  config,
  onSave,
  health,
}: ApiSettingsModalProps) {
  const [provider, setProvider] = useState<ApiSettingsConfig["provider"]>(config.provider);
  const [apiKey, setApiKey] = useState(config.apiKey);
  const [cfAccountId, setCfAccountId] = useState(config.cfAccountId || "");
  const [cfApiToken, setCfApiToken] = useState(config.cfApiToken || "");

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSave({
      provider,
      apiKey: apiKey.trim(),
      cfAccountId: cfAccountId.trim(),
      cfApiToken: cfApiToken.trim(),
    });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/15 text-indigo-400">
              <KeyRound className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white">AI Provider Settings</h2>
              <p className="text-xs text-slate-400">Free Gemini + Cloudflare FLUX.1 supported</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-1.5 rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
          <div className="flex items-center gap-2 font-medium text-slate-200">
            <ShieldCheck
              className={`h-4 w-4 ${
                health?.ai_configured ? "text-emerald-400" : "text-amber-400"
              }`}
            />
            {health?.ai_configured
              ? `Text LLM active (${health.active_provider?.toUpperCase()})`
              : "No server LLM key detected in backend/.env"}
          </div>
          <div className="flex items-center gap-2 font-medium text-slate-300">
            <ShieldCheck
              className={`h-4 w-4 ${
                health?.cf_image_configured ? "text-emerald-400" : "text-slate-500"
              }`}
            />
            {health?.cf_image_configured
              ? "Cloudflare FLUX.1 [schnell] image gen active"
              : "Cloudflare FLUX.1 optional (uses CSS canvas if unset)"}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Text &amp; Brand Intelligence Provider
            </label>
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value as ApiSettingsConfig["provider"])}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            >
              <option value="auto">Auto-detect</option>
              <option value="gemini">Google Gemini (Free Tier)</option>
              <option value="cloudflare">Cloudflare Workers AI (Free Llama 3.3)</option>
              <option value="openai">OpenAI</option>
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Session Gemini / OpenAI API Key (Optional override)
            </label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="AIza... or sk-..."
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="border-t border-slate-800 pt-3">
            <p className="mb-2 text-xs font-semibold text-indigo-300">
              Cloudflare Workers AI · FLUX.1 [schnell] (Optional Free Images)
            </p>
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Cloudflare Account ID
                </label>
                <input
                  type="text"
                  value={cfAccountId}
                  onChange={(e) => setCfAccountId(e.target.value)}
                  placeholder="32-character Cloudflare Account ID"
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600 focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Cloudflare API Token (Workers AI Read/Run)
                </label>
                <input
                  type="password"
                  value={cfApiToken}
                  onChange={(e) => setCfApiToken(e.target.value)}
                  placeholder="Cloudflare Bearer Token"
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600 focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-700 px-4 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500"
            >
              Save Settings
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

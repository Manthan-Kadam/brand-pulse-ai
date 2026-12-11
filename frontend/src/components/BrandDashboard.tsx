import { useEffect, useState } from "react";
import {
  Check,
  Copy,
  ExternalLink,
  Layers,
  Palette,
  Pencil,
  Sparkles,
  Swords,
  Type,
  Users,
  Wand2,
} from "lucide-react";
import type { BrandProfile } from "../types/brand";

interface BrandDashboardProps {
  profile: BrandProfile;
  onUpdateProfile: (next: BrandProfile) => void;
  onOpenStudio: () => void;
}

export function BrandDashboard({
  profile,
  onUpdateProfile,
  onOpenStudio,
}: BrandDashboardProps) {
  const [copiedHex, setCopiedHex] = useState<string | null>(null);
  const [editingDesc, setEditingDesc] = useState(false);
  const [descDraft, setDescDraft] = useState(profile.business_description);

  const originalLogoBg =
    profile.logo.background_hint ||
    profile.brand_colors.find((c) => c.role.toLowerCase() === "background")?.hex ||
    (profile.visual_theme.is_dark_mode_brand ? "#020617" : "#FFFFFF");

  useEffect(() => {
    setDescDraft(profile.business_description);
    setEditingDesc(false);
  }, [profile.id, profile.business_description]);

  // Dynamically load any Google Fonts detected on the target website
  useEffect(() => {
    const links: HTMLLinkElement[] = [];
    for (const href of profile.typography.google_fonts_urls) {
      if (!href.startsWith("https://fonts.googleapis.com")) continue;
      const el = document.createElement("link");
      el.rel = "stylesheet";
      el.href = href;
      document.head.appendChild(el);
      links.push(el);
    }
    return () => {
      links.forEach((l) => l.remove());
    };
  }, [profile.typography.google_fonts_urls]);

  const copyHex = async (hex: string) => {
    try {
      await navigator.clipboard.writeText(hex);
      setCopiedHex(hex);
      setTimeout(() => setCopiedHex(null), 1500);
    } catch {
      // ignore clipboard errors
    }
  };

  const saveDescription = () => {
    onUpdateProfile({
      ...profile,
      business_description: descDraft.trim() || profile.business_description,
    });
    setEditingDesc(false);
  };

  return (
    <section className="space-y-6">
      {/* Top Identity Banner */}
      <div className="rounded-3xl border border-slate-800 bg-slate-900/80 p-6 shadow-xl">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-start">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-start">
            {/* Original Brand Logo */}
            <div className="shrink-0">
              <div
                className="flex h-24 w-36 items-center justify-center overflow-hidden rounded-2xl border border-slate-700/80 p-3 shadow-sm"
                style={{ backgroundColor: originalLogoBg }}
              >
                {profile.logo.data_url ? (
                  <img
                    src={profile.logo.data_url}
                    alt={profile.logo.alt || profile.brand_name}
                    className="max-h-full max-w-full object-contain"
                  />
                ) : (
                  <span className="text-2xl font-extrabold text-indigo-600">
                    {profile.brand_name.slice(0, 2).toUpperCase()}
                  </span>
                )}
              </div>
            </div>

            {/* Brand Summary */}
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-2xl font-bold text-white">{profile.brand_name}</h2>
                <span className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-0.5 text-xs font-semibold text-indigo-300">
                  {profile.industry}
                </span>
                <a
                  href={profile.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-xs text-slate-400 transition hover:text-indigo-300"
                >
                  {profile.domain}
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>

              {profile.tagline && (
                <p className="text-sm font-medium text-indigo-200/90">
                  &ldquo;{profile.tagline}&rdquo;
                </p>
              )}

              {editingDesc ? (
                <div className="space-y-2 pt-1">
                  <textarea
                    value={descDraft}
                    onChange={(e) => setDescDraft(e.target.value)}
                    rows={3}
                    className="w-full max-w-2xl rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
                  />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={saveDescription}
                      className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setDescDraft(profile.business_description);
                        setEditingDesc(false);
                      }}
                      className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="group flex items-start gap-2">
                  <p className="max-w-3xl text-sm leading-relaxed text-slate-300">
                    {profile.business_description}
                  </p>
                  <button
                    type="button"
                    onClick={() => setEditingDesc(true)}
                    title="Edit description"
                    className="mt-0.5 shrink-0 rounded-md p-1 text-slate-500 opacity-70 transition hover:bg-slate-800 hover:text-slate-200 group-hover:opacity-100"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={onOpenStudio}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-indigo-600 to-violet-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-600/25 transition hover:from-indigo-500 hover:to-violet-500"
          >
            <Wand2 className="h-4 w-4" />
            Generate Social Post
          </button>
        </div>
      </div>

      {/* Bento Grid: Colors, Typography, Theme & Audience */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Brand Color Palette */}
        <div className="rounded-3xl border border-slate-800 bg-slate-900/75 p-5">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Palette className="h-4 w-4 text-indigo-400" />
              <h3 className="text-sm font-semibold text-white">Brand Color Palette</h3>
            </div>
            <span className="text-xs text-slate-500">Click to copy</span>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-2">
            {profile.brand_colors.map((c, idx) => (
              <button
                key={`${c.hex}-${idx}`}
                type="button"
                onClick={() => copyHex(c.hex)}
                className="group flex items-center gap-3 rounded-2xl border border-slate-800 bg-slate-950/70 p-2.5 text-left transition hover:border-slate-700"
              >
                <span
                  className="h-10 w-10 shrink-0 rounded-xl border border-white/15 shadow-inner"
                  style={{ backgroundColor: c.hex }}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1">
                    <span className="truncate font-mono text-xs font-semibold text-slate-100">
                      {c.hex}
                    </span>
                    {copiedHex === c.hex ? (
                      <Check className="h-3 w-3 shrink-0 text-emerald-400" />
                    ) : (
                      <Copy className="h-3 w-3 shrink-0 text-slate-500 opacity-0 transition group-hover:opacity-100" />
                    )}
                  </div>
                  <p className="truncate text-[11px] font-medium text-slate-400">
                    {c.role}
                    {c.name ? ` · ${c.name}` : ""}
                  </p>
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* Typography */}
        <div className="rounded-3xl border border-slate-800 bg-slate-900/75 p-5">
          <div className="mb-4 flex items-center gap-2">
            <Type className="h-4 w-4 text-sky-400" />
            <h3 className="text-sm font-semibold text-white">Typography</h3>
          </div>

          <div className="space-y-3">
            <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-500">
                <span>Heading Font</span>
                <span className="font-mono text-sky-300">{profile.typography.heading_font}</span>
              </div>
              <p
                className="mt-2 truncate text-2xl font-bold text-white"
                style={{ fontFamily: `"${profile.typography.heading_font}", sans-serif` }}
              >
                Aa Bb Cc · {profile.brand_name}
              </p>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-500">
                <span>Body Font</span>
                <span className="font-mono text-sky-300">{profile.typography.body_font}</span>
              </div>
              <p
                className="mt-2 text-xs leading-relaxed text-slate-300"
                style={{ fontFamily: `"${profile.typography.body_font}", sans-serif` }}
              >
                The quick brown fox jumps over the lazy dog — clear body copy specimen.
              </p>
            </div>

            {profile.typography.font_families.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {profile.typography.font_families.map((font) => (
                  <span
                    key={font}
                    className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-300"
                  >
                    {font}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Visual Theme & Target Audience */}
        <div className="rounded-3xl border border-slate-800 bg-slate-900/75 p-5">
          <div className="mb-4 flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-white">Visual Theme &amp; Audience</h3>
          </div>

          <div className="space-y-4">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Style &amp; Tone
              </p>
              <p className="mt-1 text-sm text-slate-200">
                {profile.visual_theme.layout_vibe || "Modern digital brand"}
              </p>
              {profile.visual_theme.tone_of_voice && (
                <p className="mt-1 text-xs text-slate-400">
                  Voice: <span className="text-slate-200">{profile.visual_theme.tone_of_voice}</span>
                </p>
              )}
              <div className="mt-2 flex flex-wrap gap-1.5">
                {profile.visual_theme.style_keywords.map((kw) => (
                  <span
                    key={kw}
                    className="rounded-full border border-emerald-500/25 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300"
                  >
                    {kw}
                  </span>
                ))}
              </div>
            </div>

            <div className="border-t border-slate-800 pt-3">
              <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <Users className="h-3.5 w-3.5 text-slate-400" />
                Target Audience
              </div>
              <ul className="space-y-1.5">
                {profile.target_audience.map((aud, i) => (
                  <li
                    key={i}
                    className="flex items-start gap-2 text-xs leading-snug text-slate-300"
                  >
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-400" />
                    <span>{aud}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </div>

      {/* Products & Services + Competitors */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Products & Services */}
        <div className="rounded-3xl border border-slate-800 bg-slate-900/75 p-5">
          <div className="mb-4 flex items-center gap-2">
            <Layers className="h-4 w-4 text-violet-400" />
            <h3 className="text-sm font-semibold text-white">Products &amp; Services</h3>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {profile.products_and_services.map((item, idx) => (
              <div
                key={`${item.name}-${idx}`}
                className="rounded-2xl border border-slate-800 bg-slate-950/70 p-3.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <h4 className="text-sm font-semibold text-white">{item.name}</h4>
                  {item.category && (
                    <span className="shrink-0 rounded-md bg-violet-500/15 px-2 py-0.5 text-[10px] font-semibold text-violet-300">
                      {item.category}
                    </span>
                  )}
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                  {item.description}
                </p>
              </div>
            ))}
          </div>
        </div>

        {/* Competitors */}
        <div className="rounded-3xl border border-slate-800 bg-slate-900/75 p-5">
          <div className="mb-4 flex items-center gap-2">
            <Swords className="h-4 w-4 text-amber-400" />
            <h3 className="text-sm font-semibold text-white">Relevant Competitors</h3>
          </div>

          <div className="space-y-3">
            {profile.competitors.map((comp, idx) => (
              <div
                key={`${comp.domain}-${idx}`}
                className="rounded-2xl border border-slate-800 bg-slate-950/70 p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-white">{comp.name}</span>
                  <a
                    href={comp.url.startsWith("http") ? comp.url : `https://${comp.domain}`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-amber-300 hover:underline"
                  >
                    {comp.domain}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-slate-300">{comp.description}</p>
                <p className="mt-1.5 text-[11px] text-slate-400">
                  <span className="font-semibold text-slate-300">Differentiator:</span>{" "}
                  {comp.differentiator}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

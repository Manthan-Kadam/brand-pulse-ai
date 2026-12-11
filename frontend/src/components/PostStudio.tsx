import { useState } from "react";
import {
  Check,
  Copy,
  Download,
  Image as ImageIcon,
  Loader2,
  MessageSquareShare,
  Send,
  Sparkles,
} from "lucide-react";
import { generateSocialPost } from "../api/client";
import type {
  ApiSettingsConfig,
  AspectRatio,
  BrandProfile,
  ChatMessage,
  PostGenerationResponse,
  TemplateStyle,
} from "../types/brand";

interface PostStudioProps {
  profile: BrandProfile;
  apiConfig: ApiSettingsConfig;
}

const QUICK_PROMPTS = [
  "Create a Christmas post for my business",
  "Generate a recap post for my business",
  "Create a product spotlight post highlighting our main offering",
  "Design a bold customer value announcement post",
];

const ASPECT_OPTIONS: { value: AspectRatio; label: string }[] = [
  { value: "1:1", label: "1:1 Square" },
  { value: "4:5", label: "4:5 Portrait" },
  { value: "16:9", label: "16:9 Landscape" },
];

const TEMPLATE_OPTIONS: { value: TemplateStyle; label: string }[] = [
  { value: "auto", label: "Auto Style" },
  { value: "editorial", label: "Editorial" },
  { value: "bold_card", label: "Bold Card" },
  { value: "minimal_showcase", label: "Minimal" },
  { value: "announcement", label: "Announcement" },
];

export function PostStudio({ profile, apiConfig }: PostStudioProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content: `Ready to design social posts for ${profile.brand_name}! Ask me for a business recap, product launch, feature highlight, or any custom campaign.`,
    },
  ]);
  const [promptInput, setPromptInput] = useState("");
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>("1:1");
  const [templateStyle, setTemplateStyle] = useState<TemplateStyle>("auto");
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [generatedPosts, setGeneratedPosts] = useState<PostGenerationResponse[]>([]);
  const [activePost, setActivePost] = useState<PostGenerationResponse | null>(null);
  const [copiedCaption, setCopiedCaption] = useState(false);

  const sendPrompt = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || isGenerating) return;

    const nextHistory: ChatMessage[] = [...messages, { role: "user", content: trimmed }];
    setMessages(nextHistory);
    setPromptInput("");
    setIsGenerating(true);
    setError(null);

    try {
      const result = await generateSocialPost({
        brandProfile: profile,
        prompt: trimmed,
        aspectRatio,
        templateStyle,
        chatHistory: nextHistory,
        apiConfig,
      });

      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: result.design_spec.assistant_reply },
      ]);
      setGeneratedPosts((prev) => [result, ...prev]);
      setActivePost(result);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to generate post.";
      setError(msg);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Sorry, I ran into an error: ${msg}` },
      ]);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    sendPrompt(promptInput);
  };

  const handleDownload = () => {
    if (!activePost) return;
    const link = document.createElement("a");
    link.href = activePost.image_data_url;
    const slug = profile.brand_name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
    link.download = `${slug}-social-post-${activePost.post_id.slice(0, 6)}.png`;
    document.body.appendChild(link);
    link.click();
    link.remove();
  };

  const copyCaption = async () => {
    if (!activePost) return;
    const fullText = `${activePost.design_spec.caption}\n\n${activePost.design_spec.hashtags
      .map((h) => (h.startsWith("#") ? h : `#${h}`))
      .join(" ")}`;
    try {
      await navigator.clipboard.writeText(fullText);
      setCopiedCaption(true);
      setTimeout(() => setCopiedCaption(false), 1600);
    } catch {
      // ignore
    }
  };

  return (
    <section
      id="post-studio"
      className="rounded-3xl border border-slate-800 bg-slate-900/85 p-5 shadow-2xl sm:p-6"
    >
      <div className="mb-5 flex flex-col justify-between gap-4 border-b border-slate-800 pb-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2">
            <MessageSquareShare className="h-5 w-5 text-indigo-400" />
            <h2 className="text-lg font-bold text-white">AI Social Post Studio</h2>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            Generates graphics aligned with {profile.brand_name}&apos;s extracted logo, colors,
            typography, and voice.
          </p>
        </div>

        {/* Aspect Ratio & Template Controls */}
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={aspectRatio}
            onChange={(e) => setAspectRatio(e.target.value as AspectRatio)}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-200 focus:border-indigo-500 focus:outline-none"
          >
            {ASPECT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            value={templateStyle}
            onChange={(e) => setTemplateStyle(e.target.value as TemplateStyle)}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-200 focus:border-indigo-500 focus:outline-none"
          >
            {TEMPLATE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Chat Interface */}
        <div className="flex flex-col rounded-2xl border border-slate-800 bg-slate-950/70 lg:col-span-5">
          <div className="flex-1 space-y-3 overflow-y-auto p-4" style={{ maxHeight: "430px", minHeight: "280px" }}>
            {messages.map((msg, idx) => (
              <div
                key={idx}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                    msg.role === "user"
                      ? "bg-indigo-600 text-white"
                      : "border border-slate-800 bg-slate-900 text-slate-200"
                  }`}
                >
                  {msg.content}
                </div>
              </div>
            ))}

            {isGenerating && (
              <div className="flex justify-start">
                <div className="inline-flex items-center gap-2 rounded-2xl border border-slate-800 bg-slate-900 px-3.5 py-2.5 text-xs text-slate-300">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-400" />
                  Composing copy, brand palette, and high-res post graphic...
                </div>
              </div>
            )}
          </div>

          {/* Quick Prompts */}
          <div className="border-t border-slate-800/80 px-3 py-2.5">
            <p className="mb-2 text-[11px] font-medium text-slate-500">Quick prompts</p>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_PROMPTS.map((qp) => (
                <button
                  key={qp}
                  type="button"
                  disabled={isGenerating}
                  onClick={() => sendPrompt(qp)}
                  className="rounded-full border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-indigo-500/40 hover:text-white disabled:opacity-50"
                >
                  {qp}
                </button>
              ))}
            </div>
          </div>

          {/* Input Box */}
          <form onSubmit={handleSubmit} className="border-t border-slate-800 p-3">
            <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900 px-3 py-1.5">
              <input
                type="text"
                value={promptInput}
                onChange={(e) => setPromptInput(e.target.value)}
                placeholder="e.g. Generate a recap post for my business..."
                disabled={isGenerating}
                className="flex-1 bg-transparent py-1.5 text-sm text-white placeholder:text-slate-500 focus:outline-none"
              />
              <button
                type="submit"
                disabled={isGenerating || !promptInput.trim()}
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white transition hover:bg-indigo-500 disabled:opacity-40"
              >
                <Send className="h-3.5 w-3.5" />
              </button>
            </div>
            {error && <p className="mt-2 text-xs text-rose-400">{error}</p>}
          </form>
        </div>

        {/* Right: Image Preview + Caption + History */}
        <div className="flex flex-col gap-4 lg:col-span-7">
          {activePost ? (
            <>
              <div className="flex flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-950/80 p-4">
                <img
                  src={activePost.image_data_url}
                  alt={activePost.design_spec.headline}
                  className="max-h-[440px] w-auto rounded-xl border border-slate-800 object-contain shadow-2xl"
                />

                <div className="mt-4 flex w-full flex-wrap items-center justify-between gap-3 border-t border-slate-800/80 pt-3">
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <span>
                      {activePost.width} &times; {activePost.height}px
                    </span>
                    <span>&middot;</span>
                    <span className="capitalize">
                      {activePost.design_spec.layout_variant.replace("_", " ")}
                    </span>
                    {activePost.used_ai_background && (
                      <>
                        <span>&middot;</span>
                        <span className="inline-flex items-center gap-1 text-indigo-300">
                          <Sparkles className="h-3 w-3" />
                          AI artwork layer
                        </span>
                      </>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={handleDownload}
                    className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download PNG
                  </button>
                </div>
              </div>

              {/* Caption Box */}
              <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Suggested Social Caption
                  </span>
                  <button
                    type="button"
                    onClick={copyCaption}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs text-slate-300 transition hover:text-white"
                  >
                    {copiedCaption ? (
                      <>
                        <Check className="h-3 w-3 text-emerald-400" />
                        Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" />
                        Copy Caption
                      </>
                    )}
                  </button>
                </div>
                <p className="whitespace-pre-line text-xs leading-relaxed text-slate-300">
                  {activePost.design_spec.caption}
                </p>
                {activePost.design_spec.hashtags.length > 0 && (
                  <p className="mt-2 text-xs font-medium text-indigo-300">
                    {activePost.design_spec.hashtags
                      .map((h) => (h.startsWith("#") ? h : `#${h}`))
                      .join(" ")}
                  </p>
                )}
              </div>

              {/* Thumbnail History */}
              {generatedPosts.length > 1 && (
                <div className="flex items-center gap-2 overflow-x-auto pb-1">
                  {generatedPosts.map((p) => (
                    <button
                      key={p.post_id}
                      type="button"
                      onClick={() => setActivePost(p)}
                      className={`shrink-0 overflow-hidden rounded-xl border-2 transition ${
                        activePost.post_id === p.post_id
                          ? "border-indigo-500"
                          : "border-slate-800 opacity-70 hover:opacity-100"
                      }`}
                    >
                      <img
                        src={p.image_data_url}
                        alt={p.design_spec.headline}
                        className="h-16 w-16 object-cover"
                      />
                    </button>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="flex h-full min-h-[360px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-950/40 p-8 text-center">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-500/10 text-indigo-400">
                <ImageIcon className="h-7 w-7" />
              </div>
              <h3 className="mt-4 text-sm font-semibold text-white">
                Your generated social post will appear here
              </h3>
              <p className="mt-1.5 max-w-sm text-xs leading-relaxed text-slate-400">
                Try clicking <span className="text-indigo-300">&ldquo;Generate a recap post for my business&rdquo;</span> on
                the left, or type your own campaign idea.
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

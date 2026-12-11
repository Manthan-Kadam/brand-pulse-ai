import type {
  AnalyzeProgressEvent,
  ApiSettingsConfig,
  AspectRatio,
  BrandProfile,
  ChatMessage,
  HealthStatus,
  PostGenerationResponse,
  TemplateStyle,
} from "../types/brand";

const rawBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || "";
const fallbackVercelBackend =
  import.meta.env.PROD &&
  typeof window !== "undefined" &&
  window.location.hostname.endsWith(".vercel.app")
    ? "https://brandpulse-ai-wmnt.onrender.com"
    : "";

const API_BASE = rawBase
  ? (/^https?:\/\//i.test(rawBase) ? rawBase : `https://${rawBase}`).replace(/\/$/, "")
  : fallbackVercelBackend;

function formatHttpError(status: number, detail?: string): string {
  if (detail) return detail;
  if (status === 405 && import.meta.env.PROD && !API_BASE) {
    return "Backend API URL (VITE_API_BASE_URL) is not configured for this deployed frontend. Add VITE_API_BASE_URL in Vercel Environment Variables pointing to your Render backend URL, then redeploy.";
  }
  return `Request failed with status ${status}`;
}

function buildHeaders(apiConfig?: ApiSettingsConfig): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (apiConfig?.apiKey?.trim()) {
    headers["X-API-Key"] = apiConfig.apiKey.trim();
  }
  if (apiConfig?.provider && apiConfig.provider !== "auto") {
    headers["X-AI-Provider"] = apiConfig.provider;
  }
  if (apiConfig?.cfAccountId?.trim()) {
    headers["X-CF-Account-Id"] = apiConfig.cfAccountId.trim();
  }
  if (apiConfig?.cfApiToken?.trim()) {
    headers["X-CF-Api-Token"] = apiConfig.cfApiToken.trim();
  }
  return headers;
}

export async function fetchHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/api/health`);
  if (!res.ok) {
    throw new Error("Backend health check failed.");
  }
  return res.json();
}

export async function analyzeBrandStream(
  url: string,
  apiConfig: ApiSettingsConfig,
  onProgress: (event: AnalyzeProgressEvent) => void
): Promise<BrandProfile> {
  const res = await fetch(`${API_BASE}/api/analyze/stream`, {
    method: "POST",
    headers: buildHeaders(apiConfig),
    body: JSON.stringify({ url }),
  });

  if (!res.ok) {
    let detail: string | undefined;
    try {
      const err = await res.json();
      if (err?.detail) detail = err.detail;
    } catch {
      // ignore non-json error
    }
    throw new Error(formatHttpError(res.status, detail));
  }

  if (!res.body) {
    throw new Error("Streaming response body is unavailable.");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalProfile: BrandProfile | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      const lines = block.split("\n");
      let eventType = "message";
      let dataStr = "";
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataStr += line.slice(5).trim();
        }
      }
      if (!dataStr) continue;
      const parsed = JSON.parse(dataStr);

      if (eventType === "progress") {
        onProgress(parsed as AnalyzeProgressEvent);
      } else if (eventType === "error") {
        throw new Error(parsed.detail || "Website analysis failed.");
      } else if (eventType === "complete") {
        finalProfile = parsed as BrandProfile;
      }
    }
  }

  if (!finalProfile) {
    throw new Error("Analysis stream closed before returning brand data.");
  }
  return finalProfile;
}

export async function generateSocialPost(params: {
  brandProfile: BrandProfile;
  prompt: string;
  aspectRatio: AspectRatio;
  templateStyle: TemplateStyle;
  chatHistory: ChatMessage[];
  apiConfig: ApiSettingsConfig;
}): Promise<PostGenerationResponse> {
  const res = await fetch(`${API_BASE}/api/generate-post`, {
    method: "POST",
    headers: buildHeaders(params.apiConfig),
    body: JSON.stringify({
      brand_profile: params.brandProfile,
      prompt: params.prompt,
      aspect_ratio: params.aspectRatio,
      template_style: params.templateStyle,
      chat_history: params.chatHistory,
    }),
  });

  if (!res.ok) {
    let detail: string | undefined;
    try {
      const err = await res.json();
      if (err?.detail) detail = err.detail;
    } catch {
      // ignore
    }
    throw new Error(formatHttpError(res.status, detail));
  }

  return res.json();
}

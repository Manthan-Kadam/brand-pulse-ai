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

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") || "";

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
    let message = `Request failed with status ${res.status}`;
    try {
      const err = await res.json();
      if (err?.detail) message = err.detail;
    } catch {
      // ignore non-json error
    }
    throw new Error(message);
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
    let message = `Post generation failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) message = err.detail;
    } catch {
      // ignore
    }
    throw new Error(message);
  }

  return res.json();
}

import { apiUrl } from "@/lib/config";
import type { Connection, Health } from "@/types/health";

export function isHealth(value: unknown): value is Health {
  if (!value || typeof value !== "object") return false;
  const data = value as Record<string, unknown>;
  return (
    data.status === "healthy" &&
    data.service === "vectorseek-api" &&
    typeof data.version === "string" &&
    /^\d+\.\d+\.\d+$/.test(data.version)
  );
}

export async function checkHealth(signal: AbortSignal): Promise<Connection> {
  const deadline = AbortSignal.timeout(5000);
  try {
    const response = await fetch(`${apiUrl}/api/v1/health`, {
      cache: "no-store",
      signal: AbortSignal.any([signal, deadline]),
    });
    if (!response.ok) return { state: "unavailable", reason: `HTTP ${response.status}` };

    const data: unknown = await response.json();
    return isHealth(data) ? { state: "connected", version: data.version } : { state: "invalid" };
  } catch (error) {
    if (error instanceof SyntaxError) return { state: "invalid" };
    return { state: "unavailable", reason: deadline.aborted ? "Timed out" : "Network error" };
  }
}

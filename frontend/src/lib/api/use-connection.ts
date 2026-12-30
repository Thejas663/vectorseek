import { useEffect, useState } from "react";
import type { Connection } from "@/types/health";
import { checkHealth } from "./health";

export function useConnection() {
  const [connection, setConnection] = useState<Connection>({ state: "connecting" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    // Let React dispose of a short-lived development mount before sending a request.
    queueMicrotask(async () => {
      if (controller.signal.aborted) return;
      const result = await checkHealth(controller.signal);
      if (!controller.signal.aborted) setConnection(result);
    });
    return () => controller.abort();
  }, [attempt]);

  function retry() {
    setConnection({ state: "connecting" });
    setAttempt((previous) => previous + 1);
  }

  return { connection, retry };
}

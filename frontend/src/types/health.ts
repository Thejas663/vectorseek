export type Health = {
  status: "healthy";
  service: "vectorseek-api";
  version: string;
};

export type Connection =
  | { state: "connecting" }
  | { state: "connected"; version: string }
  | { state: "unavailable"; reason: string }
  | { state: "invalid" };

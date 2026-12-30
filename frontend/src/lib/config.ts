export const repository = "https://github.com/Thejas663/vectorseek";

function apiBase(value: string) {
  if (!URL.canParse(value)) throw new Error("NEXT_PUBLIC_API_URL must be a valid absolute URL.");
  const url = new URL(value);
  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.search ||
    url.hash
  ) {
    throw new Error(
      "NEXT_PUBLIC_API_URL must be an HTTP(S) base URL without credentials, query or fragment.",
    );
  }
  return url.href.replace(/\/+$/, "");
}

export const apiUrl = apiBase(process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000");

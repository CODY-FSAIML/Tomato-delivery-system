// The server advertises the isolated demo only when explicitly configured.
export const loopback = globalThis.location?.origin === "http://127.0.0.1:4180";

export const hosted =
  globalThis.document
    ?.querySelector('meta[name="tomato-demo"]')
    ?.getAttribute("content") === "enabled";
export const interactive = loopback || hosted;
export function transport(
  path: string,
  actor?: { id: string; token?: string },
) {
  const demo = hosted && !["/health", "/ready"].includes(path);
  const headers: Record<string, string> = {};
  if (demo) {
    headers["X-Demo"] = "1";
    if (actor) headers["X-Actor"] = actor.id;
  } else if (actor?.token) headers.Authorization = "Bearer " + actor.token;
  return {
    url: demo ? "/demo-api" + path : path,
    headers,
    credentials: demo ? ("same-origin" as const) : ("omit" as const),
  };
}

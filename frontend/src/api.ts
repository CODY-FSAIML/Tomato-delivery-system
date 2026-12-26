import { z } from "zod";
import { hosted, interactive, transport } from "./environment";
export { interactive };
const point = z.object({ lat: z.number(), lng: z.number() });
export type Point = z.infer<typeof point>;
const actor = z.object({
  id: z.string().uuid(),
  token: z.string().optional(),
  capacity: z.number().optional(),
});
export type Actor = z.infer<typeof actor>;
const session = z.object({
  near: point,
  order: z.string().uuid().nullable().optional(),
  riders: actor.array().length(2),
  customers: actor.array().length(1),
  restaurants: actor.array().length(3),
});
export type Session = z.infer<typeof session>;
export const stages = [
  "PLACED",
  "ACCEPTED",
  "READY",
  "PICKED_UP",
  "DELIVERED",
  "CANCELLED",
] as const;
export const order = z.object({
  id: z.string().uuid(),
  restaurant_id: z.string(),
  status: z.enum(stages),
  paid: z.boolean(),
  total: z.number(),
  items: z.array(
    z.object({
      name: z.string(),
      price: z.coerce.number(),
      quantity: z.number(),
    }),
  ),
  pickup: point,
  delivery: point,
  rider_id: z.string().nullable(),
  rider_online: z.boolean().optional(),
  rider_location: point.nullish(),
  eta_minutes: z.number().nullish(),
  route_stops: z.string().array().optional(),
});
export type Order = z.infer<typeof order>;
export type Trace = {
  path: string;
  status: number;
  ms: number;
  result: string;
};
export const traces: Trace[] = [];
export function fail(code: number, retry: string | null) {
  return new Error(
    (
      {
        401: "Session expired. Restart demo.",
        403: "This role cannot perform that action.",
        409: "Order changed or offer expired. Check the latest status.",
        429: "Rate limited. Retry in " + (retry || "60") + " seconds.",
        422: "Check order details and try again.",
      } as Record<number, string>
    )[code] || "Service unavailable. Check the local runner and retry.",
  );
}
export function record(
  path: string,
  status: number,
  start: number,
  result: unknown,
) {
  const allowed = [
    "status",
    "paid",
    "total",
    "online",
    "mode",
    "eta_minutes",
    "event_type",
  ];
  const safe = Object.fromEntries(
    Object.entries(result || {}).filter(
      ([k, v]) =>
        allowed.includes(k) &&
        ["boolean", "number", "string"].includes(typeof v),
    ),
  );
  traces.unshift({
    path: path.replace(/[a-f\d-]{36}/gi, ":id"),
    status,
    ms: Math.round(performance.now() - start),
    result: JSON.stringify(safe),
  });
  traces.splice(60);
}
export async function call<T>(
  schema: z.ZodType<T>,
  path: string,
  a?: Actor,
  body?: unknown,
  key?: string,
  signal?: AbortSignal,
) {
  if (!interactive && !["/health", "/ready"].includes(path))
    throw new Error(
      "Interactive demo requires the isolated local runner on port 4180.",
    );
  const start = performance.now(),
    method = body ? "POST" : "GET";
  const timeout = AbortSignal.timeout(12000);
  const route = transport(path, a);
  const res = await fetch(route.url, {
    method,
    signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
    redirect: "error",
    credentials: route.credentials,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(path.startsWith("/_local/") ? { "X-Demo": "1" } : {}),
      ...route.headers,
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body: JSON.stringify(body),
  }).catch(() => {
    throw fail(0, null);
  });
  const json = await res.json().catch(() => null);
  record(method + " " + path, res.status, start, json);
  if (!res.ok) throw fail(res.status, res.headers.get("Retry-After"));
  const parsed = schema.safeParse(json);
  if (!parsed.success)
    throw new Error("Unexpected response. Verify the API version.");
  return parsed.data;
}
export const api = {
  start: () =>
    call(session, hosted ? "/start" : "/_local/start", undefined, {}),
  end: () => call(z.object({}), "/end", undefined, {}),
  health: (path: string, signal: AbortSignal) =>
    call(
      z.object({ status: z.string() }),
      path,
      undefined,
      undefined,
      undefined,
      signal,
    ),
  create: (
    a: Actor,
    restaurant_id: string,
    items: Order["items"],
    delivery: Point,
    key: string,
  ) =>
    call(
      order,
      "/api/orders",
      a,
      {
        restaurant_id,
        items,
        delivery,
        total: items.reduce((s, i) => s + i.quantity * i.price, 0),
      },
      key,
    ),
  pay: (a: Actor, id: string) =>
    call(
      z.object({ paid: z.literal(true) }),
      hosted ? "/payment" : "/_local/" + id,
      a,
      {},
    ),
  get: (a: Actor, id: string) => call(order, "/api/orders/" + id, a),
  change: (a: Actor, id: string, status: Order["status"]) =>
    call(order, "/api/orders/" + id + "/status", a, { status }),
  locate: (a: Actor, p: Point) =>
    call(
      point.extend({ timestamp: z.number(), online: z.boolean() }),
      "/api/riders/" + a.id + "/location",
      a,
      p,
    ),
  offers: (a: Actor, signal: AbortSignal) =>
    call(
      z.object({
        offers: z.array(
          z.object({ order_id: z.string(), offer_id: z.string().uuid() }),
        ),
      }),
      "/api/riders/" + a.id + "/offers",
      a,
      undefined,
      undefined,
      signal,
    ),
  accept: (a: Actor, id: string) =>
    call(order, "/api/riders/" + a.id + "/offers/" + id + "/accept", a, {}),
  ask: (a: Actor, order_id: string, question: string) =>
    call(
      z.object({
        answer: z.string().min(1),
        order_id: z.string().uuid(),
        mode: z.enum(["deterministic_tool", "llm_tool_call"]),
      }),
      "/api/support/ask",
      a,
      { order_id, question },
    ),
};

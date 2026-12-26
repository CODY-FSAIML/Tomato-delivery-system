import { transport } from "./environment";
import { useEffect, useState } from "react";
import { order, record, type Actor, type Order } from "./api";
export function parser(handle: (id: string, data: string) => void) {
  let buffer = "",
    id = "",
    lines: string[] = [];
  return (chunk: string) => {
    buffer += chunk;
    let i;
    while ((i = buffer.search(/[\r\n]/)) >= 0) {
      if (buffer[i] === "\r" && i === buffer.length - 1) break;
      const line = buffer.slice(0, i);
      buffer = buffer.slice(i + (buffer.slice(i, i + 2) === "\r\n" ? 2 : 1));
      if (!line) {
        if (lines.length) handle(id, lines.join("\n"));
        lines = [];
        continue;
      }
      const value = line.slice(line.indexOf(":") + 1).replace(/^ /, "");
      if (line.startsWith("id:") && /^\d+$/.test(value)) id = value;
      if (line.startsWith("data:")) lines.push(value);
    }
  };
}
export function useTrack(
  id: string | undefined,
  customer: Actor | undefined,
  update: (o: Order) => void,
) {
  const [state, set] = useState("Connecting");
  useEffect(() => {
    if (!id || !customer) return;
    const controller = new AbortController();
    let cursor = "",
      last = "",
      delay = 1000,
      timer: number,
      watch: number;
    const path = "/api/orders/" + id + "/track";
    async function connect() {
      const stream = new AbortController();
      const reset = () => {
        clearTimeout(watch);
        watch = window.setTimeout(() => stream.abort(), 35000);
      };
      reset();
      try {
        const started = performance.now();
        const route = transport(path, customer);
        const response = await fetch(route.url, {
          headers: {
            ...route.headers,
            ...(cursor ? { "Last-Event-ID": cursor } : {}),
          },
          signal: AbortSignal.any([controller.signal, stream.signal]),
          redirect: "error",
          credentials: route.credentials,
        });
        if ([401, 403].includes(response.status)) {
          set("Authorization expired · Restart demo");
          return;
        }
        if (response.status === 429)
          delay = Number(response.headers.get("Retry-After") || 60) * 1000;
        if (!response.ok || !response.body) throw Error();
        set("Connected");
        const parse = parser((next, data) => {
          if (controller.signal.aborted || last === next + data) return;
          const raw = JSON.parse(data),
            o = order.parse(raw);
          if (o.id !== id) return;
          if (raw.event_type !== "order_update") update(o);
          record("SSE " + path, 200, started, raw);
          last = next + data;
          cursor = next;
          delay = 1000;
        });
        const reader = response.body
          .pipeThrough(new TextDecoderStream())
          .getReader();
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          reset();
          parse(value);
        }
      } catch {
        /* retry transient disconnects */
      } finally {
        clearTimeout(watch);
        stream.abort();
      }
      if (!controller.signal.aborted) {
        set("Reconnecting…");
        timer = window.setTimeout(connect, delay);
        delay = Math.min(15000, delay * 2);
      }
    }
    void connect();
    return () => {
      controller.abort();
      clearTimeout(timer);
      clearTimeout(watch);
    };
  }, [id, customer, update]);
  return state;
}

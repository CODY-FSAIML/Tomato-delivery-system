import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, traces } from "./api";
const notes = [
  [
    "Dispatch & concurrency",
    "READY writes a durable job in the order transaction. PostgreSQL workers use FOR UPDATE SKIP LOCKED. Capacity counts active plus reserved slots. Unique indexes guard single assignment.",
  ],
  [
    "Matching & redispatch",
    "PostGIS filters nearby riders. A location goes stale after 60 seconds. A 30-second offer reserves capacity until acceptance, release or timeout. Late accepts fail and dispatch retries.",
  ],
  [
    "Checkout & replay",
    "An idempotency key binds the customer to one request body. HMAC covers the timestamp and raw payment bytes. Duplicate events and already-paid orders are rejected.",
  ],
  [
    "Live tracking & support",
    "Bearer-authenticated SSE replays order events after Last-Event-ID. Current snapshots carry ETA. Gemini can select a support intent. The local runner uses deterministic order tools.",
  ],
  [
    "Batching & surge",
    "Optional route planning checks detours for two orders. Surge can prioritize higher-pressure zones. Queue depth, locks and worker metrics are private. No admin access here.",
  ],
];
function Probe({ path }: { path: string }) {
  const q = useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => api.health(path, signal),
    refetchInterval: 30000,
  });
  return (
    <button onClick={() => q.refetch()}>
      {path} · {q.isFetching ? "Checking" : q.data?.status || "Unavailable"}
    </button>
  );
}
export default function Engineering({ sources }: { sources: string[] }) {
  const rows = traces.slice();
  return (
    <>
      <small>Developer mode</small>
      <h2>Engineering playground</h2>
      <div className="actions">
        <Probe path="/health" />
        <Probe path="/ready" />
      </div>
      <section className="diagram">
        <small>Educational model</small>
        <div className="flow">
          {[
            "React",
            "FastAPI · JWT",
            "Database + jobs",
            "Dispatch worker",
            "SSE → React",
          ].map((x) => (
            <b key={x}>{x}</b>
          ))}
        </div>
        Placed → Paid → Accepted → Ready → Assigned → Picked up → Delivered
        <p>
          Payment and assignment are flags on the order. Cancellation depends on
          role and stage.
        </p>
      </section>
      <div className="layout">
        <div className="panel">
          <h3>Request inspector</h3>
          <p>Observed in this tab · latest HTTP durations in ms</p>
          {rows.some((x) => !x.path.startsWith("SSE")) && (
            <ResponsiveContainer width="100%" height={160}>
              <BarChart
                data={rows
                  .filter((x) => !x.path.startsWith("SSE"))
                  .slice(0, 12)
                  .reverse()}
              >
                <XAxis hide dataKey="path" />
                <YAxis width={40} />
                <Tooltip />
                <Bar dataKey="ms" fill="#c8351f" radius={4} />
              </BarChart>
            </ResponsiveContainer>
          )}
          <div
            className="logs"
            tabIndex={0}
            role="region"
            aria-label="Recent responses"
          >
            {rows.map((x, i) => (
              <div key={i}>
                <b>
                  {x.status} {x.path}
                </b>
                <br />
                {x.result}
              </div>
            ))}
          </div>
        </div>
        <div>
          <section className="panel">
            <h3>Support sources</h3>
            {sources.length ? (
              <>
                <p>Recent replies, newest first</p>
                <ol>
                  {sources
                    .slice(-5)
                    .reverse()
                    .map((s, i) => (
                      <li key={i}>
                        <code>{s}</code>
                      </li>
                    ))}
                </ol>
              </>
            ) : (
              <p>No replies yet.</p>
            )}
            <p>
              Order snapshots use the authorized receipt. A deterministic reply
              can mean no model was configured or selection failed. A model tool
              call confirms intent selection only. The API does not identify the
              provider.
            </p>
          </section>
          {notes.map(([title, text]) => (
            <details className="panel" key={title}>
              <summary>{title}</summary>
              <p>{text}</p>
            </details>
          ))}
        </div>
      </div>
    </>
  );
}

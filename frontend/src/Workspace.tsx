import { lazy, Suspense, useEffect, useRef, useState } from "react";
import {
  QueryClient,
  QueryClientProvider,
  useQueries,
} from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { motion, useReducedMotion } from "motion/react";
import { RotateCcw, Bike, Store, ShoppingBag, CodeXml } from "lucide-react";
import {
  api,
  local,
  stages,
  type Session,
  type Order,
  type Point,
} from "./api";
import { useTrack } from "./sse";
import { Shop } from "./Shop";
import { venues } from "./menu";
import "./workspace.css";
const MapView = lazy(() => import("./Map")),
  Engineering = lazy(() => import("./Engineering"));
const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
export default function Workspace() {
  return (
    <QueryClientProvider client={client}>
      <Demo />
    </QueryClientProvider>
  );
}
const roles = ["customer", "restaurant", "rider", "engineering"];
function Demo() {
  const [role, setRole] = useState(
    roles.includes(location.pathname.slice(1))
      ? location.pathname.slice(1)
      : "customer",
  );
  const [session, setSession] = useState<Session>(),
    [o, setOrder] = useState<Order>(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [rider, setRider] = useState(0),
    [now, setNow] = useState(Date.now()),
    [pos, setPositions] = useState<
      Record<number, Point & { timestamp: number }>
    >({}),
    [answer, setAnswer] = useState(""),
    [moves, setMoves] = useState(0),
    [guided, setGuided] = useState(true);
  const lock = useRef(false),
    started = useRef(false),
    reduce = useReducedMotion();
  const { register, handleSubmit } = useForm<{ question: string }>();
  const customer = session?.customers[0],
    current = session?.riders[rider],
    venue =
      session?.restaurants.findIndex((x) => x.id === o?.restaurant_id) ?? -1;
  const done = o?.status === "DELIVERED" || o?.status === "CANCELLED";
  const stream = useTrack(done ? undefined : o?.id, customer, setOrder);
  const waiting = o?.status === "READY" && !o.rider_id;
  const queries = useQueries({
    queries: (session?.riders || []).map((a) => ({
      queryKey: ["offers", a.id],
      queryFn: ({ signal }: { signal: AbortSignal }) => api.offers(a, signal),
      enabled: waiting,
      refetchInterval: (query: { state: { error: unknown } }) =>
        waiting ? (query.state.error ? 60000 : 1800) : (false as const),
    })),
  });
  const offers = queries.map((q) =>
    waiting && !q.error
      ? q.data?.offers.find((f) => f.order_id === o?.id)
      : undefined,
  );
  const assigned = session?.riders.findIndex((a) => a.id === o?.rider_id) ?? -1;
  const recipient = assigned >= 0 ? assigned : offers.findIndex(Boolean);
  const offer = offers[rider];
  const [seen, setSeen] = useState<Record<string, number>>({});
  useEffect(() => {
    for (const f of offers)
      if (f && !seen[f.offer_id])
        setSeen((v) => ({ ...v, [f.offer_id]: Date.now() }));
  }, [offers, seen]);
  useEffect(() => {
    if (!session && role !== "engineering") return;
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(tick);
  }, [session, role]);
  function go(next: string, index = recipient) {
    if (next === "rider" && index >= 0) setRider(index);
    setRole(next);
    history.pushState(null, "", "/" + next);
    window.scrollTo(0, 0);
  }
  useEffect(() => {
    window.onpopstate = () =>
      setRole(
        roles.includes(location.pathname.slice(1))
          ? location.pathname.slice(1)
          : "customer",
      );
    return () => {
      window.onpopstate = null;
    };
  }, []);
  async function run(fn: () => Promise<unknown>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed. Retry.");
    } finally {
      setBusy(false);
      lock.current = false;
    }
  }
  async function ping(s: Session, i: number, p: Point) {
    const data = await api.locate(s.riders[i], p);
    setPositions((v) => ({ ...v, [i]: data }));
  }
  const start = () =>
    run(async () => {
      const s = await api.start();
      setSession(s);
      await Promise.all(
        s.riders.map((_, i) =>
          ping(s, i, { lat: s.near.lat + 0.001 * (i + 1), lng: s.near.lng }),
        ),
      );
    });
  useEffect(() => {
    if (location.pathname === "/demo" && local && !started.current) {
      started.current = true;
      void start();
    }
  }, []);
  function change(status: Order["status"]) {
    if (!o || !session) return;
    void run(async () => {
      if (status === "READY")
        await Promise.all(
          session.riders.map((_, i) =>
            ping(session, i, pos[i] || session.near),
          ),
        );
      setOrder(
        await api.change(
          role === "restaurant"
            ? session.restaurants[venue]
            : role === "rider"
              ? current!
              : customer!,
          o.id,
          status,
        ),
      );
    });
  }
  const step = !session
    ? 0
    : !o
      ? 1
      : done
        ? 8
        : !o.paid
          ? 2
          : o.status === "PLACED"
            ? 3
            : o.status === "ACCEPTED"
              ? 4
              : waiting
                ? 5
                : o.status === "READY"
                  ? 6
                  : 7;
  const next =
    step <= 2
      ? "customer"
      : step <= 4
        ? "restaurant"
        : step < 8
          ? "rider"
          : "customer";
  const prompts = [
    "Start a private local session",
    "Choose dishes and create your order",
    "Confirm a simulated payment",
    "Accept the paid order",
    "Mark the food ready",
    recipient >= 0
      ? "Offer for rider " + (recipient + 1)
      : "Waiting for dispatch · refresh stale GPS in Rider",
    "Confirm pickup with rider " + (assigned + 1),
    !moves
      ? "Move the rider, then check customer tracking"
      : !answer
        ? "Try order support in Customer, then return to Rider"
        : "Confirm delivery",
    "Session summary",
  ];
  const action = (label: string, status: Order["status"], disabled = false) => (
    <button
      className={status === "CANCELLED" ? "cancel" : "btn"}
      disabled={busy || disabled}
      onClick={() => change(status)}
    >
      {label}
    </button>
  );
  return (
    <>
      <header>
        <div className="wrap spread">
          <a className="brand" href="/">
            <img
              width="36"
              height="36"
              alt=""
              src="/images/branding/tomato.svg"
            />
            Tomato<span>Live</span>
          </a>
          <button disabled={busy} onClick={() => location.assign("/demo")}>
            <RotateCcw size={16} />
            Restart demo
          </button>
        </div>
      </header>
      <main className="wrap work">
        <div className="tabs">
          {[ShoppingBag, Store, Bike, CodeXml].map((Icon, i) => (
            <button
              key={i}
              aria-pressed={role === roles[i]}
              disabled={busy}
              onClick={() => go(roles[i])}
            >
              <Icon size={18} />
              {roles[i]}
            </button>
          ))}
        </div>
        {role !== "engineering" && (
          <section className="guide">
            <div>
              <button onClick={() => setGuided(!guided)} aria-expanded={guided}>
                Guided mode {guided ? "on" : "off"}
              </button>{" "}
              <small>
                {session ? "Local session" : "Demo"} · {step}/8
              </small>
              {guided && <h3>{prompts[step]}</h3>}
            </div>
            {!session ? (
              <button className="btn" disabled={busy || !local} onClick={start}>
                {busy ? "Starting…" : "Start demo"}
              </button>
            ) : next !== role ||
              (role === "rider" && recipient >= 0 && recipient !== rider) ? (
              <button className="btn" onClick={() => go(next)}>
                Switch to {next}
                {next === "rider" && recipient >= 0
                  ? " " + (recipient + 1)
                  : ""}
              </button>
            ) : step === 7 && moves > 0 ? (
              <button onClick={() => go("customer")}>Customer tracking</button>
            ) : null}
          </section>
        )}
        {!local && (
          <p className="notice">
            Browse sample data here. Live actions require the isolated local
            demo runner.
          </p>
        )}
        {error && (
          <div role="alert" className="notice">
            {error} <button onClick={() => setError("")}>Dismiss</button>
          </div>
        )}
        {busy && <div role="status">Working…</div>}
        <motion.div
          key={role}
          initial={reduce ? false : { opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
        >
          <Suspense fallback={<p>Loading view…</p>}>
            {role === "engineering" ? (
              <Engineering />
            ) : !o && role === "customer" ? (
              <Shop
                busy={busy}
                checkout={(v, items, drop, key) =>
                  run(async () => {
                    const s = session || (await api.start());
                    setSession(s);
                    setOrder(
                      await api.create(
                        s.customers[0],
                        s.restaurants[v].id,
                        items,
                        {
                          lat: s.near.lat + 0.012,
                          lng: s.near.lng + (drop ? -0.016 : 0.016),
                        },
                        key,
                      ),
                    );
                    window.scrollTo(0, 0);
                  })
                }
              />
            ) : (
              <>
                {role === "rider" && current && session && (
                  <div className="panel spread">
                    <select
                      aria-label="Rider identity"
                      value={rider}
                      onChange={(e) => setRider(+e.target.value)}
                    >
                      {session.riders.map((a, i) => (
                        <option key={a.id} value={i}>
                          Rider {i + 1} · {a.id.slice(0, 6)}
                        </option>
                      ))}
                    </select>
                    <span>
                      Capacity {current.capacity} ·{" "}
                      {!pos[rider]
                        ? "GPS unconfirmed"
                        : now / 1000 - pos[rider].timestamp < 60
                          ? "Online at last ping"
                          : "Offline estimate"}
                    </span>
                    <button
                      disabled={busy}
                      onClick={() =>
                        run(() =>
                          ping(session, rider, pos[rider] || session.near),
                        )
                      }
                    >
                      Refresh GPS
                    </button>
                  </div>
                )}
                {!o ? (
                  <article>
                    <h3>No orders yet</h3>
                    <button onClick={() => go("customer")}>Browse menu</button>
                  </article>
                ) : role === "rider" && assigned !== rider && !offer ? (
                  <article>
                    <h3>No active offer for this rider</h3>
                    <p>
                      {queries[rider]?.error?.message ||
                        "Offers expire after 30 seconds. Dispatch may try another online rider."}
                    </p>
                  </article>
                ) : (
                  <div className="layout">
                    <section className="panel">
                      <small>
                        {done ? "Final status" : "Order"} · {o.id.slice(0, 8)} ·{" "}
                        {done ? "Stream closed" : stream}
                      </small>
                      {role === "rider" && offer ? (
                        <>
                          <h2>Incoming delivery</h2>
                          <p>
                            Accept to see pickup and drop-off. The server checks
                            availability.
                          </p>
                        </>
                      ) : (
                        <>
                          <h2>
                            {o.status === "DELIVERED"
                              ? "Delivered"
                              : o.status === "CANCELLED"
                                ? "Cancelled"
                                : venues[venue]}
                          </h2>
                          <div className="timeline">
                            {stages
                              .slice(0, o.status === "CANCELLED" ? 0 : 5)
                              .map((x, i) => (
                                <span
                                  key={x}
                                  className={
                                    i <= stages.indexOf(o.status)
                                      ? "active"
                                      : ""
                                  }
                                >
                                  {x.replace("_", " ")}
                                </span>
                              ))}
                          </div>
                          <p>
                            {o.paid ? "Paid · simulated" : "Payment pending"} ·{" "}
                            {assigned >= 0
                              ? "Rider " + (assigned + 1)
                              : waiting
                                ? "Awaiting rider"
                                : "Unassigned"}
                          </p>
                        </>
                      )}
                      <div className="actions">
                        {role === "customer" && !done && (
                          <>
                            {!o.paid && (
                              <button
                                className="btn"
                                disabled={busy}
                                onClick={() =>
                                  run(async () => {
                                    await api.pay(customer!, o.id);
                                    setOrder(await api.get(customer!, o.id));
                                  })
                                }
                              >
                                Simulate payment
                              </button>
                            )}
                            {["PLACED", "ACCEPTED"].includes(o.status) &&
                              action("Cancel order", "CANCELLED")}
                          </>
                        )}
                        {role === "restaurant" && !done && (
                          <>
                            {action(
                              "Accept order",
                              "ACCEPTED",
                              !o.paid || o.status !== "PLACED",
                            )}
                            {action(
                              "Mark ready",
                              "READY",
                              o.status !== "ACCEPTED",
                            )}
                            {action(
                              "Cancel order",
                              "CANCELLED",
                              o.status === "PICKED_UP",
                            )}
                          </>
                        )}
                        {role === "rider" && !done && (
                          <>
                            {offer ? (
                              <>
                                <b>
                                  ~
                                  {Math.max(
                                    0,
                                    30 -
                                      Math.floor(
                                        (now - (seen[offer.offer_id] || now)) /
                                          1000,
                                      ),
                                  )}
                                  s from first sighting
                                </b>
                                <button
                                  className="btn"
                                  disabled={busy}
                                  onClick={() =>
                                    run(async () =>
                                      setOrder(
                                        await api.accept(
                                          current!,
                                          offer.offer_id,
                                        ),
                                      ),
                                    )
                                  }
                                >
                                  Accept offer
                                </button>
                              </>
                            ) : o.status === "READY" ? (
                              action("Confirm pickup", "PICKED_UP")
                            ) : (
                              <>
                                <button
                                  disabled={busy || moves >= 4}
                                  onClick={() =>
                                    run(async () => {
                                      const f = Math.min(1, (moves + 1) / 4);
                                      await ping(session!, rider, {
                                        lat:
                                          o.pickup.lat +
                                          (o.delivery.lat - o.pickup.lat) * f,
                                        lng:
                                          o.pickup.lng +
                                          (o.delivery.lng - o.pickup.lng) * f,
                                      });
                                      setMoves(moves + 1);
                                    })
                                  }
                                >
                                  Move rider
                                </button>
                                {action("Confirm delivery", "DELIVERED")}
                              </>
                            )}
                          </>
                        )}
                      </div>
                      {!done && !(role === "rider" && offer) && (
                        <>
                          <h3>
                            {o.eta_minutes == null
                              ? "ETA unavailable"
                              : o.eta_minutes + " min · estimated"}{" "}
                            {o.rider_id &&
                              (o.rider_online
                                ? "· Online"
                                : "· GPS unconfirmed")}
                          </h3>
                          {o.route_stops && (
                            <p>Batch · {o.route_stops.join(" → ")}</p>
                          )}
                          <MapView o={o} />
                        </>
                      )}
                    </section>
                    {role === "rider" && offer ? (
                      <article>
                        <Bike />
                        <h3>Dispatch offer</h3>Only one rider can claim this
                        delivery.
                      </article>
                    ) : (
                      <aside className="panel">
                        <h3>Order summary</h3>
                        {o.items.map((i) => (
                          <div key={i.name} className="spread item">
                            {i.quantity} × {i.name}
                            <b>₹{i.quantity * i.price}</b>
                          </div>
                        ))}
                        <h3>Total ₹{o.total}</h3>
                        {role === "customer" && (
                          <form
                            onSubmit={handleSubmit(({ question }) =>
                              run(async () => {
                                const data = await api.ask(
                                  customer!,
                                  o.id,
                                  question,
                                );
                                setAnswer(data.answer + " · " + data.mode);
                              }),
                            )}
                          >
                            <label>
                              Order support
                              <input
                                required
                                maxLength={1000}
                                defaultValue="Where is my order?"
                                {...register("question")}
                              />
                            </label>
                            <button disabled={busy}>Ask support</button>
                            <p role="status">{answer}</p>
                          </form>
                        )}
                      </aside>
                    )}
                  </div>
                )}
              </>
            )}
          </Suspense>
        </motion.div>
      </main>
    </>
  );
}

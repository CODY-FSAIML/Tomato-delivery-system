import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { MessageCircle, LoaderCircle, Send } from "lucide-react";
import { api, type Actor, type Order } from "./api";

const suggestions = [
  "What did I order?",
  "How much was it?",
  "Did I pay?",
  "Where is my order?",
  "Is a rider assigned?",
  "What’s my ETA?",
];
export function topic(question: string) {
  const q = question.toLowerCase().replace(/\s+/g, " ");
  if (
    /\b(eta|arrive|arrival|how much longer|how much time|minutes|where|late|delayed|tracking)\b/.test(
      q,
    )
  )
    return "tracking";
  if (/\b(price|amount|cost|total|how much|bill|pricing)\b/.test(q))
    return "total";
  if (
    /\b(items?|contents?|receipt|dishes|quantity|quantities|how many)\b|what (?:did i|have i|was my|is in my) order|what (?:i |have i )?ordered|what['’]s (?:in )?my order/.test(
      q,
    )
  )
    return "receipt";
  if (/\b(paid|pay|payment|charged|unpaid)\b/.test(q)) return "payment";
  if (
    /\b(assigned|assignment|who is delivering|who is my rider|do i have a rider|has a rider accepted)\b/.test(
      q,
    )
  )
    return "assignment";
  return "tracking";
}
type Topic = ReturnType<typeof topic>;
const money = (value: number) =>
  "₹" + value.toLocaleString("en-IN", { maximumFractionDigits: 2 });
export function describe(
  kind: Exclude<Topic, "tracking">,
  o: Pick<Order, "paid" | "rider_id" | "items" | "total" | "status">,
) {
  switch (kind) {
    case "payment":
      return o.paid
        ? "Your simulated payment of " + money(o.total) + " was confirmed."
        : "No payment has been confirmed for this order.";
    case "assignment":
      return o.status === "CANCELLED"
        ? "This order was cancelled."
        : o.status === "DELIVERED"
          ? "This order has been delivered."
          : o.rider_id
            ? "A rider has been assigned to your order."
            : "No rider has been assigned yet.";
    case "total":
      return "Your order total is " + money(o.total) + ".";
    case "receipt":
      return (
        (o.items.length
          ? o.items
              .map(
                (i) =>
                  i.quantity +
                  " × " +
                  i.name +
                  " at " +
                  money(i.price) +
                  " each",
              )
              .join("\n")
          : "Item details are unavailable.") +
        "\nTotal: " +
        money(o.total)
      );
  }
}
type Turn = {
  question: string;
  reply?: string;
  source?: string;
  error?: string;
};
export function useSupport() {
  const [turns, set] = useState<Turn[]>([]);
  const lock = useRef(false);
  const last = turns.at(-1);
  const pending = !!last && !last.reply && !last.error;
  async function send(customer: Actor, id: string, input: string) {
    const question = input.trim();
    if (!question || question.length > 1000 || lock.current) return;
    lock.current = true;
    const turn: Turn = { question };
    set((prev) => [...prev.slice(-24), turn]);
    let result: Turn;
    try {
      const kind = topic(question);
      if (kind === "tracking") {
        const data = await api.ask(customer, id, question);
        if (data.order_id !== id)
          throw new Error("Unable to verify this order. Please try again.");
        result = { question, reply: data.answer, source: data.mode };
      } else {
        const data = await api.get(customer, id);
        if (data.id !== id)
          throw new Error("Unable to verify this order. Please try again.");
        result = {
          question,
          reply: describe(kind, data),
          source: "order_snapshot",
        };
      }
    } catch (e) {
      result = {
        question,
        error:
          e instanceof Error
            ? e.message
            : "Unable to check this order. Try again.",
      };
    } finally {
      lock.current = false;
    }
    set((prev) => [...prev.slice(0, -1), result]);
  }
  return { turns, pending, send };
}
export function Support({
  chat,
  customer,
  id,
}: {
  chat: ReturnType<typeof useSupport>;
  customer: Actor;
  id: string;
}) {
  const { register, handleSubmit, reset, watch } = useForm<{
    question: string;
  }>({ defaultValues: { question: "" } });
  const log = useRef<HTMLDivElement>(null);
  const { turns, pending, send } = chat;
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [turns]);
  const ask = (q: string) => void send(customer, id, q);
  return (
    <section className="chat" aria-label="Order support">
      <h3 className="row">
        <MessageCircle size={20} />
        Order support
      </h3>
      <p>
        Check your receipt, payment or delivery. Each question is answered
        separately.
      </p>
      <div
        className="conversation"
        ref={log}
        role="log"
        aria-label="Conversation"
        tabIndex={0}
      >
        {turns.map((t, i) => (
          <div key={i}>
            <div className="question">{t.question}</div>
            {t.error ? (
              <div role="alert">
                {t.error}
                {i === turns.length - 1 && (
                  <button type="button" onClick={() => ask(t.question)}>
                    Try again
                  </button>
                )}
              </div>
            ) : t.reply ? (
              <div className="reply">
                <strong>
                  {t.source === "order_snapshot"
                    ? "Order details"
                    : "Delivery update"}
                </strong>
                {t.reply}
              </div>
            ) : (
              <div role="status" className="row">
                <LoaderCircle className="motion-safe:animate-spin" size={17} />
                Checking your order…
              </div>
            )}
          </div>
        ))}
      </div>
      <div className="suggestions">
        {suggestions.map((q) => (
          <button
            type="button"
            disabled={pending}
            key={q}
            onClick={() => ask(q)}
          >
            {q}
          </button>
        ))}
      </div>
      <form
        onSubmit={handleSubmit(({ question }) => {
          ask(question);
          reset();
        })}
      >
        <label>
          Ask about this order
          <input
            {...register("question")}
            maxLength={1000}
            placeholder="Type a question…"
          />
        </label>
        <button className="btn" disabled={pending || !watch("question").trim()}>
          <Send size={16} />
          Send question
        </button>
      </form>
    </section>
  );
}

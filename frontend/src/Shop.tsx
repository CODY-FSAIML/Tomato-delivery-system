import { useState, useRef } from "react";
import { Plus, Minus, ShoppingBag, Search } from "lucide-react";
import { menu, venues, photo, categories } from "./menu";
import type { Order } from "./api";
import { interactive } from "./environment";
const query = new URLSearchParams(location.search);
export function Shop({
  checkout,
  busy,
}: {
  checkout: (
    venue: number,
    items: Order["items"],
    drop: number,
    key: string,
  ) => void;
  busy: boolean;
}) {
  const [cat, setCategory] = useState(query.get("category") ?? ""),
    [venue, setVenue] = useState(query.get("venue") ?? ""),
    [q, setSearch] = useState(""),
    [cart, set] = useState<Record<string, number>>({}),
    [drop, setDrop] = useState(0);
  const key = useRef(""),
    dialog = useRef<HTMLDialogElement>(null),
    [dish, show] = useState(menu[0]);
  const chosen = menu.filter((d) => cart[d.id]),
    kitchen = chosen[0]?.venue;
  const items = chosen.map(({ name, id, price }) => ({
    name,
    price,
    quantity: cart[id],
  }));
  const list = menu.filter(
    (d) =>
      (cat === "" || +cat === d.category) &&
      (venue === "" || +venue === d.venue) &&
      (d.name + " " + venues[d.venue] + " " + d.description)
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  function change(id: string, n: number) {
    key.current = "";
    set({ ...cart, [id]: Math.min(5, Math.max(0, (cart[id] || 0) + n)) });
  }
  return (
    <div className="layout">
      <section>
        <small>Sample menu</small>
        <h2>Find your next meal</h2>
        <div className="filters">
          <label>
            <Search size={18} />
            <input
              aria-label="Search dishes"
              placeholder="Search dishes or kitchens"
              value={q}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <select
            aria-label="Restaurant"
            value={venue}
            onChange={(e) => setVenue(e.target.value)}
          >
            <option value="">All kitchens</option>
            {venues.map((v, i) => (
              <option key={v} value={i}>
                {v}
              </option>
            ))}
          </select>
          <select
            aria-label="Category"
            value={cat}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="">All categories</option>
            {categories.map((c, i) => (
              <option key={c} value={i}>
                {c}
              </option>
            ))}
          </select>
        </div>
        {!list.length && (
          <p>
            No matches.{" "}
            <button
              onClick={() => {
                setSearch("");
                setVenue("");
                setCategory("");
              }}
            >
              Clear filters
            </button>
          </p>
        )}
        <div className="dishes">
          {list.map((d) => (
            <article key={d.id}>
              <button
                className="detail"
                onClick={() => {
                  show(d);
                  dialog.current?.showModal();
                }}
              >
                <img
                  width="640"
                  height="480"
                  loading="lazy"
                  src={photo(d.id)}
                  alt=""
                />
                <span>{venues[d.venue]}</span>
                {d.name}
              </button>
              <div className="spread">
                <b>₹{d.price}</b>
                <button
                  disabled={busy || (!!chosen.length && kitchen !== d.venue)}
                  aria-label={"Add " + d.name}
                  onClick={() => change(d.id, 1)}
                >
                  <Plus size={16} />
                  Add
                </button>
              </div>
            </article>
          ))}
        </div>
      </section>
      <aside id="bag" className="panel">
        <div className="row">
          <ShoppingBag />
          <h3>Your bag</h3>
        </div>
        {!chosen.length ? (
          <p>Add a dish from a sample kitchen to begin.</p>
        ) : (
          <>
            <p>{venues[kitchen]} · One kitchen per order</p>
            {chosen.map((d) => (
              <div className="spread item" key={d.id}>
                {d.name}
                <div className="row">
                  <button
                    disabled={busy}
                    aria-label={"Remove " + d.name}
                    onClick={() => change(d.id, -1)}
                  >
                    <Minus size={16} />
                  </button>
                  {cart[d.id]}
                  <button
                    disabled={busy}
                    aria-label={"Increase " + d.name}
                    onClick={() => change(d.id, 1)}
                  >
                    <Plus size={16} />
                  </button>
                </div>
              </div>
            ))}
            <label>
              Demo drop-off
              <select
                disabled={busy}
                value={drop}
                onChange={(e) => {
                  setDrop(+e.target.value);
                  key.current = "";
                }}
              >
                <option value="0">Home · East</option>
                <option value="1">Office · West</option>
              </select>
            </label>
            <h3 className="spread">
              Total{" "}
              <span>
                ₹{items.reduce((s, i) => s + i.quantity * i.price, 0)}
              </span>
            </h3>
            <button
              className="btn"
              disabled={busy || !interactive}
              onClick={() =>
                checkout(
                  kitchen,
                  items,
                  drop,
                  (key.current ||= crypto.randomUUID()),
                )
              }
            >
              {interactive ? "Create order" : "Checkout unavailable in preview"}
            </button>
            <p>Simulated payment only</p>
          </>
        )}
      </aside>
      {!!chosen.length && (
        <button
          className="jump btn"
          onClick={() => document.querySelector("#bag")?.scrollIntoView()}
        >
          View bag ({items.reduce((s, i) => s + i.quantity, 0)})
        </button>
      )}
      <dialog ref={dialog} aria-label="Dish details">
        <img width="640" height="480" alt={dish.name} src={photo(dish.id)} />
        <h3>
          {dish.name} · ₹{dish.price}
        </h3>
        <p>{dish.description}</p>
        <button onClick={() => dialog.current?.close()}>Close</button>
      </dialog>
    </div>
  );
}

import { lazy, Suspense, useState } from "react";
import { interactive } from "./environment";
import { createRoot } from "react-dom/client";
import {
  ArrowUpRight,
  ArrowRight,
  Bike,
  MapPin,
  Store,
  ShoppingBag,
  Terminal,
  Menu,
  X,
  Radio,
} from "lucide-react";
import { categories, menu, venues, site } from "./menu";
import "@fontsource-variable/manrope";
import "@fontsource-variable/fraunces";
import "./style.css";
const Workspace = lazy(() => import("./Workspace"));
const code = "https://github.com/CODY-FSAIML/Tomato-delivery-system";
const docs =
  "https://tomato-live-drh8f8f8e5bbgxdf.austriaeast-01.azurewebsites.net/docs";
function Brand() {
  return (
    <a className="brand" href="/">
      <img width="38" height="38" alt="" src="/images/branding/tomato.svg" />
      Tomato<span>Live</span>
    </a>
  );
}
function Home() {
  const [open, set] = useState(false);
  return (
    <>
      <header>
        <div className="wrap flex items-center justify-between">
          <Brand />
          <nav className={open ? "show" : ""} onClick={() => set(false)}>
            <a href="#explore">Explore</a>
            <a href="#delivery">How it works</a>
            <a href="/engineering">Engineering</a>
            <a href={code}>
              GitHub <ArrowUpRight size={16} />
            </a>
          </nav>
          <a className="btn dark" href="/demo">
            {interactive ? "Launch demo" : "Preview"} <ArrowUpRight size={18} />
          </a>
          <button
            className="toggle"
            aria-label="Navigation"
            aria-expanded={open}
            onClick={() => set(!open)}
          >
            {open ? <X /> : <Menu />}
          </button>
        </div>
      </header>
      <main className="wrap">
        <section className="hero">
          <div>
            <span className="tag">
              <Radio size={17} /> Interactive delivery sandbox
            </span>
            <h1>
              From kitchen
              <br />
              to <em>doorstep.</em>
            </h1>
            <p>
              {interactive
                ? "Order a meal, run the kitchen and ride along. Experience all three sides of food delivery in one live demo."
                : "Browse sample kitchens and explore how dispatch works. Ordering and live tracking are available in the local demo."}
            </p>
            <div className="actions">
              <a className="btn" href="/demo">
                {interactive
                  ? "Launch interactive demo"
                  : "Explore the preview"}{" "}
                <ArrowRight size={19} />
              </a>
              <a className="link" href="/engineering">
                <Terminal size={19} /> Engineering
              </a>
            </div>
          </div>
          <div className="scene">
            <img
              className="cover"
              alt="Chicken biryani with saffron rice and fresh mint"
              fetchPriority="high"
              width="1200"
              height="1060"
              srcSet="/images/hero/biryani-small.webp 720w, /images/hero/biryani.webp 1200w"
              sizes="(max-width:880px) 92vw, 45vw"
              src="/images/hero/biryani.webp"
            />
            <span className="place">
              <MapPin size={16} />
              {site}, India
            </span>
            <div className="ticket">
              <div className="row">
                <b className="icon">
                  <Bike />
                </b>
                <div>
                  <small>Tracking preview</small>
                  <strong>On the way</strong>
                </div>
              </div>
              <div className="line">
                <i />
                <i />
                <i />
                <i />
              </div>
            </div>
          </div>
        </section>
        <section id="explore">
          <div className="spread">
            <h2>What are you craving?</h2>
            <a className="link" href="/customer">
              View menu <ArrowRight size={18} />
            </a>
          </div>
          <div className="cats">
            {categories.map((c, i) => (
              <a key={c} href={"/customer?category=" + i}>
                <img
                  alt=""
                  width="110"
                  height="110"
                  loading="lazy"
                  src={
                    "/images/categories/" +
                    menu.find((d) => d.category === i)!.id +
                    ".webp"
                  }
                />
                {c}
              </a>
            ))}
          </div>
          <h2>Sample restaurants</h2>
          <div className="three">
            {venues.map((v, i) => (
              <a key={v} href={"/customer?venue=" + i}>
                <img
                  loading="lazy"
                  width="640"
                  height="480"
                  className="venue"
                  alt=""
                  src={
                    "/images/restaurants/" +
                    ["haveli", "loft", "garden"][i] +
                    ".webp"
                  }
                />
                <h3>{v} ↗</h3>
                {
                  [
                    "Indian • Biryani & curries",
                    "Italian • Pizza & pasta",
                    "Café • Bowls & coffee",
                  ][i]
                }
              </a>
            ))}
          </div>
        </section>
        <section id="delivery">
          <small>How it works</small>
          <h2>One order, three perspectives</h2>
          <div className="three">
            {[ShoppingBag, Store, Bike].map((Icon, i) => (
              <article key={i}>
                <Icon />
                <h3>{["Customer", "Restaurant", "Rider"][i]}</h3>
                {
                  [
                    "Build a sample order, simulate payment and follow authenticated live updates.",
                    "Accept a paid order and signal the kitchen is ready for dispatch.",
                    "Claim a timed offer and share simulated GPS updates through delivery.",
                  ][i]
                }
              </article>
            ))}
          </div>
          <br />
          <h3>Inside the delivery system</h3>
          <p>
            React + TypeScript → FastAPI + JWT → PostgreSQL / PostGIS → dispatch
            workers → live SSE
          </p>
          <a className="link" href="/engineering">
            Explore the architecture <ArrowRight />
          </a>
        </section>
      </main>
      <footer>
        <div className="wrap spread">
          <Brand />
          <a href={code}>GitHub ↗</a>
          <a href={docs}>Live API docs ↗</a>
          <span>Fictional menus · No real payments</span>
        </div>
      </footer>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  location.pathname === "/" ? (
    <Home />
  ) : (
    <Suspense fallback={<p>Opening workspace…</p>}>
      <Workspace />
    </Suspense>
  ),
);

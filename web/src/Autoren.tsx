import type { Award } from "./buecher";
import { Cover } from "./BuecherRueckblick";

/** Eine Auszeichnung: Symbol, Titel, die drei besten Cover, Autor und Begründung. */
function Autor({ a }: { a: Award }) {
  return (
    <div className="au">
      <i className={`bi bi-${a.icon}`} aria-hidden="true" />
      <div className="au-title">{a.title}</div>
      <div className="au-fan">
        {a.books.slice(0, 3).map((b) => (
          <Cover key={b.id} src={b.cover} title={b.title} eager />
        ))}
      </div>
      <b className="au-name">{a.name}</b>
      <small>{a.why}</small>
    </div>
  );
}

/** Lebenswerk-Rückblick: die ersten drei Auszeichnungen, die erste groß. */
export function AutorenTop({ list }: { list: Award[] }) {
  return (
    <>
      <div className="br-s-eyebrow">Deine liebsten Autoren</div>
      <div className="au-top">
        {list.slice(0, 3).map((a) => (
          <Autor key={a.title} a={a} />
        ))}
      </div>
    </>
  );
}

/** Regal „Alle Jahre“: alle Auszeichnungen als Karten zum Wischen. */
export function AutorenReihe({ list }: { list: Award[] }) {
  return (
    <section className="shelf">
      <div className="section-head static">
        <span>Lieblingsautoren</span>
        <span className="rule" />
      </div>
      <div className="au-strip">
        {list.map((a) => (
          <Autor key={a.title} a={a} />
        ))}
      </div>
    </section>
  );
}

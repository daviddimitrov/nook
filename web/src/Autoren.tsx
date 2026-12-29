import type { FavAuthor } from "./buecher";
import { Cover } from "./BuecherRueckblick";

/** Ein Lieblingsautor: die drei besten Cover, Name, Sterne-Schnitt und Zahl der Bücher. */
function Autor({ a }: { a: FavAuthor }) {
  const avg = a.avg.toLocaleString("de-DE", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return (
    <div className="au">
      <div className="au-fan">
        {a.books.slice(0, 3).map((b) => (
          <Cover key={b.id} src={b.cover} title={b.title} eager />
        ))}
      </div>
      <b className="au-name">{a.name}</b>
      <span className="au-avg" role="img" aria-label={`${avg} von 5 Sternen im Schnitt`}>
        {avg} <i className="bi bi-star-fill" />
      </span>
      <small>{a.books.length} Bücher</small>
    </div>
  );
}

/** Lebenswerk-Rückblick: die drei liebsten Autoren, der erste groß. */
export function AutorenTop({ list }: { list: FavAuthor[] }) {
  return (
    <>
      <div className="br-s-eyebrow">{list.length === 1 ? "Dein liebster Autor" : "Deine liebsten Autoren"}</div>
      <div className="au-top">
        {list.slice(0, 3).map((a) => (
          <Autor key={a.name} a={a} />
        ))}
      </div>
    </>
  );
}

/** Regal „Alle Jahre“: alle Lieblingsautoren als Karten zum Wischen. */
export function AutorenReihe({ list }: { list: FavAuthor[] }) {
  return (
    <section className="shelf">
      <div className="section-head static">
        <span>Lieblingsautoren</span>
        <span className="mono muted">{list.length}</span>
        <span className="rule" />
      </div>
      <div className="au-strip">
        {list.map((a) => (
          <Autor key={a.name} a={a} />
        ))}
      </div>
    </section>
  );
}

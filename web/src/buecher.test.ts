import { describe, expect, it } from "vitest";

import { authorKey, compareWith, suggestions, booksCsv, heightExample, lifetime, neighborYear, swipeDir, heightText, pageStats, stackCm, stackOf, sameBook, myCopy, readings, authorOfYear, favoriteWriters, bestMonth, bothRead, friendsRound, countdown, crownChoices, crownCols, daysSince, daysText, durationText, extremes, firstYear, genreChoices, publishedText, readHours, recommendPrompt, reviewYear, shareFan, shelves, sinceText, timeline, timeTravel, topGenre, unrated, wishlist, yearKing, yearReview } from "./buecher";
import { slideMs } from "./BuecherRueckblick";
import type { Book } from "./types";

const book = (id: string, rating: number | null, year = 2025, status: Book["status"] = "gelesen"): Book => ({ id, title: id, author: "", status, rating, year });
const NOW = new Date("2026-12-13T12:00:00Z").getTime();

const timed = (id: string, started: string | null, finished: string | null, rating = 2): Book => ({ ...book(id, rating, 2026), started, finished });

describe("Bücher", () => {
  it("jede Lesung zählt in ihrem Jahr, mit Nummer und der einen Bewertung des Buchs", () => {
    const b: Book = { ...book("a", 3, 2026), reads: [{ year: 2023, crown: true }, { year: 2026 }] };
    expect(readings([b]).map((r) => [r.year, r.rating, r.n, r.crown])).toEqual([
      [2023, 3, 1, true],
      [2026, 3, 3, false],
    ]);
    const lese: Book = { ...book("l", 2, 2026, "lese"), reads: [{ year: 2024 }] };
    expect(readings([lese]).map((r) => [r.status, r.year, r.rating, r.n])).toEqual([["gelesen", 2024, 2, 1]]);
    expect(readings([book("x", 2)]).map((r) => r.n)).toEqual([1]);
  });
  it("gleicher Titel, anderer Autor ist ein anderes Buch", () => {
    const bolz = { title: "Nullerjahre", author: "Hendrik Bolz" };
    expect(sameBook(bolz, { title: "Nullerjahre: Jugend", author: "Anna Muster, Hendrik Bolz" })).toBe(true);
    expect(sameBook(bolz, { title: "Nullerjahre (TB)", author: "Hendrik Bolz" })).toBe(true);
    expect(sameBook(bolz, { title: "Nullerjahre", author: "Franz Walter" })).toBe(false);
    expect(sameBook(bolz, { title: "Nullerjahre", author: "Mecklenburgisches Staatstheater" })).toBe(false);
    expect(sameBook({ ...bolz, id: "x" }, { title: "Anders", googleId: "x" })).toBe(true);
    expect(sameBook({ title: "Nullerjahre", author: "" }, bolz)).toBe(true);
  });
  it("Lesedauer erst ab 1 Stunde, alter Start ohne Uhrzeit zählt ab 0 Uhr", () => {
    expect(readHours(timed("a", "2026-12-16T08:00", "2026-12-16T08:59"))).toBeNull();
    expect(readHours(timed("b", null, "2026-12-16T08:00"))).toBeNull();
    expect(readHours(timed("c", "2026-12-16", "2026-12-16T05:00"))).toBe(5);
    expect(readHours({ ...timed("d", null, null), days: 4 })).toBe(96); // Nachtrag in Tagen
    expect([durationText(5.4), durationText(30), durationText(80)]).toEqual(["5 Std.", "1 Tag", "3 Tage"]);
  });

  it("längste und kürzeste Lektüre ohne Abgebrochene, Gleichstand zeigt alle, unter 2 Büchern nichts", () => {
    const x = extremes([
      timed("lang", "2026-01-01T00:00", "2026-01-11T00:00"),
      timed("kurz1", "2026-02-01T10:00", "2026-02-01T13:00"),
      timed("kurz2", "2026-03-01T10:00", "2026-03-01T13:10"),
      timed("ab", "2025-01-01T00:00", "2026-01-01T00:00", 0),
    ]);
    expect([x?.longest.map((b) => b.id), x?.long, x?.shortest.map((b) => b.id), x?.short]).toEqual([["lang"], "10 Tage", ["kurz2", "kurz1"], "3 Std."]);
    expect(extremes([timed("a", "2026-01-01T00:00", "2026-01-02T00:00"), timed("b", null, null)])).toBeNull();
  });

  it("sortiert Gelesenes in Regale nach Sternen, Neues zuerst, Unbewertete am Ende, leere fallen weg", () => {
    const s = shelves([book("a", 5, 2024), book("b", 5, 2026), book("c", 0), book("alt", null), book("d", null, 2026, "lese")]);
    expect(s.map((x) => [x.name, x.books.map((b) => b.id)])).toEqual([
      ["Lieblingsbücher", ["b", "a"]],
      ["Abgebrochen", ["c"]],
      ["Noch nicht neu bewertet", ["alt"]],
    ]);
  });

  it("Vergleich beim Bewerten: gleiches Genre zuerst, neueste Bewertung zuerst, höchstens 3, nie das Buch selbst", () => {
    const b = (id: string, ratedAt: string | null, genre: string, rating = 4) => ({ ...book(id, rating), ratedAt, genre });
    const all = [b("alt", "2026-01-01", "Horror"), b("x", "2026-12-01", "Fantasy"), b("neu", "2026-05-01", "Horror"), b("y", null, "Fantasy"), b("selbst", "2026-12-02", "Horror"), b("fuenf", "2026-12-03", "Horror", 5)];
    expect(compareWith(all, 4, { id: "selbst", author: "", genre: "Horror" }).map((x) => x.id)).toEqual(["neu", "alt", "x"]);
    expect(compareWith(all, 4).map((x) => x.id)).toEqual(["selbst", "x", "neu"]);
    expect(compareWith(all, 1)).toEqual([]);
    const by = (id: string, author: string, ratedAt: string, genre: string) => ({ ...b(id, ratedAt, genre), author });
    const mix = [by("genre", "Anna Seghers", "2026-12-01", "Fantasy"), by("alt", "Joanne K. Rowling", "2026-01-01", "Krimi"), by("neu", "Tom Fletcher, J.K. Rowling", "2026-02-01", "Krimi"), by("fremd", "Peter Rowling", "2026-12-02", "Krimi")];
    expect(compareWith(mix, 4, { id: "z", author: "J. K. Rowling", genre: "Fantasy" }).map((x) => x.id)).toEqual(["neu", "alt", "genre"]);
  });

  it("Neu bewerten: nur Gelesenes ohne Sterne, Abgebrochene nicht, neueste zuerst", () => {
    expect(unrated([book("a", null, 2020), book("b", null, 2026), book("c", 0), book("d", 4), book("e", null, 2026, "lese")]).map((b) => b.id)).toEqual(["b", "a"]);
  });

  it("zeigt Erscheinungsdatum für Kommendes und Jahr für Erschienenes", () => {
    expect(publishedText("2027-03-12", NOW)).toBe("erscheint 12. März 2027");
    expect(publishedText("2027", NOW)).toBe("erscheint 2027");
    expect(publishedText("2016-07-26", NOW)).toBe("erschienen 2016");
    expect(publishedText(null, NOW)).toBe("");
  });

  it("Jahresrückblick zählt gelesen, abgebrochen und 5-Sterne-Highlights je Lesejahr, Unbewertete nur als offen", () => {
    const r = yearReview([book("a", 5, 2026), book("b", 1, 2026), book("c", 0, 2026), book("d", 2, 2024), book("e", null, 2026, "lese"), book("f", null, 2026)]);
    expect(r.map((y) => [y.year, y.read, y.aborted, y.open, y.highlights.map((b) => b.id)])).toEqual([
      [2026, 2, 1, 1, ["a"]],
      [2024, 1, 0, 0, []],
    ]);
  });

  it("zeigt den Rückblick nur am 31. Dezember und im Januar auf der Startseite", () => {
    expect(reviewYear(new Date(2027, 0, 15).getTime())).toBe(2026);
    expect(reviewYear(new Date(2026, 11, 31).getTime())).toBe(2026);
    expect(reviewYear(new Date(2026, 11, 30, 23, 59).getTime())).toBeNull();
    expect(reviewYear(new Date(2027, 1, 1).getTime())).toBeNull();
  });

  it("Prompt für Claude enthält Skala und alle Bücher mit Autor, Jahr und Wertung", () => {
    const p = recommendPrompt([{ ...book("Dark Matter", 1, 2026), author: "Blake Crouch" }, book("x", 0, 2024), book("y", null, 2026, "lese"), book("z", null, 2026, "merk")]);
    expect(p).toContain("Skala: 5 Sterne = Lieblingsbuch");
    expect(p).toContain("- Dark Matter – Blake Crouch – 2026 – 1 Stern");
    expect(p).toContain("- x – ? – 2024 – abgebrochen");
    expect(p).toContain("Lese ich gerade:\n- y");
    expect(p).toContain("Merkliste:\n- z");
    const nur = recommendPrompt([{ ...book("a", 2), year: undefined }, book("b", 3), book("c", 1)]);
    expect(nur).toContain("- a – ? – ? – 2 Sterne");
    expect(nur.indexOf("- b")).toBeLessThan(nur.indexOf("- c"));
    expect(nur).not.toContain("Merkliste");
  });

  it("Merkliste: nächste Erscheinung zuerst, der Rest bleibt in Reihenfolge", () => {
    const merk = (id: string, published: string | null) => ({ ...book(id, null), status: "merk" as const, published });
    expect(wishlist([merk("alt", "2020"), merk("jahr", "2027"), merk("monat", "2027-01"), merk("tag", "2027-01-20"), merk("ohne", null), merk("bald", "2026-12-20"), book("gelesen", 3)], NOW).map((b) => b.id)).toEqual(["bald", "tag", "monat", "jahr", "alt", "ohne"]);
  });

  it("seit wann ich lese und Countdown bis zum Erscheinen", () => {
    expect([sinceText("2026-12-13T07:00", NOW), sinceText("2026-12-12", NOW), sinceText("2026-12-06T22:00", NOW), sinceText(null, NOW)]).toEqual(["seit heute", "seit gestern", "seit 7 Tagen", ""]);
    expect([daysSince("2026-12-13T07:00", NOW), daysSince("2026-12-12", NOW), daysSince("2026-12-20", NOW)]).toEqual([0, 1, 0]);
    expect([daysText("2026-12-13T07:00", NOW), daysText("2026-12-12", NOW), daysText("2026-12-03", NOW)]).toEqual(["heute", "1 Tag", "10 Tage"]);
    expect([countdown("2026-12-14", NOW), countdown("2026-12-25", NOW), countdown("2027-03-13", NOW)]).toEqual(["morgen", "12 Tage", "3 Monate"]);
    const inDays = (d: number) => countdown(new Date(NOW + d * 864e5).toISOString().slice(0, 10), NOW);
    expect([2, 13, 14, 17, 18, 52, 53, 57, 76, 77].map(inDays)).toEqual(["2 Tage", "13 Tage", "2 Wochen", "2 Wochen", "3 Wochen", "7 Wochen", "2 Monate", "2 Monate", "2 Monate", "3 Monate"]);
    expect([350, 351, 532, 533, 1000].map(inDays)).toEqual(["11 Monate", "1 Jahr", "1 Jahr", "2 Jahre", "3 Jahre"]);
    expect([countdown("2026-12-13", NOW), countdown("2026", NOW), countdown(null, NOW)]).toEqual(["", "", ""]);
    expect([countdown("2026-12", NOW), countdown("2027-01", NOW), countdown("2026-11", NOW), countdown("2028-01", NOW), countdown("2027", NOW)]).toEqual(["Dezember", "Januar", "", "1 Jahr", "2027"]);
    expect([publishedText("2027-01", NOW), publishedText("2026-11", NOW)]).toEqual(["erscheint im Januar 2027", "erschienen 2026"]);
  });

  it("Zeitleiste erst ab 3 Büchern mit Start und Ende, mit längster Pause", () => {
    const books = [timed("a", "2026-01-01T00:00", "2026-01-15T00:00"), timed("b", "2026-01-10T00:00", "2026-02-01T00:00"), timed("c", "2026-04-01T00:00", "2026-04-10T00:00")];
    const t = timeline([...books, timed("alt", null, null), { ...timed("nach", null, null), days: 3 }], 2026);
    expect(t?.bars.map((b) => b.book.id)).toEqual(["a", "b", "c"]);
    expect(t?.bars[0].from).toBe(0);
    expect(t?.pauseWeeks).toBe(8);
    expect(timeline(books.slice(0, 2), 2026)).toBeNull();
  });

  it("beide gelesen nach Titel, uneinig erst ab 3 Sternen Unterschied", () => {
    const mine = [{ ...book("Momo", 3), title: "Momo" }, { ...book("Gym", 1), title: "Gym" }, book("Nur ich", 2)];
    const r = bothRead(mine, [{ title: "momo", rating: 0 }, { title: "Gym", rating: 2 }]);
    expect(r.both.map((b) => [b.title, b.mine, b.theirs])).toEqual([["Momo", 3, 0], ["Gym", 1, 2]]);
    expect(r.apart?.title).toBe("Momo");
    expect(bothRead(mine, [{ title: "Gym", rating: 2 }]).apart).toBeNull();
  });

  it("viele Freunde: Rangliste mit dir, gemeinsame Bücher nach Anzahl Freunde, Podest, größter Streit", () => {
    const mine = [book("Momo", 3), book("Gym", 1), book("Eva", 2)];
    const r = friendsRound(mine, [
      { name: "A", books: [{ title: "Momo", rating: 0 }, { title: "Gym", rating: 1 }, { title: "", rating: 2 }, { title: "", rating: 2 }] },
      { name: "B", books: [{ title: "Gym", rating: 2 }] },
      { name: "C", books: [] },
    ]);
    expect(r.ranking.map((x) => [x.name, x.n])).toEqual([["Du", 3], ["A", 3], ["B", 1], ["C", 0]]);
    expect(r.together.map((b) => [b.title, b.friends.map((f) => f.name)])).toEqual([["Gym", ["A", "B"]], ["Momo", ["A"]]]);
    expect(r.podium.map((p) => [p.name, p.n])).toEqual([["A", 2], ["B", 1]]);
    expect(r.apart).toEqual({ name: "A", title: "Momo", diff: 3 });
  });

  it("Teilen-Fächer: Lieblinge zuerst, ohne Abgebrochene, höchstens 5", () => {
    const fan = shareFan([book("a", 1), book("b", 3), book("c", 0), book("d", 2), book("e", 1), book("f", 1), book("g", 2)]);
    expect(fan.map((b) => b.id)).toEqual(["b", "d", "g", "a", "e"]);
  });

  it("Lieblingsgenre: Ausweich-Genre verliert bei Gleichstand", () => {
    const g = (id: string, genre: string) => ({ ...book(id, 2, 2026), genre });
    expect(topGenre([g("a", "Jugendbuch"), g("b", "Jugendbuch"), g("c", "Dystopie"), g("d", "Dystopie")])?.genre).toBe("Dystopie");
    expect(topGenre([g("a", "Jugendbuch"), g("b", "Jugendbuch"), g("c", "Jugendbuch"), g("d", "Dystopie"), g("e", "Dystopie")])?.genre).toBe("Jugendbuch");
  });

  it("Genre, Autor:in, Zeitreise und Monat erst mit genug Daten", () => {
    const b = (id: string, rating: number, extra: Partial<Book>) => ({ ...book(id, rating, 2026), ...extra });
    const books = [
      b("a", 3, { genre: "Thriller", author: "Kessler", published: "2019-01-01", finished: "2026-03-02T20:00" }),
      b("b", 2, { genre: "Thriller", author: "Kessler", published: "2024", finished: "2026-03-20T20:00" }),
      b("c", 1, { genre: "Roman", author: "Weir", published: "2011-05", finished: "2026-07-01T20:00" }),
      b("d", 0, { genre: "Roman", author: "Weir", published: "1990", finished: "2026-07-02T20:00" }),
    ];
    expect(topGenre(books)?.genre).toBe("Thriller");
    expect(authorOfYear(books)?.author).toBe("Kessler");
    const t = timeTravel(books);
    expect([t?.oldest.id, t?.newest.id, t?.avg]).toEqual(["c", "b", 2018]);
    expect(bestMonth(books)?.month).toBe("März");
    const few = books.slice(0, 2);
    expect([topGenre(few), timeTravel(few), bestMonth(few), authorOfYear([books[0], books[2]])]).toEqual([null, null, null, null]);
    expect(bestMonth([...few, b("x", 2, { finished: "2026-01-01" })])).toBeNull();
  });

  it("Buch des Jahres aus der besten Stufe, mindestens 3 Sterne", () => {
    expect(crownChoices([book("a", 5), book("b", 4)]).map((b) => b.id)).toEqual(["a"]);
    expect(crownChoices([book("b", 4), book("c", 3)]).map((b) => b.id)).toEqual(["b"]);
    expect(crownChoices([book("c", 2), book("d", null)])).toEqual([]);
  });

  it("Krönung: nie mehr Reihen als Spalten, mindestens drei Spalten", () => {
    expect([2, 9, 10, 16, 17, 40].map(crownCols)).toEqual([3, 3, 4, 4, 5, 7]);
  });

  it("Einziger Kandidat ist automatisch Buch des Jahres, sonst nur das gekrönte", () => {
    expect(yearKing([book("a", 3), book("b", 2)])?.id).toBe("a");
    expect(yearKing([book("a", 3), book("b", 3)])).toBeUndefined();
    expect(yearKing([book("a", 3), { ...book("b", 3), crown: true }])?.id).toBe("b");
    expect(yearKing([book("c", 1)])).toBeUndefined();
  });

  it("Erstausgabe schlägt Neuauflage", () => {
    expect(firstYear({ ...book("o", 3), published: "2021-05-01", firstYear: 1949 })).toBe(1949);
    expect(firstYear({ ...book("o", 3), published: "2021" })).toBe(2021);
    expect(firstYear(book("o", 3))).toBe(0);
  });
});

describe("Seiten im Rückblick", () => {
  const b = (id: string, pages: number | null, rating = 2) => ({ id, title: id, author: "", status: "gelesen" as const, rating, year: 2026, pages });
  it("zählt nur gelesene mit Seitenzahl, dickstes und dünnstes bei Gleichstand alle", () => {
    const p = pageStats([b("a", 554), b("b", 169), b("c", 169), b("d", 900, 0), b("e", null)]);
    expect(p?.total).toBe(892);
    expect(p?.thickest.map((x) => x.id)).toEqual(["a"]);
    expect(p?.thinnest.map((x) => x.id)).toEqual(["b", "c"]);
    expect(pageStats([b("a", 554), b("e", null)])).toBeNull();
  });
  it("rechnet die Stapelhöhe und schreibt sie lesbar", () => {
    expect(stackCm(3875, 12)).toBe(31);
    expect(stackCm(10, 0)).toBe(1);
    expect(heightText(31)).toBe("31 cm");
    expect(heightText(245)).toBe("2,45 m");
  });
});

describe("Stapel im Vergleich", () => {
  it("zählt nur gelesene mit Seitenzahl", () => {
    expect(stackOf([{ rating: 2, pages: 3875 }, { rating: 0, pages: 900 }, { rating: 1, pages: null }])).toBe(stackCm(3875, 1));
    expect(stackOf([{ rating: 0, pages: 900 }])).toBe(0);
  });
});

describe("Höhenvergleich, Jahre, Wischen", () => {
  it("nimmt das Beispiel mit der ähnlichsten Höhe", () => {
    expect(heightExample(2)).toBe("eine Kirschtomate");
    expect(heightExample(26)).toBe("eine Gurke");
    expect(heightExample(145)).toBe("eine Kuh");
    expect(heightExample(560)).toBe("eine Giraffe");
    expect(heightExample(5000)).toBe("ein Kirchturm");
    expect(heightExample(50000)).toBe("die Freiheitsstatue");
  });

  it("findet das Nachbarjahr", () => {
    const years = [2026, 2025, 2024];
    expect(neighborYear(years, 2025, 1)).toBe(2024);
    expect(neighborYear(years, 2025, -1)).toBe(2026);
    expect(neighborYear(years, 2026, -1)).toBeNull();
    expect(neighborYear(years, 2024, 1)).toBeNull();
    expect(neighborYear(years, 1999, 1)).toBeNull();
  });

  it("wertet nur deutliches waagerechtes Wischen", () => {
    expect(swipeDir(-100, 10)).toBe(1);
    expect(swipeDir(100, 10)).toBe(-1);
    expect(swipeDir(-30, 0)).toBeNull();
    expect(swipeDir(-100, 90)).toBeNull();
  });
});

describe("Alle Jahre sortiert nach Autor", () => {
  const mk = (id: string, author: string, year: number): Book => ({ id, title: id, author, status: "gelesen", rating: 2, year }) as Book;
  it("authorKey nimmt den Nachnamen des ersten Autors", () => {
    expect(authorKey("Sarah Kuttner")).toBe("kuttner");
    expect(authorKey("Eva Lohmann & Max Frisch")).toBe("lohmann");
  });
  it("sortiert nach Autor, dann Jahr", () => {
    const list = shelves([mk("a", "Zoe Zed", 2020), mk("b", "Anna Abel", 2024), mk("c", "Anna Abel", 2019)], true);
    expect(list[0].books.map((b) => b.id)).toEqual(["c", "b", "a"]);
  });
});

describe("Lebenswerk", () => {
  it("fasst alle Jahre zusammen", () => {
    const l = lifetime([book("a", 5, 2020), book("b", 0, 2021), book("c", 2, 2022), book("d", null, 2022, "merk")]);
    expect([l.year, l.read, l.aborted, l.highlights.length, l.books.length]).toEqual([0, 2, 1, 1, 3]);
  });
  it("zählt mehrfach gelesene Bücher nur einmal", () => {
    const l = lifetime(readings([{ ...book("a", 3, 2024), reads: [{ year: 2020 }, { year: 2022 }] }, book("b", 2, 2023)]));
    expect([l.read, l.books.map((x) => [x.id, x.year])]).toEqual([2, [["a", 2024], ["b", 2023]]]);
  });
});

describe("Lieblingsautoren", () => {
  // [Sterne, Lesejahr] je Buch
  const by = (author: string, ...list: [number | null, number | null][]) => list.map(([r, y], i) => ({ ...book(`${author}${i}`, r, y as number), author }));
  const all = (books: Book[]) => favoriteWriters(books, 2026).map((a) => `${a.title}: ${a.name}, ${a.why}`);
  const other = by("Z Rest", [3, 2024], [3, 2024], [3, 2024]);
  it("vergibt jeden Titel an die passende Person", () => {
    const [k1, k2, ...k] = by("K Krone", [4, 2023], [4, 2024], [3, 2024]);
    const [w, ...ws] = by("W Wieder", [3, 2024], [3, 2024], [3, 2025]);
    const list = all([
      ...by("A Note", [5, 2023], [5, 2024], [5, 2025]),
      ...by("B Viel", ...Array.from({ length: 9 }, (_, i): [number, number] => [3, 2018 + (i % 8)])),
      ...by("C Treu", [3, 2014], [3, 2016], [3, 2018], [3, 2020], [3, 2022], [3, 2024]),
      ...by("D Sicher", [4, 2023], [4, 2024], [4, 2025], [5, 2025]),
      ...by("E Neu", [2, 2025], [3, 2026], [3, 2026]),
      ...by("F Pause", [2, 2017], [3, 2022], [3, 2022]),
      { ...k1, crown: true },
      { ...k2, crown: true },
      ...k,
      ...by("G Binge", [3, 2024], [3, 2024], [3, 2024], [3, 2024]),
      { ...w, reads: [{ year: 2022 }, { year: 2023 }] },
      ...ws,
      ...by("H Besser", [2, 2022], [2, 2022], [4, 2024], [4, 2024]),
      ...by("I Bahn", [1, 2024], [5, 2024], [3, 2025]),
      ...by("J Hass", [2, 2022], [2, 2023], [3, 2024], [2, 2025]),
    ]);
    expect(list).toEqual([
      "Beste Noten: A Note, 5,0 Sterne im Schnitt",
      "Am meisten gelesen: B Viel, 9 Bücher",
      "Längste Treue: C Treu, 2014 bis 2024",
      "Nie enttäuscht: D Sicher, Nie unter 4 Sternen",
      "Kronensammler: K Krone, 2-mal Buch des Jahres",
      "Binge: G Binge, 4 Bücher in 2024",
      "Wiederholungstäter: W Wieder, 2-mal noch mal gelesen",
      "Wird immer besser: H Besser, Erst 2,0, jetzt 4,0 Sterne",
      "Neuentdeckung: E Neu, Neu seit 2025",
      "Comeback: F Pause, Nach 5 Jahren Pause",
      "Achterbahn: I Bahn, Von 1 bis 5 Sterne",
      "Hassliebe: J Hass, 4 Bücher, nur 2,3 Sterne",
    ]);
  });
  it("ohne sinnvolle Auswahl kein Titel: nur eine Person, Gleichstand oder zu wenig", () => {
    expect(all(by("A Allein", [5, 2020], [5, 2021], [5, 2026]))).toEqual([]);
    expect(all([...other, ...by("Y Rest", [3, 2024], [3, 2024], [3, 2024])])).toEqual([]);
  });
  it("eine Person kann mehrere gewinnen, Cover beste zuerst", () => {
    const list = favoriteWriters([...by("A Alles", [4, 2020], [5, 2021], [4, 2026], [4, 2026]), ...other], 2026).filter((a) => a.name === "A Alles");
    expect(list.map((a) => [a.name, a.title])).toEqual(["Beste Noten", "Am meisten gelesen", "Längste Treue", "Nie enttäuscht", "Comeback"].map((t) => ["A Alles", t]));
    expect(list[0].books[0].rating).toBe(5);
  });
  it("frühere Lesungen zählen zum Zeitraum, ohne Lesejahr keine Neuentdeckung", () => {
    const [x, ...more] = by("A Alt", [3, 2026], [3, 2026], [3, 2026]);
    expect(all([{ ...x, reads: [{ year: 2019 }] }, ...more, ...other])).toContain("Längste Treue: A Alt, 2019 bis 2026");
    expect(all([x, ...more, ...other])).toContain("Neuentdeckung: A Alt, Neu seit 2026");
    expect(all([...more, { ...x, year: null }, ...other])).toEqual(["Binge: Z Rest, 3 Bücher in 2024"]);
  });
  it("wer gerade wieder liest, zählt keine Lesung und keine Krone doppelt", () => {
    const [x, ...more] = by("A Lese", [3, 2024], [3, 2024], [3, 2024]);
    const books = [{ ...x, status: "lese" as const, year: null, reads: [{ year: 2022, crown: true }, { year: 2024, crown: true }] }, ...more, ...other];
    const list = all(lifetime(readings(books)).books);
    expect(list).toContain("Kronensammler: A Lese, 2-mal Buch des Jahres");
    expect(list.join()).not.toContain("Wiederholungstäter");
  });
  it("unter 3 gelesenen Büchern nichts, abgebrochene zählen nicht", () => {
    expect(all([...by("A Eins", [5, 2026], [5, 2026], [0, 2026]), ...by("B Zwei", [5, 2026], [5, 2026], [null, 2026])])).toEqual([]);
  });
  it("Schreibweisen gelten als eine Person", () => {
    expect(all([...by("J. K. Rowling", [5, 2025], [5, 2025]), ...by("Joanne K. Rowling, Jack Thorne", [4, 2025]), ...other])).toContain("Beste Noten: J. K. Rowling, 4,7 Sterne im Schnitt");
  });
});

describe("Story-Seite", () => {
  it("steht mindestens 9 s und 4 s länger als die längste Animation", () => {
    expect(slideMs([])).toBe(9000);
    expect(slideMs([1200, Infinity, NaN])).toBe(9000);
    expect(slideMs([8000, 3000])).toBe(12000);
  });
});

describe("CSV-Export", () => {
  it("eine Zeile je Buch, Excel-tauglich, ohne Formeln", () => {
    const csv = booksCsv([
      { id: "1", title: 'Momo; "Zeit"', author: "=Ende", status: "gelesen", rating: 3, year: 2025, crown: true, reads: [{ year: 2019 }] },
      { id: "2", title: "Weg", author: "X", status: "gelesen", rating: 0, year: null },
      { id: "3", title: "Bald", author: "Y", status: "merk" },
    ]);
    const lines = csv.split("\r\n");
    expect(csv.startsWith("\uFEFFTitel;Autor;Status")).toBe(true);
    expect(lines[1]).toBe(`"Momo; ""Zeit""";'=Ende;Gelesen;3;2025;;;;;;ja;;2019;`);
    expect(lines[2]).toBe("Weg;X;Abgebrochen;;;;;;;;;;;");
    expect(lines[3]).toBe("Bald;Y;Merkliste;;;;;;;;;;;");
    expect(lines).toHaveLength(5);
  });
  it("CSV mit Notizen, nach Seite sortiert, ohne Seite ans Ende", () => {
    const n = (text: string, page: number | null, quote = false) => ({ id: text, bookId: "1", quote, text, page, added: "2026-12-26" });
    const csv = booksCsv([{ id: "1", title: "T", author: "A", status: "lese" }], [n("ohne", null), n("spät", 90, true), n("früh", 3)]);
    expect(csv).toContain('"S. 3: früh\nS. 90: „spät“\nohne"');
  });
});

describe("genreChoices", () => {
  const genres = ["Dystopie", "Klassiker", "Gegenwartsroman"];
  it("zeigt die KI-Top-3 in fester Reihenfolge, egal welches gewählt ist", () => {
    expect(genreChoices({ genre: "Dystopie", genres })).toEqual(genres);
    expect(genreChoices({ genre: "Klassiker", genres })).toEqual(genres);
  });
  it("selbst gewähltes Genre außerhalb der Top 3 steht vorn", () => {
    expect(genreChoices({ genre: "Horror", genres })).toEqual(["Horror", "Dystopie", "Klassiker"]);
  });
  it("ohne KI-Genres nur das gewählte", () => {
    expect(genreChoices({ genre: "Horror" })).toEqual(["Horror"]);
    expect(genreChoices({ genre: null })).toEqual([]);
  });
});

describe("Suchvorschläge", () => {
  it("Autor:innen mit Suchwort zuerst, dann Titel, höchstens 8", () => {
    const hit = (title: string, author: string) => ({ googleId: title, title, author });
    const hits = [hit("Harry Potter und die Kammer des Schreckens", "J.K. Rowling"), hit("Der Ruf des Kuckucks", "Robert Galbraith, J.K. Rowling")];
    expect(suggestions(hits, "rowling").map((s) => [s.kind, s.text])).toEqual([
      ["autor", "J.K. Rowling"],
      ["titel", "Harry Potter und die Kammer des Schreckens"],
      ["titel", "Der Ruf des Kuckucks"],
    ]);
    expect(suggestions(hits, "Kammer des")).toHaveLength(2);
    const twice = [...hits, hit("Aus dem Zaubererarchiv", "J. K. Rowling")];
    expect(suggestions(twice, "Rowling").filter((s) => s.kind === "autor").map((s) => s.text)).toEqual(["J.K. Rowling"]);
  });
});

describe("myCopy", () => {
  it("findet andere Ausgabe, gelesen gewinnt, fremdes Buch bleibt frei", () => {
    const mine = [
      { id: "a", title: "Yellowface", author: "R. F. Kuang", status: "merk" },
      { id: "b", title: "Yellowface", author: "Rebecca F. Kuang", status: "gelesen" },
    ] as Book[];
    expect(myCopy(mine, { googleId: "x", title: "Yellowface", author: "Kuang" })?.id).toBe("b");
    expect(myCopy(mine, { googleId: "x", title: "Babel", author: "Kuang" })).toBeUndefined();
  });
});

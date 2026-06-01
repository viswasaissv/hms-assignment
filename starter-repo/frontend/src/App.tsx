import { useCallback, useEffect, useState } from "react";
import { askAssistant, checkHealth, fetchBookings, fetchEvents } from "./api";

type Booking = {
  booking_id: string;
  room_type: string;
  checkin: string;
  checkout: string;
  status: string;
  amount_inr: number;
  source: string;
};

type Event = {
  event_id: string;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
};

type AskResult = {
  answer: string | null;
  sql: string | null;
  rows: Record<string, unknown>[];
  source?: string | null;
  type?: string;
  blocked?: boolean;
  refused?: boolean;
};

const PROPERTIES = [
  { id: "hotel_a", label: "Hotel Surya (Varanasi)" },
  { id: "hotel_b", label: "Coastal Stay PG (Bengaluru)" },
];

export default function App() {
  const [propertyId, setPropertyId] = useState("hotel_a");
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [events, setEvents] = useState<Event[]>([]);
  const [question, setQuestion] = useState("");
  const [askResult, setAskResult] = useState<AskResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [online, setOnline] = useState(true);

  const loadFeed = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const ok = await checkHealth();
      setOnline(ok);
      if (!ok) throw new Error("Backend unreachable");

      const [b, e] = await Promise.all([
        fetchBookings(propertyId),
        fetchEvents(propertyId),
      ]);
      setBookings(b.items || []);
      setEvents(e.events || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  }, [propertyId]);

  useEffect(() => {
    loadFeed();
    const interval = setInterval(loadFeed, 10000);
    return () => clearInterval(interval);
  }, [loadFeed]);

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setAsking(true);
    setAskResult(null);
    try {
      const result = await askAssistant(propertyId, question.trim());
      setAskResult(result);
    } catch (err) {
      setAskResult({
        answer: err instanceof Error ? err.message : "Ask failed",
        sql: null,
        rows: [],
      });
    } finally {
      setAsking(false);
    }
  }

  return (
    <div className="app">
      <header className="header">
        <h1>🏨 Owner Console</h1>
        <p className="subtitle">Apna hotel manage karo — data + guest messages</p>
        {!online && <span className="badge badge-warn">Offline</span>}
      </header>

      <section className="card">
        <label htmlFor="property">Property</label>
        <select
          id="property"
          value={propertyId}
          onChange={(e) => setPropertyId(e.target.value)}
        >
          {PROPERTIES.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
        </select>
      </section>

      <section className="card">
        <div className="section-head">
          <h2>Lifecycle Feed</h2>
          <button className="btn-sm" onClick={loadFeed} disabled={loading}>
            Refresh
          </button>
        </div>

        {loading && <p className="state">Loading feed…</p>}
        {error && !loading && (
          <p className="state state-error">{error}</p>
        )}
        {!loading && !error && bookings.length === 0 && events.length === 0 && (
          <p className="state">Koi activity nahi — abhi kuch nahi hua.</p>
        )}

        {!loading && !error && (
          <>
            <h3 className="subhead">Bookings ({bookings.length})</h3>
            <ul className="list">
              {bookings.map((b) => (
                <li key={b.booking_id} className="list-item">
                  <strong>{b.room_type}</strong> · {b.status}
                  <br />
                  <small>
                    {b.checkin} → {b.checkout} · ₹{b.amount_inr} · {b.source}
                  </small>
                </li>
              ))}
            </ul>

            <h3 className="subhead">Events ({events.length})</h3>
            <ul className="list">
              {events.map((ev) => (
                <li key={ev.event_id} className="list-item">
                  <strong>{ev.event_type}</strong>
                  <br />
                  <small>{new Date(ev.created_at).toLocaleString()}</small>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section className="card">
        <h2>Ask the Assistant</h2>
        <p className="hint">Data ya product help — Hinglish mein pucho</p>
        <form onSubmit={handleAsk}>
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="e.g. is mahine kitni booking aayi? / how do I change my rate?"
            rows={3}
          />
          <button type="submit" disabled={asking || !question.trim()}>
            {asking ? "Thinking…" : "Pucho"}
          </button>
        </form>

        {askResult && (
          <div className={`answer ${askResult.blocked ? "blocked" : ""}`}>
            <p>{askResult.answer}</p>
            {askResult.source && (
              <p className="cite">📄 Source: {askResult.source}</p>
            )}
            {askResult.sql && (
              <pre className="sql">{askResult.sql}</pre>
            )}
            {askResult.rows && askResult.rows.length > 0 && (
              <pre className="rows">{JSON.stringify(askResult.rows, null, 2)}</pre>
            )}
          </div>
        )}
      </section>

      <footer className="footer">
        HMS Capstone · polls every 10s
      </footer>
    </div>
  );
}

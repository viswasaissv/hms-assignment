const BASE = import.meta.env.VITE_BACKEND_URL || "http://localhost:8000";

export async function fetchBookings(propertyId: string) {
  const res = await fetch(`${BASE}/bookings?property_id=${propertyId}`);
  if (!res.ok) throw new Error(`Bookings failed: ${res.status}`);
  return res.json();
}

export async function fetchEvents(propertyId: string) {
  const res = await fetch(`${BASE}/events?property_id=${propertyId}`);
  if (!res.ok) throw new Error(`Events failed: ${res.status}`);
  return res.json();
}

export async function askAssistant(propertyId: string, question: string) {
  const res = await fetch(`${BASE}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ property_id: propertyId, question }),
  });
  if (!res.ok) throw new Error(`Ask failed: ${res.status}`);
  return res.json();
}

export async function checkHealth() {
  const res = await fetch(`${BASE}/health`);
  return res.ok;
}

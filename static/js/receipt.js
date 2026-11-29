// Live status: ask the server every 5 seconds and update the badge.
const badge = document.getElementById("order-status");
const url = badge.dataset.statusUrl;
const FINAL = ["completed", "cancelled"];

async function refresh() {
  try {
    const res = await fetch(url);
    if (!res.ok) return;
    const data = await res.json();
    badge.textContent = data.label;
    badge.className = "badge badge-" + data.status;
    if (FINAL.includes(data.status)) clearInterval(timer);  // stop when finished
  } catch (err) {
    // network hiccup: just try again on the next tick
  }
}

const timer = setInterval(refresh, 5000);
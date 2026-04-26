"""
Web Spending Tracker — Flask version of spending_bot.py
Pipeline: text input → keyword parser → JSON storage → monthly summary
"""

import json
import re
from pathlib import Path
from datetime import datetime, date
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)

DATA_FILE = Path("spendings.json")
CURRENCY = "UZS"

CATEGORY_KEYWORDS = {
    "food":          ["lunch", "dinner", "breakfast", "cafe", "restaurant", "food", "eat",
                      "eating", "grocery", "groceries", "supermarket", "meal", "pizza",
                      "burger", "sushi", "snack", "coffee", "tea", "bread", "fruit"],
    "transport":     ["taxi", "uber", "metro", "bus", "train", "flight", "airport", "car",
                      "transport", "fuel", "gas", "petrol", "ride", "travel", "parking", "toll"],
    "shopping":      ["bought", "buy", "shop", "shopping", "clothes", "dress", "shoes",
                      "mall", "store", "purchase", "jacket", "shirt", "pants", "bag"],
    "health":        ["doctor", "medicine", "pharmacy", "hospital", "health", "clinic",
                      "drug", "medical", "dentist", "gym", "fitness", "sport", "vitamin"],
    "entertainment": ["movie", "cinema", "concert", "game", "entertainment", "netflix",
                      "spotify", "theater", "show", "ticket", "event", "subscription"],
    "utilities":     ["electricity", "water", "internet", "phone", "bill", "utility",
                      "rent", "gas bill", "utilities", "service", "wifi"],
    "education":     ["book", "course", "school", "university", "tuition", "education",
                      "class", "training", "study", "lesson", "tutorial"],
}

CATEGORY_EMOJI = {
    "food": "🍽️", "transport": "🚌", "shopping": "🛍️",
    "health": "💊", "entertainment": "🎬", "utilities": "💡",
    "education": "📚", "other": "📦",
}

# ── DATA HELPERS ──────────────────────────────────────────────────────────────

def load_data() -> dict:
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text())
    return {}

def save_data(data: dict):
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2))

def month_key() -> str:
    return date.today().strftime("%Y-%m")

def add_spending(amount: float, category: str, description: str, raw: str) -> dict:
    data = load_data()
    mk = month_key()
    if mk not in data:
        data[mk] = []
    entry = {
        "id": len(data[mk]) + 1,
        "amount": amount,
        "category": category,
        "description": description,
        "raw": raw,
        "date": date.today().isoformat(),
        "time": datetime.now().strftime("%H:%M"),
    }
    data[mk].append(entry)
    save_data(data)
    return entry

def get_monthly_summary(mk: str | None = None) -> dict:
    data = load_data()
    mk = mk or month_key()
    entries = data.get(mk, [])
    by_cat: dict[str, float] = {}
    total = 0.0
    for e in entries:
        by_cat[e["category"]] = by_cat.get(e["category"], 0) + e["amount"]
        total += e["amount"]
    return {
        "month": mk,
        "total": total,
        "by_category": dict(sorted(by_cat.items(), key=lambda x: -x[1])),
        "entries": entries,
        "count": len(entries),
    }

# ── PARSER ────────────────────────────────────────────────────────────────────

def parse_spending(text: str) -> dict | None:
    """Extract amount + category from free-form text using regex + keywords."""
    # Find the first number (handles 50,000 / 50.000 / 50000 / 1.5M / 80K)
    num_pat = re.search(
        r"(\d[\d,\.]*)\s*([KkMm])?",
        text.replace(" ", ""),  # strip spaces so "50 000" works too
    )
    if not num_pat:
        return None

    raw_num = num_pat.group(1).replace(",", "").replace(".", "")
    multiplier = {"k": 1_000, "m": 1_000_000}.get((num_pat.group(2) or "").lower(), 1)
    try:
        amount = float(raw_num) * multiplier
    except ValueError:
        return None

    if amount <= 0:
        return None

    lower = text.lower()
    category = "other"
    for cat, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            category = cat
            break

    # Build a short description from non-numeric words
    words = re.sub(r"[\d,\.]+\s*[KkMm]?\b", "", text).split()
    desc_words = [w for w in words if len(w) > 2][:5]
    description = " ".join(desc_words).strip() or category

    return {"amount": amount, "category": category, "description": description}

# ── FORMATTERS ────────────────────────────────────────────────────────────────

def fmt_amount(amount: float) -> str:
    if amount >= 1_000_000:
        return f"{amount/1_000_000:.1f}M {CURRENCY}"
    if amount >= 1_000:
        return f"{amount/1_000:.0f}K {CURRENCY}"
    return f"{amount:.0f} {CURRENCY}"

# ── HTML TEMPLATE ─────────────────────────────────────────────────────────────

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spending Tracker</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: system-ui, sans-serif; background: #0f1117; color: #e2e8f0; min-height: 100vh; }
  .container { max-width: 700px; margin: 0 auto; padding: 24px 16px; }
  h1 { font-size: 1.5rem; font-weight: 700; margin-bottom: 4px; }
  .subtitle { color: #718096; font-size: .875rem; margin-bottom: 24px; }

  .card { background: #1a1d27; border: 1px solid #2d3148; border-radius: 12px; padding: 20px; margin-bottom: 16px; }
  .card h2 { font-size: 1rem; font-weight: 600; margin-bottom: 14px; color: #a0aec0; text-transform: uppercase; letter-spacing: .05em; }

  .input-row { display: flex; gap: 8px; }
  input[type=text] {
    flex: 1; background: #0f1117; border: 1px solid #2d3148; border-radius: 8px;
    color: #e2e8f0; font-size: 1rem; padding: 10px 14px; outline: none;
  }
  input[type=text]:focus { border-color: #667eea; }
  input[type=text]::placeholder { color: #4a5568; }
  button {
    background: #667eea; color: #fff; border: none; border-radius: 8px;
    padding: 10px 18px; font-size: .9rem; font-weight: 600; cursor: pointer; white-space: nowrap;
  }
  button:hover { background: #5a67d8; }
  button.danger { background: #e53e3e; font-size: .75rem; padding: 4px 10px; }
  button.danger:hover { background: #c53030; }

  #status { margin-top: 10px; font-size: .875rem; min-height: 20px; }
  .ok  { color: #68d391; }
  .err { color: #fc8181; }

  .entry { display: flex; align-items: center; gap: 10px; padding: 10px 0; border-bottom: 1px solid #1e2130; }
  .entry:last-child { border-bottom: none; }
  .entry-emoji { font-size: 1.2rem; width: 28px; text-align: center; }
  .entry-info { flex: 1; }
  .entry-desc { font-size: .95rem; }
  .entry-meta { font-size: .75rem; color: #718096; }
  .entry-amount { font-weight: 700; font-size: .95rem; color: #90cdf4; white-space: nowrap; }

  .bar-row { margin-bottom: 12px; }
  .bar-label { display: flex; justify-content: space-between; font-size: .85rem; margin-bottom: 4px; }
  .bar-track { background: #2d3148; border-radius: 4px; height: 8px; }
  .bar-fill  { background: #667eea; border-radius: 4px; height: 8px; transition: width .4s; }

  .total-row { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 16px; }
  .total-label { color: #a0aec0; font-size: .875rem; }
  .total-value { font-size: 1.4rem; font-weight: 700; color: #90cdf4; }

  #entries-list, #summary-body { min-height: 40px; }
  .empty { color: #4a5568; font-size: .875rem; padding: 8px 0; }
</style>
</head>
<body>
<div class="container">
  <h1>💸 Spending Tracker</h1>
  <p class="subtitle">Type what you spent — amount + description. E.g. <em>50000 lunch</em> or <em>taxi 30000</em></p>

  <div class="card">
    <h2>Add Spending</h2>
    <div class="input-row">
      <input type="text" id="spending-input" placeholder="80000 taxi to airport" autocomplete="off">
      <button onclick="addSpending()">Add</button>
    </div>
    <div id="status"></div>
  </div>

  <div class="card">
    <h2>This Month Summary</h2>
    <div id="summary-body"><div class="empty">No entries yet.</div></div>
  </div>

  <div class="card">
    <h2>Recent Entries</h2>
    <div id="entries-list"><div class="empty">No entries yet.</div></div>
  </div>
</div>

<script>
const fmt = s => s;

async function addSpending() {
  const input = document.getElementById('spending-input');
  const status = document.getElementById('status');
  const text = input.value.trim();
  if (!text) return;

  status.innerHTML = '<span style="color:#718096">Parsing…</span>';
  try {
    const res = await fetch('/add', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text})
    });
    const data = await res.json();
    if (data.error) {
      status.innerHTML = `<span class="err">❌ ${data.error}</span>`;
    } else {
      status.innerHTML = `<span class="ok">✅ Recorded: ${data.description} — ${data.amount_fmt}</span>`;
      input.value = '';
      loadEntries();
      loadSummary();
    }
  } catch(e) {
    status.innerHTML = `<span class="err">❌ Request failed</span>`;
  }
}

async function undo(id, mk) {
  await fetch('/undo', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({id, month: mk})});
  loadEntries();
  loadSummary();
}

async function loadEntries() {
  const res = await fetch('/entries');
  const data = await res.json();
  const el = document.getElementById('entries-list');
  if (!data.length) { el.innerHTML = '<div class="empty">No entries yet.</div>'; return; }
  el.innerHTML = data.map(e => `
    <div class="entry">
      <div class="entry-emoji">${e.emoji}</div>
      <div class="entry-info">
        <div class="entry-desc">${e.description}</div>
        <div class="entry-meta">${e.category} · ${e.date} ${e.time}</div>
      </div>
      <div class="entry-amount">${e.amount_fmt}</div>
      <button class="danger" onclick="undo(${e.id}, '${e.month}')">✕</button>
    </div>`).join('');
}

async function loadSummary() {
  const res = await fetch('/summary');
  const d = await res.json();
  const el = document.getElementById('summary-body');
  if (!d.count) { el.innerHTML = '<div class="empty">No entries yet.</div>'; return; }
  const bars = Object.entries(d.by_category).map(([cat, amt]) => {
    const pct = (amt / d.total * 100).toFixed(0);
    const emoji = d.emoji[cat] || '📦';
    return `<div class="bar-row">
      <div class="bar-label"><span>${emoji} ${cat}</span><span>${d.fmt[cat]} (${pct}%)</span></div>
      <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
    </div>`;
  }).join('');
  el.innerHTML = `
    <div class="total-row">
      <span class="total-label">${d.month_name} · ${d.count} entries</span>
      <span class="total-value">${d.total_fmt}</span>
    </div>
    ${bars}`;
}

document.getElementById('spending-input').addEventListener('keydown', e => {
  if (e.key === 'Enter') addSpending();
});

loadEntries();
loadSummary();
</script>
</body>
</html>
"""

# ── ROUTES ────────────────────────────────────────────────────────────────────

@app.get("/")
def index():
    return render_template_string(HTML)

@app.post("/add")
def add():
    text = (request.json or {}).get("text", "").strip()
    if not text:
        return jsonify({"error": "Empty input"})
    parsed = parse_spending(text)
    if not parsed:
        return jsonify({"error": "Couldn't detect an amount. Try: '50000 lunch'"})
    entry = add_spending(parsed["amount"], parsed["category"], parsed["description"], text)
    return jsonify({**entry, "amount_fmt": fmt_amount(entry["amount"])})

@app.post("/undo")
def undo():
    body = request.json or {}
    entry_id, mk = body.get("id"), body.get("month")
    data = load_data()
    if mk in data:
        data[mk] = [e for e in data[mk] if e["id"] != entry_id]
        save_data(data)
    return jsonify({"ok": True})

@app.get("/entries")
def entries():
    summary = get_monthly_summary()
    result = []
    for e in reversed(summary["entries"][-20:]):
        result.append({
            **e,
            "emoji": CATEGORY_EMOJI.get(e["category"], "📦"),
            "amount_fmt": fmt_amount(e["amount"]),
            "month": summary["month"],
        })
    return jsonify(result)

@app.get("/summary")
def summary():
    s = get_monthly_summary()
    year, m = s["month"].split("-")
    month_name = datetime(int(year), int(m), 1).strftime("%B %Y")
    return jsonify({
        "month_name": month_name,
        "total": s["total"],
        "total_fmt": fmt_amount(s["total"]),
        "by_category": s["by_category"],
        "fmt": {cat: fmt_amount(amt) for cat, amt in s["by_category"].items()},
        "emoji": CATEGORY_EMOJI,
        "count": s["count"],
    })

if __name__ == "__main__":
    print("Spending Tracker running at http://localhost:7860")
    app.run(host="0.0.0.0", port=7860, debug=False)

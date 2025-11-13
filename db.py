import os, sqlite3, time, json

DB_PATH = os.getenv("DB_PATH", "./data.db")
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.execute("PRAGMA journal_mode=WAL")

def _table_has_column(table: str, column: str) -> bool:
    cur = _conn.execute(f"PRAGMA table_info({table})")
    cols = [r[1] for r in cur.fetchall()]
    return column in cols

_conn.executescript("""
CREATE TABLE IF NOT EXISTS seen_pairs(
  pairAddress TEXT PRIMARY KEY,
  tokenAddress TEXT NOT NULL,
  firstSeen INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS holder_balances(
  tokenAddress TEXT NOT NULL,
  holder TEXT NOT NULL,
  last_amount TEXT NOT NULL,
  updatedAt INTEGER NOT NULL,
  PRIMARY KEY(tokenAddress, holder)
);
CREATE TABLE IF NOT EXISTS posted_pairs(
  pairAddress TEXT PRIMARY KEY,
  lastPosted INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS watchlist(
  tokenAddress TEXT PRIMARY KEY,
  riskLabel TEXT NOT NULL,
  intervalSec INTEGER NOT NULL,
  holdersJson TEXT NOT NULL,
  addedAt INTEGER NOT NULL,
  lastChecked INTEGER NOT NULL
);
""")
_conn.commit()

# añadir columnas nuevas si faltan
if not _table_has_column("watchlist", "symbol"):
    try:
        _conn.execute("ALTER TABLE watchlist ADD COLUMN symbol TEXT DEFAULT ''")
        _conn.commit()
    except sqlite3.OperationalError:
        pass

if not _table_has_column("watchlist", "name"):
    try:
        _conn.execute("ALTER TABLE watchlist ADD COLUMN name TEXT DEFAULT ''")
        _conn.commit()
    except sqlite3.OperationalError:
        pass

def get_holder_balance(token: str, holder: str) -> str | None:
    cur = _conn.execute(
        "SELECT last_amount FROM holder_balances WHERE tokenAddress=? AND holder=?",
        (token, holder),
    )
    row = cur.fetchone()
    return row[0] if row else None

def upsert_holder_balance(token: str, holder: str, amount: str) -> None:
    _conn.execute(
        """INSERT INTO holder_balances(tokenAddress, holder, last_amount, updatedAt)
           VALUES(?,?,?,?)
           ON CONFLICT(tokenAddress, holder) DO UPDATE SET last_amount=excluded.last_amount, updatedAt=excluded.updatedAt
        """,
        (token, holder, amount, int(time.time()*1000)),
    )
    _conn.commit()

def already_posted_pair(pair_address: str) -> bool:
    cur = _conn.execute("SELECT 1 FROM posted_pairs WHERE pairAddress=?", (pair_address,))
    return cur.fetchone() is not None

def mark_pair_posted(pair_address: str):
    _conn.execute(
        "INSERT INTO posted_pairs(pairAddress, lastPosted) VALUES(?,?) "
        "ON CONFLICT(pairAddress) DO UPDATE SET lastPosted=excluded.lastPosted",
        (pair_address, int(time.time()*1000)),
    )
    _conn.commit()

def watchlist_add(token_address: str, risk_label: str, interval_sec: int,
                  holders: list[str], symbol: str = "", name: str = ""):
    now = int(time.time())
    holders_json = json.dumps(holders)
    _conn.execute(
        """INSERT INTO watchlist(tokenAddress, riskLabel, intervalSec, holdersJson, addedAt, lastChecked, symbol, name)
           VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(tokenAddress) DO UPDATE SET
              riskLabel=excluded.riskLabel,
              intervalSec=excluded.intervalSec,
              holdersJson=excluded.holdersJson,
              symbol=excluded.symbol,
              name=excluded.name
        """,
        (token_address, risk_label, interval_sec, holders_json, now, 0, symbol, name),
    )
    _conn.commit()

def watchlist_due(max_items: int = 500):
    ttl_h = int(os.getenv("WATCH_TTL_HOURS", "24"))
    min_added = int(time.time()) - ttl_h * 3600
    cur = _conn.execute(
        """SELECT tokenAddress, riskLabel, intervalSec, holdersJson, addedAt, lastChecked, symbol, name
           FROM watchlist
           WHERE addedAt >= ? AND (lastChecked = 0 OR (lastChecked + intervalSec) <= ?)
           ORDER BY lastChecked ASC
           LIMIT ?""",
        (min_added, int(time.time()), max_items),
    )
    items = []
    for r in cur.fetchall():
        items.append({
            "tokenAddress": r[0],
            "riskLabel": r[1],
            "intervalSec": int(r[2]),
            "holders": json.loads(r[3] or "[]"),
            "addedAt": int(r[4]),
            "lastChecked": int(r[5]),
            "symbol": r[6] or "",
            "name": r[7] or "",
        })
    return items

def watchlist_touch(token_address: str):
    _conn.execute("UPDATE watchlist SET lastChecked=? WHERE tokenAddress=?", (int(time.time()), token_address))
    _conn.commit()

def watchlist_count():
    cur = _conn.execute("SELECT COUNT(*) FROM watchlist")
    return int(cur.fetchone()[0])

def watchlist_trim(max_items: int):
    cur = _conn.execute(
        """SELECT tokenAddress FROM watchlist
           ORDER BY CASE riskLabel
                     WHEN 'SCAM' THEN 0
                     WHEN 'HIGH' THEN 1
                     WHEN 'MED'  THEN 2
                     WHEN 'LOW'  THEN 3
                     ELSE 4 END,
                    addedAt DESC"""
    )
    rows = [r[0] for r in cur.fetchall()]
    if len(rows) <= max_items:
        return 0
    to_delete = rows[max_items:]
    _conn.executemany("DELETE FROM watchlist WHERE tokenAddress=?", [(x,) for x in to_delete])
    _conn.commit()
    return len(to_delete)

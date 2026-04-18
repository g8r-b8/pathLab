#!/usr/bin/env python3
"""Identify papers relevant to quantitative finance and emit the paper ids
to /data/machine_favorites.json.

Scoring rules (a paper is 'quant-finance relevant' if it scores ≥ threshold):

  +3  faculty is in an MFE/MFin/Finance/CFRM program bucket
  +3  primary_field matches a finance-adjacent field
      (Economics, Econometrics and Finance / Economics / Business)
  +2  primary_subfield is a finance-adjacent subfield
  +2  title contains a strong quant-finance keyword
      (Black-Scholes, volatility, derivative, option pricing, hedging,
       portfolio optimization, yield curve, value-at-risk, stochastic volatility,
       market microstructure, algorithmic trading, risk premia, ...)
  +1  venue is a finance/econ journal
  +1  title contains a weaker finance keyword
      (portfolio, risk, finance, market, asset, pricing, investment, bond,
       equity, interest rate, Monte Carlo, econometric, ...)

Threshold: 4 (at least two independent signals).
"""
import json, re, sqlite3
from pathlib import Path

HERE = Path(__file__).parent
OUT  = HERE / "graph_data" / "machine_favorites.json"
DB   = HERE.parent / "quant_programs.db"

QUANT_PROGRAM_RE = re.compile(
    r"mfe|mfin|cfrm|mqf|mafn|mmf|qcf|quant|financial math|"
    r"math\s*finance|mathematical finance|probabilit|finance|economics",
    re.I)

FINANCE_FIELDS = {
    "Economics, Econometrics and Finance",
    "Economics",
    "Business, Management and Accounting",
    "Business",
    "Decision Sciences",
}

FINANCE_SUBFIELDS = {
    "Finance", "Economics and Econometrics",
    "Statistics, Probability and Uncertainty",
    "Applied Mathematics",
    "Accounting", "Management Science and Operations Research",
    "Strategy and Management",
}

STRONG_KWS = [
    "black-scholes", "black scholes", "option pricing", "options pricing",
    "volatility smile", "stochastic volatility", "volatility surface",
    "volatility modeling", "implied volatility",
    "derivative pricing", "pricing of derivatives",
    "portfolio optimization", "portfolio selection",
    "hedging", "optimal hedging", "dynamic hedging",
    "yield curve", "interest rate model", "term structure",
    "value-at-risk", "value at risk",  "expected shortfall",
    "market microstructure", "high-frequency trading", "high frequency trading",
    "algorithmic trading", "algorithmic execution",
    "limit order book", "market making",
    "risk parity", "risk premia", "factor investing",
    "credit risk", "default risk", "cds", "credit default swap",
    "monte carlo pricing", "american option", "exotic option",
    "libor", "sabr model", "heston model",
    "merton model", "kelly criterion",
    "cvar", "coherent risk", "tail risk",
]

WEAK_KWS = [
    "portfolio", "finance", "financial", "derivative",
    "market", "asset pricing", "asset",
    "investment", "investor", "bond", "equity",
    "pricing", "hedge",
    "interest rate",
    "volatility",
    "risk", "risk management", "risk measure",
    "trading", "execution",
    "monte carlo",
    "econometric", "economic", "arbitrage",
    "mean-variance", "cvar",
    "stochastic", "stochastic control", "stochastic differential",
]

FINANCE_VENUE_KWS = [
    "finance", "financial", "econometrica", "econ",
    "quantitative finance", "review of financial", "journal of financial",
    "mathematical finance", "operations research", "risk",
    "banking", "portfolio management", "derivatives",
]


def kw_hit(text, kws):
    t = text.lower()
    for k in kws:
        if k in t:
            return k
    return None


def score(row):
    s = 0
    hits = []
    prog = (row["program"] or "").lower()
    if QUANT_PROGRAM_RE.search(prog):
        s += 3; hits.append("prog")
    field = row["primary_field"] or ""
    if field in FINANCE_FIELDS:
        s += 3; hits.append(f"field:{field}")
    sub = row["primary_subfield"] or ""
    if sub in FINANCE_SUBFIELDS:
        s += 2; hits.append(f"sub:{sub}")

    title = row["title"] or ""
    k = kw_hit(title, STRONG_KWS)
    if k: s += 2; hits.append(f"strong:{k}")

    venue = (row["venue"] or "").lower()
    if any(v in venue for v in FINANCE_VENUE_KWS):
        s += 1; hits.append(f"venue:{venue[:30]}")

    wk = kw_hit(title, WEAK_KWS)
    if wk and not k:
        s += 1; hits.append(f"weak:{wk}")

    return s, hits


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    # Join papers with faculty to get program bucket
    rows = conn.execute("""
        SELECT p.school, p.faculty_name, p.openalex_work_id,
               p.title, p.primary_field, p.primary_subfield, p.venue,
               p.cited_by_count,
               f.program
        FROM papers p
        LEFT JOIN faculty f
          ON f.school = p.school AND f.name = p.faculty_name
        WHERE p.cited_by_count >= 10
    """).fetchall()

    print(f"scanning {len(rows):,} candidate papers")

    favs = []         # machine-favorited paper ids, using work_id-scoped id
    per_field_count = {}
    per_program_count = {}

    for r in rows:
        s, hits = score(r)
        if s < 4:
            continue
        # Use the work_id-scoped id so the same paper matches even though
        # the list view uses faculty-scoped paper ids; the PaperList also
        # checks machineFav.has(p.work_id).
        wid = r["openalex_work_id"]
        if not wid:
            continue
        fav_id = f"paper::{wid}"
        favs.append(fav_id)
        per_field_count[r["primary_field"]] = per_field_count.get(r["primary_field"], 0) + 1
        prog = (r["program"] or "").strip()
        per_program_count[prog] = per_program_count.get(prog, 0) + 1

    # dedupe (same work can be scored multiple times if two faculty co-authored)
    favs = sorted(set(favs))

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(favs, indent=0))
    print(f"\nwrote {len(favs):,} machine-favorited papers to {OUT}")
    print("\ntop contributing fields:")
    for f, n in sorted(per_field_count.items(), key=lambda x: -x[1])[:15]:
        print(f"  {f or '(none)':40s}  {n:>5,}")
    print("\ntop contributing programs:")
    for p, n in sorted(per_program_count.items(), key=lambda x: -x[1])[:10]:
        print(f"  {p[:40] or '(none)':40s}  {n:>5,}")


if __name__ == "__main__":
    main()

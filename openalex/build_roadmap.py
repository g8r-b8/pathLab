#!/usr/bin/env python3
"""Build a curated quant-finance learning roadmap from our papers table.

Each chapter targets a topic. For each chapter:
  - We keyword-match candidate papers by title (and venue as a weak signal).
  - Rank candidates by citation count.
  - Require the paper to already be in machine_favorites.json
    (so every roadmap paper is independently vouched for as relevant).
  - Take the top N per chapter.

Writes: openalex/graph_data/roadmap.json
"""
import json, re, sqlite3
from pathlib import Path

HERE = Path(__file__).parent
OUT  = HERE / "graph_data" / "roadmap.json"
DB   = HERE.parent / "quant_programs.db"
MACHINE_FAV_PATH = HERE / "graph_data" / "machine_favorites.json"

PAPERS_PER_CHAPTER = 6
MIN_CITES_FOR_ROADMAP = 20


def rx(kws):
    parts = [re.escape(k) for k in kws]
    return re.compile(r"\b(" + "|".join(parts) + r")\b", re.I)


CHAPTERS = [
    {
        "key": "foundations",
        "title": "Foundations of Asset Pricing",
        "summary": "Core theoretical building blocks: efficient markets, CAPM, "
                   "rational expectations, no-arbitrage pricing.",
        "level": "intro",
        "match": rx([
            "capital asset pricing", "efficient market", "no-arbitrage",
            "no arbitrage", "arbitrage pricing", "rational expectations",
            "state price", "complete market", "risk-neutral",
            "risk neutral", "martingale measure", "equilibrium asset pricing",
        ]),
    },
    {
        "key": "stochastic",
        "title": "Stochastic Calculus & Continuous-Time Finance",
        "summary": "Brownian motion, Itô calculus, and the continuous-time framework "
                   "that underpins modern derivatives pricing.",
        "level": "intermediate",
        "match": rx([
            "stochastic calculus", "itô", "ito's lemma", "brownian motion",
            "continuous-time", "continuous time finance",
            "stochastic differential equation", "girsanov",
            "malliavin", "backward stochastic",
        ]),
    },
    {
        "key": "options",
        "title": "Option Pricing & Volatility Models",
        "summary": "Black-Scholes, its descendants, and the long lineage of "
                   "volatility surface models (Heston, SABR, local-vol).",
        "level": "intermediate",
        "match": rx([
            "black-scholes", "black scholes", "option pricing",
            "stochastic volatility", "volatility smile", "volatility surface",
            "implied volatility", "sabr", "heston", "local volatility",
            "jump-diffusion", "jump diffusion", "exotic option",
            "american option", "barrier option",
        ]),
    },
    {
        "key": "fixed_income",
        "title": "Interest Rates & Fixed Income",
        "summary": "Term-structure models, bond pricing, and the rates ecosystem "
                   "(HJM, LIBOR market model, short rate).",
        "level": "intermediate",
        "match": rx([
            "yield curve", "term structure", "interest rate model",
            "short rate", "short-rate", "libor", "hjm",
            "heath-jarrow-morton", "heath jarrow morton",
            "forward rate", "bond pricing", "swaption", "bermudan",
        ]),
    },
    {
        "key": "portfolio",
        "title": "Portfolio Theory & Optimization",
        "summary": "From Markowitz mean-variance to factor models, Black-Litterman, "
                   "and robust / risk-parity allocation.",
        "level": "intermediate",
        "match": rx([
            "portfolio selection", "portfolio optimization", "mean-variance",
            "mean variance", "markowitz", "black-litterman", "factor model",
            "factor investing", "risk parity", "risk premia",
            "asset allocation", "robust portfolio", "kelly criterion",
            "sharpe ratio",
        ]),
    },
    {
        "key": "risk",
        "title": "Risk Management",
        "summary": "Measuring and managing market, credit, and systemic risk: "
                   "VaR, expected shortfall, coherent measures, credit models.",
        "level": "intermediate",
        "match": rx([
            "value-at-risk", "value at risk", "expected shortfall",
            "coherent risk", "risk measure", "tail risk", "cvar",
            "credit risk", "default risk", "credit default swap",
            "copula", "systemic risk", "stress test",
        ]),
    },
    {
        "key": "microstructure",
        "title": "Market Microstructure & Execution",
        "summary": "Limit order books, price impact, optimal execution, "
                   "and high-frequency dynamics.",
        "level": "advanced",
        "match": rx([
            "market microstructure", "limit order book", "order book",
            "price impact", "market impact", "optimal execution",
            "almgren", "high-frequency trading", "high frequency trading",
            "market making", "algorithmic trading", "algorithmic execution",
            "liquidity provision", "adverse selection",
        ]),
    },
    {
        "key": "econometrics",
        "title": "Financial Econometrics & Time Series",
        "summary": "GARCH, cointegration, realized volatility, and the statistical "
                   "toolkit for empirical finance.",
        "level": "intermediate",
        "match": rx([
            "garch", "arch model", "cointegration", "unit root",
            "realized volatility", "realized variance", "high-frequency data",
            "regime switch", "copula", "vector autoregression",
            "state space", "volatility forecasting",
        ]),
    },
    {
        "key": "ml_finance",
        "title": "Machine Learning for Finance",
        "summary": "Recent work applying deep learning, RL, and modern ML to "
                   "pricing, trading, and prediction tasks.",
        "level": "advanced",
        "match": rx([
            "deep learning", "neural network",
            "reinforcement learning",
            "machine learning", "transformer",
            "gaussian process", "gan", "diffusion model",
        ]),
        # extra filter: title must mention finance/trading/option/etc
        "require_any": rx([
            "financ", "option", "volatility", "trading", "market",
            "portfolio", "asset", "pricing", "hedge",
            "risk",
        ]),
    },
    {
        "key": "behavioral",
        "title": "Behavioral & Empirical Asset Pricing",
        "summary": "Anomalies, behavioral biases, cross-section of returns, "
                   "and the empirical side of modern asset pricing.",
        "level": "advanced",
        "match": rx([
            "anomal", "cross-section", "cross section of returns",
            "momentum", "value premium", "size premium",
            "behavioral", "overreaction", "underreaction",
            "fama-french", "fama french", "q-factor", "q factor",
            "asset pricing test",
        ]),
    },
]


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    machine_favs = set(json.load(MACHINE_FAV_PATH.open()))

    rows = conn.execute("""
        SELECT school, faculty_name, openalex_work_id, title,
               primary_field, primary_subfield, cited_by_count,
               publication_year, venue, doi, oa_url, landing_page_url
        FROM papers
        WHERE cited_by_count >= ? AND openalex_work_id IS NOT NULL
    """, (MIN_CITES_FOR_ROADMAP,)).fetchall()

    print(f"scanning {len(rows):,} candidates (≥{MIN_CITES_FOR_ROADMAP} cites)")

    # Dedupe by work_id, keep the highest-cited authorship's metadata.
    by_wid = {}
    for r in rows:
        wid = r["openalex_work_id"]
        prev = by_wid.get(wid)
        if not prev or (r["cited_by_count"] or 0) > (prev["cited_by_count"] or 0):
            by_wid[wid] = dict(r)

    papers = list(by_wid.values())
    # Restrict to machine-favorited papers (strong relevance signal).
    papers = [p for p in papers
              if f"paper::{p['openalex_work_id']}" in machine_favs]
    print(f"machine-favorited + ≥{MIN_CITES_FOR_ROADMAP} cites: {len(papers):,}")

    # For each chapter, pick top-N papers by cites that match.
    chapter_json = []
    used = set()  # avoid the same paper repeated across chapters
    for ch in CHAPTERS:
        hits = []
        for p in papers:
            wid = p["openalex_work_id"]
            if wid in used:
                continue
            title = p["title"] or ""
            if not ch["match"].search(title):
                continue
            if "require_any" in ch and not ch["require_any"].search(title):
                continue
            hits.append(p)
        hits.sort(key=lambda p: -(p["cited_by_count"] or 0))
        picked = hits[:PAPERS_PER_CHAPTER]
        for p in picked:
            used.add(p["openalex_work_id"])

        chapter_json.append({
            "key": ch["key"],
            "title": ch["title"],
            "summary": ch["summary"],
            "level": ch["level"],
            "papers": [{
                "id": f"paper::{p['school']}::{p['faculty_name']}::{p['openalex_work_id']}",
                "work_id": f"paper::{p['openalex_work_id']}",
                "title": p["title"],
                "faculty": p["faculty_name"],
                "school": p["school"],
                "year": p["publication_year"],
                "cites": p["cited_by_count"],
                "venue": p["venue"],
                "field": p["primary_field"],
                "subfield": p["primary_subfield"],
                "doi": p["doi"],
                "oa_url": p["oa_url"],
                "landing_page_url": p["landing_page_url"],
            } for p in picked],
        })
        print(f"  {ch['title']:45s}  {len(picked)} papers")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(chapter_json, indent=2))
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()

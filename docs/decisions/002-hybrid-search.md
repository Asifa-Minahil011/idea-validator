Title: Use hybrid search (vector + keyword) for the knowledge base
Status: Accepted
Context: We need evidence retrieval over about 3,200 cards from Hacker News, GitHub and dev.to. Users search both by product name and by describing a problem.
Options: (1) vector only, (2) keyword only, (3) hybrid with rank fusion and a light rerank
Decision: Hybrid (reciprocal rank fusion plus a name-match boost).
Why: Recall at 5 on our 20 hand-written queries was 0.85 for vector only, 0.30 for keyword only and 0.90 for hybrid. Keyword search is weak on paraphrased queries but finds exact product names that vectors can miss, so hybrid keeps both strengths.
Cost: Two indexes to maintain (Postgres full-text and Qdrant) and a little extra latency per query. The gain over vector-only is small (one query in 20), so we will re-measure on a larger query set.
AI use: Drafted by AI, queries checked and edited by us, numbers measured by us.

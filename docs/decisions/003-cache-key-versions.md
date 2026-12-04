# Cache keys include profile version and rubric version

**Status:** Accepted

**Context:** Verdicts are expensive (several model calls). The same idea can get different verdicts for different students, and rubric or rule changes must not serve old answers (Guide section 12).

**Options:** (1) key on idea text only, (2) key on idea + user, (3) key on idea + user + profile version + rubric version.

**Decision:** `verdict:{user}:{hash(idea)}:p{profile_version}:r{rubric_version}`. `profiles.version` increases on every profile save; `RUBRIC_VERSION` is in the ConfigMap.

**Why:** Editing the profile or bumping the rubric automatically makes old keys unreachable; no explicit invalidation code. Verified: same idea twice gives a cache hit; after changing hours per week the same idea is a miss. Hits and misses are exported as `cache_hits_total` and `cache_misses_total` and flagged in the UI.

**Cost:** Old keys stay until their TTL expires. Engine or threshold changes should also bump `RUBRIC_VERSION` (or the engine version, once B adds it to the key).

**AI use:** Drafted by AI, tested by us.

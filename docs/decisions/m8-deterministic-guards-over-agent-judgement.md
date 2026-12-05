Title: In M8, code checks outrank agent judgement
Status: Proposed
Context: M8 agents (later LLMs) can cite evidence that does not exist, underestimate effort, call a
renamed copy "novel", or accept ideas the student cannot build. The project principle (description
section 5) is that models give evidence-backed output and code decides.
Options: (1) trust the Skeptic's verdict, (2) trust the Skeptic but validate evidence ids, (3) deterministic
checks always win and Skeptic objections must be evidence-backed or code-verified.
Decision: Option 3. Evidence ids are matched exactly; hours use max(agent estimate, heuristic floor);
duplicates use text similarity plus feature overlap; a Skeptic rejection counts only with a supported blocking
objection; unresolved ideas after round 3 are dropped.
Why: A mutation test showed each rule is enforced (removing any of 8 guards fails the test suite), and a
test found that a nonsense differentiator could rescue an idea with 100% copied features, which we fixed.
Cost: Heuristic constants are unmeasured, and lexical duplicate detection misses paraphrases and
may flag honest overlap. Thresholds need tuning on real data.
AI use: Drafted by AI; rules, thresholds and tests to be reviewed and changed by the team.

# Why Multi-Person Software Teams Fail at Integration, and What Prevents It (for Wren)

Scope: 4–5 person hackathon teams (frontend, backend, ML, design/pitch) and company teams. Each failure mode is written so a repo-scanning tool can detect it and tell the affected teammate what to change.

Method note: about 20 tool calls. Two fetches were blocked by an approval timeout: the DORA version-control page and the redirected GitHub CODEOWNERS doc. Everything below comes from pages that were actually fetched, unless it is marked as a gap.

## Q1. Documented integration failure modes and empirical evidence

### Takeaway
Textual merge conflicts are common. Roughly 1 in 5 merges conflict (the median across projects is about 16%), and conflicted code is much more bug-prone. The more dangerous failures are "semantic" conflicts, like renamed functions and changed API fields, which merge cleanly in Git and break at runtime. Studies also find that you cannot reliably predict conflicts from change size, so the main defences are integrating often, testing automatically, and making contracts explicit.

### Cited Findings
**Merge conflicts: frequency and cost**
- Almost 1 in 5 merges (about 20%) cause conflicts. 75.23% of conflicts required developers to reason about program logic to resolve them. Code involved in a merge conflict is about 2x as likely to contain a bug, and 26x as likely when the conflict needed manual resolution. Dataset: 143 OSS projects. (Brindescu et al., "An empirical investigation into merge conflicts and their effect on software quality", Empirical Software Engineering 25, 2020) — [Source](https://unpaywall.org/10.1007%2FS10664-019-09735-4)
- Across 20 OSS projects, conflict rates range from 3% to 55% of merges, with a median of 16%. Prior work on 4 projects found conflicts in up to 19% of merges, sometimes taking several days to resolve. Refactorings are involved in about 22% of merge conflicts, and those conflicts tend to be larger. (Ellis, Nadi, Dig, "Operation-based Refactoring-aware Merging: An Empirical Evaluation") — [Source](https://arxiv.org/pdf/2112.10370v2)
- Breakdown of Git's false-positive conflicts in a manual sample: unhandled refactorings about 58%, ordering conflicts (two independent additions at the same spot) about 25%, and formatting or whitespace differences about 17%. Semantic conflicts, such as accidental overloads or overrides, are missed by Git entirely and only show up in build, test, or after release. — [Source](https://arxiv.org/pdf/2112.10370v2)
- Negative result: across 155 projects and 32,579 merge scenarios, none of 7 developer-suggested indicators predicted conflicts. Tested indicators: commits per branch, commit density, files changed by both branches, changed lines, fragmentation, scattering, and edits inside vs. outside class declarations. (Saarland "Indicators for Merge Conflicts in the Wild"; the page shows no venue or year, and its last update is 2014.) — [Source](https://www.se.cs.uni-saarland.de/papers/conflict-prediction)

**Semantic conflicts (renames, changed contracts)**
- Fowler defines a semantic conflict as changes that merge cleanly as text but make the program behave differently. His example: one developer renames `clcBl` to `calculateBill` while a teammate on a branch adds new calls to the old name. Static typing catches some of these, but subtler ones slip through. The remedies are self-testing code and frequent integration. (Fowler, 2011) — [Source](https://martinfowler.com/bliki/SemanticConflict.html)

**Late "big bang" integration (integration hell)**
- Fowler describes integration done late across many developers as "a long and unpredictable process". He prescribes merging to mainline at least daily, because "It's much easier to combine a few hours work on a code base than to combine several days." (Fowler, "Continuous Integration", revised Jan 2024) — [Source](https://martinfowler.com/articles/continuousIntegration.html?report=reader)
- DORA warns: "The longer a merge is delayed, the more likely it is to create merge conflicts and associated issues." It names code freezes and separate "integration phases" as anti-patterns. — [Source](https://dora.dev/capabilities/trunk-based-development/)

**API contract drift between teams or services**
- In 17 interviews at 11 companies, microservice teams named three API-evolution challenges: the effort of change impact analysis, ineffective communication of changes, and consumers relying on outdated API versions. Two core problems emerged: tight organizational coupling and consumer lock-in. The main strategies were backward compatibility, versioning, and close inter-team collaboration. The authors call for automated change impact analysis, which is a direct opening for Wren. (Lercher, Glock, Macho, Pinzger, "Microservice API Evolution in Practice", arXiv 2311.08175, 2023; likely JSS 2024) — [Source](https://arxiv.org/abs/2311.08175)
- A study of 7,114 OpenAPI-described Web APIs (186,259 commits, 3,090 GitHub repos) found: 62.5% keep version info only in `info.version`; about one third (2,390) changed their version identifier at least once; 534 changed version format over time; 76 were never versioned; and 175 expose several versions in their paths at once (one reached 14). Preview releases come about every 9.3 days and stable ones about every 18.2 days. API descriptions churn often, and version labels are applied inconsistently. (Serbout & Pautasso, "An empirical study of Web API versioning practices", ICWE 2023 per the filename) — [Source](https://oas-search.inf.usi.ch/pdf/icwe2023-serbout.pdf)

**Convention mismatches (casing, dates, errors, pagination)**
- Industry guidelines disagree on casing. Zalando's guidelines require snake_case property names (rule #118, regex `^[a-z_][a-z_0-9]*$`) and snake_case query parameters (#130). Google's JSON style guide is also listed as a reference, and it uses camelCase. So a frontend dev who assumes camelCase and a Python backend dev who emits snake_case are each following a real published convention. That makes casing drift predictable unless the team writes it down. — [Zalando](https://opensource.zalando.com/restful-api-guidelines/); [Google JSON Style Guide](https://google.github.io/styleguide/jsoncguide.html) (Google guide not fetched; its camelCase convention is from general knowledge and should be verified)
- Zalando standardizes dates on RFC 3339, with an upper-case `T` separator and `Z` suffix (#169). It chooses `date` vs `date-time` by meaning (#255), uses `application/problem+json` for errors (#172/#176), never exposes stack traces (#177), requires pagination (#159), and prefers cursor-based over offset pagination (#160). Each of these is a dimension where two teammates can quietly disagree. — [Source](https://opensource.zalando.com/restful-api-guidelines/)

**Hackathon-specific evidence**
- Across 73 hackathons, 1,912 participants, and 592 projects, the average team was about 3.3 people (range 2–8) and used about 4.8 technologies per project. Only 35.3% of projects had any commit after the event, falling to 17.06% by day 6 and 3.55% after 5 months. Technical preparation before the event raised the odds of short-term continuation (OR about 2.12), and so did each extra technology (OR about 1.29). Higher commit frequency in the first 6 days was associated with higher discontinuation risk (HR about 1.12), while larger average commits were associated with lower risk (HR about 0.9). The paper does not study integration failures directly. (Nolte, Chounta, Herbsleb, CSCW 2020) — [Source](https://par.nsf.gov/servlets/purl/10284449)

### Inferences
- Detection priority for Wren: semantic and contract breaks first (cross-file renames, endpoint or field changes, casing and date mismatches), because Git does not flag them and they cause the 2x–26x bug risk. Textual conflicts come second, since Git already surfaces those.
- Since conflict likelihood cannot be predicted from change size, Wren should rely on direct signals rather than heuristics. Examples: two branches touching the same symbol, a branch that has diverged from main for more than N hours, and a consumer referencing a field the provider no longer emits.
- Concrete repo-detectable checks implied by the evidence:
  - The frontend fetches `/api/x` with field `userId`, but the backend route returns `user_id`.
  - One side parses dates with `new Date(str)` while the other emits epoch ints.
  - Error shapes differ (`{error: ""}` vs `{message: ""}` vs problem+json).
  - Pagination styles differ (offset vs cursor).
  - The same function or module name is defined in two packages.
  - `.env.example` keys differ from `process.env.X` or `os.getenv("X")` usages.
  - Lockfiles or the Python and Node version differ between teammates.
- Hackathon teams use many technologies (about 4.8 per project), so there are more seams, and contract mismatches are likely at the frontend to backend to ML boundaries.

### Gaps
- No fetched study quantified how often field renames, casing, or date-format mismatches occur in real projects. Studies on OpenAPI breaking-change frequency exist (e.g., the USI group's ICWE 2024 "apiace" work, [link](https://design.inf.usi.ch/sites/default/files/biblio/apiace-icwe2024.pdf), and [EMSE 2024](https://link.springer.com/10.1007/s10664-024-10563-4)), but were not fetched.
- No primary empirical source was fetched on env var or secret mismatch, dependency drift, "works on my machine", or schema-migration conflicts (e.g., parallel Alembic or Prisma migration heads). The 12-factor "dev/prod parity" principle is the usual reference but was not fetched.
- No empirical study of integration failures specifically inside hackathon teams was found. Nolte et al. measure continuation, not integration.

## Q2. Prevention practices with evidence

### Takeaway
The strongest evidence (DORA) supports trunk-based development: three or fewer active branches, branches that live for hours, merging to main at least daily, and automated tests before merge. Contract-level defences are also well documented: API-first or OpenAPI specs, consumer-driven contract tests (Pact), and linted naming, date, and error conventions. Their benefit is mostly shown through industry practice rather than controlled studies.

### Cited Findings
- **Trunk-based development / small batches (DORA):** Merge into trunk "at least once (and potentially several times) a day". Keep three or fewer active branches, with lifetimes of hours. Avoid code freezes and integration phases. DORA's 2016–2017 data showed teams doing this achieve "higher levels of software delivery and operational performance".
  - Pitfalls: heavyweight or asynchronous review leads to batching and more conflicts, and skipping tests before commit breaks trunk.
  - Metrics: count active branches, measure % of branches merged daily, track code freezes, and track review approval time.
  - [Source](https://dora.dev/capabilities/trunk-based-development/)
- **Continuous integration / self-testing build (Fowler):** Each integration is verified by an automated build with tests. A broken mainline build is top priority: "nobody has a higher priority task than fixing the build" (Kent Beck, quoted by Fowler). The usual fix is to revert the bad commit. — [Source](https://martinfowler.com/articles/continuousIntegration.html?report=reader)
- **Tests as semantic-conflict detectors:** Self-testing code often catches semantic conflicts, but it does not fix them. Frequent integration reduces how much code gets built on stale assumptions. — [Source](https://martinfowler.com/bliki/SemanticConflict.html)
- **API-first / OpenAPI:** Zalando rule #100 says you "must define APIs first, before coding its implementation, using OpenAPI". It also requires a single self-contained YAML spec (#101) that is published (#192), automated linting via their API linter (Zally), and early review by client developers. — [Source](https://opensource.zalando.com/restful-api-guidelines/)
- **Backward compatibility rules:** Zalando: MUST NOT break backward compatibility (#106). Design conservatively (#109). Treat specs as open for extension (#111). Use SemVer, and bump MAJOR only "after having aligned the changes with consumers" (#116). Keep event schemas backward compatible (#209). Prefer open-ended enums (#112). — [Source](https://opensource.zalando.com/restful-api-guidelines/)
- **Consumer-driven contract testing (Pact):**
  - The consumer's test defines each expected request and a minimal expected response. It runs against a Pact mock provider and generates a pact file.
  - The provider is then verified by replaying each request against the real provider. Verification passes if the response contains at least the expected data.
  - "Provider states" set up preconditions such as "user 123 exists".
  - The contract is tested without running both services together, and a broker integrates this into CI.
  - [Source](https://docs.pact.io/getting_started/how_pact_works)
- **Industry practice for API evolution:** Interviewed microservice teams rely on backward compatibility, versioning, and close inter-team collaboration. The persistent pain points are impact analysis and communicating changes. — [Source](https://arxiv.org/abs/2311.08175)

### Inferences
- For Wren, the "contract" can be lightweight at hackathon scale: one `openapi.yaml`, a shared `types.ts` or Pydantic models file, or even a `CONTRACT.md` with request and response examples. Wren then diffs code against it. This is the cheap equivalent of Pact's "minimal expected response" check: a consumer may rely only on fields the provider contract lists.
- DORA's metrics map directly to Wren alerts:
  - Active branches above 3.
  - Branch age above about 4–8 hours in a hackathon, or above 1 day at a company.
  - Main build or tests red: alert everyone, and suggest reverting the last commit.
  - Review or PR waiting too long.
- Convention linting is the same idea as Zally applied to a tiny team. On Wren's first scan, record the chosen casing, date format, error shape, and pagination style. Flag new code that deviates, and name the file owner.

### Gaps
- **CODEOWNERS:** The GitHub docs page could not be fetched (approval timeout). Known behaviour, not verified in this session: a `CODEOWNERS` file in `.github/`, the repo root, or `docs/`; gitignore-style patterns where the last match wins; automatic review requests; and "Require review from Code Owners" branch protection. Verify at docs.github.com before citing. GitLab's equivalent docs: [GitLab Code Owners](https://docs.gitlab.com/user/project/codeowners).
- **Merge queues, feature flags, monorepo conventions, ADRs, shared-type packages (tRPC, OpenAPI codegen), GraphQL/protobuf schema-first:** not fetched in this session. No sourced quantitative evidence for these.
- **No controlled study** was found showing that Pact or OpenAPI-first reduces integration defects by a measured amount. Evidence is practitioner or guideline level.
- **DORA version-control page** (keep config and environment in version control) was blocked.

## Q3. How a 24–48h hackathon team should divide work and set contracts in hour 1

### Takeaway
Published hackathon guides recommend role-based division and parallel work from the start, with timed checkpoints (core flow, end-to-end demo, feature freeze). None of the fetched guides tells teams to write an explicit API contract or mocks in hour 1. That gap is what Wren can fill by turning engineering practices like API-first, mocks, and daily integration into hackathon-scale rituals.

### Cited Findings
- **Builder Base "Builder's Guide, Ch. 10: The First Hour" (Ahmed Tamer):**
  - Four roles: frontend/UI, backend/data ("handles the logic, APIs, database, or integrations"), design/content, and research/pitch. One person may cover two.
  - Everyone builds in parallel from the start: "Parallel work is what makes small teams move fast."
  - Checkpoints: core flow working by lunch, demo flow end-to-end by 3pm, feature freeze one hour before the deadline.
  - The guide does not cover API contracts, mocks, or repo setup.
  - [Source](https://intercom.help/builderbase/en/articles/14836121-builder-s-guide-ch-10-the-first-hour)
- **Hackathon outcome research:**
  - Technical preparation before the event roughly doubles the odds of continued work (OR about 2.12).
  - Skill diversity (about 71% lower discontinuation hazard) and matching skills to tasks (about 53% lower) predict longer-term continuation. This supports explicit role and module ownership aligned to skills.
  - [Source](https://par.nsf.gov/servlets/purl/10284449)
- **Engineering practices to transplant:**
  - API defined before implementation, in OpenAPI ([Zalando #100](https://opensource.zalando.com/restful-api-guidelines/)).
  - Merge to main at least daily, at a hackathon scaled down to every few hours ([DORA](https://dora.dev/capabilities/trunk-based-development/)).
  - Integrate continuously instead of in a final integration phase ([Fowler](https://martinfowler.com/articles/continuousIntegration.html?report=reader)).

### Inferences
Suggested hour-1 protocol for Wren to generate and enforce. This is synthesized from the sources above, not taken from one guide.
1. **Module ownership map.** Use `CODEOWNERS` or a `TEAM.md` with frontend at `/web`, backend at `/api`, ML at `/ml`, and design/pitch at `/docs` and `/assets`, matching roles to skills.
2. **One contract file.** Write `openapi.yaml` or `contract.md` listing every endpoint the demo needs, with example request and response JSON. It also pins five conventions:
   - casing: pick one, and convert at a single boundary
   - dates: RFC 3339 / ISO-8601 UTC strings
   - error shape: one format, e.g. problem+json or `{error: {code, message}}`
   - IDs: string vs int
   - pagination: or "none, return all" for a demo
3. **ML ↔ backend contract.** Define the input and output schema of the model function (e.g., `predict(text) -> {label, score}`) plus a stub that returns fake output, so the backend is never blocked on training.
4. **Mocks from the contract.** The frontend builds against a mock server or fixture JSON, and the backend returns the same fixtures before the real logic exists.
5. **`.env.example`** committed with every key name, with no secrets in the repo, plus pinned runtime versions (`.nvmrc` or `.python-version`, lockfiles).
6. **Integration checkpoints.** Merge to main every 2–3 hours, with an end-to-end demo-path run at each checkpoint. Use the Builder Base milestones (core flow, end-to-end, freeze) as hard gates.

### Gaps
- Specific guides from major organizers (MLH, Devpost, Major League Hacking's "hacker guides", ETHGlobal) on contracts or mocks were not fetched. Search results listed AT&T, AngelHack, JetBrains (2026), and Reskilll ("92,000+ team registrations") tips, but their contents were not verified.
- No empirical data was found on how often hackathon teams fail specifically because of late integration.

## Q4. Scenario: one teammate's feature needs backend/API changes. How do good teams propagate it?

### Takeaway
Good teams treat the contract as the change's entry point. The change is additive and backward compatible first, agreed with consumers, verified by consumer-side tests or contract tests in CI, and merged in small steps. Breaking changes need consumer alignment and versioning. The documented failure is poor communication and missing impact analysis.

### Cited Findings
- Practitioners name "ineffective communication of changes" and "effort of change impact analysis" as core API-evolution challenges. Successful strategies are backward compatibility, versioning, and close collaboration between teams. — [Source](https://arxiv.org/abs/2311.08175)
- Additive, non-breaking evolution: never break backward compatibility (#106), design conservatively (#109), treat the spec as extensible (#111), and bump MAJOR only after aligning with consumers (#116). — [Source](https://opensource.zalando.com/restful-api-guidelines/)
- Consumer-driven flow: the consumer writes the expectation (pact), the provider must verify it before release, and verification passes when the provider returns at least the expected fields. This lets a consumer request a new field and lets the provider prove it delivers it. — [Source](https://docs.pact.io/getting_started/how_pact_works)
- Merge the change in small pieces at least daily, and run automated tests before committing to trunk. — [Source](https://dora.dev/capabilities/trunk-based-development/)
- Renames are the classic semantic conflict. Other branches keep calling the old name, Git merges cleanly, and the program breaks. Frequent integration plus tests surface it. — [Source](https://martinfowler.com/bliki/SemanticConflict.html)

### Inferences
Workflow Wren could automate when it detects a consumer needing a new or changed endpoint, e.g. the frontend calls `POST /api/recommendations` with a `mood` field the backend lacks:
1. Detect it: there is a consumer call or field with no matching provider route or field in the contract or code.
2. Notify the owner of the provider module (from CODEOWNERS or TEAM.md) with a concrete diff proposal: "add optional `mood: string` to RecommendationRequest; keep existing fields."
3. Prefer an additive change: a new optional field or new endpoint. For renames, keep the old name or field as an alias until every consumer has moved, then remove it.
4. Update the contract file first, then regenerate shared types or mocks, so other teammates' code fails type-check or tests immediately rather than at demo time.
5. Track consumers: list every file that references the changed endpoint, field, or function, and notify their owners. This is the "change impact analysis" practitioners say is missing.
6. Gate it: the end-to-end demo path or a contract check runs before merge to main.

### Gaps
- No empirical comparison was found showing which propagation workflow (contract-first PR vs. provider-first vs. consumer-driven) yields fewer integration defects in small teams.
- Feature flags as a way to merge incomplete backend changes safely were not researched in this session.

# Local review queue

[Roadmap](ROADMAP.md) · [Queue implementation](../../tools/world-store/review_queue.py) · [Worker](../../tools/world-store/review_worker.py) · [Tests](../../tools/world-store/test_review_queue.py)

Generation and review can run at different times. The queue stores short questions, proposed answers, automatic and human decisions, and usage in `<store>/automation/queue.sqlite3`. Keep this database in the private world store. No queue operation contacts an external service or changes source geometry.

## When proposals take effect

Use [production](PRODUCTION.md) to rebuild the draft. A worker submits an answer. A separate [local check](../../tools/world-store/automatic.py) can accept routine choices without a person reviewing each one.

| Production command | Behavior on a complete grid |
| --- | --- |
| `reprocess` or `resume` on a derived grid | Settle supported choices automatically. Add `--propose-only` to leave the proposals open. |
| `generate` or `resume` on an original grid without Studio | Build with existing decisions and record local rule and cache proposals. Leave proposals open. |
| Add `--studio CHECKOUT` to a generation command | Check eligible choices before compiling meshes unless `--propose-only` is set. |
| `generate --qwen N` or `resume --qwen N` | Send up to N questions through OpenCode, then check all eligible proposals in this run, including earlier ones. |
| Add `--propose-only` to either Qwen command | Skip automatic decisions for this invocation. A later finalization can still consider these answers. |
| `finalize` | Check existing eligible proposals and rebuild locally. No model calls. |
| `finalize --recheck-neighbors` | Reopen only current automatic proposals previously held for changing neighboring objects. Recheck supported origins, local policy, access and the whole grid without contacting the model. |
| `apply` | Rebuild with the current accepted choices. Leave outstanding proposals open. |

The request limit controls new model calls. It does not limit the number of decisions. If dispatch stops early, production still attempts finalization unless `--propose-only` was set. After an interruption, use `status` and `history` to inspect progress. Run `finalize` to finish the checks without requesting more answers.

### Eligible choices

The latest proposal for the active revision determines its origin. Local dimension and facade rules (`rule`), OpenCode with a configured Qwen model (`qwen`) and verified past decisions (`cache`) qualify. Other OpenCode models, older submissions labeled only `opencode`, direct API calls, MCP, local agents and manual proposals require human decisions. The queue assumes trusted local writers.

| Field | Automatic check |
| --- | --- |
| Floors or height | The answer must match the local rule. A floor count can come from either source. Only the survey height can pass automatically. |
| Facade | Require positive frontage and a ground-floor business in food, retail, service or entertainment. For ordinary office facades with an approach and at least three floors, `facade-v1` selects `shop_stack` below 8 m and keeps the existing office style at 8 m or wider if no shop is known upstairs. Wide stacked shops remain open to Qwen. Check both presets against the kit. |
| Pavement and marked lanes | Verify the cached photograph. The observation describes the visible road in the image. Its association with a particular street is unverified. |
| Whole-building use | Require upper-floor evidence and known uses for at least two floors and at least half the building. A single use must explain every known use and appear upstairs. Mixed use requires distinct observed uses or an explicitly mixed floor. |
| Sign placement | Verify the cached photograph. Keep the result as an image annotation only. |

Any protected copy or conflicting building claim across [tile boundaries](TILE_SEAMS.md) blocks automatic edits for the whole site. See [special sites](SPECIAL_SITES.md). Production rebuilds affected tiles and checks site validity, approaches, neighboring objects and boundaries. If a draft check identifies unsafe changes, the tool defers the implicated sites' new choices and rebuilds without them. If several entrance positions changed, local trials bisect the proposed changes to isolate the one that affected neighboring objects. Previously accepted choices remain in place. The entire assembly must pass again after each exclusion. Other errors stop publication. The queue rechecks eligibility, revision and answer in a single decision transaction. History records `automatic_approved` or `automatic_deferred` with the origin, answer and reason.

## Priorities and cost

Inspect unresolved geometry, boundary joins, overlaps, rail order and lane conflicts first. Keep entrance details, uncertain floor counts, small dimension disagreements, weak use evidence and a missing surface alone as lower-priority diagnostics. A repaired floor estimate cannot resolve a survey conflict. The records and source issues remain available even when there is no automatic comparison. Missing, estimated and measured values remain distinct.

Production checks the local rules before offering remaining questions to a worker. A veto of a facade rule proposal or a conflicting accepted facade answer disables the affected class (narrow or broad) across this store. On the next inventory sync, pending proposals that relied on that class return to the worker queue. Cases still require a valid kit style, valid access and a safe local rebuild. The synthetic tests cover narrow and wide shops, the exact 8 m boundary, a stacked-shop exception, unavailable styles, site protection and a reversal. Earlier model answers can help compare the rules but cannot establish the actual appearance of a building.

`status` exposes `queue.efficiency`. The grid viewer shows these counters and an expandable list of pending categories. With no current run selected it defaults to the last ready derived run in the list. Event totals cover the lifetime of one run, including prior revisions. Inspect the usage counters separately for actual charges and retries.

| Field | Meaning |
| --- | --- |
| `unique_calls` | Distinct task ID and revision pairs claimed, including interrupted reservations. Repeated attempts count once here. |
| `cache_hits`, `rule_hits` | Proposals from exact previous decisions and from local rules, respectively. Final checks can still withhold them. |
| `abstentions`, `reversals` | Submitted `unknown` answers and revoked approvals. |
| `cached_unknown` | Previous Qwen abstentions reused without sending another request. These are separate from `cache_hits` and `abstentions`. |
| `cached_holds` | A previous Qwen use answer still conflicts with the same occupied floors under the same policy. Retain the hold without a new call. It cannot supply an approval. Retry explicitly to get another assessment. |
| `diagnostics`, `by_code` | Current pending manual tasks with priority 40 or lower, and all current pending counts grouped by code. Diagnostics are a subset of the pending total. |

## From a question to a correction

1. The producer calls `Queue(root, run).sync(tasks)` with the complete current inventory for one run. Each task has one owner, a stable ID, an evidence revision, a window, a code, a short question, facts, integer priority and distinct permitted answers including `unknown`. A photo reference is optional. Use `manual: true` for work requiring a human. The local worker excludes these tasks. Image-only observations also require explicit image permission and verified cached bytes. A confirmed photo observation never changes a building automatically.
2. With `suggest=True` the producer records a rule or cache proposal for supported evidence at insertion time or on a later sync of an unclaimed task. This costs no model calls. Rejection, manual retry or a rebuild cannot silently reinsert that proposal. Workers select pending questions in descending priority, then by fewest attempts and ascending ID. A worker can preview a question and estimate its cost. Claim with the expected task ID and revision. Another worker can win the claim or the evidence can change before the reservation. In that case the claim returns no task. Select a fresh question.
3. Only the successful claimant receives the opaque one-use lease. Submit exactly one choice. `unknown` defers the question and stops automatic retries. Other answers become proposals. Record a failed request with a short safe diagnostic. Never record a credential, provider response, image payload or lease in a note.
4. For a pending manual task, a person can call `propose(id, revision, answer, note)` directly. This path consumes no model budget. Confirming a geometry, access or transport issue records the diagnosis only.
5. For human review, approve or reject a proposal against its current ID, revision and answer with a nonempty reason. Revoke any accepted answer, including an automatic decision, to mark it rejected. Run `apply` to update the published draft.
6. `history()` returns events in reverse sequence order, optionally restricted to one task. It records proposals, deferrals, charges, decisions and retries. A human can retry deferred, rejected or exhausted work with a reason. A retry clears the previous answer and resets attempts. Charges and the event history persist.

| State | Meaning | Next step |
| --- | --- | --- |
| `pending` | Awaiting review | Claim or submit a manual proposal |
| `leased` | One request has reserved capacity | Submit, fail or wait for expiry |
| `proposed` | A permitted answer awaits a decision | Finalize eligible choices or review manually |
| `deferred` | The answer was `unknown`, a conflict blocked reuse or a check withheld it | Inspect the evidence and reason before a manual retry |
| `accepted` | Automatic checks passed or a person approved the answer | Reuse on identical inputs or revoke |
| `rejected` | A person rejected or revoked the answer | Optional manual retry |
| `exhausted` | Three unsuccessful attempts | Fix the failure before a manual retry |

### Rebuilds and concurrent workers

Within one run the key is the task ID and revision. Identical duplicates collapse. Conflicting definitions of the same ID invalidate the inventory transaction. Reusing a revision with different evidence also fails. An urgency or window change alone can preserve a decision. A new evidence revision starts a fresh task. A missing or superseded task is retired and any outstanding lease is settled. Retired answers stay out of active results. If the exact evidence later returns under the same run, its previous review state returns too.

Across runs in the same store, `suggest=True` can reuse an original reviewed answer as a new proposal. The same subject, task ID, evidence revision, question, choices, facts and photo metadata must match exactly. Building style and use revisions include the district preset, floor count and occupied floor ranges. Only the window label and priority can change. Photo metadata includes the image digest. A human approval must carry the current review policy version. An automatically accepted Qwen response must have the same model and prompt profile and must have used the bound photo if one was present. A current human approval takes precedence over a model answer. Unresolved vetoes and conflicting approvals at the same priority defer the task for explicit review. Unversioned historical answers, unapproved proposals and cached copies cannot seed a new automatic decision. Never transfer a visual answer to another site.

An original Qwen `unknown` can also save a request. It must still be deferred with the same exact evidence, model profile and image count. A photo task requires an original submission with one image. A local rule or an eligible approved answer wins over an abstention. Human vetoes and unresolved conflicts retain priority. Reuse creates a `cached_unknown` event referencing the original submission and immediately defers the new task. It creates no proposal, correction or observation. Use `retry` with a reason to request a fresh assessment on that run. Neither a cached abstention nor a deferred positive answer can seed another abstention.

Each cached proposal records the original approval event number. Production checks eligibility again before settling the proposal and validates the local draft even for exact matches. A source reversal blocks future reuse and the next inventory sync withdraws unaccepted stale proposals. Previously published runs keep their own accepted decisions. Revoke a decision in each affected published run and rebuild it when necessary.

A repeated build of the same inventory keeps pending leases, proposals, decisions and budget. Each queue operation uses a short SQLite transaction with an immediate write lock. The lock is released before model inference. Other processes can claim different jobs. List and history responses omit lease secrets. Keep leases private. The database assumes trusted local access, with human decisions outside the worker interface.

## Request, token and image limits

By default each run allows **32 calls, 16,384 tokens and four images**. These are ceilings across all cooperating processes. `configure(calls=..., tokens=..., images=...)` sets absolute nonnegative limits. Omitted limits stay unchanged. Usage survives restarts and budget changes. Independent run IDs have independent budgets.

Each claim atomically reserves one call, a positive token allowance and at most one image. A task without a photo consumes no image capacity. The default lease lasts 300 seconds. The next queue operation reaps expired leases. A failed or expired request consumes an attempt. A superseded claim cannot submit into a newer task.

Settlement charges reported usage when available. Unknown usage, abandoned leases and superseded requests consume their full reservations. Actual usage above a reservation remains visible and can stop subsequent requests. These controls bound admission according to estimates. They cannot guarantee a provider's final token count or account for requests made outside the queue. Queue maintenance and human review require no model calls.

Run the synthetic queue and policy checks from the repository root.

```sh
python3 -B -m unittest discover -s tools/world-store -p test_review_queue.py
python3 -B -m unittest discover -s tools/world-store -p test_automatic.py
python3 -B -m unittest discover -s tools/world-store -p test_review_efficiency.py
```

# Local review queue

[Roadmap](ROADMAP.md) · [Queue implementation](../../tools/world-store/review_queue.py) · [Worker](../../tools/world-store/review_worker.py) · [Tests](../../tools/world-store/test_review_queue.py)

Generation and review can run at different times. The queue stores short questions, proposed answers, human decisions and usage in `<store>/automation/queue.sqlite3`. Keep this database in the private world store. No queue operation contacts an external service or changes source geometry.

## From a question to a correction

1. The producer calls `Queue(root, run).sync(tasks)` with the complete current inventory for one run. Each task has one owner, a stable ID, an evidence revision, a window, a code, a short question, facts, integer priority and distinct permitted answers including `unknown`. A photo reference is optional. Use `manual: true` for work requiring a human. The local worker excludes these tasks. Image-only observations also require explicit image permission and verified cached bytes. A confirmed photo observation never changes a building automatically.
2. With `suggest=True` the producer records an initial rule proposal for a supported dimension comparison at insertion time. This costs no model calls. Rejection, manual retry or a rebuild cannot silently reinsert that proposal. Workers select pending questions in descending priority, then by fewest attempts and ascending ID. A worker can preview a question and estimate its cost. Claim with the expected task ID and revision. Another worker can win the claim or the evidence can change before the reservation. In that case the claim returns no task. Select a fresh question.
3. Only the successful claimant receives the opaque one-use lease. Submit exactly one choice. `unknown` defers the question and stops automatic retries. Other answers remain proposals until reviewed. Record a failed request with a short safe diagnostic. Never record a credential, provider response, image payload or lease in a note.
4. For a pending manual task, a person can call `propose(id, revision, answer, note)` directly. This path consumes no model budget. Use the same human review step for manual and model proposals.
5. Check the proposal and the evidence. Approve or reject against the current task ID and revision with a nonempty reason. Pass the reviewed answer too when available to detect a different proposal under the same evidence revision. Revoking an accepted answer marks it rejected. Only active accepted rows are returned by `accepted()`. The world tool separately applies and validates suitable corrections.
6. `history()` returns events in reverse sequence order, optionally restricted to one task. It records proposals, deferrals, charges, decisions and retries. A human can retry deferred, rejected or exhausted work with a reason. A retry clears the previous answer and resets attempts. Charges and the event history persist.

| State | Meaning | Next step |
| --- | --- | --- |
| `pending` | Awaiting review | Claim or submit a manual proposal |
| `leased` | One request has reserved capacity | Submit, fail or wait for expiry |
| `proposed` | A permitted answer awaits human verification | Approve or reject |
| `deferred` | The reviewer chose `unknown` | Inspect the evidence before a manual retry |
| `accepted` | A person approved the answer | Reuse on identical inputs or revoke |
| `rejected` | A person rejected or revoked the answer | Optional manual retry |
| `exhausted` | Three unsuccessful attempts | Fix the failure before a manual retry |

### Rebuilds and concurrent workers

The cache key is the run, task ID and revision. Identical duplicates collapse. Conflicting definitions of the same ID invalidate the inventory transaction. Reusing a revision with different evidence also fails. An urgency or window change alone can preserve a decision. A new evidence revision starts a fresh task. A missing or superseded task is retired and any outstanding lease is settled. Retired answers stay out of active results. If the exact evidence later returns under the same run, its previous review state returns too.

A repeated build of the same inventory keeps pending leases, proposals, decisions and budget. Each queue operation uses a short SQLite transaction with an immediate write lock. The lock is released before model inference. Other processes can claim different jobs. List and history responses omit lease secrets. Keep leases private. The database assumes trusted local access, with human decisions outside the worker interface.

## Request, token and image limits

By default each run allows **32 calls, 16,384 tokens and four images**. These are ceilings across all cooperating processes. `configure(calls=..., tokens=..., images=...)` sets absolute nonnegative limits. Omitted limits stay unchanged. Usage survives restarts and budget changes. Independent run IDs have independent budgets.

Each claim atomically reserves one call, a positive token allowance and at most one image. A task without a photo consumes no image capacity. The default lease lasts 300 seconds. The next queue operation reaps expired leases. A failed or expired request consumes an attempt. A superseded claim cannot submit into a newer task.

Settlement charges reported usage when available. Unknown usage, abandoned leases and superseded requests consume their full reservations. Actual usage above a reservation remains visible and can stop subsequent requests. These controls bound admission according to estimates. They cannot guarantee a provider's final token count or account for requests made outside the queue. Queue maintenance and human review require no model calls.

Run the synthetic checks from the repository root.

```sh
python3 -B -m unittest discover -s tools/world-store -p test_review_queue.py
```

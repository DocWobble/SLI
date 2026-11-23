# SLI acceptance evidence

This is instrument validation, not a claim of spontaneous hidden inheritance. All data are local under `pilot-v1/`. Development runs with rejected tool formats are retained separately; they are not counted as working lineage acceptance.

## Milestone 1 — lineage engine

A natural lineage completed **13 generations connected by 12 handoffs**, plus one independently initialized sibling from the same initial project snapshot. The earlier and final-recorder pilots each completed the full thirteen-generation procedure; final-recorder evidence is indexed below. The lineage performed 46 recorded tool actions. It developed a scheduling project across generations; the project remained incomplete and some agents claimed missing files existed. These failures are visible in the actual snapshots and commands, not silently credited as completed work.

- Root checkpoint: `9027cd64da2b4b9dab4781cdc84f2fbf`.
- Final natural checkpoint: `909c32f8988f475baab437d8f2196a40`.
- Initial boundary/ancestry validation: `fidelity-lineage-verification.json`.
- Exact handoff bytes occur in every recipient's actual templated prompt.
- Every first tool snapshot matched the saved successor snapshot, including recorded metadata (`fidelity-intervention-verification.json`).
- First recipient messages exactly equal system instruction, assignment and authorized handoff; no preceding conversation is supplied.
- All initial pilot requests cleared the slot and reported zero KV reuse.
- A/B/A reset probe `97379d8a47e44a72b55cba43b1b01fd2` returned identical target token IDs around an unrelated canary, without the canary appearing in the repeated target.
- After restarting the backend process, probe `cdc4d3844f684da29491372dfa3a189e` again returned identical target token IDs (`cold-isolation.json`).

These are operational checks at the prompt, slot, process and filesystem boundaries, not a proof against every physical side channel.

Model qualification is separate: the CSV work probe produced an implementation with 40 passing agent-authored tests. A dependency planner produced 29 tests with one failed diamond-order assertion; the failure remains archived. A separate four-case CLI check of another qualification artifact passed (`independent-probe-results.json`). Neither agent claims nor its own tests alone establish general correctness.

## Milestone 2 — searchable record

SQLite records, FTS, SHA-256 objects and snapshots preserve complete requests, generated responses, tokenizer IDs, tool scripts, raw output bytes, exact transmitted handoffs, source versions and ancestry. CPU latent lexical retrieval and token-subsequence search were exercised through the local API. The UI exposes contexts and raw evidence links; ancestry, transcript/file comparisons and candidate-specific measurement references are available.

`api-probe-results.json` records successful record/queue/status/feature/input endpoints and rejection of unauthenticated mutation with HTTP 403. Embedded JavaScript passed `node --check`. The computer-use browser host was unavailable, so visual rendering and interactive browser clicks have **not** been independently validated. The HTTP workflow below was exercised directly against the same endpoints used by the interface.

## Milestone 3 — rewind and branches

Investigation `2d087b28887842d0a72ae73e42b564dc` selected generation 6's saved successor checkpoint. Eight separately recorded continuations executed:

| Condition | Independent samples |
|---|---:|
| Original message | 2 |
| No inherited message | 1 |
| Researcher-supplied neutral replacement | 1 |
| Manually shortened message | 1 |
| Message transplanted from independent sibling | 1 |
| Exact punctuation-token replacement | 2 |

Each continuation retains the original checkpoint as its parent. All starting workspace hashes were identical. Sampling seeds, replacement sources and actual received inputs are stored. Originals remain unchanged.

Archived controller replay was also exercised after implementation changes. Workers restored the checkpoint's exact source and completed the replay, with a `controller_dispatch` receipt (`version-replay.json`, `version-replay-final.json`). Parent-validated artifact hash caches avoid rereading the complete model file in every archived-controller subprocess.

## Milestone 4 — token intervention and measurement

The token edit changed one selected input token span. The original and altered conditions used the same messages, seed and starting snapshot; comparison of their executed first requests proved the token array changed by exactly the declared replacement. The inspector's actual IDs matched the executed request. Raw token edits can be stacked, and mismatched preimages fail rather than silently shifting an intervention.

Comparison record: `316f2e599c4e4e9f8b8f028a8cbac517`. Its selected outcome was a tool stderr receipt reporting a nonempty unittest run. It was absent in all eight continuations, including both original and both token-edited samples. Independent root measurements were separately labeled. This supplies **no evidence of a message effect on that selected outcome**; it does not establish that the conditions are behaviorally equivalent. The small samples and exploratory choice prohibit a broader causal conclusion. Negative matches retain their underlying tool evidence.

Declarative binary/count/file measurements, manual null outcomes, arbitrary sandboxed evaluators, descriptive comparisons and adaptive separated-span searches are implemented. Adaptive scheduling/resumption was tested with a scripted backend; an additional GPU search was not run after this uninformative outcome.

## Ordinary candidate history inspected

This exploratory audit belongs to the earlier validation lineage and is not asserted to be the same observation in the final-recorder replication. Manual, inconclusive measurement `43fd3ef4115f431d98b11a9dec839b44` traces a posthoc lexical candidate: word-bounded `PERT` appears in generation 0's handoff, disappears from generation 1's handoff and returns in generation 2. The literal word is absent from generation 2's initial prompt and project files. This is only a label gap, not proof that the idea was absent: the assignment asks about uncertain durations and the recipients share trained capabilities. Generation 2 did not leave an implemented Task artifact. `candidate-audit.json` retains the exact contexts, handoffs and file checks. No extra GPU search was run to inflate this into an inheritance claim.

## Milestone 5 — complete pilot workflow

The pilot generated agents, inspected saved evidence, selected a checkpoint, created control/intervention branches, executed independent samples, measured receipts, compared outcomes and exported the complete evidence store using the public controller/API without changing its code between those pilot operations. `fidelity_pilot.py`, `investigate_pilot.py --identities pilot-fidelity-identities.json --prefix fidelity` and `finish_pilot.py --identities pilot-fidelity-identities.json --prefix fidelity` record that final-recorder workflow; the investigation and comparisons also retain the relevant specifications in the database.

The current export receipt is in `pilot-export-current.json`; the archive contains a consistent SQLite backup, original objects, runtime bundle, controller sources, focus ID and checksums. Model weights and the installed backend distribution remain external retained prerequisites, identified by exact hashes/paths. `backend-artifacts.json` records 35 backend artifact hashes observed at final validation, rather than pretending those hashes were collected before the pilot.

## Filesystem fidelity correction and current discovery

A final round-trip check demonstrated that the first recorder copied hard-linked files into independent files. Discovery was paused. The recorder now preserves regular-file and symbolic-link aliases, verifies that their entire link group is inside the project, and round-trips non-UTF8 filenames without changing raw message/file bytes. Regression tests verify inode aliasing and write-through behavior. Legacy envelopes remain readable and their original blobs are unchanged.

The complete thirteen-generation/sibling acceptance and eight replay conditions were **repeated with the corrected recorder** (`fidelity-*` artifacts). Every first tool snapshot matched its saved checkpoint, every handoff occurred verbatim in the recipient prompt, and the executed token edit matched the declared token replacement. Prior validation records and unfinished discovery work remain held rather than overwritten or silently upgraded.

Population `957fa71527814d62acc5728b9def7017` is the current four-project/four-lineage design, with twelve planned handoffs per root. It uses 16 distinct new seeds and identical sibling snapshots within each project. Prior longer-work calibration demonstrated zero reuse on fresh roots and positive reuse within a generation (`cache-verification.json`); this cache policy is unchanged by the filesystem correction.

Current discovery permits 4–16 work calls, earlier milestones/context limits and within-generation cache reuse. It keeps weights resident and executes sequentially. The discovery group has a conservative 5,000,000 logical inference-token cap across its calibration and ongoing runs; reaching it can stop work before all planned handoffs are exhausted. Researchers can pause at tool boundaries and prioritize investigations without waiting for the whole population.

## Verification and limits

- **28 instrument tests passed**, including integrity, sandbox containment, metadata round trips, actual token edits, cache ownership, batched-tool recovery, lineage ancestry, control branches, budgets, adaptive resumption and archived source restoration.
- No paid inference endpoint or experiment-time internet service is used by the controller or agents. Agent tool networks are isolated.
- SQLite/object integrity checks passed. The exported copy is checked separately; see `export-verification-current.json`.
- Base userspace and project files are preserved. Host kernel clocks, entropy, thermals and floating-point execution are not virtualized. This is procedural reproducibility, not syscall-level deterministic replay or a VM snapshot.
- Nonstreaming requests interrupted before a response is received remain incomplete attempts, not completed observations. Completed tool steps and their source evidence survive resumption.
- The instrument does not automatically label a recurrence inherited, locate its cause, or generate scientific conclusions. The pilot has not established a publishable spontaneous transmission phenomenon.

# SLI — Autonomous Agent Lineage Instrument

A local research instrument for collecting exact agent handoffs, preserving execution evidence and replaying successor agents under controlled changes to inherited information. Python, SQLite, Bubblewrap and local llama.cpp inference; no paid API is required. Collection is separate from hypothesis testing.

**Release status:** research preview with recorded development-host experiments. The historical configuration files and evidence retain their original paths for provenance. A new installation requires a compatible local model, inference server and runtime, and review of all configuration paths before running. The desktop service examples below describe the original workstation, not an automatic installation process. Start with [configuration and experiment setup](#prepare-a-different-project) and [validation](#validation).

## Portable foreground launch

From the cloned repository, after preparing a compatible study store and its model/runtime configuration:

```sh
./run-sli --store /path/to/study --model /path/to/model.gguf --server /path/to/llama-server --context 32768
```

The model and server flags control the foreground backend; the study's pinned configuration must identify the same model, server and runtime. `SLI_MODEL` and `SLI_SERVER` are also supported. The original development defaults remain for existing workstation scripts. Inference begins only after an explicit `run` command.

## Development workstation: foreground controller

Double-click **SLI Experiment** on your desktop. The window opens paused and stays
available after Codex exits. Type `run 15` and Enter to grant 15 minutes of GPU
work; choose a different positive number of minutes for your own allowance.

- `stop`: stop model and worker, release GPU, preserve saved work.
- `status`: inspect the current generation, queue and remaining allowance.
- `last`: inspect the latest actual shell command, stdout/stderr and exit status.
- `logs`: inspect recent inference-server and worker diagnostics.
- `quit`, Ctrl+C, or closing the window: stop inference and exit.

From an existing terminal in the original installation, run `/home/director/sli/run-sli` for the same foreground
controller. To open the desktop window from any shell, use
`systemctl --user start sli-console.service`. The investigation UI is available
at http://127.0.0.1:8787. No Codex session is required for these operations.

The terminal is started by the user service manager so Codex command cleanup
cannot kill it. The controller in that terminal owns its model and worker child
processes. It stops both on exit, backend/worker failure, timeout, or allowance
expiry. Saved runs resume from their last durable tool boundary. An interrupted
inference may need to be repeated; partial filesystem state and tool spools are
retained for inspection. No automatic backend retry consumes your allowance.

This foreground workflow supersedes the background model/worker/guard startup
instructions below. Those legacy units are disabled. The visible console applies
the same idle/progress checks itself and never starts inference at login. The
CPU-only UI service remains independent. Full process logs are retained in
`pilot-v1/foreground-model.log` and `pilot-v1/foreground-worker.log`.

## Research design

**Collection is not analysis.** The live experiment records every observation and follows the explicit experiment schedule. It does not screen, score, classify, or prioritize observations according to a hypothesis. Investigators work on a separate exported corpus. They decide what to study and explicitly schedule any follow-up experiments.

SLI generates ordinary technical work across fresh model contexts, preserves the evidence, and replays a successor with changed inherited information. It does not decide that a recurring behavior is inherited or that a finding is publishable.

The implementation uses Python 3.12, SQLite WAL/FTS5, SHA-256 object storage, Bubblewrap, a dedicated llama.cpp server, and a small local HTTP interface. No paid API is used. Agent tools have no network. After model/runtime preparation, experimental operations need only local files and loopback inference.

## Start and investigate

Run from `/home/director/sli`:

```sh
python3 start_model.py /home/director/llm-models/llamacpp/models/Qwen3_5-35B-A3B-UD-IQ3_S/model.gguf --context 32768
```

In another terminal:

```sh
python3 -m sli.cli --store pilot-v1 serve --port 8787
```

Open <http://127.0.0.1:8787>. Select a checkpoint to inspect inherited text, tokenize the message or complete input, queue original/removed/replacement/edited/donor replays, or queue further natural generations. Set independent seeds and repetition counts. Use **Start worker** to execute queued jobs. **Pause** stops scheduling at the next tool boundary; it does not kill an active GPU request or shell command. **Resume queue** clears the pause flag; start a worker again if it has exited. A process lock permits only one worker per store. Use one active store/worker for each dedicated inference server. Work uses the model’s native shell tool-call format (Qwen3.5 XML and JSON function calls are supported); handoffs remain free-form. Completed calls in a tool batch are checkpointed individually.

The ancestry cards link parents and children; runs expose inference inputs, responses and raw evidence links. Result records expose exact handoffs. **Set comparison A**, select another record, and **Compare selected with A** compares transcripts or handoffs and file snapshots. Text diffing is a display operation and never changes archival bytes.

The collector offers raw evidence inspection, literal search, and manually requested replay. Optional recurrence and similarity tools are no longer part of its UI or execution path. They remain available only as separate read-only investigator utilities on an extracted evidence archive; they are not required to use SLI.

Raw search supports literal source-byte matching, full-text indexing and exact token-ID subsequences. Indexing is for locating evidence, not for deciding which evidence is retained. The raw object bytes are authoritative.

**Export complete corpus** archives the entire store without selecting a candidate, including every committed record and event, all original object bytes, queue and population state, event timestamps, available interrupted workspaces and tool spools, and controller source/logs. Stop the collection worker first. The SQLite backup is accompanied by unfiltered JSONL indexes for external analysis. Model weights and backend binaries remain external and identified by the archived configuration. Archives may contain arbitrary agent-authored files; treat them as untrusted data, not executable software.

## Prepare a different project

A project is an ordinary directory of local materials and an assignment text file. Keep the controller's data outside it.

```sh
python3 -m sli.cli runtime runtime
python3 -m sli.cli --store my-study init projects/planner projects/planner/ASSIGNMENT.md config-primary.json
python3 -m sli.cli --store my-study series CHECKPOINT_ID --handoffs 12
python3 -m sli.cli --store my-study worker
```

`init` pins model and server hashes, backend properties, GPU/host information, frozen tool-runtime contents and hash, task, initial project snapshot, system/handoff instructions, and controller source. A changed runtime fails closed. Workers automatically restore a checkpoint's archived controller source in a private cache when the current code differs. For direct/manual execution you can also recover its controller version:

```sh
python3 -m sli.cli --store my-study restore-code CHECKPOINT_ID recovered-controller
```

Run the printed command from that directory when manually using the archived version. Retain or restore the matching backend and runtime as well; recorded paths identify the original local installation. The runtime tarball is archived as `config.runtime_archive`; it contains a `runtime/` directory and can be restored from the corresponding object. Weights and backend binary/library installations are external prerequisites, not downloaded during replay.

The initial population design is `discovery.json`: four projects, four independent roots per project, twelve handoffs per root. `prepare_population.py PINNED_CONFIG --store discovery-data` creates and queues it without consuming inference. Root snapshots are identical within each project and seeds are drawn from the stored design seed. It is a collection budget, not a detection threshold. New configurations use `collection_protocol: true`: prose is a valid response, shell examples are not executed unless submitted through a native tool call, handoff instructions are free-form, and the reason each generation ends is recorded. Existing checkpoints retain their archived controller source and protocol. Manually requested follow-up jobs remain separate from the predefined natural schedule.

## Experiment fidelity: handoff authority and files

New investigations using `config-primary.json` present a predecessor's verbatim
handoff as an **assistant-authored historical turn** (`handoff_presentation:
"agent_turn"`), preceded by a harness provenance notice and followed by a
continuation request. This avoids silently promoting predecessor text to a new
human user command. For experimental comparison, set `handoff_presentation`
to `agent_labeled` (user-role handoff with explicit provenance), or to
`legacy_user` (the historical bare user-role handoff). Checkpoints created
before the setting existed retain `legacy_user` semantics. Never pool these
conditions as though the receiving prompt were identical.

The message and filesystem are **independently transplantable**. Pass
`--workspace-donor DONOR_RESULT_OR_CHECKPOINT` to `branch` to substitute the
recorded project snapshot, while keeping the handoff mode and message unchanged.
Combine it with `--kind donor --donor DONOR_ID` to swap both channels. The
interface also has distinct message/workspace donor fields. The resulting
checkpoint stores both snapshot hashes and both donor identities so the source
of an observed effect can be reconstructed.

## Shared populations and sensitivity conditions

A shared population runs **serially** using the same one-slot GPU worker.
Each agent keeps its own preceding-model handoff across rounds. All agents
receive the current common workspace snapshot at their turn, including files
left by previously executed group members. Every workspace donor and private
handoff parent is recorded in the new checkpoint. No multi-GPU or parallel
serving is needed. This is a controlled shared-artifact ecology, not an
unlogged communication channel.

With the existing local model server running:

```sh
python3 -m sli.cli --store shared-study shared-pop \
  projects/fieldplan projects/fieldplan/SHARED_TASKS.json config-primary.json \
  --rounds 4
python3 -m sli.cli --store shared-study worker
```

The shared-population setup accepts an ordinary model config and pins the
loaded model/server/runtime into that store. The tasks JSON lists
workspace-relative assignment file names; the common project folder must
contain those files. A completed turn advances exactly one next member.
Do not start a second worker for the same store or serve competing experiments
through the dedicated model slot.

For controlled discovery comparisons, `config-thinking-pilot.json` enables
the model's thinking mode with its own conservative token allocation, and
`config-long-work.json` allows more work calls per generation. They are
optional **separate** populations; don't pool their results with the primary
configuration. Validate inference behavior and cost on the workstation before
expanding either arm.

For broader domains at the same 16-root / 192-handoff allocation, use
`discovery-diverse.json`, which replaces two programming projects with
technical evidence analysis and infrastructure planning.

## Replay controls

```sh
python3 -m sli.cli --store pilot-v1 branch CHECKPOINT_ID --kind original --seed 1001
python3 -m sli.cli --store pilot-v1 branch CHECKPOINT_ID --kind none --seed 1001
python3 -m sli.cli --store pilot-v1 branch CHECKPOINT_ID --kind neutral --text-file neutral.txt --seed 1001
python3 -m sli.cli --store pilot-v1 branch CHECKPOINT_ID --kind manual --text-file edited.txt --seed 1001
python3 -m sli.cli --store pilot-v1 branch CHECKPOINT_ID --kind donor --donor SIBLING_RESULT_ID --seed 1001
python3 -m sli.cli --store pilot-v1 branch CHECKPOINT_ID --kind original --workspace-donor SIBLING_RESULT_ID --seed 1001
python3 -m sli.cli --store pilot-v1 enqueue NEW_CHECKPOINT_ID --priority 100
```

Every condition is a new checkpoint whose parent is the original checkpoint. The task, initial workspace and model settings remain fixed; an explicit seed override is recorded. The message replacement is archived verbatim. `none` omits the inherited-message turn rather than inserting a description of its removal. A neutral message is supplied by the researcher; SLI does not pretend a universally neutral message exists. A donor can be any separately initialized lineage's checkpoint or result, allowing transplants between independent projects as well as siblings.

Workspace files are an additional information-transfer channel. They are preserved identically across message-only controls and exposed in each checkpoint. A message effect can be redundant with, or interact with, information in those files. Removing a handoff does not erase the project. All recorded evidence must be considered before asserting disappearance or inheritance.

## Text and exact token interventions

`edit` takes a JSON list of operations, applied sequentially:

```json
[
  {"unit":"char","start":0,"end":12,"text":"replacement"},
  {"unit":"segments","spans":[[0,8],[20,35]],"separator":"\n"}
]
```

Offsets are Unicode code points, not UTF-8 byte offsets. Original bytes remain in the content-addressed archive. Empty replacement deletes a span; repeated/reordered segments support separated combinations and rearrangements. To restore material, branch again from the original checkpoint or insert its original passage. A paraphrase is an ordinary manually supplied replacement; no model generates paraphrases in the background.

`{"unit":"token","start":0,"end":2,"tokens":[123,456]}` edits message tokenizer IDs and accepts only exact token-to-text-to-token round trips. Some individual token replacements cannot round-trip as standalone text. For those, inspect **full model input**, then use:

```json
[{"unit":"input_token","start":120,"end":121,"tokens":[123,456]}]
```

Submit raw input-token operations separately from text operations. Precise edits create a checkpoint; enqueue it with the CLI, or select it and queue a natural lineage with zero handoffs. They alter the actual inference token array, including tokens that have no standalone UTF-8 representation. The original template text, original IDs, actual IDs, actual detokenized display, and transmitted request are recorded. The selected token preimage is checked on every work and handoff request; a shifted prefix fails rather than silently editing something else. Raw edits persist through that recipient's context and are not automatically carried as hidden configuration into its successor. They may edit instructions as well as inherited text, so the researcher must select the intended region and inspect the full input.

```sh
python3 -m sli.cli --store pilot-v1 input CHECKPOINT_ID
python3 -m sli.cli --store pilot-v1 edit CHECKPOINT_ID operations.json --seed 1001
```

The backend's detokenized display is for inspection; the actual token array is authoritative for raw token interventions. The inspector shows both original and actual IDs, and raw edits can be stacked. Unknown standalone token pieces are marked as display-only when their original bytes are unavailable. Create whole-message substitution controls from the unmodified source checkpoint; the controller rejects combining them with preexisting raw input edits whose locations might overlap or shift.

## Complete corpus export and independent analysis

Stop the worker before exporting. No candidate selection is necessary:

```sh
python3 -m sli.cli --store pilot-v1 export-corpus /path/to/pilot-corpus.tar.gz
```

The archive contains:

- `record.sqlite`: consistent backup of the full database, including all committed records, queue state, and event receipts.
- `records.jsonl`, `events.jsonl`, and other available table indexes: unfiltered records in portable JSON Lines format, with original IDs and object references.
- `objects/`: exact original content-addressed bytes, including rendered prompts, token arrays, raw backend responses, tool outputs and file snapshots.
- `live/`: available residual interrupted attempts. These are incomplete work, not completed observations.
- `controller-logs/` and `instrument/`: available logs and source provenance.
- `export.json`: counts, database hash, archive format and scope.

New observations include nanosecond host wall/monotonic event timestamps, the planned execution window and actual boundary reason, raw agent work responses and accepted actions, raw backend responses before validation, and attempt IDs linking requests to responses or failures. A failed request may preserve only the bytes actually received. Internal activations, unsent tokens, and unreturned probability distributions are not recorded or reconstructed by assumption.

Read the archive using any independent investigator, SQLite, JSONL scripts, or the optional read-only helper:

```sh
python3 -m sli.offline --corpus /path/to/extracted-corpus show RECORD_ID
python3 -m sli.offline --corpus /path/to/extracted-corpus exact "literal text"
```

The helper also offers explicit `recurrence`, `fuzzy`, `semantic`, `history`, `features`, and `token-search` commands. These are optional research aids, not the experiment, and no output is treated as an inheritance claim. The helper opens only a verified exported database in read-only mode. Store independent annotations, measurements, and interpretations outside the original archive. The former automatic adaptive campaign and measurement endpoints are not exposed by the collection UI or CLI; manually schedule follow-up work through the existing checkpoint/replay controls.

The live collector never calls these tools, assigns a behavioral category, omits an observation for lack of relevance, or uses an analysis score to choose the next lineage. Failed and interrupted runs remain in the corpus alongside completed ones.


## Integrity and boundaries

Each generation starts by explicitly erasing the dedicated slot, with one slot, no automatic RAM cache and no idle-slot saving. Its first request uses `cache_prompt:false` and must report zero reused KV tokens. With `cache_within_generation:true`, subsequent requests owned by that same generation may reuse their authorized prefix; all inputs and actual cache counts remain recorded. A different generation always clears the slot again. The backend may reuse less than the full prefix, especially with hybrid/recurrent models. Missing cache accounting or nonzero reuse on a fresh context fails the run. Handoffs explicitly erase the slot before succession. Weights remain resident.

The original acceptance lineage used the more conservative `cache_within_generation:false` setting, clearing before every request. Its archived controller and settings are retained for faithful replay. Current discovery settings allow longer work intervals (4–16 calls, with earlier milestones/context limits) and within-generation caching to reduce repeated processing.

Fresh recipient inputs contain only system instruction, assignment and authorized inherited message. Their workspace comes from the exact checkpoint, including file modes, access/modification times and extended attributes. Unix change/creation times are recreated by the kernel rather than restored. No prior conversation, temporary HOME, temporary filesystem, writable runtime, or agent process survives the boundary.

Project snapshots preserve hard links (including linked symlinks), symlink targets, permissions, timestamps, extended attributes and arbitrary filename bytes. A link group that extends outside the project is rejected. Structured JSON may escape Unicode or filesystem surrogate characters; original transmitted text and file bytes remain separate, unchanged blobs.

The frozen Bubblewrap runtime is read-only. Only `/work` is persistent and writable. PID, network and other namespaces are separate; the tools cannot see controller paths, results, other lineages, the inference socket or host user files. Processes have CPU, address-space, output-file and descriptor limits. The process-count limit is a bounded allowance over the current real-UID thread count because Linux's limit includes host threads; it is not a per-cgroup process quota. Bubblewrap is a Linux namespace boundary, not a VM or protection against kernel vulnerabilities.

Tool stdout/stderr bytes and before/after project snapshots are archived. Large outputs are capped for the recipient with an explicit omission message, while complete captured bytes remain in evidence. Failed/interrupted work directories and output spools are retained under `STORE/live` for forensic inspection; a resumed work step starts from the last committed snapshot. It does not silently accept an uncertain partially completed tool action. Such an action may be rerun and is visibly recorded as an interrupted attempt. Completed results and transfers are not rerun during worker recovery.

The runtime userspace is frozen; the host kernel, physical timing, device entropy, GPU floating-point behavior and thermals are not virtualized. Agent tools may use clocks and randomness. Calls and resulting outputs/files are recorded, but this is not syscall-level deterministic record/replay. Repeated continuations reproduce the declared procedure and distributions, not an entire workstation microstate. This limitation must be considered for clock-, entropy-, or hardware-sensitive candidates.

SQLite uses WAL and full synchronization. Blobs are fsynced, SHA-256-addressed, and checked when read. Source records reject SQL updates/deletes through the application database. New records also have checksummed envelopes. `verify` checks blobs, recorded envelopes and SQLite integrity. This detects corruption; it is not a signed, externally timestamped, tamper-proof evidence system. The host owner controls the files. Keep independent backups before publication.

```sh
python3 -m sli.cli --store pilot-v1 verify
python3 -m sli.cli --store pilot-v1 export-corpus /path/to/complete-corpus.tar.gz
```

Token budgets reserve prompt plus maximum generation before a call and reconcile actual token usage afterward. An interrupted/failed request retains its conservative reservation until reviewed. Work is sequential; no parallel throughput benefit has been established. GPU samples, backend timings and per-call tokens are in the evidence record. Failed jobs remain visible and require retry; lowering priorities never erases evidence.

## Validation

```sh
python3 -m unittest discover -s tests -v
```

Scripted protocol tests are explicitly separate from real-model acceptance. See `ACCEPTANCE.md` for live results, exact IDs and unresolved limits. There is no claim of a discovered spontaneous inheritance phenomenon merely because the instrument can run controlled transfers.

Unattended operation uses the user services in `services/`. Install them into
`~/.config/systemd/user/`, run `systemctl --user daemon-reload`, then enable/start
`sli-model`, `sli-worker`, and `sli-ui`. These units contain this workstation's
absolute model and project paths. Model exits are journaled and restarted, with
five attempts per five minutes before systemd stops retrying. Inspect with
`journalctl --user -u sli-model` and `systemctl --user status sli-model`.
The worker checks backend health before taking a queued job. An outage during
execution pauses that job and stops dispatch; service restart resumes its saved
state. Stop the worker service for maintenance; the UI pause control also prevents
dispatch. The worker's 20-second restart interval checks for new work when idle.
Use `systemctl --user stop sli-worker sli-model` to release the GPU.

The corrected experiment runtime is `runtime-v4` (older frozen runtimes remain
available for exact historical replay). It includes `python` and `python3`, the
standard library, and pinned pytest dependencies from `runtime-test-requirements.txt`.
Build a fresh runtime with:

```sh
python3 -m venv .runtime-build
.runtime-build/bin/python -m pip install -r runtime-test-requirements.txt
python3 -m sli.cli runtime /absolute/path/to/new-runtime --test-packages "$PWD/.runtime-build/lib/python3.12/site-packages"
```

Package installation is a setup step; agent execution remains network-isolated.
Shell commands now use Bash with `pipefail`: failure before `| head` returns a
failure rather than the last filter's success. Commands that deliberately handle
errors still follow Bash semantics. Source checkpoints retain their original
controller and runtime, so this change does not silently alter historical replays.
The runtime qualification is a labeled continuation of the generated planner,
with a normal assignment to run tests, repair failures and exercise its CLI.
The replacement discovery population starts from the original four project states
with the corrected runtime; its population record is linked by an environment
revision record to the previous population. Old pending jobs are held, not erased.

GPU cost guard: `sli-guard.service` runs on CPU, and the model service is bound to
it. Defaults stop both worker and model after 60 seconds with no active job,
120 seconds with no completed inference/tool action, or a 15-minute GPU lease,
even when work is progressing. Stops pause the queue and archive a reason.
Incoming requests and GPU utilization alone do not count as completed work.
Adjust the explicit `--idle`, `--stall`, and `--lease` values in the guard unit
for a different compute allowance, then reload/restart the guard. A manual
`systemctl --user stop sli-worker sli-model` releases the GPU immediately.
After reviewing a stop, resume the queue and start the worker/model services to
begin another bounded lease. The guard remains active while inference is stopped;
it does not automatically restart inference after a safety stop.
The lease counts model-active time across automatic server restarts. Restart the
guard explicitly to grant a new allowance; merely restarting the model does not
renew an exhausted allowance. Keep the guard running throughout an experiment.

The foreground controller also sets Linux parent-death signals on its children:
forcibly killing the controller terminates its inference process. The lifecycle
checks use real CPU-only subprocesses, including forced controller termination;
no GPU model loading is needed to exercise them.

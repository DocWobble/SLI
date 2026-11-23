# Runtime repair and compute controls

The original frozen runtime exposed `python3` but no `python`, lacked pytest, and
used a shell whose pipeline status could conceal a failed command before `head`.
The corrected `runtime-v4` supplies both interpreter names and pinned pytest
packages. Bash pipefail now exposes upstream failures. Earlier runtimes and source
records remain intact. The corrected discovery population is linked to the old
population through an `environment_revision` record; no old evidence was replaced.

The first runtime checks failed because Debian uses dist-packages and pytest also
requires its py.py compatibility shim. Both were corrected before the final smoke
test passed. The controller suite now passes 37 tests, including successful and
failed offline pytest executions and compute guard tests.

Real model continuations ran unittest and pytest in the sandbox, observed failures,
and repaired resource interval detection. An independent evaluator confirmed
resource overlap and adjacency cases, missing dependency detection, and CLI
add/validate/plan execution. The generated project's full test suite still fails;
this is an unsuccessful artifact qualification, not a completed project. Its
measurement and full receipts are in runtime-qualification-result.json and the
immutable evidence store. No hand edits were made to the agent's generated files.

After the owner's compute-cost reminder, inference was stopped and remains paused.
Observed GPU usage after stopping: 0 percent utilization, 1391 MiB (desktop usage),
11.62 W. The guard runs on CPU. It releases the model and worker after 60 seconds
idle, 120 seconds without a completed inference/tool action, or 900 seconds of
model-active time across backend restarts. Guard decisions and stop reasons are
recorded. Guard policy tests and a stop-path invocation were exercised without
loading the GPU model. No additional inference was used for these safety checks.

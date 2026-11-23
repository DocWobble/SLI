# Original inference process termination

The command-execution trace records the original long turn completing at
2026-11-23T16:21:58.156Z. At 16:22:58.373Z, both foreground commands owned by
that turn completed as failed with exit_code -1:

- Command session 12331: start_model.py, redirected to server-final.log.
- Command session 43319: sli.cli serve, redirected to ui.log.

Both ended at the same millisecond, 60.217 seconds after the turn completed.
The detached worker's first remote disconnect and subsequent connection-refused
errors occurred at 16:22:58Z. The server log stops mid-request without a backend
error. No matching crash report was present in /var/crash or systemd's coredump
directory; the queried journal interval returned no matching OOM/segfault/GPU fault.
These negative checks alone do not establish the cause.

The positive evidence is the simultaneous termination of two unrelated foreground
commands exactly one minute after their owning turn finished. This strongly
identifies execution-session cleanup as the termination mechanism. The launch
error was treating session-owned foreground commands as unattended services.
Redirection to log files did not detach their lifetimes. The trace records a tool
exit code, not a specific Unix termination signal, so that signal is not claimed.
The worker remained alive because it had been detached separately.

The replacement model and UI are systemd user services, owned by the user service
manager rather than a command-execution session. The model service additionally
requires the CPU compute guard. Inference remains stopped following the owner's
compute-cost reminder. No GPU inference was used for this investigation.

Machine-readable excerpts: server-failure-evidence.json. The source is the local
Codex session trace named in the excerpt's command context; these are operational
records, not model-generated experimental observations.

# Online backup

Private source repository: https://github.com/DocWobble/SLI

The Git repository contains controller code, tests, task seeds, launchers,
documentation, model identifiers/hashes and validation receipts. Model weights
are not included.

Full experiment snapshots are attached to dated releases at
https://github.com/DocWobble/SLI/releases. Each snapshot contains the project,
SQLite online backups of all experimental stores, original content-addressed
objects and transcripts, runtime userspaces, logs, local configuration, and
interrupted workspaces. This includes ignored experimental data which a Git push
alone would omit. Disposable caches, the dependency-build venv and model weights
are excluded. A manifest hashes every regular file; a separate SHA256 file covers
the compressed archive.

Create a fresh backup without GPU work:

```sh
cd /home/director/sli
python3 backup.py
python3 backup.py --verify /path/to/sli-backup-TIMESTAMP.tar.gz
```

Upload a verified snapshot (requires your GitHub CLI login):

```sh
gh release create backup-TIMESTAMP --repo DocWobble/SLI --target "$(git rev-parse HEAD)" --title "Backup TIMESTAMP" --notes "Source and experimental evidence snapshot; model weights excluded." /path/to/sli-backup-TIMESTAMP.tar.gz /path/to/sli-backup-TIMESTAMP.tar.gz.sha256
```

To restore, clone the private repository for source alone, or download a release
archive plus its SHA256 file using `gh release download --repo DocWobble/SLI
--pattern 'sli-backup-*'`. Check `sha256sum -c` in the download directory and run
`python3 backup.py --verify ARCHIVE` before extracting with
`tar -xzf ARCHIVE -C /your/restore/directory`. The archive has a `sli/` top-level
directory. Keep the restored project in a separate directory while inspecting it.

Model binaries must be obtained separately using their recorded hashes and source
revisions. This workstation's absolute model/runtime paths in configuration and
service files must be adjusted on another machine. The desktop launcher and user
service files are provided under `services/`; installing them is a separate step.
Archives are point-in-time backups, not continuous synchronization. Repeat the
backup after collecting new experimental evidence.

# ops/

Operational scripts for the lab Jetson. All are read-only with respect to the project folder.

| Script | Purpose | Docs |
|---|---|---|
| `ascl_save_final.sh` | Private full archive + clean shareable release, secret scan, checksums, optional verified USB copy | [BACKUP_AND_RESTORE](../docs/BACKUP_AND_RESTORE.md) |
| `find_ascl_on_jetson.sh` | Audit: where the project is, which layers are present, `.env` values (token hidden), prerequisites | [TROUBLESHOOTING](../docs/TROUBLESHOOTING.md) |
| `jetson_capabilities.sh` | Device profile (`--bench` adds GPU/memory/disk/LLM benchmarks) into `~/JETSON_PROFILE/` | [JETSON_PLATFORM](../docs/JETSON_PLATFORM.md) |

`ascl_save_final.sh` accepts `PROJECT=/path/to/ascl-voice-agent` (default `~/Downloads/ascl-voice-agent`); `find_ascl_on_jetson.sh` searches `$HOME` and `/opt` automatically.

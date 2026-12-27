# Inspect a validation workflow

Check available applications and review the plan contract before requesting
work. The index lists configured IDs only. Examples describe the intended
workflow and do not imply that either application is installed.

```sh
khufu agent-context --json
khufu agent-context --command "plan create" --detail --json
```

Commands come before application IDs and profile names. While `truncated` is
true, repeat the request with `--cursor` set to the returned `next_cursor`.
Keep the filters and limit unchanged and collect each array across pages until
`truncated` is false. Restart from the first page if the index changes.

For Episodic, smoke validation should create and retrieve a series profile and
verify the initial revision. For Ghillie, verify deterministic report creation
and its report ID. A successful health probe alone proves neither behaviour.

```sh
khufu plan create --app episodic --suite smoke --json
khufu plan create --app ghillie --suite smoke --json
```

A parsed command is no evidence of deployment. Use only a returned plan ID from
a successful operation when requesting a run.

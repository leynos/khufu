# Migration guide from development builds to the unpublished 0.1.0 candidate

## Who should read this

Developers using local Khufu builds and tools consuming agent context can test
discovery before the first release. No earlier public release exists. This
guide covers the transition to the 0.1.0 candidate only.

## Impact at a glance

| Change                                                          | Obligation         |
| --------------------------------------------------------------- | ------------------ |
| Supply the installed wheel and its lock for workspace discovery | Required if called |
| Accept paged application details in expanded agent context      | Required if called |
| Inspect a workspace with the new read-only commands             | Optional           |

## 1. Select the local candidate

Follow
[the discovery instructions](users-guide.md#inspect-a-local-application-candidate).
Set `KHUFU_CANDIDATE_WHEEL` and `KHUFU_CANDIDATE_RELEASE_LOCK` from the
independently selected build. Set `KHUFU_WORKSPACE` when the mapping lives
outside the current directory.

## 2. Read every selected application

Use `khufu app list` for summaries and `khufu app get episodic` for one public
contract. Readers of `khufu agent-context --application episodic` or
`khufu agent-context --detail` must collect `application_contracts` across
pages. Repeat the same query and limit with each returned cursor until it is
null. Neither command starts an application.

## What does not need to change

The default agent context continues to list application IDs. Discovery requires
no application imports, startup hooks or changes to consumer charts.

## Migration checklist

- [ ] Verify the installed candidate and both workspace digests.
- [ ] Compare one application detail with its expanded context entry.
- [ ] Check that the reader handles a page containing no contract entries.

## Common errors and fixes

`INVALID_CANDIDATE` reports "Workspace validation failed". Check that both
candidate inputs are regular files. Reinstall the selected wheel in a clean
environment if the installed package or its metadata differs.

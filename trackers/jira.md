---
name: jira
description: Jira issues via the REST API (Cloud or Data Center)
requires: []
adapter: scripts/lib/briefing_providers/jira.py
---

# Provider: Jira

Reads Jira issues through its REST API. No Jira CLI is needed. Credentials
stay in an account file as a reference to a secret; they do not belong in a
briefing profile or in `bridge-config.yaml`.

This file documents `scripts/lib/briefing_providers/jira.py`. When the
two disagree, the adapter is right.

## When to use

Use this provider when your team tracks work in Jira Cloud or Jira Data
Center. The adapter uses Cloud API v3 by default and supports Data Center's
API v2, as well as bearer tokens for Data Center.

## Profile section

Add a tracker section to `workflow/briefings/<id>.yaml`:

```yaml
sections:
  - kind: tracker
    id: jira-team
    title: "Jira"
    provider: jira
    account_ref: identity/accounts/jira-example.yaml   # a path from the Bridge root
    query:
      # jql: project = ACME AND statusCategory != Done ORDER BY updated DESC
      limit: 50                  # default 50
      # fields: [summary, status, issuetype, assignee, updated, labels, priority]
    # state_map: {"Waiting for vendor": blocked}
```

All query keys are optional. `jql` defaults to
`assignee = currentUser() AND statusCategory != Done ORDER BY updated DESC`;
`limit` defaults to 50; and `fields` defaults to `summary`, `status`,
`issuetype`, `assignee`, `updated`, `labels`, and `priority`. A custom JQL
replaces the default query. `state_map`, when present, maps raw status names
to normalized states as described in `trackers/README.md`.

The account file named by `account_ref` holds the endpoint and secret
reference. `account_ref` is a path from the Bridge root, not a bare id:
`jira-example` alone fails with `account_ref jira-example does not exist`.

```yaml
# identity/accounts/jira-example.yaml
id: jira-example
scope: user
display_name: "Jira (example)"
owner: your-handle
base_url: https://example.atlassian.net
token_ref: keychain://example/jira-api-token
email: you@example.com          # required for basic auth (Jira Cloud)
# auth: bearer                  # use for a Data Center personal access token
# api_version: 2                # default 3; use 2 for Data Center
# account_id: your-account-id    # Cloud: your accountId. Data Center: your username
```

For Cloud, the default `auth: basic` uses the account email and API token.
For Data Center, set `auth: bearer` to send the token as a bearer token.
The token itself must be stored in the referenced secret store, never in this
file. Data Center accepts personal access tokens from version 8.14.

`account_id` only matters with a custom `jql`. The default query asks Jira
for `currentUser()`, so every row is yours anyway. On Cloud, `account_id`
holds your `accountId`. Data Center users have no `accountId`, so there it
holds your username, which the adapter compares with the assignee's `name`.

## Collect

With the default `api_version: 3`, the adapter sends a POST request to
`{base_url}/rest/api/3/search/jql` with a JSON body containing `jql`,
`maxResults`, and `fields`. With `api_version: 2`, it sends a GET request to
`{base_url}/rest/api/2/search` with those values as query parameters. The
request uses Basic authentication by default, or Bearer authentication when
`auth: bearer` is set. It is a single request without pagination: you get at
most `limit` rows, and Jira may return fewer.

The response's `issues` are normalized as follows:

| Normalized field | Jira source |
|---|---|
| `id` | issue `key` |
| `title` | `fields.summary` |
| `raw_state` | `fields.status.name` |
| `state` | see State mapping; an optional `state_map` overrides it |
| `type` | `fields.issuetype.name`; see Type mapping |
| `assignee` | `fields.assignee.displayName`, or `null` |
| `assigned_to_me` | `true` for the default JQL. With a custom JQL, `true` only when `account_id` equals the assignee's `accountId` (Cloud) or `name` (Data Center) |
| `url` | `{base_url}/browse/{key}` |
| `changed_at` | `fields.updated` |
| `project` | project key, taken from the issue key prefix |
| `labels` | `fields.labels` |
| `priority` | `fields.priority.name`, or the raw priority value |
| `tracker` | `jira` |
| `category` | see Category rules |

## State mapping

Jira's `statusCategory.key` decides first. A status in the `done` category
is always `done`, whatever its name says, as in the Linear, GitLab and GitHub
adapters and in this adapter's own lookup. For every other status the name
can refine the state. The first matching row wins:

| Jira status | Normalized state | Category |
|---|---|---|
| Category `done` | `done` | `done` |
| Name contains `block` (any case) | `blocked` | `open` |
| Name contains `review` (any case) | `review` | `qa` |
| Name has a word starting with `test` (`In Test`, `Testing`, not `Latest`), or the word `qa`, or starts with `qa` | `review` | `qa` |
| Category `new` | `new` | `open` |
| Category `indeterminate` | `in_progress` | `open` |
| Missing or unrecognized category | `new` | `open` |

A section's `state_map` can override the normalized state for a matching raw
status name. The adapter derives category before that override.

## Type mapping

Issue type names are matched case-insensitively:

| Jira type | Normalized type |
|---|---|
| `bug` | `bug` |
| `story` | `story` |
| `task`, `sub-task`, `subtask` | `task` |
| `epic` | `epic` |
| `feature`, `improvement`, `new feature` | `feature` |
| Anything else | `issue` |

## Category rules

`review` goes to `qa`, `done` goes to `done`, and every other state,
`blocked` included, goes to `open`.

## Failure modes

The section reports an error while the rest of the briefing continues when:

| Condition | Error |
|---|---|
| `account_ref` is missing | `this provider needs account_ref (an identity/accounts/<id>.yaml)` |
| `account_ref` names no file, for example a bare id | `account_ref <ref> does not exist` |
| `account_ref` points outside the Bridge | `account_ref <ref> points outside this Bridge` |
| Account lacks `base_url` or `token_ref` | `jira account file is missing 'base_url'` (or `'token_ref'`) |
| Basic auth is selected but `email` is missing | `jira account file is missing 'email' (needed for Cloud basic auth)` |
| Secret cannot be resolved, or the request fails | The secret or HTTP error is shown (the token is not included) |
| Response is not an object with an `issues` list | `jira: unexpected search answer` |
| API version does not match the deployment | An HTTP error from Jira. Cloud has removed `/rest/api/2/search` and answers 410, so use `api_version: 3` there. Data Center has no v3, so use `api_version: 2` |
| Authentication mode does not match the token | Jira returns an authentication/authorization HTTP error; use basic with Cloud email + API token, or bearer with a Data Center PAT |

## Lookup

Besides `collect`, the adapter has `lookup(refs, section, ctx)`, which the
triage (`scripts/triage.py`) reads as tracker evidence. It asks for all given
issue keys in one search, `key in (ACME-1, ACME-2)`, through the same
endpoint, authentication and API version as collect, with the fields
`summary`, `status` and `description`. Only refs shaped like a Jira key
(`ACME-42`) reach the JQL. Each answer carries the raw status name, `done`
from the `done` status category, and the description as plain text (API v3
returns Atlassian Document Format, which the adapter flattens). Any failure
means no evidence, never an error.

## Example run

Illustrative normalized row (credentials omitted):

```json
{
  "id": "ACME-42",
  "title": "Retry failed webhook delivery",
  "state": "in_progress",
  "raw_state": "In Progress",
  "type": "bug",
  "assignee": "Example User",
  "assigned_to_me": true,
  "url": "https://example.atlassian.net/browse/ACME-42",
  "changed_at": "2026-10-03T10:20:00.000+0000",
  "project": "ACME",
  "labels": ["backend"],
  "priority": "High",
  "category": "open",
  "tracker": "jira"
}
```

## Related

- `trackers/README.md`: shared tracker schema and configuration contract
- `scripts/lib/briefing_providers/jira.py`: the adapter this page documents
- `scripts/tests/test_briefing_providers.py` and `scripts/tests/fixtures/briefing/jira/`: recorded-answer tests
- [`docs/briefings.md`](../docs/briefings.md) § Tracker providers and § Tokens
- [`rules/secret-placement.md`](../rules/secret-placement.md): secret reference requirements

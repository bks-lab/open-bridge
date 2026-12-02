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
    account_ref: jira-example  # identity/accounts/jira-example.yaml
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
reference:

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
# account_id: 12345abc           # enables assigned_to_me for custom JQL
```

For Cloud, the default `auth: basic` uses the account email and API token.
For Data Center, set `auth: bearer` to send the token as a bearer token.
The token itself must be stored in the referenced secret store, never in this
file.

## Collect

With the default `api_version: 3`, the adapter sends a POST request to
`{base_url}/rest/api/3/search/jql` with a JSON body containing `jql`,
`maxResults`, and `fields`. With `api_version: 2`, it sends a GET request to
`{base_url}/rest/api/2/search` with those values as query parameters. The
request uses Basic authentication by default, or Bearer authentication when
`auth: bearer` is set.

The response's `issues` are normalized as follows:

| Normalized field | Jira source |
|---|---|
| `id` | issue `key` |
| `title` | `fields.summary` |
| `raw_state` | `fields.status.name` |
| `state` | see State mapping; an optional `state_map` overrides it |
| `type` | `fields.issuetype.name`; see Type mapping |
| `assignee` | `fields.assignee.displayName`, or `null` |
| `assigned_to_me` | `true` for default JQL; with custom JQL, true only when `account_id` matches the issue assignee |
| `url` | `{base_url}/browse/{key}` |
| `changed_at` | `fields.updated` |
| `project` | project key, taken from the issue key prefix |
| `labels` | `fields.labels` |
| `priority` | `fields.priority.name`, or the raw priority value |
| `tracker` | `jira` |
| `category` | see Category rules |

## State mapping

Jira `statusCategory.key` maps to a starting state. Status names containing
`block`, `review`, or a test/QA marker take precedence:

| Jira status | Normalized state | Category |
|---|---|---|
| Name contains `block` (any case) | `blocked` | `open` |
| Name contains `review` (any case) | `review` | `qa` |
| Name contains `test`, or contains the word `qa`, or starts with `qa` | `review` | `qa` |
| Category `new` | `new` | `open` |
| Category `indeterminate` | `in_progress` | `open` |
| Category `done` | `done` | `done` |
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

Statuses mapped to `review` go to `qa`; `done` goes to `done`; all other
statuses go to `open`.

## Failure modes

The section reports an error while the rest of the briefing continues when:

| Condition | Error |
|---|---|
| `account_ref` is missing | Jira account reference is required |
| Account lacks `base_url` or `token_ref` | The account file is missing that key |
| Basic auth is selected but `email` is missing | The account file is missing `email` |
| Secret cannot be resolved, or the request fails | The secret or HTTP error is shown (the token is not included) |
| Response is not an object with an `issues` list | `jira: unexpected search answer` |
| API version and endpoint do not match the Jira deployment | Jira returns an HTTP error; use v3 for Cloud or v2 for Data Center |
| Authentication mode does not match the token | Jira returns an authentication/authorization HTTP error; use basic with Cloud email + API token, or bearer with a Data Center PAT |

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
  "changed_at": "2026-10-03T10:20:00.000Z",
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

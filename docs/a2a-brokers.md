---
summary: "A2A brokers: relays a Bridge reaches peers through, one file each under infra/a2a-brokers/ (address, client script, own name there, identity references, peers). Several at once, for example production and test. The file format, the client contract the cockpit and any tool call, and how it differs from infra/a2a-peers/."
type: guide
last_updated: 2026-12-23
related:
  - ../infra/a2a-brokers/_schema.yaml
  - ../infra/a2a-brokers/_template.yaml
  - ../infra/a2a-peers/_schema.yaml
  - ../skills/a2a/references/peers.md
  - ../skills/a2a/references/rounds.md
  - ../scripts/lib/bridge_cockpit/config.py
  - ../scripts/lib/bridge_cockpit/agents.py
  - bridge-cockpit.md
  - a2a-journal.md
  - ../rules/secret-placement.md
---

# A2A brokers

A Bridge reaches another A2A agent one of two ways:

| Way | Where it is declared | What one file is |
|---|---|---|
| directly | `infra/a2a-peers/<name>.yaml` | one peer: its card URL, how to sign in to it |
| through a broker | `infra/a2a-brokers/<name>.yaml` | one relay: where it is, this Bridge's name and identity there, the peers it may ask there |

A broker (or relay) sits between Bridges: every Bridge signs in to it once, and
the broker carries questions to the others by name. A Bridge may use several:
an organisation's production broker beside its test broker, or the brokers of
two organisations. Each is one file, so adding a test environment never means
editing the production entry, and nothing names "the" broker.

## The file

```yaml
# infra/a2a-brokers/team-test.yaml
name: team-test                  # slug, equals the filename
scope: user                      # user; org when an overlay ships the file
summary: "The team's test broker, for the test bridges"
url: "https://a2a-test.example.org"
client: skills/team-a2a/scripts/team_broker.py
bridge: alex                     # this Bridge's name at the broker
environment: test                # prod | test | dev
credentials:                     # references only, never values
  client_id: "keychain://team-a2a-test/alex-client-id"
  client_secret: "keychain://team-a2a-test/alex-client-secret"
peers: [sam-a, sam-b]            # whom this Bridge may ask there
```

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | the broker's short name, the same as the filename; the cockpit shows it as "through <name>" |
| `scope` | yes | `user`, or `org` when an org overlay ships the file; never `core`, an entry names an identity |
| `url` | yes | the broker's origin without a path; https, loopback http only for a broker on this machine |
| `client` | yes | the script that speaks this broker, `skills/<skill>/scripts/<name>.py` ([the client contract](#the-client-contract)) |
| `bridge` | no | this Bridge's own name at the broker, the asker the others see; a shared entry leaves it out and the client derives it |
| `environment` | no | `prod` (default), `test` or `dev`; shown beside every peer of a broker that is not `prod` |
| `credentials` | no | this Bridge's identity at the broker as secret references; the client names the keys it reads; a shared entry leaves it out |
| `peers` | no | the peers this Bridge may ask through the broker: a name, or `{id, summary, owner}` to label it |
| `options` | no | settings only the client reads (a mode, a timeout); CORE passes them on unread |
| `summary`, `owner`, `network` | no | for people: what it is, who runs it, tailnet or public |

`scripts/validate-bridge.py` holds every file to `_schema.yaml` in CI: a raw
secret, a credential that is not a reference (`keychain://`, `env://`,
`azure-keyvault://`, `1password://`, …), plain http to another host, a client
outside `skills/` or an unknown key fails there, not at the first question
([rules/secret-placement.md](../rules/secret-placement.md)). The file's tier is
its `scope:` ([extension-model.md](extension-model.md#scope-model)); undeclared
it stays local.

## A broker the organisation shares

An org overlay may ship a broker file (`scope: org`) to every member, for
example the organisation's test broker with its test systems. Such an entry
holds only what is the same for everyone and leaves out `bridge` and
`credentials`:

```yaml
# infra/a2a-brokers/team-test.yaml, shipped by the org overlay
name: team-test
scope: org
summary: "The team's test broker. Every peer here is a test system, never a person's real Bridge."
url: "https://a2a-test.example.org"
client: skills/team-a2a/scripts/team_broker.py
environment: test
peers:
  - {id: sam-a, summary: "Test system of Sam (testfeld, machine one)"}
  - {id: sam-b, summary: "Test system of Sam (testfeld, machine one)"}
options:
  bridge_suffix: test            # client-specific: how it derives each member's name
```

The client derives each member's own name and identity references, by a rule it
documents (the BKS client, for one, appends `options.bridge_suffix` to the
member's own Bridge name). A member who wants something else writes `bridge`
and `credentials` into the file of the same name in their own Bridge; the
overlay's three-way merge keeps that local change. The labels in `peers` reach
the cockpit as each peer's summary, and `environment: test` puts the badge
"test" beside every one of them, so a member sees at a glance that these are
test systems.

## The client contract

CORE ships no broker client: how a broker authenticates and addresses a peer is
the broker's business, so a skill that knows it does the talking. CORE calls the
client in exactly these shapes, with the broker's name always in front, and
reads the last JSON line it prints:

| Call | Answer |
|---|---|
| `<client> --broker <name> peers --json` | `{"peers": [{"id", "summary"?, "owner"?, "own"?}, ...]}` |
| `<client> --broker <name> card --json <peer>` | `{"card": {<agent card>}}` |
| `<client> --broker <name> ask --json --wait <0..90> [--context <id>] <peer> -- <text>` | as `skills/a2a/scripts/a2a.py ask --json` |
| `<client> --broker <name> get --json <peer> <task>` | as `a2a.py get --json` |

`--wait` is the number of seconds the client may poll for the answer, 0 to 90. The
cockpit's one-to-one talk sends 90; a round
([rounds.md](../skills/a2a/references/rounds.md)) sends 0 and wants the receipt with
the task id at once. A client that takes only 90 shows up there as `unclear` with its
own error line.

A client:

- reads `infra/a2a-brokers/<name>.yaml` and refuses a name that has no file
  there, so `--broker` can never point it at an address nobody declared;
- resolves `credentials` through `skills/secrets` itself, never prints a value
  and sends it only to the file's `url`;
- when the file leaves out `bridge` or `credentials`, derives them by a
  documented rule, and never so that another broker's identity is used;
- writes its sends into the A2A journal where it can ([a2a-journal.md](a2a-journal.md)):
  only there a round can find out what became of a send that was cut off;
- lists each peer with the `summary` and `owner` the file gives it;
- may list this Bridge itself with `"own": true`, when others can ask it through
  this broker: the directory then shows it with your own Bridges;
- may keep supporting its older single-broker setting when `--broker` is left
  out, so existing Bridges keep working while they move to files.

Receiving questions at a broker (a connector, a runtime that answers) is the
client skill's own setup. A broker file says how this Bridge **asks**; whether
it also answers there is not part of it.

## In the cockpit

Every broker file becomes a source of peers on the cockpit's agents page by
itself, beside the peer files and `cockpit.a2a_sources`
([bridge-cockpit.md](bridge-cockpit.md#5-asking-claude-the-relay)). The runner lets the
client through only in the four shapes above and only with the name of a
declared broker. A peer of a broker that is not `prod` carries its environment
as a badge, so an answer from a test bridge is never mistaken for a real one. A
file the cockpit cannot use (no client, a name that is not the filename) is left
out and named in `bridge-cockpit.py status`.

## Related

- [a2a-journal.md](a2a-journal.md): what each Bridge records of its A2A traffic
- [skills/a2a/references/rounds.md](../skills/a2a/references/rounds.md): one question to several peers, across brokers
- [skills/a2a/references/peers.md](../skills/a2a/references/peers.md): peers reached directly

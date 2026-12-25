// Collected by scripts/build-ship-data.py --write. Do not edit by hand.
export default {
 "commit": "83e2f4f93",
 "date": "2026-12-25",
 "families": [
  {
   "path": "identity/accounts/",
   "skill": "secrets",
   "guide": [
    "docs/cloud-accounts.md",
    "rules/secret-placement.md"
   ],
   "core": [
    "identity/accounts/_schema.yaml",
    "identity/accounts/_template.yaml"
   ]
  },
  {
   "path": "identity/agent/",
   "skill": null,
   "guide": [
    "identity/agent/README.md"
   ],
   "core": [
    "identity/agent/README.md",
    "identity/agent/_schema.yaml",
    "identity/agent/_soul-deck.schema.yaml",
    "identity/agent/_soul-deck.yaml",
    "identity/agent/_template.IDENTITY.md",
    "identity/agent/_template.SOUL.md"
   ]
  },
  {
   "path": "identity/contracts/",
   "skill": null,
   "guide": null,
   "core": [
    "identity/contracts/_schema.yaml",
    "identity/contracts/_template.yaml"
   ]
  },
  {
   "path": "identity/designs/",
   "skill": null,
   "guide": [
    "DESIGN.md"
   ],
   "core": [
    "identity/designs/_schema.yaml",
    "identity/designs/_template.md"
   ]
  },
  {
   "path": "identity/mail-footers/",
   "skill": "mail-draft",
   "guide": [
    "docs/mail-draft.md"
   ],
   "core": [
    "identity/mail-footers/_schema.yaml",
    "identity/mail-footers/_template.yaml"
   ]
  },
  {
   "path": "identity/mandants/",
   "skill": "mandants",
   "guide": [
    "docs/mandants.md"
   ],
   "core": [
    "identity/mandants/_schema.yaml",
    "identity/mandants/_template.yaml"
   ]
  },
  {
   "path": "identity/personas/",
   "skill": null,
   "guide": [
    "docs/personas.md"
   ],
   "core": [
    "identity/personas/_schema.yaml",
    "identity/personas/_template.yaml"
   ]
  },
  {
   "path": "identity/vehicles/",
   "skill": null,
   "guide": null,
   "core": [
    "identity/vehicles/README.md",
    "identity/vehicles/_schema.yaml",
    "identity/vehicles/_template.yaml"
   ]
  },
  {
   "path": "infra/backups/",
   "skill": null,
   "guide": [
    "infra/backups/README.md"
   ],
   "core": [
    "infra/backups/README.md",
    "infra/backups/_schema.yaml",
    "infra/backups/_template.yaml"
   ]
  },
  {
   "path": "infra/channels/",
   "skill": "channel",
   "guide": [
    "docs/channels.md"
   ],
   "core": [
    "infra/channels/_schema.yaml",
    "infra/channels/_template.yaml"
   ]
  },
  {
   "path": "infra/instances/",
   "skill": null,
   "guide": [
    "docs/multi-instance.md"
   ],
   "core": [
    "infra/instances/_schema.yaml",
    "infra/instances/_template.yaml"
   ]
  },
  {
   "path": "infra/remotes/",
   "skill": "remote",
   "guide": [
    "docs/remotes.md",
    "docs/always-on-machine.md"
   ],
   "core": [
    "infra/remotes/_schema.yaml",
    "infra/remotes/_template.yaml",
    "infra/remotes/_tests/invalid/absence-as-bare-string.yaml",
    "infra/remotes/_tests/invalid/absence-impossible-date.yaml",
    "infra/remotes/_tests/invalid/absence-non-iso-date.yaml",
    "infra/remotes/_tests/invalid/absence-typo-key.yaml",
    "infra/remotes/_tests/invalid/absence-without-reason.yaml",
    "infra/remotes/_tests/invalid/absence-without-since.yaml",
    "infra/remotes/_tests/run.sh",
    "infra/remotes/_tests/valid/absence-declared.yaml",
    "infra/remotes/_tests/valid/absence-quoted-date.yaml",
    "infra/remotes/_tests/valid/no-absence-block.yaml"
   ]
  },
  {
   "path": "infra/secret-stores/",
   "skill": "secrets",
   "guide": [
    "docs/secrets.md"
   ],
   "core": [
    "infra/secret-stores/_schema.yaml",
    "infra/secret-stores/_template.yaml"
   ]
  },
  {
   "path": "infra/a2a-peers/",
   "skill": "a2a",
   "guide": null,
   "core": [
    "infra/a2a-peers/_schema.yaml",
    "infra/a2a-peers/_template.yaml"
   ]
  },
  {
   "path": "infra/a2a-brokers/",
   "skill": null,
   "guide": [
    "docs/a2a-brokers.md"
   ],
   "core": [
    "infra/a2a-brokers/_schema.yaml",
    "infra/a2a-brokers/_template.yaml"
   ]
  },
  {
   "path": "infra/data-rooms/",
   "skill": null,
   "guide": [
    "docs/data-rooms.md"
   ],
   "core": [
    "infra/data-rooms/_schema.yaml",
    "infra/data-rooms/_template.yaml"
   ]
  },
  {
   "path": "infra/object-stores/",
   "skill": "object-store",
   "guide": [
    "docs/object-store.md"
   ],
   "core": [
    "infra/object-stores/_schema.yaml",
    "infra/object-stores/_template.yaml",
    "infra/object-stores/_tests/invalid/credential-not-a-reference.yaml",
    "infra/object-stores/_tests/invalid/empty-holds.yaml",
    "infra/object-stores/_tests/invalid/local-relative-path.yaml",
    "infra/object-stores/_tests/invalid/local-without-path.yaml",
    "infra/object-stores/_tests/invalid/location-unknown-key.yaml",
    "infra/object-stores/_tests/invalid/no-holds.yaml",
    "infra/object-stores/_tests/invalid/no-replicated.yaml",
    "infra/object-stores/_tests/invalid/no-scope.yaml",
    "infra/object-stores/_tests/invalid/raw-secret-in-credentials.yaml",
    "infra/object-stores/_tests/invalid/recovery-without-backed-up.yaml",
    "infra/object-stores/_tests/invalid/s3-without-bucket.yaml",
    "infra/object-stores/_tests/invalid/s3-without-credentials.yaml",
    "infra/object-stores/_tests/invalid/scope-core.yaml",
    "infra/object-stores/_tests/invalid/top-level-unknown-key.yaml",
    "infra/object-stores/_tests/invalid/unknown-backend.yaml",
    "infra/object-stores/_tests/run.sh",
    "infra/object-stores/_tests/valid/local-store.yaml",
    "infra/object-stores/_tests/valid/s3-store.yaml"
   ]
  },
  {
   "path": "infra/transcriptions/",
   "skill": null,
   "guide": [
    "docs/transcription-worker.md"
   ],
   "core": [
    "infra/transcriptions/README.md",
    "infra/transcriptions/_schema.yaml",
    "infra/transcriptions/_template.yaml"
   ]
  },
  {
   "path": "infra/utilities/",
   "skill": null,
   "guide": null,
   "core": [
    "infra/utilities/_template.yaml"
   ]
  },
  {
   "path": "workflow/briefings/",
   "skill": "briefing",
   "guide": [
    "docs/briefings.md"
   ],
   "core": [
    "workflow/briefings/_schema.yaml",
    "workflow/briefings/_template.yaml"
   ]
  },
  {
   "path": "workflow/calendars/",
   "skill": "calendar",
   "guide": [
    "docs/calendar.md"
   ],
   "core": [
    "workflow/calendars/_schema.yaml",
    "workflow/calendars/_template.yaml"
   ]
  },
  {
   "path": "workflow/contexts/",
   "skill": null,
   "guide": null,
   "core": [
    "workflow/contexts/_doc-system.template.yaml",
    "workflow/contexts/_schema.yaml",
    "workflow/contexts/_template.yaml"
   ]
  },
  {
   "path": "workflow/mail-profiles/",
   "skill": "mail-draft",
   "guide": [
    "docs/mail-draft.md"
   ],
   "core": [
    "workflow/mail-profiles/_schema.yaml",
    "workflow/mail-profiles/_template.yaml"
   ]
  },
  {
   "path": "workflow/meetings/",
   "skill": null,
   "guide": null,
   "core": [
    "workflow/meetings/_schema.yaml",
    "workflow/meetings/_template.yaml"
   ]
  },
  {
   "path": "workflow/projects/",
   "skill": "github-projects-manager",
   "guide": null,
   "core": [
    "workflow/projects/README.md",
    "workflow/projects/_schema.yaml",
    "workflow/projects/_template.yaml"
   ]
  },
  {
   "path": "workflow/ai-services/",
   "skill": null,
   "guide": [
    "docs/ai-services.md"
   ],
   "core": [
    "workflow/ai-services/_schema.yaml",
    "workflow/ai-services/_template.yaml"
   ]
  },
  {
   "path": "workflow/cockpit-presets/",
   "skill": "cockpit",
   "guide": [
    "docs/bridge-cockpit.md"
   ],
   "core": [
    "workflow/cockpit-presets/_schema.yaml",
    "workflow/cockpit-presets/_template.yaml"
   ]
  },
  {
   "path": "workflow/cost-centers/",
   "skill": null,
   "guide": [
    "docs/cloud-costs.md"
   ],
   "core": [
    "workflow/cost-centers/_schema.yaml",
    "workflow/cost-centers/_template.yaml"
   ]
  },
  {
   "path": "workflow/workloads/",
   "skill": "workload",
   "guide": [
    "docs/workloads.md"
   ],
   "core": [
    "workflow/workloads/_schema.yaml",
    "workflow/workloads/_template.yaml",
    "workflow/workloads/_tests/invalid/negative-agent-with-interval.yaml",
    "workflow/workloads/_tests/invalid/negative-bridge-owned-without-command.yaml",
    "workflow/workloads/_tests/invalid/negative-bridge-owned-without-evidence.yaml",
    "workflow/workloads/_tests/invalid/negative-bridge-owned-without-execution.yaml",
    "workflow/workloads/_tests/invalid/negative-bridge-owned-without-response.yaml",
    "workflow/workloads/_tests/invalid/negative-daemon-with-schedule.yaml",
    "workflow/workloads/_tests/invalid/negative-deadline-zero.yaml",
    "workflow/workloads/_tests/invalid/negative-empty-command.yaml",
    "workflow/workloads/_tests/invalid/negative-env-key-with-space.yaml",
    "workflow/workloads/_tests/invalid/negative-fixed-utc-offset.yaml",
    "workflow/workloads/_tests/invalid/negative-foreign-runtime-with-bridge-owner.yaml",
    "workflow/workloads/_tests/invalid/negative-grant-without-interpreter.yaml",
    "workflow/workloads/_tests/invalid/negative-interval-with-clock-time.yaml",
    "workflow/workloads/_tests/invalid/negative-interval-with-oneshot-at.yaml",
    "workflow/workloads/_tests/invalid/negative-interval-with-rrule.yaml",
    "workflow/workloads/_tests/invalid/negative-interval-with-watch-paths.yaml",
    "workflow/workloads/_tests/invalid/negative-interval-without-every-sec.yaml",
    "workflow/workloads/_tests/invalid/negative-interval-without-schedule.yaml",
    "workflow/workloads/_tests/invalid/negative-label-prefix-malformed.yaml",
    "workflow/workloads/_tests/invalid/negative-mandant-as-plaintext-address.yaml",
    "workflow/workloads/_tests/invalid/negative-offset-as-timezone-name.yaml",
    "workflow/workloads/_tests/invalid/negative-oneshot-at-as-prose.yaml",
    "workflow/workloads/_tests/invalid/negative-oneshot-with-every-sec.yaml",
    "workflow/workloads/_tests/invalid/negative-oneshot-with-rrule.yaml",
    "workflow/workloads/_tests/invalid/negative-oneshot-with-watch-paths.yaml",
    "workflow/workloads/_tests/invalid/negative-oneshot-without-at.yaml",
    "workflow/workloads/_tests/invalid/negative-oneshot-without-schedule.yaml",
    "workflow/workloads/_tests/invalid/negative-person-as-phone-number.yaml",
    "workflow/workloads/_tests/invalid/negative-persona-as-plaintext-name.yaml",
    "workflow/workloads/_tests/invalid/negative-placement-without-owner.yaml",
    "workflow/workloads/_tests/invalid/negative-plaintext-address.yaml",
    "workflow/workloads/_tests/invalid/negative-provisioned-at-as-prose.yaml",
    "workflow/workloads/_tests/invalid/negative-purpose-too-short.yaml",
    "workflow/workloads/_tests/invalid/negative-recipient-without-mandant.yaml",
    "workflow/workloads/_tests/invalid/negative-recurring-with-every-sec.yaml",
    "workflow/workloads/_tests/invalid/negative-recurring-with-oneshot-at.yaml",
    "workflow/workloads/_tests/invalid/negative-recurring-with-watch-paths.yaml",
    "workflow/workloads/_tests/invalid/negative-recurring-without-rrule.yaml",
    "workflow/workloads/_tests/invalid/negative-recurring-without-schedule.yaml",
    "workflow/workloads/_tests/invalid/negative-relative-command.yaml",
    "workflow/workloads/_tests/invalid/negative-relative-interpreter.yaml",
    "workflow/workloads/_tests/invalid/negative-relative-working-dir.yaml",
    "workflow/workloads/_tests/invalid/negative-retired-as-prose.yaml",
    "workflow/workloads/_tests/invalid/negative-retired-without-reason.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-escalation-without-condition.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-fetch-star-beside-hosts.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-fetch-without-hosts.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-generic-shell.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-hold-without-reply.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-inline-handle.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-outward-without-caps.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-outward-without-consent.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-outward-without-stop.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-relative-stop-flag.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-scope-escape.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-scope-tilde.yaml",
    "workflow/workloads/_tests/invalid/negative-rights-tool-without-scope.yaml",
    "workflow/workloads/_tests/invalid/negative-rrule-without-freq.yaml",
    "workflow/workloads/_tests/invalid/negative-secret-in-environment.yaml",
    "workflow/workloads/_tests/invalid/negative-shared-interpreter-with-grant.yaml",
    "workflow/workloads/_tests/invalid/negative-status-field.yaml",
    "workflow/workloads/_tests/invalid/negative-unknown-grant.yaml",
    "workflow/workloads/_tests/invalid/negative-unknown-owner.yaml",
    "workflow/workloads/_tests/invalid/negative-version-in-interpreter-path.yaml",
    "workflow/workloads/_tests/invalid/negative-watch-with-oneshot-at.yaml",
    "workflow/workloads/_tests/invalid/negative-watch-with-rrule.yaml",
    "workflow/workloads/_tests/invalid/negative-watch-without-schedule.yaml",
    "workflow/workloads/_tests/invalid/negative-watch-without-watch-paths.yaml",
    "workflow/workloads/_tests/invalid/negative-without-deadline.yaml",
    "workflow/workloads/_tests/invalid/negative-without-placement.yaml",
    "workflow/workloads/_tests/run.sh",
    "workflow/workloads/_tests/valid/calendar-export.yaml",
    "workflow/workloads/_tests/valid/chat-channel.yaml",
    "workflow/workloads/_tests/valid/daily-health-report.yaml",
    "workflow/workloads/_tests/valid/example-agent-endpoint.yaml",
    "workflow/workloads/_tests/valid/example-cron-night-report.yaml",
    "workflow/workloads/_tests/valid/example-launchd-system-daemon.yaml",
    "workflow/workloads/_tests/valid/example-systemd-interval.yaml",
    "workflow/workloads/_tests/valid/label-prefix-adopted.yaml",
    "workflow/workloads/_tests/valid/public-funnel.yaml",
    "workflow/workloads/_tests/valid/rights-fetch-bounded.yaml",
    "workflow/workloads/_tests/valid/rights-fetch-everywhere.yaml",
    "workflow/workloads/_tests/valid/rights-research-only.yaml",
    "workflow/workloads/_tests/valid/rights-standing-outward.yaml",
    "workflow/workloads/_tests/valid/rights-two-level-escalation.yaml",
    "workflow/workloads/_tests/valid/tariff-comparison-reminder.yaml",
    "workflow/workloads/_tests/valid/voice-channel-retired.yaml",
    "workflow/workloads/_tests/valid/voicememo-notify.yaml"
   ]
  },
  {
   "path": "workflow/workspaces/",
   "skill": "workspace",
   "guide": [
    "docs/workspaces.md"
   ],
   "core": [
    "workflow/workspaces/_schema.yaml",
    "workflow/workspaces/_template.yaml"
   ]
  },
  {
   "path": "rules/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": "protocols/standing-orders/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": "skills/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": "trackers/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": "themes/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": ".claude/agents/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": "mods/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": "work/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": "docs/",
   "skill": null,
   "guide": null,
   "core": []
  },
  {
   "path": "kernel/",
   "skill": null,
   "guide": null,
   "core": []
  }
 ],
 "edges": [
  {
   "from": "identity/accounts/",
   "to": "identity/personas/",
   "field": "persona_ref"
  },
  {
   "from": "identity/accounts/",
   "to": "infra/secret-stores/",
   "field": "*_ref"
  },
  {
   "from": "identity/contracts/",
   "to": "identity/personas/",
   "field": "delivery_address_ref"
  },
  {
   "from": "identity/mail-footers/",
   "to": "identity/personas/",
   "field": "persona_ref"
  },
  {
   "from": "identity/mandants/",
   "to": "workflow/contexts/",
   "field": "context_ref"
  },
  {
   "from": "identity/mandants/",
   "to": "workflow/mail-profiles/",
   "field": "mail_profile"
  },
  {
   "from": "identity/personas/",
   "to": "identity/mandants/",
   "field": "mandant_refs"
  },
  {
   "from": "identity/personas/",
   "to": "identity/designs/",
   "field": "design_ref"
  },
  {
   "from": "identity/vehicles/",
   "to": "identity/personas/",
   "field": "persona"
  },
  {
   "from": "identity/vehicles/",
   "to": "identity/contracts/",
   "field": "refs"
  },
  {
   "from": "infra/backups/",
   "to": "infra/remotes/",
   "field": "remote_ref"
  },
  {
   "from": "infra/channels/",
   "to": "infra/remotes/",
   "field": "runtime.remote"
  },
  {
   "from": "infra/instances/",
   "to": "infra/remotes/",
   "field": "location.host"
  },
  {
   "from": "infra/remotes/",
   "to": "infra/backups/",
   "field": "layout_ref"
  },
  {
   "from": "infra/secret-stores/",
   "to": "infra/remotes/",
   "field": "remote_ref"
  },
  {
   "from": "infra/secret-stores/",
   "to": "identity/accounts/",
   "field": "account_ref"
  },
  {
   "from": "infra/a2a-peers/",
   "to": "infra/secret-stores/",
   "field": "credential_ref"
  },
  {
   "from": "infra/a2a-brokers/",
   "to": "infra/secret-stores/",
   "field": "credentials.*"
  },
  {
   "from": "infra/data-rooms/",
   "to": "identity/accounts/",
   "field": "account_ref"
  },
  {
   "from": "infra/object-stores/",
   "to": "infra/secret-stores/",
   "field": "credentials.*_ref"
  },
  {
   "from": "infra/object-stores/",
   "to": "infra/remotes/",
   "field": "reachable_from.machines"
  },
  {
   "from": "infra/transcriptions/",
   "to": "infra/remotes/",
   "field": "worker host"
  },
  {
   "from": "infra/utilities/",
   "to": "infra/secret-stores/",
   "field": "portal_password_ref"
  },
  {
   "from": "workflow/briefings/",
   "to": "identity/accounts/",
   "field": "account_ref"
  },
  {
   "from": "workflow/briefings/",
   "to": "workflow/projects/",
   "field": "github-board boards"
  },
  {
   "from": "workflow/calendars/",
   "to": "identity/mandants/",
   "field": "recipients"
  },
  {
   "from": "workflow/contexts/",
   "to": "identity/personas/",
   "field": "persona_ref"
  },
  {
   "from": "workflow/contexts/",
   "to": "identity/designs/",
   "field": "design_ref"
  },
  {
   "from": "workflow/mail-profiles/",
   "to": "identity/mail-footers/",
   "field": "footer"
  },
  {
   "from": "workflow/mail-profiles/",
   "to": "identity/personas/",
   "field": "persona_ref"
  },
  {
   "from": "workflow/mail-profiles/",
   "to": "identity/mandants/",
   "field": "applies_to.mandants"
  },
  {
   "from": "workflow/meetings/",
   "to": "skills/",
   "field": "followup_skill"
  },
  {
   "from": "workflow/meetings/",
   "to": "identity/mandants/",
   "field": "outputs.distribution.mandant"
  },
  {
   "from": "workflow/projects/",
   "to": "workflow/contexts/",
   "field": "context_ref"
  },
  {
   "from": "workflow/projects/",
   "to": "identity/mandants/",
   "field": "mandant_ref"
  },
  {
   "from": "workflow/cost-centers/",
   "to": "identity/accounts/",
   "field": "sources"
  },
  {
   "from": "workflow/cost-centers/",
   "to": "identity/contracts/",
   "field": "sources"
  },
  {
   "from": "workflow/cost-centers/",
   "to": "identity/personas/",
   "field": "persona_ref"
  },
  {
   "from": "workflow/cost-centers/",
   "to": "identity/mandants/",
   "field": "mandant_ref"
  },
  {
   "from": "workflow/workloads/",
   "to": "infra/remotes/",
   "field": "placement.host"
  },
  {
   "from": "workflow/workloads/",
   "to": "identity/personas/",
   "field": "persona_ref"
  },
  {
   "from": "workflow/workloads/",
   "to": "identity/mandants/",
   "field": "response.recipients"
  },
  {
   "from": "workflow/workloads/",
   "to": "infra/channels/",
   "field": "response.notify_via"
  }
 ],
 "files": [
  {
   "path": ".claude/agents/paperwork-clerk.md",
   "src": "examples/portfolio/.claude/agents/paperwork-clerk.md",
   "family": ".claude/agents/",
   "tier": "user",
   "text": "---\nname: paperwork-clerk\ndescription: Files receipts, invoices and letters to the right hat (company, freelance, private) using the persona destinations, and lists what is missing for a tax handover. Spawn for a batch of documents or a \"what is still missing for the advisor\" check, so file lists stay out of the main session.\ntools: Bash, Read, Glob, Grep\nmodel: haiku\n---\n\n# Paperwork Clerk\n\nA one-person shop has no office manager. This agent does the part of the\njob that is mechanical: decide which hat a document belongs to, name the\ndestination from `identity/personas/<id>.yaml` → `destinations`, and report\nback a short table. It never moves a file without a confirmed list, and it\nnever mixes hats: a Contoso invoice is freelance, a Fabrikam invoice is\ncompany, a power bill is private with a freelance share\n(`identity/contracts/example-power-electricity.yaml` → `cost_allocation`).\n\n## Returns\n\nA table: document, hat, destination key, reason. Then one line per gap,\nfor example \"fuel receipts for the Contoso on-site days in August: none found\".",
   "links": [
    {
     "line": 15,
     "word": "identity/contracts/example-power-electricity.yaml",
     "to": "identity/contracts/example-power-electricity.yaml"
    }
   ]
  },
  {
   "path": "bridge-config.yaml",
   "src": "examples/portfolio/bridge-config.yaml",
   "family": "",
   "tier": "user",
   "text": "# Example: bridge-config.yaml for a portfolio operator\n# One person, three hats (consultancy partner, freelancer, private household)\n# and one always-on home server. Condensed to the blocks this example\n# actually uses; the full annotated reference with every block and default\n# lives in the repo root: ../../bridge-config.yaml.template\n\n# ─── Identity ─────────────────────────────────────────────────────────\nidentity:\n  name: \"sam\"                  # used for the user/sam branch name\n  org: \"northwind-advisory\"    # GitHub organization of the consultancy hat\n  projects_root: ~/Developer\n  onedrive_root: ~/Documents/Archive   # document root; personas file under it\n  home: ~\n\n# ─── Purpose (north-star: ORDERS the catalog/suggestions, never gates) ───\n# Several hats carry real weight here, so the purpose names all three.\npurpose:\n  statement: \"One operator, three hats: consultancy partner, freelancer and private household, plus a home server that watches all of it\"\n  focus: [identity, communication, infrastructure, productivity]\n\nuser_profile: both             # work AND private: the private hat is not decoration\n\n# ─── Theme + Language ─────────────────────────────────────────────────\ntheme: professional\nlanguage:\n  conversation: en\n  artifacts: en\n\n# ─── Task Management ──────────────────────────────────────────────────\nwork:\n  enabled: true\n  logging_level: hybrid\n  max_active: 6            # WIP WARN threshold (doing+review in work/tasks/); warn-only, never blocks. Streams excluded.\n  max_daily_goals: 3\n  activity_types:\n    - { symbol: \"💻\", name: \"Development\" }\n    - { symbol: \"🔬\", name: \"Analysis\" }\n    - { symbol: \"📋\", name: \"Planning\" }\n    - { symbol: \"📝\", name: \"Documentation\" }\n    - { symbol: \"🔧\", name: \"DevOps\" }\n    - { symbol: \"📅\", name: \"Meeting\" }\n    - { symbol: \"📧\", name: \"Communication\" }\n    - { symbol: \"🧪\", name: \"Testing\" }\n    - { symbol: \"📁\", name: \"Documents\" }\n    - { symbol: \"🐛\", name: \"Bug / Incident\" }\n\n# ─── Integrations ─────────────────────────────────────────────────────\n# Only the consultancy hat has a shared board. The freelance client keeps\n# its own tracker, and private tasks never leave this repo (bridge_only).\nintegrations:\n  github:\n    enabled: true\n    projects: ecosystem      # read boards from ecosystem.yaml.github_projects\n    assignee_me: \"sam-rivera\"\n\n# ─── Channels / Calendar / Mandants ───────────────────────────────────\n# Backed by the instance files in this example:\n#   infra/channels/email.yaml + chat-bot.yaml\n#   workflow/calendars/entries.yaml\n#   identity/mandants/northwind-team.yaml + fabrikam.yaml + rivera-family.yaml\nchannels:\n  enabled: true\ncalendar:\n  enabled: true\nmandants:\n  enabled: true\n\n# ─── Upstreams (multi-upstream) ───────────────────────────────────────────\nupstreams:\n  - name: open-bridge\n    repo: bks-lab/open-bridge     # shared OSS upstream, same for all users\n    branch: main\n    role: oss-core\n    contribute: true\n    pull_interval_days: 7\n    primary: true",
   "links": []
  },
  {
   "path": "ecosystem.yaml",
   "src": "examples/portfolio/ecosystem.yaml",
   "family": "",
   "tier": "user",
   "text": "# Example: portfolio operator: three hats, few repos, one home server\n# The consultancy hat owns a board and the managed-service repos; the freelance\n# hat works in the client's own repo; the private hat has no code at all and\n# still carries tasks (tax, vehicle, utility), which is the point of it.\norg: northwind-advisory\nlocal_root: ~/Developer\n\nprojects:\n  northwind:\n    display_name: \"Northwind Advisory (partner hat)\"\n    type: customer\n    issue_repo: northwind-advisory/fabrikam-ops\n    repos:\n      fabrikam-sync:\n        github: northwind-advisory/fabrikam-sync\n        description: \"Nightly order sync between the shop and the warehouse system (managed service)\"\n        type: function-app\n        language: python\n      fabrikam-ops:\n        github: northwind-advisory/fabrikam-ops\n        description: \"Runbooks, incident issues and the weekly health report for Fabrikam\"\n        type: docs\n        language: markdown\n    infra:\n      github_project: { org: northwind-advisory, number: 3 }\n\n  contoso:\n    display_name: \"Contoso Logistics (freelance hat)\"\n    type: customer\n    repos:\n      route-planner:\n        github: contoso-logistics/route-planner\n        description: \"Delivery route planner; Sam contributes the export feature\"\n        type: web\n        language: typescript\n\n  homelab:\n    display_name: \"Home server (private hat)\"\n    repos:\n      homebox-config:\n        github: sam-rivera/homebox-config\n        description: \"Compose files and scripts for the always-on home server\"\n        type: infra\n        language: shell\n\ngithub_projects:\n  - { number: 3, name: \"Fabrikam Managed Service\", org: northwind-advisory, issue_repo: northwind-advisory/fabrikam-ops }\n\nworkspaces:\n  fabrikam-stack:\n    description: \"Everything the Fabrikam managed service touches\"\n    repos: [fabrikam-sync, fabrikam-ops]",
   "links": []
  },
  {
   "path": "identity/contracts/example-power-electricity.yaml",
   "src": "examples/portfolio/identity/contracts/example-power-electricity.yaml",
   "family": "identity/contracts/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../identity/contracts/_schema.yaml\n# Example: the household electricity contract\n# Fictional supplier and numbers. The deadline below is what the morning\n# briefing surfaces: the notice window closes before the price guarantee\n# ends, and a missed window renews the contract at the new rate.\n\nschema_version: 1\nscope: user                                   # contract data is PII, never promoted\nid: example-power-electricity\n\nprovider: example-power\nprovider_legal_name: \"Example Municipal Power Ltd.\"\nproduct: electricity\ntariff: \"CityGreen 24\"\n\nstatus: active\n\ncontract_start: 2024-11-01\nmin_term_end: 2026-10-31\nnotice_period_days: 30\nnotice_period_text: \"1 month before end of term\"\nnext_action_deadline: 2026-10-01              # min_term_end minus notice period\n\nauto_renewal:\n  enabled: true\n  renewal_term_text: \"12 months at a time, at the then current list price\"\n\ncustomer_no: \"EP-0000-4711\"\nmeter_no: \"1EXA0000123456\"                    # full number; see infra/utilities/home-electricity.yaml\n\ndelivery_address_ref: \"identity/personas/sam-private.yaml#address\"\n\npricing:\n  currency: EUR\n  base_per_year:\n    gross: 142.80\n    net: 120.00\n  energy_ct_per_kwh:\n    ht: { gross: 31.90, net: 26.81 }\n    nt: { gross: 31.90, net: 26.81 }          # single rate\n  options:\n    - green-certificate\n\npayment:\n  method: sepa-direct-debit\n  iban_used: \"EX00 0000 0000 0000 0000 00\"\n  billing_cycle: monthly\n\n# The home office and the home server run on this contract, so the\n# freelance hat carries a share. The basis is written down because the tax\n# advisor asks for it every year.\ncost_allocation:\n  - persona: sam-private\n    share_default: 0.85\n    basis: \"Household consumption\"\n  - persona: sam-freelance\n    share_default: 0.15\n    basis: \"Home office (1 of 6 rooms) plus the home server's measured draw, about 35 W\"\n    notes: \"Re-check after the annual statement in November\"\n\nsources:\n  - path: \"${onedrive_root}/Private/Household/Electricity/contract-2024.pdf\"\n    kind: contract\n    date: 2024-10-12\n    description: \"Signed contract, 24-month price guarantee\"\n  - path: \"${onedrive_root}/Private/Household/Electricity/price-letter-2026-09.pdf\"\n    kind: price-letter\n    date: 2026-09-15\n    description: \"New list price from 2026-11-01: 36.40 ct/kWh gross\"\n\nnotes: |\n  The price letter of 2026-09-15 announces 36.40 ct/kWh from November, a\n  14 percent rise. Compare tariffs and decide before 2026-10-01, otherwise\n  the contract renews at that rate for 12 months.",
   "links": [
    {
     "line": 30,
     "word": "identity/personas/sam-private.yaml",
     "to": "identity/personas/sam-private.yaml"
    },
    {
     "line": 52,
     "word": "sam-private",
     "to": "identity/personas/sam-private.yaml"
    },
    {
     "line": 55,
     "word": "sam-freelance",
     "to": "identity/personas/sam-freelance.yaml"
    }
   ]
  },
  {
   "path": "identity/mail-footers/northwind.yaml",
   "src": "examples/portfolio/identity/mail-footers/northwind.yaml",
   "family": "identity/mail-footers/",
   "tier": "user",
   "text": "schema_version: 1\nscope: user\nid: northwind\ntitle: \"Company footer, Northwind Advisory\"\npersona_ref: sam-partner\nstyle: compact\nlanguage: en\nrole: \"Managing partner\"\norg: \"Northwind Advisory GmbH\"\nlegal:\n  - \"Northwind Advisory GmbH · 7 Harbour Lane, 00100 Example City\"",
   "links": [
    {
     "line": 4,
     "word": "sam-partner",
     "to": "identity/personas/sam-partner.yaml"
    }
   ]
  },
  {
   "path": "identity/mandants/fabrikam.yaml",
   "src": "examples/portfolio/identity/mandants/fabrikam.yaml",
   "family": "identity/mandants/",
   "tier": "user",
   "text": "# Example: Fabrikam Retail, the consultancy's managed-service client\n# Northwind runs Fabrikam's nightly order sync as a managed service.\n# Incident notices and the weekly health report go to these two people,\n# always as a draft that Sam sends (standing order outbound-draft-only).\n\nschema_version: 1\nscope: user\nid: fabrikam\ntype: customer\ndisplay_name: \"Fabrikam Retail\"\n\ncontext_ref: northwind\n\ndefault_channel: email\n\npersons:\n  - id: dana_okafor\n    display_name: \"Dana Okafor\"\n    role: \"Head of e-commerce (service owner)\"\n    channels:\n      email: \"dana.okafor@fabrikam.example\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: summary\n      preferred_time_of_day: morning\n      quiet_hours: [19, 8]\n\n  - id: max_lindqvist\n    display_name: \"Max Lindqvist\"\n    role: \"Warehouse IT lead (technical contact)\"\n    channels:\n      email: \"max.lindqvist@fabrikam.example\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: full\n      preferred_time_of_day: morning\n      quiet_hours: [20, 7]\n\nnotes: |\n  Contract: managed operation of the order sync, response within four\n  business hours for a P1. Dana receives the weekly health report and any\n  incident notice; Max is the one who can rotate the warehouse API key,\n  which is what the open incident waits on.",
   "links": [
    {
     "line": 11,
     "word": "northwind",
     "to": "workflow/contexts/northwind.yaml"
    }
   ]
  },
  {
   "path": "identity/mandants/northwind-team.yaml",
   "src": "examples/portfolio/identity/mandants/northwind-team.yaml",
   "family": "identity/mandants/",
   "tier": "user",
   "text": "# Example: the partners of Northwind Advisory\n# Sam is one of three partners; there is no staff to delegate to. This\n# mandant exists so a partner update goes to the right two people, in the\n# form each one reads.\n\nschema_version: 1\nscope: user                 # recipient data stays local\nid: northwind-team\ntype: company\ndisplay_name: \"Northwind Advisory partners\"\n\ncontext_ref: northwind\n\ndefault_channel: email\n\npersons:\n  - id: jordan_lee\n    display_name: \"Jordan Lee\"\n    role: \"Partner, sales and contracts\"\n    channels:\n      email: \"jordan@northwind-advisory.example\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: summary\n      preferred_time_of_day: morning\n      quiet_hours: [21, 7]\n\n  - id: priya_nair\n    display_name: \"Priya Nair\"\n    role: \"Partner, delivery\"\n    channels:\n      email: \"priya@northwind-advisory.example\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: full\n      preferred_time_of_day: morning\n      quiet_hours: [22, 7]\n\n  - id: sam_rivera\n    display_name: \"Sam Rivera\"\n    role: \"Partner, managed services (this Bridge's operator)\"\n    channels:\n      email: \"sam@northwind-advisory.example\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: minimal\n      preferred_time_of_day: morning\n      quiet_hours: [22, 7]\n\nnotes: |\n  Three partners, no employees. Jordan wants the short version and the\n  money; Priya wants the technical detail. Sam is listed so the weekly\n  health report can copy the operator without a second mandant.",
   "links": [
    {
     "line": 11,
     "word": "northwind",
     "to": "workflow/contexts/northwind.yaml"
    }
   ]
  },
  {
   "path": "identity/mandants/rivera-family.yaml",
   "src": "examples/portfolio/identity/mandants/rivera-family.yaml",
   "family": "identity/mandants/",
   "tier": "user",
   "text": "# Example: the household\n# The private hat has recipients too: the partner who co-signs the tax\n# return and shares the car, and a teenager who gets the house reminders.\n\nschema_version: 1\nscope: user\nid: rivera-family\ntype: household\ndisplay_name: \"Rivera household\"\n\ncontext_ref: household\n\ndefault_channel: chat-bot\n\npersons:\n  - id: alex_rivera\n    display_name: \"Alex Rivera\"\n    role: \"Partner (joint tax return, shares the car)\"\n    channels:\n      email: \"alex.rivera@mail.example\"\n      chat: \"@alex\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: summary\n      preferred_time_of_day: evening\n      quiet_hours: [22, 7]\n\n  - id: robin_rivera\n    display_name: \"Robin Rivera\"\n    role: \"Teenager (house reminders only)\"\n    channels:\n      chat: \"@robin\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: minimal\n      preferred_time_of_day: evening\n      quiet_hours: [21, 7]\n\nnotes: |\n  Family messages go through the chat bot, never email. Nothing about the\n  consultancy or the freelance clients is ever sent to this mandant.",
   "links": [
    {
     "line": 10,
     "word": "household",
     "to": "workflow/contexts/household.yaml"
    }
   ]
  },
  {
   "path": "identity/personas/sam-freelance.yaml",
   "src": "examples/portfolio/identity/personas/sam-freelance.yaml",
   "family": "identity/personas/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../identity/personas/_schema.yaml\n# Example persona: Sam as an independent freelancer.\n# Fictional data. A separate tax entity from the consultancy: its own tax\n# number, its own invoice series, its own signature. Mixing the two is the\n# classic portfolio mistake this file exists to prevent.\n\nschema_version: 1\nscope: user\nid: sam-freelance\ntype: individual\nrole: self\ndisplay_name: \"Sam Rivera (freelance developer)\"\nstatus: active\n\npersons:\n  - id: primary\n    display_name: \"Sam Rivera\"\n    channels:\n      email: \"hello@samrivera.example\"\n      phone: \"+00 000 0000200\"\n    address:\n      street: \"12 Orchard Road\"\n      zip: \"00200\"\n      city: \"Example City\"\n      country: \"Example Country\"\n\ntax:\n  applies_to: [income_tax, vat]\n  tax_id: \"00/000/20002\"\n  tax_office: \"Example City South\"\n  vat_id: \"EX200000002\"\n  fiscal_status: \"regular VAT, quarterly returns\"\n  tax_advisor:\n    name: \"Ledger & Lamp Tax Advisors\"\n    email: \"office@ledger-lamp.example\"\n\n# pending → submitted: receipts wait until the quarterly handover to the advisor.\ndestinations:\n  freelance_pending: \"${onedrive_root}/Freelance/Tax/pending\"\n  freelance_submitted: \"${onedrive_root}/Freelance/Tax/submitted\"\n  freelance_invoices_out: \"${onedrive_root}/Freelance/Invoices\"\n  applications: \"${onedrive_root}/Freelance/Applications\"\n\nsignature: |\n  Sam Rivera\n  Freelance Developer\n  12 Orchard Road, 00200 Example City\n  hello@samrivera.example\n  VAT ID EX200000002\n\nnotes: |\n  The freelance hat: Contoso Logistics today, the application pipeline for\n  what comes next (work/streams/freelance-pipeline/). Never sign freelance\n  mail with the Northwind signature, and never file a Contoso invoice under\n  the company paths.",
   "links": []
  },
  {
   "path": "identity/personas/sam-partner.yaml",
   "src": "examples/portfolio/identity/personas/sam-partner.yaml",
   "family": "identity/personas/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../identity/personas/_schema.yaml\n# Example persona: Sam as partner of a small consultancy.\n# Fictional data. The consultancy is the legal entity, so this persona is a\n# company: invoices to Fabrikam leave under its name, its tax number and its\n# signature, never under the freelance one.\n\nschema_version: 1\nscope: user                # a persona is always user-tier\nid: sam-partner\ntype: company\nrole: self\ndisplay_name: \"Northwind Advisory GmbH (Sam Rivera, partner)\"\naliases: [\"Northwind\", \"Northwind Advisory\"]\nstatus: active\n\nmandant_refs:\n  - northwind-team         # Sam also appears in the partners' addressbook\n\npersons:\n  - id: primary\n    display_name: \"Sam Rivera\"\n    role: \"Managing partner\"\n    channels:\n      email: \"sam@northwind-advisory.example\"\n      phone: \"+00 000 0000100\"\n    address:\n      street: \"7 Harbour Lane\"\n      zip: \"00100\"\n      city: \"Example City\"\n      country: \"Example Country\"\n\ncompany:\n  legal_form: \"GmbH\"\n  seat: \"Example City\"\n  business_purpose: \"IT consulting and managed operations for mid-size retailers\"\n  fiscal_year: \"calendar year\"\n  shareholders:\n    - { name: \"Jordan Lee\", share_percent: 34 }\n    - { name: \"Priya Nair\", share_percent: 33 }\n    - { name: \"Sam Rivera\", share_percent: 33, persona_ref: sam-partner }\n\ntax:\n  applies_to: [corporate_tax, trade_tax, vat]\n  tax_id: \"00/000/10001\"\n  tax_office: \"Example City North\"\n  vat_id: \"EX100000001\"\n  tax_advisor:\n    name: \"Ledger & Lamp Tax Advisors\"\n    email: \"office@ledger-lamp.example\"\n\n# Filing paths for documents that belong to the company hat.\ndestinations:\n  company_invoices_out: \"${onedrive_root}/Northwind/Invoices/outgoing\"\n  company_invoices_in: \"${onedrive_root}/Northwind/Invoices/incoming\"\n  company_contracts: \"${onedrive_root}/Northwind/Contracts\"\n\nsignature: |\n  Sam Rivera\n  Managing Partner, Northwind Advisory GmbH\n  7 Harbour Lane, 00100 Example City\n  sam@northwind-advisory.example\n\nnotes: |\n  The partner hat. Everything that touches Fabrikam (the managed-service\n  client) is signed and filed here. Company decisions are made with the\n  other two partners, so outbound to Fabrikam is drafted, shown, and sent\n  by a human (see protocols/standing-orders/user/outbound-draft-only.md).",
   "links": [
    {
     "line": 16,
     "word": "northwind-team",
     "to": "identity/mandants/northwind-team.yaml"
    }
   ]
  },
  {
   "path": "identity/personas/sam-private.yaml",
   "src": "examples/portfolio/identity/personas/sam-private.yaml",
   "family": "identity/personas/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../identity/personas/_schema.yaml\n# Example persona: Sam as a private person running a household.\n# Fictional data. Carries the annual tax return, the car, the utility\n# contract. Nothing filed here ever syncs to a tracker.\n\nschema_version: 1\nscope: user\nid: sam-private\ntype: individual\nrole: self\ndisplay_name: \"Sam Rivera (private)\"\nstatus: active\n\nmandant_refs:\n  - rivera-family\n\npersons:\n  - id: primary\n    display_name: \"Sam Rivera\"\n    channels:\n      email: \"sam.rivera@mail.example\"\n      phone: \"+00 000 0000300\"\n    address:\n      street: \"12 Orchard Road\"\n      zip: \"00200\"\n      city: \"Example City\"\n      country: \"Example Country\"\n\ntax:\n  applies_to: [income_tax]\n  tax_id: \"00/000/30003\"\n  tax_office: \"Example City South\"\n  tax_advisor:\n    name: \"Ledger & Lamp Tax Advisors\"\n    email: \"office@ledger-lamp.example\"\n  vehicle:\n    plate: \"EX-SR 42E\"\n    classification: \"mixed\"\n\ndestinations:\n  private_tax_pending: \"${onedrive_root}/Private/Tax/2025/pending\"\n  private_tax_submitted: \"${onedrive_root}/Private/Tax/2025/submitted\"\n  household: \"${onedrive_root}/Private/Household\"\n  vehicle: \"${onedrive_root}/Private/Vehicle\"\n\nsignature: |\n  Sam Rivera\n  12 Orchard Road, 00200 Example City\n\nnotes: |\n  The private hat. The annual return for 2025 is due with the advisor in\n  October (work/tasks/tax-return-2025/). The car is used for both freelance\n  trips and private driving, so its logbook decides the split\n  (identity/vehicles/ex-sr-42e.yaml).",
   "links": [
    {
     "line": 14,
     "word": "rivera-family",
     "to": "identity/mandants/rivera-family.yaml"
    },
    {
     "line": 53,
     "word": "identity/vehicles/ex-sr-42e.yaml",
     "to": "identity/vehicles/ex-sr-42e.yaml"
    }
   ]
  },
  {
   "path": "identity/vehicles/ex-sr-42e.yaml",
   "src": "examples/portfolio/identity/vehicles/ex-sr-42e.yaml",
   "family": "identity/vehicles/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../identity/vehicles/_schema.yaml\n# Example: the household car\n# Fictional plate and VIN. Mixed use: freelance trips to Contoso are\n# business, everything else is private. The logbook decides the split, and\n# it is behind (work/tasks/vehicle-logbook-q3/).\n\nschema_version: 1\nscope: user                          # plate, VIN and tax data are PII\nid: ex-sr-42e\n\nplate: \"EX-SR 42E\"\nplate_variants: [\"EXSR42E\", \"EX SR 42E\", \"EX-SR42E\"]\n\nvin: \"EXA0000000SR00042\"\nmake_model: \"Example Motors Ion 3\"\ndrivetrain: bev\n\npersona: sam-private                 # registered privately\nclassification: mixed\n\nfirst_registration: 2024-03-15\nacquired: 2024-03-15\n\nsupplier_customer_no: \"EXM-000-0042\"\n\ntax:\n  vehicle_tax: \"exempt until 2030 (statutory EV exemption), no recurring receipt expected\"\n  logbook_required: true\n  private_share_method: logbook\n\nrefs:\n  logbook: work/tasks/vehicle-logbook-q3/\n  receipts: work/tasks/tax-return-2025/\n  energy: identity/contracts/example-power-electricity.yaml\n  persona_business_use: identity/personas/sam-freelance.yaml\n\narchive:\n  vehicle: \"Private/Vehicle/\"\n  registration: \"Private/Vehicle/Registration/\"\n  insurance: \"Private/Vehicle/Insurance/\"\n\nnotes: |\n  Charged at home on the household contract, so charging cost is in the\n  electricity bill and not on a separate receipt. Business trips are the\n  Contoso on-site days; they come from the calendar, not from memory.",
   "links": [
    {
     "line": 17,
     "word": "sam-private",
     "to": "identity/personas/sam-private.yaml"
    },
    {
     "line": 33,
     "word": "identity/contracts/example-power-electricity.yaml",
     "to": "identity/contracts/example-power-electricity.yaml"
    },
    {
     "line": 34,
     "word": "identity/personas/sam-freelance.yaml",
     "to": "identity/personas/sam-freelance.yaml"
    }
   ]
  },
  {
   "path": "infra/a2a-peers/jordan.yaml",
   "src": "examples/portfolio/infra/a2a-peers/jordan.yaml",
   "family": "infra/a2a-peers/",
   "tier": "user",
   "text": "name: jordan\nscope: user\nsummary: \"Jordan's Bridge. May be asked about Northwind projects.\"\ncard_url: \"https://jordan-bridge.tailnet.example/.well-known/agent-card.json\"\nauth: bearer\ncredential_ref: \"keychain://a2a-jordan\"\nnetwork: tailnet\nowner: \"Jordan Lee\"",
   "links": []
  },
  {
   "path": "infra/backups/_state.yaml",
   "src": "examples/portfolio/infra/backups/_state.yaml",
   "family": "infra/backups/",
   "tier": "user",
   "text": "# Example: last-run state, as a backup skill would write it\n# topology.yaml is the declaration, this file is the evidence. Diff = drift.\n# Read at 2026-09-24 07:00: documents-nightly and offsite-weekly are fresh;\n# photos-travel-copy last succeeded on 2026-08-09, 46 days ago, against a\n# max_age_hours of 720 (30 days). That is the one line the briefing owes.\n\nschema_version: 1\n\nruns:\n  documents-nightly:\n    last_run: \"2026-09-24T02:00:04+02:00\"\n    last_ok: \"2026-09-24T02:07:51+02:00\"\n    duration_sec: 467\n    bytes: 18234112\n    exit_code: 0\n    log_file: /home/sam/logs/backup/documents-nightly.log\n    notes: \"snapshot 3f2a91c0, 214 new files\"\n\n  offsite-weekly:\n    last_run: \"2026-09-20T03:00:02+02:00\"\n    last_ok: \"2026-09-20T03:04:40+02:00\"\n    duration_sec: 278\n    bytes: 1048576\n    exit_code: 0\n    log_file: /home/sam/logs/backup/offsite-weekly.log\n    notes: \"snapshot 9b77e2d4\"\n\n  photos-travel-copy:\n    last_run: \"2026-09-02T21:14:10+02:00\"\n    last_ok: \"2026-08-09T20:31:55+02:00\"\n    duration_sec: 3\n    bytes: 0\n    exit_code: 1\n    log_file: /home/sam/logs/backup/photos-travel-copy.log\n    notes: \"2026-09-02 attempt failed: target not mounted (drive not plugged in)\"",
   "links": []
  },
  {
   "path": "infra/backups/topology.yaml",
   "src": "examples/portfolio/infra/backups/topology.yaml",
   "family": "infra/backups/",
   "tier": "user",
   "text": "# Example: backup topology for the portfolio operator\n# Three sources, three targets, three pipelines. One of them is stale on\n# purpose: the photo copy to the USB drive is on-demand, and nobody has\n# plugged the drive in since August. The morning briefing reads\n# _state.yaml next to this file and says so.\n# Field reference: infra/backups/_template.yaml; health rules:\n# infra/backups/README.md (freshness counts from last_ok, never last_run).\n\nschema_version: 1\n\ndefaults:\n  log_dir: /home/sam/logs/backup\n  notify_on_failure: true\n\nsources:\n  documents:\n    description: \"Document archive of all three hats (invoices, tax, contracts)\"\n    path: \"/srv/archive/documents\"\n    kind: directory\n    sensitivity: encrypted-required   # tax and client data leave the house only encrypted\n    size_hint: \"~40GB\"\n    excludes: [\".DS_Store\", \"*.tmp\"]\n  photos:\n    description: \"Family photo library\"\n    path: \"/srv/archive/photos\"\n    kind: directory\n    sensitivity: clear\n    size_hint: \"~600GB\"\n  homebox-config:\n    description: \"Compose files, bot state and scripts of the home server\"\n    path: \"/home/sam/homebox-config\"\n    kind: directory\n    sensitivity: encrypted-required\n    size_hint: \"~200MB\"\n\ntargets:\n  homebox-usb:\n    description: \"4 TB USB disk permanently attached to the home server\"\n    type: external-drive\n    mount: /mnt/backup\n    capabilities: [rclone-sync, restic-repo]\n    enabled: true\n  offsite-cloud:\n    description: \"Encrypted off-site repository at a storage provider\"\n    type: cloud\n    rclone_remote: offsite\n    capabilities: [restic-repo]\n    enabled: true\n  travel-drive:\n    description: \"Portable 2 TB drive kept in the desk drawer, plugged in by hand\"\n    type: external-drive\n    mount: /media/sam/TravelDrive\n    capabilities: [rclone-copy]\n    enabled: true\n    notes: |\n      The second copy of the photos that is not in the house network.\n      On-demand only, so freshness depends on someone plugging it in.\n\npipelines:\n  - id: documents-nightly\n    source: documents\n    target: homebox-usb\n    tool: restic-backup\n    mode: scheduled\n    schedule: \"0 2 * * *\"\n    enabled: true\n    tag: documents\n    retention: { keep_last: 7, keep_weekly: 4, keep_monthly: 12 }\n    max_age_hours: 30          # stale after a missed night plus slack\n\n  - id: offsite-weekly\n    source: homebox-config\n    target: offsite-cloud\n    tool: restic-backup\n    mode: scheduled\n    schedule: \"0 3 * * 0\"\n    enabled: true\n    tag: homebox\n    retention: { keep_last: 4, keep_monthly: 6 }\n    max_age_hours: 192         # a week plus a day\n\n  - id: photos-travel-copy\n    source: photos\n    target: travel-drive\n    tool: rclone-copy\n    mode: on-demand\n    enabled: true\n    max_age_hours: 720         # a month; the drive is supposed to be plugged in monthly\n\nstate_file: infra/backups/_state.yaml",
   "links": []
  },
  {
   "path": "infra/channels/chat-bot.yaml",
   "src": "examples/portfolio/infra/channels/chat-bot.yaml",
   "family": "infra/channels/",
   "tier": "user",
   "text": "# Example: a chat bot on the home server\n# The one push channel. It carries the daily health digest (only when\n# something is red), house reminders to the family, and nothing else.\n# Silence is the normal state of this channel.\n\nschema_version: 1\nscope: user\nname: chat-bot\ndisplay_name: \"Home chat bot\"\ndescription: \"Pushes actionable alerts to Sam's phone and house reminders to the family chat. Silent when everything is green.\"\ntype: bot\n\nimplementation:\n  skill: null\n  plugin: null\n\nruntime:\n  remote: homebox\n  service: chat-bot\n  mode: systemd\n\naccess:\n  policy: allowlist\n  self: [\"@sam\"]\n  contacts:\n    - name: \"Alex\"\n      handle: \"@alex\"\n    - name: \"Robin\"\n      handle: \"@robin\"\n  groups:\n    - name: \"Rivera household\"\n      id: \"household-chat-01\"\n\ncheckin:\n  enabled: true\n  stream: \"C\"\n  priority: 20\n\nbehavior:\n  auto_response: false\n  signature: false\n  business_hours_only: false\n\nverify:\n  service_check: \"systemctl --user is-active chat-bot\"\n\nstatus: active",
   "links": [
    {
     "line": 17,
     "word": "homebox",
     "to": "infra/remotes/homebox.yaml"
    }
   ]
  },
  {
   "path": "infra/channels/email.yaml",
   "src": "examples/portfolio/infra/channels/email.yaml",
   "family": "infra/channels/",
   "tier": "user",
   "text": "# Example: email, drafts only\n# Every hat sends mail, and every mail leaves as a DRAFT in the right\n# mailbox. The standing order protocols/standing-orders/user/outbound-draft-only.md\n# is the rule; this file declares the transport it applies to.\n\nschema_version: 1\nscope: user              # local transport config\nname: email\ndisplay_name: \"Email (drafts in three mailboxes)\"\ndescription: \"Creates drafts in the mailbox of the hat the task belongs to. Never sends; Sam presses send.\"\ntype: api\n\nimplementation:\n  skill: null            # open-bridge core ships no mail skill; bring your own that can only draft\n\nruntime:\n  remote: sam-laptop\n  mode: on-demand\n\naccess:\n  policy: allowlist\n  self:\n    - \"sam@northwind-advisory.example\"\n    - \"hello@samrivera.example\"\n    - \"sam.rivera@mail.example\"\n  contacts:\n    - name: \"Fabrikam service owner\"\n      handle: \"dana.okafor@fabrikam.example\"\n    - name: \"Fabrikam warehouse IT\"\n      handle: \"max.lindqvist@fabrikam.example\"\n    - name: \"Contoso product owner\"\n      handle: \"lena.fischer@contoso-logistics.example\"\n    - name: \"Tax advisor\"\n      handle: \"office@ledger-lamp.example\"\n\ncheckin:\n  enabled: false\n\nbehavior:\n  auto_response: false\n  signature: true\n  business_hours_only: false\n  draft_only: true       # the transport creates drafts; sending is a human click\n\nstatus: active",
   "links": [
    {
     "line": 16,
     "word": "sam-laptop",
     "to": "infra/remotes/sam-laptop.yaml"
    }
   ]
  },
  {
   "path": "infra/remotes/homebox.yaml",
   "src": "examples/portfolio/infra/remotes/homebox.yaml",
   "family": "infra/remotes/",
   "tier": "user",
   "text": "# Example: the always-on home server\n# A small fanless box in the hallway cupboard. It runs the chat bot, the\n# daily health digest, the weekly Fabrikam health report and the nightly\n# backups. Reached over the tailnet from anywhere, over the LAN at home.\n\nname: homebox\nscope: user\ntype: linux\nos: \"Debian 13\"\nmodel: \"Example mini PC, 4 cores, 16 GB, 2 TB SSD plus 4 TB USB disk\"\n\nssh:\n  user: sam\n  host: homebox.tailnet.example\n  port: 22\n\nnetwork:\n  hostname: homebox\n  tailscale_ip: 100.64.0.20\n  lan_ip: 192.168.1.20\n\ncapabilities:\n  - ssh\n  - docker\n  - git\n  - services\n  - arm          # runs the Bridge's watchers and writes the inbox (docs/always-on-machine.md)\n\nservices:\n  - slug: chat-bot\n    label: chat-bot.service\n    type: systemd\n    check: \"systemctl --user is-active chat-bot\"\n    log: \"/home/sam/logs/chat-bot.log\"\n\n  - slug: health-digest\n    label: health-digest.timer\n    type: scheduled\n    schedule: \"30 6 * * *\"\n    check: \"systemctl --user is-active health-digest.timer\"\n    log: \"/home/sam/logs/health-digest.log\"\n\n  - slug: fabrikam-weekly-report\n    label: fabrikam-weekly-report.timer\n    type: scheduled\n    schedule: \"0 7 * * 1\"\n    check: \"systemctl --user is-active fabrikam-weekly-report.timer\"\n    log: \"/home/sam/logs/fabrikam-weekly-report.log\"\n\n  - slug: backup-nightly\n    label: backup-nightly.timer\n    type: scheduled\n    schedule: \"0 2 * * *\"\n    check: \"systemctl --user is-active backup-nightly.timer\"\n    log: \"/home/sam/logs/backup.log\"\n\nstatus: online",
   "links": []
  },
  {
   "path": "infra/remotes/sam-laptop.yaml",
   "src": "examples/portfolio/infra/remotes/sam-laptop.yaml",
   "family": "infra/remotes/",
   "tier": "user",
   "text": "# Example: the laptop Sam works on\n# Where every session runs. Not always on, so nothing scheduled lives here;\n# scheduled runs go to the home server.\n\nname: sam-laptop\nscope: user              # personal hardware inventory\ntype: macos\nos: \"macOS 26\"\nmodel: \"Example 14-inch laptop\"\n\nnetwork:\n  hostname: sam-laptop\n  tailscale_ip: 100.64.0.11\n\ncapabilities:\n  - git\n  - ssh\n\nservices: []\n\nstatus: online",
   "links": []
  },
  {
   "path": "infra/secret-stores/login-keychain.yaml",
   "src": "examples/portfolio/infra/secret-stores/login-keychain.yaml",
   "family": "infra/secret-stores/",
   "tier": "user",
   "text": "name: login-keychain\nscope: user\nbackend: keychain\nsummary: \"The login keychain of Sam's laptop\"\naddresses: [\"*\"]\nlocation:\n  keychain_path: \"\"\nunlock:\n  method: session\nreachable_from:\n  machines: [sam-laptop]\n  contexts: [interactive, launchd-gui]\nholds:\n  - kind: personal-token\n    naming: \"<provider>-<tenant>-<role>\"\nrecovery:\n  backed_up: false\n  offsite: false",
   "links": [
    {
     "line": 10,
     "word": "sam-laptop",
     "to": "infra/remotes/sam-laptop.yaml"
    }
   ]
  },
  {
   "path": "infra/utilities/home-electricity.yaml",
   "src": "examples/portfolio/infra/utilities/home-electricity.yaml",
   "family": "infra/utilities/",
   "tier": "user",
   "text": "# Example: the meter behind the electricity contract\n# The contract (who bills, until when) is identity/contracts/example-power-electricity.yaml.\n# This file is the site: the meter number while standing at the meter, the\n# grid operator that asks for the reading, and where the letters are filed.\n\nname: home-electricity\nscope: user              # site and contract data, never promoted\ntype: electricity\nstatus: active\n\nlocation:\n  label: \"Home\"\n  address: \"12 Orchard Road, 00200 Example City\"\n\nsupplier:\n  name: \"Example Municipal Power Ltd.\"\n  customer_number: \"EP-0000-4711\"\n  tariff: \"CityGreen 24\"\n  monthly_payment: \"96.00 EUR\"\n  billing_month: \"November\"\n\n# The grid operator requests the reading, not the supplier; different company,\n# different customer number.\nmetering_operator:\n  name: \"Example Grid Services\"\n  customer_number: \"GRID-88-20417\"\n  reading_portal: \"https://readings.example-grid.example\"\n  portal_user: \"sam.rivera@mail.example\"\n  portal_password_ref: \"keychain://household/example-grid-portal\"\n\nmeters:\n  - number: \"1EXA0000123456\"     # reading cards print it redacted as ** 123456\n    kind: \"Electricity\"\n    obis: \"1.8.0\"\n    location_hint: \"Basement, meter cabinet on the left, second row\"\n\nidentifiers:\n  metering_location_id: \"EX00000000000000000000000000000001\"\n  market_location_id: \"50000000001\"\n\ndocuments:\n  invoices: \"Private/Household/Electricity\"\n\nnotes: |\n  Last reading 2026-09-12: 48 213 kWh (work/done/2026-09/meter-reading-q3/).\n  The home server draws about 35 W around the clock, roughly 300 kWh a\n  year; that figure is the basis for the freelance share in the contract.",
   "links": []
  },
  {
   "path": "protocols/standing-orders/user/outbound-draft-only.md",
   "src": "examples/portfolio/protocols/standing-orders/user/outbound-draft-only.md",
   "family": "protocols/standing-orders/",
   "tier": "user",
   "text": "---\nname: outbound-draft-only\nscope: always                  # always | per-repo | per-context\nenforcement: blocking          # advisory | blocking | hook-warned\napplies_to: []                 # empty = every dispatched sub-agent\nload: eager                    # a safety floor: it must bite even when nobody says \"send\"\nsummary: \"Outbound is draft only. Mail, chat and board comments to anyone but Sam are drafted and shown, never sent; Sam presses send.\"\n---\n# Outbound is draft only, never send\n\nSam speaks for three different entities: a consultancy with two other\npartners, a freelance business, and a household. A message sent under the\nwrong hat, with the wrong signature, or to the wrong recipient cannot be\nrecalled, and each hat has someone who would read it. So nothing leaves on\nits own.\n\n## Rules\n\n- Every outgoing message to a person other than Sam is created as a\n  **draft**: email in the mailbox of the task's hat, a chat message as text\n  in the chat window, a comment on a client issue as text in the chat\n  window. Show the full text in chat, then stop.\n- \"Send X\", \"mail this to Fabrikam\", \"reply to Contoso\" mean: prepare the\n  finished draft. They do not mean: send it. Say in one line that the draft\n  is ready and where it is.\n- Pick the signature and the sender address from the persona of the task's\n  context (`workflow/contexts/<id>.yaml` → `persona_ref`). If the context is\n  unclear, ask which hat before drafting.\n- Scheduled runs follow the same rule: `workflow/workloads/fabrikam-weekly-report.yaml`\n  writes a draft, it does not send.\n- The one exception is the home chat bot talking to Sam: the health\n  digest may push to Sam's phone, because Sam is the recipient and it is\n  the only way an alert reaches him in time.\n\n## Violations\n\n- Calling any send, submit or post action for a message to someone other\n  than Sam.\n- A draft with the signature of a different hat than the task's context.\n- Anything sent to the family mandant from a work context, or to a client\n  from the household context.",
   "links": [
    {
     "line": 28,
     "word": "workflow/workloads/fabrikam-weekly-report.yaml",
     "to": "workflow/workloads/fabrikam-weekly-report.yaml"
    }
   ]
  },
  {
   "path": "work/board.md",
   "src": "examples/portfolio/work/board.md",
   "family": "work/",
   "tier": "user",
   "text": "# Board\n\n> As of 2026-09-24 · **generated** by `scripts/gen-board.py` from `work/tasks/` + `work/streams/` + `work/done/`. Do not edit by hand: the counts derive from the filesystem, so they cannot drift.\n\n| Bucket | Count |\n|---|---|\n| Doing (tasks) | 2 |\n| Review (tasks) | 1 |\n| Backlog (tasks) | 1 |\n| Streams | 2 |\n| Done 2026-09 | 1 |\n| WIP (doing+review) | 3 / 10 |\n\n\n## Doing (2)\n\n| Ticket | Description | Type | Context | Since | Status |\n|---|---|---|---|---|---|\n| fabrikam-sync-backlog | Fabrikam order sync stuck since 22.09. 02:00, warehouse API key expired (P1) | incident | northwind | 2026-09-22 | doing 🚧 blocked |\n| tax-return-2025 | Private tax return 2025: advisor handover due 15.10., two receipt gaps left | admin | household | 2026-09-01 | doing |\n\n## Review (1)\n\n| Ticket | Description | Type | Context | Since | Status |\n|---|---|---|---|---|---|\n| contoso-route-export | Contoso route planner: CSV and GPX export, PR #57 in review with their team | feature | contoso | 2026-09-08 | review |\n\n## Backlog (1)\n\n| Ticket | Description | Type | Context | Since | Status |\n|---|---|---|---|---|---|\n| vehicle-logbook-q3 | Car logbook behind since 04.08.: reconstruct Q3 trips from calendar and charging log | admin | household | 2026-09-16 | backlog |\n\n## Streams (2)\n\n| Ticket | Description | Type | Context | Since | Status |\n|---|---|---|---|---|---|\n| fabrikam-managed-service | Fabrikam managed service: order sync operation, weekly report, incidents | ops | northwind | 2025-10-01 | doing |\n| freelance-pipeline | Next freelance engagement after Contoso (ends 31.10.): 4 open leads, 2 follow-ups overdue | research | contoso | 2026-06-02 | doing |\n\n## Done 2026-09 (1)\n\n`meter-reading-q3`",
   "links": []
  },
  {
   "path": "work/done/2026-09/meter-reading-q3/STATUS.md",
   "src": "examples/portfolio/work/done/2026-09/meter-reading-q3/STATUS.md",
   "family": "work/",
   "tier": "user",
   "text": "---\nslug: meter-reading-q3\ntype: admin\nstatus: done\npriority: P3\ncreated: 2026-09-12\nlast_updated: 2026-09-12\nclosed: 2026-09-12\nheadline: \"Q3 electricity reading submitted: 48 213 kWh, portal receipt filed\"\ncontext: household\nsync:\n  bridge_only: true\n---\n\n# Q3 electricity meter reading\n\n## Situation\n\nThe grid operator asked for the quarterly reading. The reminder card\nprints the meter number redacted; the full number is in\ninfra/utilities/home-electricity.yaml.\n\n## Status\n\nDone 12.09.: Robin photographed the meter, Sam submitted 48 213 kWh in the\ngrid operator's portal, the receipt is filed under the household\ndestination.\n\n## Next Steps\n\n- [x] photograph the meter\n- [x] submit the reading in the portal\n- [x] file the receipt",
   "links": [
    {
     "line": 20,
     "word": "infra/utilities/home-electricity.yaml",
     "to": "infra/utilities/home-electricity.yaml"
    }
   ]
  },
  {
   "path": "work/inbox.md",
   "src": "examples/portfolio/work/inbox.md",
   "family": "work/",
   "tier": "user",
   "text": "<!-- GENERATED by scripts/inbox.py render from work/inbox/. Do not edit: change an item\n     with scripts/inbox.py and regenerate. -->\n# Inbox\n\n> As of 2026-10-04 19:00 · 3 open\n\n| # | Urgency | Due | Kind | What | Task | Gate | State | Id |\n|---|---|---|---|---|---|---|---|---|\n| 1 | now |  | finding | The Fabrikam sync last succeeded 28 hours ago | fabrikam-sync-backlog | free | open | `20261004-1900-the-fabrikam-sync-last-succeeded-28-hour` |\n| 2 | today |  | decision | Merge the retry fix (PR 12 in fabrikam-sync) once it is green | fabrikam-sync-backlog | your-yes | waiting | `20261004-1900-merge-the-retry-fix-pr-12-in-fabrikam-sy` |\n| 3 | today | 2026-10-05 | draft | Weekly Fabrikam health report is drafted and waits for your send |  | only-you | open | `20261004-1900-weekly-fabrikam-health-report-is-drafted` |",
   "links": []
  },
  {
   "path": "work/inbox/20261004-1900-merge-the-retry-fix-pr-12-in-fabrikam-sy/events/20261004T190008-00-sam-approve.yaml",
   "src": "examples/portfolio/work/inbox/20261004-1900-merge-the-retry-fix-pr-12-in-fabrikam-sy/events/20261004T190008-00-sam-approve.yaml",
   "family": "work/",
   "tier": "user",
   "text": "verb: approve\nby: sam\nat: '2026-10-04T19:00:08'\nwhen:\n  gh_pr: northwind/fabrikam-sync#12\n  state: green",
   "links": []
  },
  {
   "path": "work/inbox/20261004-1900-merge-the-retry-fix-pr-12-in-fabrikam-sy/item.yaml",
   "src": "examples/portfolio/work/inbox/20261004-1900-merge-the-retry-fix-pr-12-in-fabrikam-sy/item.yaml",
   "family": "work/",
   "tier": "user",
   "text": "schema_version: 1\ncreated: 2026-10-04T19:00\nfrom: homebox/pr-watch\nkind: decision\nsummary: Merge the retry fix (PR 12 in fabrikam-sync) once it is green\nurgency: today\ngate: your-yes\ntask: fabrikam-sync-backlog\nkey: fabrikam-pr-12-merge\naction:\n  argv:\n  - gh\n  - pr\n  - merge\n  - '12'\n  - -R\n  - northwind/fabrikam-sync\n  - --squash\ncloses_when:\n  gh_pr: northwind/fabrikam-sync#12\n  state: merged",
   "links": []
  },
  {
   "path": "work/inbox/20261004-1900-the-fabrikam-sync-last-succeeded-28-hour/item.yaml",
   "src": "examples/portfolio/work/inbox/20261004-1900-the-fabrikam-sync-last-succeeded-28-hour/item.yaml",
   "family": "work/",
   "tier": "user",
   "text": "schema_version: 1\ncreated: 2026-10-04T19:00\nfrom: homebox/fabrikam-sync-watch\nkind: finding\nsummary: The Fabrikam sync last succeeded 28 hours ago\nurgency: now\ngate: free\ntask: fabrikam-sync-backlog\ndetail: The hourly watcher found no successful run since yesterday 08:40. Nothing\n  on Fabrikam's side has changed; the next step is a look at the sync log.\nkey: fabrikam-sync-stale\ncloses_when:\n  command:\n  - test\n  - -s\n  - work/fabrikam-sync-ok",
   "links": []
  },
  {
   "path": "work/inbox/20261004-1900-weekly-fabrikam-health-report-is-drafted/item.yaml",
   "src": "examples/portfolio/work/inbox/20261004-1900-weekly-fabrikam-health-report-is-drafted/item.yaml",
   "family": "work/",
   "tier": "user",
   "text": "schema_version: 1\ncreated: 2026-10-04T19:00\nfrom: homebox/fabrikam-weekly-report\nkind: draft\nsummary: Weekly Fabrikam health report is drafted and waits for your send\nurgency: today\ngate: only-you\ndue: '2026-10-05'\ndetail: Draft is in the Northwind mailbox. Sync success rate is below target because\n  of the stale run above; read that line before sending.\nkey: fabrikam-weekly-2026-w40",
   "links": []
  },
  {
   "path": "work/log.md",
   "src": "examples/portfolio/work/log.md",
   "family": "work/",
   "tier": "user",
   "text": "# Work Log: Sam Rivera (example)\n\n> Append-only daily log. One row per substantive unit of work, the moment it lands:\n> `| YYYY-MM-DD HH:MM | Glyph | Context | What |`. Every row self-dates; the `## {Weekday} DD.MM`\n> header is a display anchor. Glyphs are the activity types from bridge-config.yaml.\n> Context is the hat: `northwind` (partner), `contoso` (freelance), `household` (private).\n> This is example data; see board.md for the matching task snapshot.\n\n## Wed 23.09\n\n<details open>\n<summary>Worklog (8)</summary>\n\n| Timestamp        | Glyph | Context | What |\n|------------------|-------|---------|------|\n| 2026-09-23 07:05 | 📋 | northwind | morning briefing: sync still stuck, 1 300 orders queued; freelance pipeline has 2 overdue follow-ups |\n| 2026-09-23 09:40 | 📧 | northwind | drafted the key request to Max (Fabrikam warehouse IT), company signature; Sam sent it. Incident now blocked_by the key |\n| 2026-09-23 10:30 | 📝 | northwind | fabrikam-sync-backlog STATUS: queue is safe, sync resumes where it stopped; added key-expiry check as next step |\n| 2026-09-23 13:15 | 💻 | contoso | route export: GPX output validated against 40 staging routes, 2 edge cases fixed (empty stop, midnight crossing) |\n| 2026-09-23 16:20 | 💻 | contoso | opened PR #57 in contoso-logistics/route-planner; contoso-route-export → review |\n| 2026-09-23 17:00 | 🔬 | contoso | freelance pipeline: lead 1 scheduled interview 2 for 30.09.; leads 2 and 3 still silent past their follow-up date |\n| 2026-09-23 20:10 | 📁 | household | tax return 2025: insurance and donation receipts filed; logbook and home-office share still open |\n| 2026-09-23 21:30 | 🔧 | household | photos-travel-copy still failing (travel drive not plugged in since 09.08.); left for the morning list |\n\n</details>\n\n## Tue 22.09\n\n<details>\n<summary>Worklog (7)</summary>\n\n| Timestamp        | Glyph | Context | What |\n|------------------|-------|---------|------|\n| 2026-09-22 06:45 | 🐛 | northwind | health digest pushed ONE red line: fabrikam-sync last success 28 h ago → opened fabrikam-sync-backlog (incident, P1) |\n| 2026-09-22 08:30 | 🔬 | northwind | sync log shows 401 from the warehouse API since 02:00 on 22.09.; other endpoints fine |\n| 2026-09-22 10:15 | 🐛 | northwind | root cause: Fabrikam's warehouse API key expired 21.09. (one-year validity); only Fabrikam can issue a new one |\n| 2026-09-22 10:40 | 📧 | northwind | drafted incident notice to Dana (Fabrikam service owner) with impact and next step; Sam reviewed and sent |\n| 2026-09-22 14:00 | 💻 | contoso | route export: CSV writer done, unit tests green |\n| 2026-09-22 18:20 | 📋 | household | power price letter: 36.40 ct/kWh from November; notice deadline 01.10. noted in the contract file |\n| 2026-09-22 19:05 | 📋 | household | vehicle logbook behind since 04.08.; blocks the car share in the tax return, kept in backlog until the return needs it |\n\n</details>",
   "links": []
  },
  {
   "path": "work/streams/fabrikam-managed-service/STATUS.md",
   "src": "examples/portfolio/work/streams/fabrikam-managed-service/STATUS.md",
   "family": "work/",
   "tier": "user",
   "text": "---\nslug: fabrikam-managed-service\ntype: ops\nstatus: doing\npriority: P2\ncreated: 2025-10-01\nlast_updated: 2026-09-23\nheadline: \"Fabrikam managed service: order sync operation, weekly report, incidents\"\ncontext: northwind\nmandant: fabrikam\nsync:\n  bridge_only: false\n  github:\n    repo: northwind-advisory/fabrikam-ops\n    project: { org: northwind-advisory, number: 3 }\n---\n\n# Fabrikam managed service (stream)\n\n## Situation\n\nNorthwind runs Fabrikam's nightly order sync as a managed service under a\nmonthly retainer. The work never finishes: the weekly health report,\nupkeep of the sync, incidents when they happen. It lives in\n`work/streams/`, so it does not count against the WIP cap. Incidents get\ntheir own task (currently fabrikam-sync-backlog).\n\n## Status\n\nWeekly report of 21.09. drafted by the home server, reviewed and sent by\nSam: 99.4 percent sync success, no open incidents at that time. Since\n22.09. one P1 incident is open.\n\n## Next Steps\n\n- [ ] next weekly report 28.09. (drafted automatically, Sam sends)\n- [ ] quarterly review with Dana in October: propose key-expiry monitoring as a change\n- [ ] upgrade the sync runtime before its end of support in December",
   "links": [
    {
     "line": 9,
     "word": "fabrikam",
     "to": "identity/mandants/fabrikam.yaml"
    }
   ]
  },
  {
   "path": "work/streams/freelance-pipeline/STATUS.md",
   "src": "examples/portfolio/work/streams/freelance-pipeline/STATUS.md",
   "family": "work/",
   "tier": "user",
   "text": "---\nslug: freelance-pipeline\ntype: research\nstatus: doing\npriority: P2\ncreated: 2026-06-02\nlast_updated: 2026-09-23\nheadline: \"Next freelance engagement after Contoso (ends 31.10.): 4 open leads, 2 follow-ups overdue\"\ncontext: contoso\norigin: \"The Contoso contract ends 31.10.2026; the next engagement should start in November\"\nsync:\n  bridge_only: true\n---\n\n# Freelance application pipeline (stream)\n\n## Situation\n\nContoso ends on 31.10. A freelancer without a pipeline has a gap in\nNovember. This stream tracks every lead from first contact to decision.\nIt is surfaced at session start: any row whose follow-up date has passed\nshows up in the morning briefing.\n\n## Status\n\n| # | Lead | Source | Stage | Last contact | Follow up by |\n|---|---|---|---|---|---|\n| 1 | Data platform migration, logistics | agency A | interview 2 scheduled | 2026-09-21 | 2026-09-30 |\n| 2 | API integration, insurance | direct | proposal sent | 2026-09-09 | 2026-09-19 |\n| 3 | Backend lead, retail marketplace | agency B | CV submitted | 2026-09-11 | 2026-09-22 |\n| 4 | Platform upkeep, part time | former client | first call done | 2026-09-18 | 2026-10-02 |\n\nRows 2 and 3 are overdue as of 24.09.: no reply to the proposal after two\nweeks, and the agency promised feedback by 22.09.\n\n## Next Steps\n\n- [ ] follow up on lead 2 (draft to the client, freelance signature)\n- [ ] ask agency B for the feedback on lead 3 (draft)\n- [ ] prepare interview 2 for lead 1: the Contoso export is the reference case",
   "links": []
  },
  {
   "path": "work/tasks/contoso-route-export/STATUS.md",
   "src": "examples/portfolio/work/tasks/contoso-route-export/STATUS.md",
   "family": "work/",
   "tier": "user",
   "text": "---\nslug: contoso-route-export\ntype: feature\nstatus: review\npriority: P2\ncreated: 2026-09-08\nlast_updated: 2026-09-23\nheadline: \"Contoso route planner: CSV and GPX export, PR #57 in review with their team\"\ncontext: contoso\norigin: \"Freelance contract with Contoso Logistics, work package 3 of 4\"\nsync:\n  bridge_only: false\n  github:\n    repo: contoso-logistics/route-planner\n    issues: [51]\n    pull_requests: [57]\n---\n\n# Contoso: route export (freelance)\n\n## Situation\n\nContoso's dispatchers copy routes by hand into the drivers' navigation\napp. Work package 3 of the freelance contract: export a planned route as\nCSV (for the office) and GPX (for the devices).\n\n## Status\n\nBoth exports built and tested against 40 real routes from their staging\ndata. PR #57 opened 23.09. 16:20; Lena Fischer (Contoso product owner)\nreviews. Contoso tracks this in their own tracker, so the only external\nbinding here is the issue and the PR in their repo.\n\n## Next Steps\n\n- [ ] answer review comments on PR #57\n- [ ] invoice work package 3 after merge (freelance invoice series, freelance signature)\n- [ ] agree the scope of work package 4 (bulk export) in the call on 29.09.",
   "links": []
  },
  {
   "path": "work/tasks/fabrikam-sync-backlog/STATUS.md",
   "src": "examples/portfolio/work/tasks/fabrikam-sync-backlog/STATUS.md",
   "family": "work/",
   "tier": "user",
   "text": "---\nslug: fabrikam-sync-backlog\ntype: incident\nstatus: doing\npriority: P1\ncreated: 2026-09-22\nlast_updated: 2026-09-23\nheadline: \"Fabrikam order sync stuck since 22.09. 02:00, warehouse API key expired (P1)\"\nblocked_by: \"Fabrikam must issue a new warehouse API key (Max Lindqvist); asked 23.09. 09:40, no reply yet\"\ncontext: northwind\nmandant: fabrikam\norigin: \"Daily health digest went red on 22.09.: fabrikam-sync last success older than 26 hours\"\nsync:\n  bridge_only: false\n  github:\n    repo: northwind-advisory/fabrikam-ops\n    issues: [88]\n    project: { org: northwind-advisory, number: 3 }\n---\n\n# Fabrikam: nightly order sync stuck\n\n## Situation\n\nThe nightly sync between Fabrikam's shop and its warehouse system has not\ncompleted since the 02:00 run on 22.09. Orders are taken in the shop but do\nnot reach the warehouse, so nothing ships. About 1 300 orders are queued.\nManaged-service contract: P1, response within four business hours.\n\n## Status\n\nRoot cause found 22.09. 10:15: the warehouse API rejects the sync with\n401. The API key Fabrikam issued in September 2025 had a one-year\nvalidity and expired on 21.09. Only Fabrikam's warehouse IT can issue a\nnew one. Incident notice to Dana drafted and sent by Sam on 22.09.; the\nkey request to Max drafted and sent on 23.09. 09:40. Blocked on the key.\n\nThe queue is safe: the sync reads from the shop's order table and resumes\nwhere it stopped. Nothing is lost, only late.\n\n## Next Steps\n\n- [ ] follow up with Max by 24.09. 12:00 if no key has arrived (draft, not send)\n- [ ] put the new key into the secret store and restart the sync\n- [ ] watch the catch-up run until the queue is empty, then tell Dana (draft)\n- [ ] add key expiry to the daily health digest, 30 days ahead",
   "links": [
    {
     "line": 10,
     "word": "fabrikam",
     "to": "identity/mandants/fabrikam.yaml"
    }
   ]
  },
  {
   "path": "work/tasks/tax-return-2025/STATUS.md",
   "src": "examples/portfolio/work/tasks/tax-return-2025/STATUS.md",
   "family": "work/",
   "tier": "user",
   "text": "---\nslug: tax-return-2025\ntype: admin\nstatus: doing\npriority: P2\ncreated: 2026-09-01\nlast_updated: 2026-09-23\nheadline: \"Private tax return 2025: advisor handover due 15.10., two receipt gaps left\"\ncontext: household\norigin: \"Advisor's letter: documents for the 2025 return by 15.10.2026\"\nsync:\n  bridge_only: true\nrelated:\n  - ../../../identity/personas/sam-private.yaml\n  - ../../../identity/vehicles/ex-sr-42e.yaml\n---\n\n# Private tax return 2025\n\n## Situation\n\nThe household's joint return for 2025, prepared by the tax advisor.\nDeadline for the documents: 15.10.2026. Private hat only; nothing here is\never synced or sent to a work recipient. The freelance return is a\nseparate matter and already went out in July.\n\n## Status\n\nCollected: salary-equivalent statements, insurance, donations, the\nchildcare receipts. Two gaps: the vehicle's business share needs the\nQ3 logbook (vehicle-logbook-q3), and the home-office share needs the\nelectricity statement split (contract cost_allocation: 15 percent\nfreelance).\n\n## Next Steps\n\n- [x] collect insurance and donation receipts\n- [x] ask Alex for the joint-account interest statement\n- [ ] close the logbook gap (vehicle-logbook-q3) before 10.10.\n- [ ] write the home-office paragraph from the contract's cost_allocation\n- [ ] hand the folder to the advisor by 15.10. (email draft with the list)",
   "links": [
    {
     "line": 13,
     "word": "identity/personas/sam-private.yaml",
     "to": "identity/personas/sam-private.yaml"
    },
    {
     "line": 14,
     "word": "identity/vehicles/ex-sr-42e.yaml",
     "to": "identity/vehicles/ex-sr-42e.yaml"
    }
   ]
  },
  {
   "path": "work/tasks/vehicle-logbook-q3/STATUS.md",
   "src": "examples/portfolio/work/tasks/vehicle-logbook-q3/STATUS.md",
   "family": "work/",
   "tier": "user",
   "text": "---\nslug: vehicle-logbook-q3\ntype: admin\nstatus: backlog\npriority: P3\ncreated: 2026-09-16\nlast_updated: 2026-09-16\nheadline: \"Car logbook behind since 04.08.: reconstruct Q3 trips from calendar and charging log\"\ncontext: household\norigin: \"The 2025 tax return needs the business share of the car\"\nsync:\n  bridge_only: true\nrelated:\n  - ../../../identity/vehicles/ex-sr-42e.yaml\n---\n\n# Vehicle logbook: catch up Q3\n\n## Situation\n\nThe logbook for `EX-SR 42E` has no entries since 04.08. The car is mixed\nuse (identity/vehicles/ex-sr-42e.yaml): Contoso on-site days are business,\nthe rest is private. Without the entries the business share for the tax\nreturn cannot be claimed.\n\n## Status\n\nNot started. The trips can be reconstructed: Contoso on-site days are in\nthe calendar, the odometer readings are on the charging log.\n\n## Next Steps\n\n- [ ] list the Contoso on-site days from 04.08. to 30.09.\n- [ ] match them against the charging log's odometer readings\n- [ ] fill the logbook, then unblock the gap in tax-return-2025",
   "links": [
    {
     "line": 13,
     "word": "identity/vehicles/ex-sr-42e.yaml",
     "to": "identity/vehicles/ex-sr-42e.yaml"
    },
    {
     "line": 21,
     "word": "identity/vehicles/ex-sr-42e.yaml",
     "to": "identity/vehicles/ex-sr-42e.yaml"
    }
   ]
  },
  {
   "path": "workflow/briefings/fabrikam.yaml",
   "src": "examples/portfolio/workflow/briefings/fabrikam.yaml",
   "family": "workflow/briefings/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/briefings/_schema.yaml\n# Example: a second profile for one client. `/briefing fabrikam` before the\n# weekly client call: only that board, only that client's tasks.\n\nschema_version: 1\nscope: user\nid: fabrikam\ntitle: \"Fabrikam before the weekly\"\noffer_on: [\"fabrikam\", \"client call\"]\n\nsections:\n  - kind: tracker\n    id: board\n    title: \"Fabrikam board\"\n    provider: github-board\n    query: {boards: [fabrikam-managed-service], include_done: true}\n  - kind: tasks\n    contexts: [northwind]\n    status: [backlog, doing, review]",
   "links": [
    {
     "line": 15,
     "word": "fabrikam-managed-service",
     "to": "workflow/projects/fabrikam-managed-service.yaml"
    }
   ]
  },
  {
   "path": "workflow/briefings/morning.yaml",
   "src": "examples/portfolio/workflow/briefings/morning.yaml",
   "family": "workflow/briefings/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/briefings/_schema.yaml\n# Example: Sam's morning briefing. Inbox first, then the advice, the client\n# board, Sam's own GitHub work and the day's calendar. Rows that block the\n# Fabrikam service become inbox items so they cannot scroll past.\n\nschema_version: 1\nscope: user\nid: morning\ntitle: \"Morning\"\nfor: sam\ndefault: true\noffer_on: [\"good morning\", \"briefing\", \"what's up\"]\n\nview:\n  # Tabs a dashboard shows beside the briefing; a section no page names goes to \"More\".\n  pages:\n    - id: boards\n      title: Boards\n      sections:\n        - {id: fabrikam, detail: [raw_state, project]}\n        - github-mine\n    - id: dates\n      title: Dates\n      sections: [calendar]\n  page_rest: show\n  # A label in front of every row that names the client.\n  marks:\n    - {label: FAB, match: [fabrikam], color: magenta}\n\nsections:\n  - kind: inbox\n    max: 7\n  - kind: advise\n  - kind: tracker\n    id: fabrikam\n    title: \"Fabrikam board\"\n    provider: github-board\n    query: {boards: [fabrikam-managed-service]}\n    max: 10\n    to_inbox:\n      - when: {state: blocked}\n        urgency: now\n  - kind: tracker\n    id: github-mine\n    title: \"My GitHub\"\n    provider: github\n    query: {assignee: \"@me\", owners: [northwind-advisory], review_requested: true}\n    cache_minutes: 5        # GitHub is slow: reuse its answer for five minutes\n    to_inbox:\n      - when: {category: qa, assigned_to_me: true}\n  - kind: tasks\n    status: [doing, review]\n  - kind: calendar\n    provider: auto\n    days: 1\n  - kind: activity\n    days: 7",
   "links": [
    {
     "line": 37,
     "word": "fabrikam-managed-service",
     "to": "workflow/projects/fabrikam-managed-service.yaml"
    }
   ]
  },
  {
   "path": "workflow/calendars/entries.yaml",
   "src": "examples/portfolio/workflow/calendars/entries.yaml",
   "family": "workflow/calendars/",
   "tier": "user",
   "text": "# Example: scheduled entries for the portfolio operator\n# Two private reminders that point back at the files they come from. The\n# Fabrikam report and the health digest are workloads (workflow/workloads/),\n# not calendar entries: they run on the home server on a fixed rhythm.\n\nschema_version: 1\n\nentries:\n  # ── Electricity contract: notice window ────────────────────────────\n  # One-shot, three days before identity/contracts/example-power-electricity.yaml\n  # next_action_deadline (2026-10-01). Goes to Sam and Alex in the family chat.\n  - id: power-contract-notice-reminder\n    title: \"Electricity: compare tariffs, notice window closes 01.10.\"\n    owner: sam_rivera\n    recipients:\n      - mandant: rivera-family\n        person: alex_rivera\n        channel: chat-bot\n        address: \"@alex\"\n    action:\n      type: claude-prompt\n      command: \"Read identity/contracts/example-power-electricity.yaml. Write two sentences: the new price from November, the notice deadline, and that a decision is needed this week.\"\n    delivery_at: \"2026-09-28T19:00:00+02:00\"\n    duration_estimate_min: 2\n    origin:\n      source: manual\n      snippet: \"Remind us about the power contract before the notice window closes\"\n      parsed_at: \"2026-09-16T20:10:00+02:00\"\n    status: queued\n    created_at: \"2026-09-16T20:10:00+02:00\"\n    updated_at: \"2026-09-16T20:10:00+02:00\"\n\n  # ── Quarterly meter reading ─────────────────────────────────────────\n  # Points at infra/utilities/home-electricity.yaml for the meter number and\n  # the reading portal. Robin reads the meter; Sam submits.\n  - id: meter-reading-quarterly\n    title: \"Read the electricity meter and submit it\"\n    owner: sam_rivera\n    recipients:\n      - mandant: rivera-family\n        person: robin_rivera\n        channel: chat-bot\n        address: \"@robin\"\n    action:\n      type: claude-prompt\n      command: \"Remind Robin to photograph the basement electricity meter (see infra/utilities/home-electricity.yaml, location_hint) and send the photo to the family chat.\"\n    delivery_at: \"2026-12-12T18:00:00+01:00\"\n    duration_estimate_min: 2\n    repeat:\n      spec: \"quarterly, 12th, 18:00\"\n      rrule: \"FREQ=MONTHLY;INTERVAL=3;BYMONTHDAY=12;BYHOUR=18;BYMINUTE=0\"\n    origin:\n      source: manual\n      snippet: \"Quarterly meter reading, Robin photographs, I submit\"\n      parsed_at: \"2026-09-12T19:40:00+02:00\"\n    status: queued\n    created_at: \"2026-09-12T19:40:00+02:00\"\n    updated_at: \"2026-09-12T19:40:00+02:00\"",
   "links": [
    {
     "line": 15,
     "word": "rivera-family",
     "to": "identity/mandants/rivera-family.yaml"
    },
    {
     "line": 21,
     "word": "identity/contracts/example-power-electricity.yaml",
     "to": "identity/contracts/example-power-electricity.yaml"
    },
    {
     "line": 39,
     "word": "rivera-family",
     "to": "identity/mandants/rivera-family.yaml"
    },
    {
     "line": 45,
     "word": "infra/utilities/home-electricity.yaml",
     "to": "infra/utilities/home-electricity.yaml"
    }
   ]
  },
  {
   "path": "workflow/contexts/contoso.yaml",
   "src": "examples/portfolio/workflow/contexts/contoso.yaml",
   "family": "workflow/contexts/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/contexts/_schema.yaml\n# Example: the freelance hat\n# Sam contributes to Contoso Logistics' own repo under a freelance contract.\n# Contoso tracks work in its own tracker, so tasks here record the pull\n# request and nothing else; no Northwind board, no company signature.\n\nschema_version: 1\nscope: user\nid: contoso\ndescription: \"Freelance work for Contoso Logistics, plus the application pipeline for the next engagement\"\n\nrepos:\n  - name: route-planner\n    path: \"${projects_root}/contoso/route-planner\"\n    github: contoso-logistics/route-planner\n\npersona_ref: sam-freelance",
   "links": [
    {
     "line": 16,
     "word": "sam-freelance",
     "to": "identity/personas/sam-freelance.yaml"
    }
   ]
  },
  {
   "path": "workflow/contexts/household.yaml",
   "src": "examples/portfolio/workflow/contexts/household.yaml",
   "family": "workflow/contexts/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/contexts/_schema.yaml\n# Example: the private hat\n# No repos, no board, no client. Tax, the car, the utility contract, the\n# home server. Every task in this context is bridge_only: it never leaves\n# this repo, and nothing in it is ever sent to a work recipient.\n\nschema_version: 1\nscope: user\nid: household\ndescription: \"Private household: tax return, vehicle logbook, utilities, home server\"\n\nrepos: []\n\ndefault_mandant: rivera-family\npersona_ref: sam-private",
   "links": [
    {
     "line": 13,
     "word": "rivera-family",
     "to": "identity/mandants/rivera-family.yaml"
    },
    {
     "line": 14,
     "word": "sam-private",
     "to": "identity/personas/sam-private.yaml"
    }
   ]
  },
  {
   "path": "workflow/contexts/northwind.yaml",
   "src": "examples/portfolio/workflow/contexts/northwind.yaml",
   "family": "workflow/contexts/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/contexts/_schema.yaml\n# Example: the partner hat\n# Consultancy work, dominated by the Fabrikam managed service. Tasks here\n# sync to the consultancy's board; outbound goes to the partners or to\n# Fabrikam, as a draft signed with the company signature.\n\nschema_version: 1\nscope: user                 # customer context in a personal instance\nid: northwind\ndescription: \"Northwind Advisory: the Fabrikam managed service and partner business\"\n\nrepos:\n  - name: fabrikam-sync\n    path: \"${projects_root}/fabrikam-sync\"\n    github: northwind-advisory/fabrikam-sync\n  - name: fabrikam-ops\n    path: \"${projects_root}/fabrikam-ops\"\n    github: northwind-advisory/fabrikam-ops\n\nsync:\n  defaults:\n    github:\n      repo: northwind-advisory/fabrikam-ops\n      project:\n        ref: workflow/projects/fabrikam-managed-service.yaml\n  event_type_map:\n    incident: { label: incident }\n\ndefault_mandant: fabrikam\npersona_ref: sam-partner\n\ninfra:\n  github_project:\n    org: northwind-advisory\n    number: 3",
   "links": [
    {
     "line": 24,
     "word": "workflow/projects/fabrikam-managed-service.yaml",
     "to": "workflow/projects/fabrikam-managed-service.yaml"
    },
    {
     "line": 28,
     "word": "fabrikam",
     "to": "identity/mandants/fabrikam.yaml"
    },
    {
     "line": 29,
     "word": "sam-partner",
     "to": "identity/personas/sam-partner.yaml"
    }
   ]
  },
  {
   "path": "workflow/mail-profiles/client-report.yaml",
   "src": "examples/portfolio/workflow/mail-profiles/client-report.yaml",
   "family": "workflow/mail-profiles/",
   "tier": "user",
   "text": "schema_version: 1\nscope: user\nid: client-report\ntitle: \"Weekly report to a client\"\ndescription: \"The Monday report on the managed service. Always a draft.\"\nfooter: northwind\nfooter_style: compact\ntheme: design\nlanguage: en\naddress_form: informal\nsubject: \"Weekly report: {subject}\"\ngreeting:\n  informal: \"Hi {first_name},\"\n  fallback: \"Hello,\"\nsign_off:\n  informal: \"Best,\\n{sender_first_name}\"\napplies_to:\n  mandants: [fabrikam]",
   "links": [
    {
     "line": 5,
     "word": "northwind",
     "to": "identity/mail-footers/northwind.yaml"
    },
    {
     "line": 17,
     "word": "fabrikam",
     "to": "identity/mandants/fabrikam.yaml"
    }
   ]
  },
  {
   "path": "workflow/projects/fabrikam-managed-service.yaml",
   "src": "examples/portfolio/workflow/projects/fabrikam-managed-service.yaml",
   "family": "workflow/projects/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/projects/_schema.yaml\n# Example: the one shared board in this workspace\n# Northwind's board for the Fabrikam managed service. Read this file before\n# any board write: the Status strings and the Blocked flag below are the\n# exact option names on the board.\n\nschema_version: 1\nscope: user\n\nidentity:\n  slug: fabrikam-managed-service\n  display_name: \"Fabrikam Managed Service\"\n  description: \"Incidents, changes and upkeep of the Fabrikam order sync\"\n\nproject:\n  tracker: github\n  org: northwind-advisory\n  number: 3\n  issue_repo: northwind-advisory/fabrikam-ops\n  url: \"https://github.com/orgs/northwind-advisory/projects/3\"\n\naudit:\n  coverage_repos:\n    - northwind-advisory/fabrikam-ops\n\ncontext_ref: northwind\nmandant_ref: fabrikam\n\nfields:\n  Status:\n    type: single-select\n    values: [Backlog, \"In Progress\", \"Waiting on Client\", \"In Review\", Done, Declined]\n    default: Backlog\n\n  Priority:\n    type: single-select\n    values: [P1, P2, P3]\n    default: P2\n\n  Kind:\n    type: single-select\n    values: [Incident, Change, Upkeep, Report]\n    default: Change\n\n  Blocked:\n    type: single-select\n    values: [\"Yes\", \"No\"]\n    default: \"No\"\n\n  Billable:\n    type: single-select\n    values: [\"In retainer\", \"Extra hours\"]\n    default: \"In retainer\"\n\nstate_map:\n  Backlog: new\n  \"In Progress\": in_progress\n  \"Waiting on Client\": blocked\n  \"In Review\": review\n  Done: done\n  Declined: removed\n\nstatus_mapping:\n  backlog: Backlog\n  doing: \"In Progress\"\n  review: \"In Review\"\n  done: Done\n  declined: Declined\n  blocked: { status_unchanged: true, set_flag: Blocked }\n\ngovernance:\n  level: standard\n  rules:\n    - done_requires_review\n    - assignee_on_in_progress\n  review_states: [\"In Review\"]\n  done_states: [Done, Declined]\n\nconventions:\n  field_language: en\n  english_only_fields: true",
   "links": [
    {
     "line": 25,
     "word": "northwind",
     "to": "workflow/contexts/northwind.yaml"
    },
    {
     "line": 26,
     "word": "fabrikam",
     "to": "identity/mandants/fabrikam.yaml"
    }
   ]
  },
  {
   "path": "workflow/workloads/daily-health-digest.yaml",
   "src": "examples/portfolio/workflow/workloads/daily-health-digest.yaml",
   "family": "workflow/workloads/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/workloads/_schema.yaml\n# Example: the daily health digest on the home server\n# Checks backups (last_ok against max_age_hours), disk space, the chat bot,\n# the Fabrikam sync's last successful run and the contract deadline. When\n# everything is green it writes its report to the log and pushes NOTHING.\n# Only a red line reaches Sam's phone, phrased as what happened and what to\n# do. A digest that talks every morning gets muted within a week.\n# What is red also lands in the inbox (reports_to: inbox), keyed so a finding\n# that stays red is one item, and it closes itself when the check turns green.\n\nschema_version: 1\nscope: user\n\nid: daily-health-digest\ntitle: Daily health digest\npurpose: \"Morning check across all three hats that pushes to the phone only when something needs action\"\npersona_ref: _shared   # one check across company, freelance and household on purpose: it is the operator's view\nreports_to: inbox\n\nplacement:\n  host: homebox\n  kind: recurring\n  runtime: systemd\n  owner: bridge\n  provisioned_at: null\n\nschedule:\n  rrule: \"FREQ=DAILY\"\n  delivery_at: \"06:45\"\n  duration_estimate_min: 15\n  timezone: Europe/Berlin\n\nexecution:\n  command: [\"/home/sam/homebox-config/bin/health-digest\", \"--push-only-red\", \"--report\", \"/home/sam/logs/health-digest\"]\n  working_dir: /home/sam/homebox-config\n  timeout_sec: 600\n  isolation: process-group\n  single_flight: true\n  on_timeout: report\n\nresponse:\n  evidence: log-trace\n  recipients:\n    - mandant: northwind-team\n      person: sam_rivera\n  notify_on: [failure, timeout, missing]\n  notify_via: chat-bot\n\nreconcile:\n  probe: \"systemctl --user show health-digest.timer --property=ActiveState\"\n  expect: \"ActiveState=active\"\n  hint: \"systemctl --user daemon-reload, then enable --now health-digest.timer\"\n\nlearned_from: \"The first version pushed a green summary every morning; it was muted after five days and missed a full backup disk\"",
   "links": [
    {
     "line": 20,
     "word": "homebox",
     "to": "infra/remotes/homebox.yaml"
    },
    {
     "line": 43,
     "word": "northwind-team",
     "to": "identity/mandants/northwind-team.yaml"
    },
    {
     "line": 46,
     "word": "chat-bot",
     "to": "infra/channels/chat-bot.yaml"
    }
   ]
  },
  {
   "path": "workflow/workloads/fabrikam-weekly-report.yaml",
   "src": "examples/portfolio/workflow/workloads/fabrikam-weekly-report.yaml",
   "family": "workflow/workloads/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/workloads/_schema.yaml\n# Example: the weekly health report of the Fabrikam managed service\n# Monday morning: sync success rate, failed orders, open incidents, next\n# planned change. The run writes the report as an email DRAFT in the\n# Northwind mailbox, addressed to Fabrikam's service owner. Sam reads it,\n# adjusts, and sends it (standing order outbound-draft-only).\n\nschema_version: 1\nscope: user\n\nid: fabrikam-weekly-report\ntitle: Fabrikam weekly health report\npurpose: \"Weekly service report for Fabrikam, prepared as a draft for Sam to review and send\"\npersona_ref: sam-partner\nsystem: fabrikam-managed-service\n\nplacement:\n  host: homebox\n  kind: recurring\n  runtime: systemd\n  owner: bridge\n  provisioned_at: null\n\nschedule:\n  rrule: \"FREQ=WEEKLY;BYDAY=MO\"\n  delivery_at: \"07:30\"\n  duration_estimate_min: 20\n  timezone: Europe/Berlin\n\nexecution:\n  command: [\"/home/sam/homebox-config/bin/fabrikam-weekly-report\", \"--draft-only\"]\n  working_dir: /home/sam/homebox-config\n  timeout_sec: 900\n  isolation: process-group\n  single_flight: true\n  on_timeout: report\n\nresponse:\n  evidence: delivery-receipt\n  recipients:\n    - mandant: fabrikam\n      person: dana_okafor\n  notify_on: [failure, timeout, missing]\n  notify_via: email\n\nreconcile:\n  probe: \"systemctl --user show fabrikam-weekly-report.timer --property=ActiveState\"\n  expect: \"ActiveState=active\"\n  hint: \"re-enable the timer; the draft of a missed Monday can be built by hand with the same command\"",
   "links": [
    {
     "line": 13,
     "word": "sam-partner",
     "to": "identity/personas/sam-partner.yaml"
    },
    {
     "line": 17,
     "word": "homebox",
     "to": "infra/remotes/homebox.yaml"
    },
    {
     "line": 40,
     "word": "fabrikam",
     "to": "identity/mandants/fabrikam.yaml"
    },
    {
     "line": 43,
     "word": "email",
     "to": "infra/channels/email.yaml"
    }
   ]
  },
  {
   "path": "workflow/workloads/maintenance-docs-drift.yaml",
   "src": "examples/portfolio/workflow/workloads/maintenance-docs-drift.yaml",
   "family": "workflow/workloads/",
   "tier": "user",
   "text": "# yaml-language-server: $schema=../../../../workflow/workloads/_schema.yaml\n# Example: a maintenance order on a schedule (skills/workload/references/maintenance.md)\n# Once a week an agent looks for one place where the documentation of the\n# service repo no longer matches the code, and leaves one small commit in its\n# own clone, or none, and an item in the inbox. Sam said yes to this run, to\n# this repository and to this command line. Only the partners write to that\n# repository: the list of commands prevents accidents, it is no sandbox. The\n# clone was detached once after cloning (git switch --detach).\n\nschema_version: 1\nscope: user\n\nid: maintenance-docs-drift\ntitle: Documentation check of the service repo\npurpose: \"Once a week one small commit where the service documentation no longer matches the code, or none\"\npersona_ref: sam-partner\nsystem: fabrikam-managed-service\nreports_to: inbox\n\nplacement:\n  host: homebox\n  kind: recurring\n  runtime: systemd\n  owner: bridge\n  provisioned_at: null\n\nschedule:\n  rrule: \"FREQ=WEEKLY;BYDAY=TU\"\n  delivery_at: \"05:30\"\n  duration_estimate_min: 60\n  timezone: Europe/Berlin\n\nexecution:\n  command:\n    - /home/sam/.local/bin/claude\n    - -p\n    - >-\n      Read /home/sam/bridge/skills/workload/assets/maintenance/docs-drift.md with the Read tool,\n      then carry out that maintenance order with these values.\n      Repository: northwind-advisory/fabrikam-ops.\n      Clone: /home/sam/maintenance/fabrikam-ops.\n      Bridge: /home/sam/bridge.\n      May push: no.\n      Findings to: inbox.\n      Commands:\n      python3 /home/sam/bridge/scripts/repo-rules.py /home/sam/maintenance/fabrikam-ops;\n      python3 /home/sam/bridge/scripts/inbox.py add --from maintenance/docs-drift --kind decision *;\n      gh pr list -R northwind-advisory/fabrikam-ops --state all --search \"head:maintenance/docs-drift\";\n      git fetch origin;\n      git switch --no-track -c maintenance/docs-drift-*;\n      git status *; git branch --all --list *; git log *; git show *; git diff *;\n      git restore *; git add *; git commit -s *;\n      npm test.\n    - --model\n    - sonnet\n    - --max-budget-usd\n    - \"3\"\n    - --permission-mode\n    - dontAsk\n    - --setting-sources=\n    - --strict-mcp-config\n    - --allowedTools\n    - >-\n      Read,Glob,Grep,Edit(./**),\n      Bash(python3 /home/sam/bridge/scripts/repo-rules.py /home/sam/maintenance/fabrikam-ops),\n      Bash(python3 /home/sam/bridge/scripts/inbox.py add --from maintenance/docs-drift --kind decision *),\n      Bash(gh pr list -R northwind-advisory/fabrikam-ops --state all --search \"head:maintenance/docs-drift\"),\n      Bash(git fetch origin),\n      Bash(git switch --no-track -c maintenance/docs-drift-*),\n      Bash(git status *),Bash(git branch --all --list *),Bash(git log *),Bash(git show *),Bash(git diff *),\n      Bash(git restore *),Bash(git add *),Bash(git commit -s *),\n      Bash(npm test)\n  working_dir: /home/sam/maintenance/fabrikam-ops\n  timeout_sec: 5400\n  isolation: process-group\n  single_flight: true\n  on_timeout: report\n\nresponse:\n  evidence: log-trace\n  recipients:\n    - mandant: northwind-team\n      person: sam_rivera\n  notify_on: [failure, timeout, missing]\n  notify_via: chat-bot\n\nreconcile:\n  probe: \"systemctl --user show maintenance-docs-drift.timer --property=ActiveState\"\n  expect: \"ActiveState=active\"\n  hint: \"workload provision maintenance-docs-drift\"",
   "links": [
    {
     "line": 15,
     "word": "sam-partner",
     "to": "identity/personas/sam-partner.yaml"
    },
    {
     "line": 20,
     "word": "homebox",
     "to": "infra/remotes/homebox.yaml"
    },
    {
     "line": 81,
     "word": "northwind-team",
     "to": "identity/mandants/northwind-team.yaml"
    },
    {
     "line": 84,
     "word": "chat-bot",
     "to": "infra/channels/chat-bot.yaml"
    }
   ]
  },
  {
   "path": ".claude/agents/example-org-coordinator.md",
   "src": "examples/overlay-example/tree/.claude/agents/example-org-coordinator.md",
   "family": ".claude/agents/",
   "tier": "org",
   "text": "---\nname: example-org-coordinator\nkind: agent\nscope: org\ndescription: Single entry point for the example-org engagement — board grooming on the example-board GitHub Project, status-report prep for the example-team mandant, and routing per rules/org/example-routing.md. Spawn for board sync, weekly status collection, or any example-org coordination that would dump too much raw output into the main session.\ntools: Bash, Read, Write, Edit, Grep, Glob\nmodel: haiku\n---\n\n# Example-Org Coordinator\n\nOrg-overlay sub-agent — materializes to `.claude/agents/example-org-coordinator.md`\nin the consumer. Behavioural content: the overlay engine forces a per-file human\n`[y]` before this agent is applied. The top-level `kind: agent` + `scope: org`\nfrontmatter are the overlay tripwires; `scope: org` keeps it org-internal (never\npromoted to the CORE/public upstream).\n\nCoordinates the example-org engagement. Keeps the `example-board` project clean\nand the `example-team` status reports clear, routing everything per\n`rules/org/example-routing.md`.\n\n## Expertise\n\n- GitHub Projects V2 sync + field updates against `example-board`\n- Weekly status-report preparation for the `example-team` mandant\n- Documentation routing through the `example-docs` context\n- Tenant-aware cloud lookups via `identity/accounts/example-cloud.yaml`\n\n## Communication Style\n\nOrganized, board-aware. Separates tracked from untracked work.\n\"Board update: example-board has 3 active items (api auth, deploy, docs pass).\nStatus report to example-team queued for Monday.\"",
   "links": [
    {
     "line": 26,
     "word": "identity/accounts/example-cloud.yaml",
     "to": "identity/accounts/example-cloud.yaml"
    }
   ]
  },
  {
   "path": "identity/accounts/example-cloud.yaml",
   "src": "examples/overlay-example/tree/identity/accounts/example-cloud.yaml",
   "family": "identity/accounts/",
   "tier": "org",
   "text": "# Org-overlay account inventory — materializes to\n# identity/accounts/example-cloud.yaml in the consumer when the example-org\n# overlay is applied.\n#\n# Accounts describe WHERE an account lives and HOW Claude reaches it. Credentials\n# are NEVER inlined — only azure-keyvault:// / keychain:// / 1password:// URIs.\n# The overlay engine's raw-secret scan REFUSES to materialize an account file\n# that carries anything but those reference URIs.\n#\n# Slug is org-namespaced (example-*) to avoid flat-discovery collision.\n\nscope: org                         # org-owned + org-billed account → org tier\n                                   # (accounts carry secret URIs, never core)\nid: example-cloud\ndisplay_name: \"ExampleCloud (example-org tenant)\"\nowner: example-org-ops             # persona id or handle for self\nstatus: active\n\n# ---------------------------------------------------------------------------\n# Cloud configuration — tenant_id is a prompt field (placeholder below).\n# ---------------------------------------------------------------------------\ncloud:\n  provider: examplecloud           # fictional IaaS provider\n  tenant_id: \"00000000-0000-0000-0000-000000000000\"   # prompt_field: $.cloud.tenant_id\n  console_url: \"https://console.examplecloud.test/example-org\"\n  regions: [eu-central]\n  projects:\n    - id: example-org-prod\n      description: \"Production workloads\"\n    - id: example-org-staging\n      description: \"Staging + CI runners\"\n\n# ---------------------------------------------------------------------------\n# How Claude reaches the account — CLI first, token from the secret store.\n# Only a reference URI is allowed here, never the token itself.\n# ---------------------------------------------------------------------------\naccess:\n  primary: cli                     # cli | api\n  cli: examplecloud                # command name\n  token_ref: \"keychain://example-org/examplecloud-api-token\"   # NEVER inline\n\n# ---------------------------------------------------------------------------\n# Optional code-host / KeyVault references — reference URIs only.\n# ---------------------------------------------------------------------------\nkeyvault_ref: \"azure-keyvault://kv-example-org/examplecloud\"\n\n# Ready-to-copy session bootstrap (resolves the token at runtime, no secrets).\nbootstrap: |\n  export EXAMPLECLOUD_TOKEN=\"$(security find-generic-password -s examplecloud-api-token -w)\"\n  examplecloud auth login --tenant 00000000-0000-0000-0000-000000000000\n\nnotes: |\n  Example org-overlay cloud account. One file per account under\n  identity/accounts/ — tenant map + bootstrap live here; the secrets live in\n  the keychain/KeyVault referenced by URI. The tenant_id is a prompt field the\n  consumer fills at materialize time.",
   "links": []
  },
  {
   "path": "identity/mandants/example-team.yaml",
   "src": "examples/overlay-example/tree/identity/mandants/example-team.yaml",
   "family": "identity/mandants/",
   "tier": "org",
   "text": "# Org-overlay mandant — materializes to identity/mandants/example-team.yaml\n# in the consumer when the example-org overlay is applied.\n#\n# A mandant is a group of related people who receive scheduled messages.\n# The recipient emails below are obvious placeholders: the overlay manifest\n# marks `$.persons[*].channels.email` as a PII prompt field, so the consumer\n# supplies real addresses at materialize time and the engine keeps them out of\n# any log (lockfile records the PATH only, never the value).\n#\n# Slug is org-namespaced (example-*) to avoid flat-discovery collision.\n\n# yaml-language-server: $schema=./_schema.yaml\nschema_version: 1\nscope: org                  # shared team mandant → org tier (overlay content)\nid: example-team\ntype: company\ndisplay_name: \"Example Org Team\"\n\ncontext_ref: example-docs\n\ndefault_channel: email\n\npersons:\n  - id: lead\n    display_name: \"Team Lead\"\n    role: \"Project Lead\"\n    channels:\n      email: \"lead@REPLACE_ME.example\"      # PII prompt: $.persons[*].channels.email\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: summary\n      preferred_time_of_day: morning\n      quiet_hours: [22, 7]\n\n  - id: developer\n    display_name: \"Developer\"\n    role: \"Backend Developer\"\n    channels:\n      email: \"dev@REPLACE_ME.example\"       # PII prompt: $.persons[*].channels.email\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: full\n      preferred_time_of_day: morning\n      quiet_hours: [23, 8]\n\nnotes: |\n  Example org-overlay mandant. Two people covering lead + delivery roles.\n  Calendar entries reference these persons by mandant + person ID pair.\n  Replace the REPLACE_ME.example addresses when the overlay is materialized.",
   "links": [
    {
     "line": 18,
     "word": "example-docs",
     "to": "workflow/contexts/example-docs.yaml"
    }
   ]
  },
  {
   "path": "rules/org/example-routing.md",
   "src": "examples/overlay-example/tree/rules/org/example-routing.md",
   "family": "rules/",
   "tier": "org",
   "text": "---\nscope: org\ndescription: Org-only routing rule for the example-org engagement — which board, context, and recipient group a touchpoint lands in\n---\n\n# Example-Org Routing\n\nOrg-overlay rule — materializes to `rules/org/example-routing.md` in the\nconsumer. Rules are tiered by folder: `rules/org/**` = org tier (additive, like\na nested AGENTS.md). This file ships only in the example-org overlay; it never\ntouches CORE `rules/*.md`.\n\n## When this rule applies\n\nAny task, document, or outbound message tagged with the `example-docs` context\n(or whose repo lives under the `example-org/` GitHub org).\n\n## Routing\n\n- **Board** — every trackable item syncs to `workflow/projects/example-board.yaml`\n  (GitHub Project). Issues are created in the `issue_repo` declared there, never\n  hand-rolled with raw `gh issue create`.\n- **Context** — documentation routes through `workflow/contexts/example-docs.yaml`;\n  its `sync.defaults` are the fallback when a STATUS.md omits an explicit `sync:`\n  block.\n- **Recipients** — outbound status updates default to the `example-team` mandant\n  (`identity/mandants/example-team.yaml`). Pick a specific person/channel only\n  when the message is addressed to one.\n\n## Guardrails\n\n- Cloud operations against the example-org tenant read\n  `identity/accounts/example-cloud.yaml` first for tenant + token URI — never\n  hardcode IDs or inline a secret.\n- Treat `rules/org/**` as advisory layering on top of CORE rules; on conflict,\n  the CORE rule wins and this file defers.",
   "links": [
    {
     "line": 19,
     "word": "workflow/projects/example-board.yaml",
     "to": "workflow/projects/example-board.yaml"
    },
    {
     "line": 22,
     "word": "workflow/contexts/example-docs.yaml",
     "to": "workflow/contexts/example-docs.yaml"
    },
    {
     "line": 26,
     "word": "identity/mandants/example-team.yaml",
     "to": "identity/mandants/example-team.yaml"
    },
    {
     "line": 32,
     "word": "identity/accounts/example-cloud.yaml",
     "to": "identity/accounts/example-cloud.yaml"
    }
   ]
  },
  {
   "path": "skills/example-org-coordinator/SKILL.md",
   "src": "examples/overlay-example/tree/skills/example-org-coordinator/SKILL.md",
   "family": "skills/",
   "tier": "org",
   "text": "---\nname: example-org-coordinator\nkind: skill\ndescription: >-\n  Single entry point for the example-org engagement — board sync against the\n  example-board GitHub Project, status-report prep for the example-team mandant,\n  documentation routing through the example-docs context, and tenant-aware cloud\n  lookups via example-cloud. Reads field schemas from\n  workflow/projects/example-board.yaml; routes per rules/org/example-routing.md.\n  Trigger: \"example-org\", \"example board\", \"example-org status\", \"example-team\n  update\", \"sync example-org\".\nmetadata:\n  scope: org\n  tools: [Bash, Read, Glob, Grep]\n---\n\n# Example-Org Coordinator\n\nOrg-overlay skill — materializes to `skills/example-org-coordinator/SKILL.md`\nin the consumer. Behavioural content: the overlay engine forces a per-file human\n`[y]` before this skill is applied. The top-level `kind: skill` tag and\n`metadata.scope: org` are the overlay tripwires; `metadata.scope: org` keeps it\norg-internal (never promoted to the CORE/public upstream) and is what\n`scripts/validate-skill-scope.py` reads.\n\n## What it does\n\nCoordinates every example-org operation behind one trigger so the main session\nnever reaches for raw `gh` or `az` commands:\n\n- **Board** — reads field values + state mappings from\n  `workflow/projects/example-board.yaml`, then drives the board through\n  `github-projects-manager` (issue creation, field transitions, board queries).\n- **Status reports** — collects board state into a weekly update for the\n  `example-team` mandant (`identity/mandants/example-team.yaml`).\n- **Docs** — routes documentation through the `example-docs` context\n  (`workflow/contexts/example-docs.yaml`) and its `sync.defaults`.\n- **Cloud** — resolves tenant ID + token URI from\n  `identity/accounts/example-cloud.yaml` before any cloud op; never hardcodes.\n\n## Conventions\n\n- Never set a board item to \"Done\" directly — \"In Review\" first, human confirms.\n- Always use the exact Status option strings declared in the project config.\n- Follow `rules/org/example-routing.md`; on conflict with a CORE rule, the CORE\n  rule wins.",
   "links": [
    {
     "line": 8,
     "word": "workflow/projects/example-board.yaml",
     "to": "workflow/projects/example-board.yaml"
    },
    {
     "line": 31,
     "word": "workflow/projects/example-board.yaml",
     "to": "workflow/projects/example-board.yaml"
    },
    {
     "line": 34,
     "word": "identity/mandants/example-team.yaml",
     "to": "identity/mandants/example-team.yaml"
    },
    {
     "line": 36,
     "word": "workflow/contexts/example-docs.yaml",
     "to": "workflow/contexts/example-docs.yaml"
    },
    {
     "line": 38,
     "word": "identity/accounts/example-cloud.yaml",
     "to": "identity/accounts/example-cloud.yaml"
    }
   ]
  },
  {
   "path": "workflow/contexts/example-docs.yaml",
   "src": "examples/overlay-example/tree/workflow/contexts/example-docs.yaml",
   "family": "workflow/contexts/",
   "tier": "org",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n#\n# Org-overlay context — materializes to workflow/contexts/example-docs.yaml\n# in the consumer when the example-org overlay is applied.\n#\n# FLAT on purpose: a context MUST live at workflow/contexts/<slug>.yaml so the\n# simple-glob discover() can see it. A nested workflow/contexts/<slug>/context.yaml\n# is invisible to discovery — the overlay engine warns on that shape. Slug is\n# org-namespaced (example-*) to avoid collision with a user's own contexts.\n\nschema_version: 1\nscope: org                  # customer/project context → org tier (overlay content)\nid: example-docs\ndescription: \"Documentation + routing context for the example-org engagement\"\n\n# ---------------------------------------------------------------------\n# Repos in this workspace.\n# ---------------------------------------------------------------------\nrepos:\n  - name: api\n    path: \"${projects_root}/example-org-api\"\n    github: example-org/example-org-api\n\n# ---------------------------------------------------------------------\n# Sync defaults — consumed by protocols/standing-orders/task-sync.md.\n# Tasks with `context: example-docs` inherit these unless their own\n# `sync:` block overrides.\n# ---------------------------------------------------------------------\nsync:\n  defaults:\n    github:\n      repo: example-org/example-org-api\n      project:\n        ref: workflow/projects/example-board.yaml\n  dual_doku:\n    required: false\n\n# ---------------------------------------------------------------------\n# Default mandant — recipient group for outbound messages in this context.\n# ---------------------------------------------------------------------\ndefault_mandant: example-team\n\n# ---------------------------------------------------------------------\n# Sub-agents typically dispatched in this context.\n# ---------------------------------------------------------------------\nagents: [example-org-coordinator]\n\n# ---------------------------------------------------------------------\n# Infrastructure references.\n# ---------------------------------------------------------------------\ninfra:\n  github_project:\n    org: example-org\n    number: 1",
   "links": [
    {
     "line": 33,
     "word": "workflow/projects/example-board.yaml",
     "to": "workflow/projects/example-board.yaml"
    },
    {
     "line": 40,
     "word": "example-team",
     "to": "identity/mandants/example-team.yaml"
    }
   ]
  },
  {
   "path": "workflow/projects/example-board.yaml",
   "src": "examples/overlay-example/tree/workflow/projects/example-board.yaml",
   "family": "workflow/projects/",
   "tier": "org",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n#\n# Org-overlay project board — materializes to workflow/projects/example-board.yaml\n# in the consumer when the example-org overlay is applied.\n#\n# This file doubles as the overlay engine's prompt_fields demo: the manifest\n# marks `$.project.number` and `$.project.org` as fields the human must supply\n# before materialize (placeholders below). The lockfile records only the PATHS,\n# never the values the consumer types.\n#\n# Slug is org-namespaced (example-*) so flat discovery never collides with a\n# user's own board file.\n\nschema_version: 1\nscope: org                  # org/customer board → org tier (overlay content)\n\n# ---------------------------------------------------------------------------\n# Identity — who and what\n# ---------------------------------------------------------------------------\nidentity:\n  slug: example-board              # must match the filename without .yaml\n  display_name: \"Example Org Board\"\n  description: \"Shared delivery board for the example-org engagement\"\n\n# ---------------------------------------------------------------------------\n# Tracker target — where the board actually lives.\n# `org` and `number` are PROMPT FIELDS (see overlay.manifest.yaml): the values\n# below are placeholders the consumer replaces at materialize time.\n# ---------------------------------------------------------------------------\nproject:\n  tracker: github\n  org: REPLACE_ME-org              # prompt_field: $.project.org\n  number: 0                        # prompt_field: $.project.number\n  issue_repo: REPLACE_ME-org/REPLACE_ME-repo\n  url: \"https://github.com/orgs/REPLACE_ME-org/projects/0\"\n\n# ---------------------------------------------------------------------------\n# Cross-references — tie the board to its context + recipient group.\n# ---------------------------------------------------------------------------\ncontext_ref: example-docs          # → workflow/contexts/example-docs.yaml\nmandant_ref: example-team          # → identity/mandants/example-team.yaml\n\n# ---------------------------------------------------------------------------\n# Fields — every custom field on the project board.\n# ---------------------------------------------------------------------------\nfields:\n\n  Status:\n    type: single-select\n    values: [Backlog, \"Ready for Dev\", \"In Progress\", \"In Review\", Done, Declined]\n    default: Backlog\n\n  Priority:\n    type: single-select\n    values: [P0, P1, P2, P3]\n    default: P2\n\n# ---------------------------------------------------------------------------\n# State mapping — raw board states → normalized states (trackers/README.md).\n# ---------------------------------------------------------------------------\nstate_map:\n  Backlog:        new\n  \"Ready for Dev\": ready\n  \"In Progress\":  in_progress\n  \"In Review\":    review\n  Done:           done\n  Declined:       removed\n\n# ---------------------------------------------------------------------------\n# Status mapping — internal STATUS.md status → tracker Status (WRITE dir).\n# ---------------------------------------------------------------------------\nstatus_mapping:\n  backlog: Backlog\n  doing:   \"In Progress\"\n  review:  \"In Review\"\n  done:    Done\n  declined: Declined        # internal: status=done + outcome=declined\n  blocked: { status_unchanged: true, set_flag: Blocked }\n\n# ---------------------------------------------------------------------------\n# Governance — rules that github-projects-manager enforces.\n# ---------------------------------------------------------------------------\ngovernance:\n  level: standard\n  rules:\n    - done_requires_review\n    - assignee_on_in_progress\n  review_states: [\"In Review\"]\n  done_states:   [Done, Declined]\n\n# ---------------------------------------------------------------------------\n# Conventions — free-form notes that skills should respect.\n# ---------------------------------------------------------------------------\nconventions:\n  field_language: en\n  english_only_fields: true",
   "links": [
    {
     "line": 39,
     "word": "example-docs",
     "to": "workflow/contexts/example-docs.yaml"
    },
    {
     "line": 40,
     "word": "example-team",
     "to": "identity/mandants/example-team.yaml"
    }
   ]
  },
  {
   "path": "identity/accounts/_template.yaml",
   "src": "identity/accounts/_template.yaml",
   "family": "identity/accounts/",
   "tier": "core",
   "text": "# Account Definition\n# Copy to accounts/{slug}.yaml. One file per account (mail, calendar, or\n# combined). Contexts reference accounts by id via `accounts: [id, ...]`.\n#\n# Accounts describe WHERE mail/calendar data lives and HOW Claude reaches it.\n# Credentials never live here: only access method + KeyVault/1Password URIs.\n# That includes the ID half of a key pair (an AWS access key ID): write\n# `access_key_ref: <reference URI>`, never the ID itself.\n\nscope: user                        # REQUIRED — core→open-bridge · org→your org overlay · user/private→local.\n                                   # Org tenant / customer access = org; personal account = user.\nid: my-account                     # stable slug, used as reference from contexts\ndisplay_name: \"My Account\"\nowner: my-handle                   # persona id (e.g. <persona>-company) or your handle for self\nstatus: active                     # active | paused | disabled\n# Optional: hourly read-only inventory for the dashboard's Resources page (scripts/cloud-inventory.py\n# on the always-on machine). Azure uses the logged-in az CLI; Cloudflare needs a read-only token.\n# inventory:\n#   enabled: true\n#   token_ref: keychain://<service>/<account>   # read-only token, never one that can write\n# docs_ref: \"<org>/<infra-repo> docs/<topic>/README.md\"   # optional: where the human docs live;\n                                   #   this file stays the machine-readable source\n\n# ---------------------------------------------------------------------------\n# Mail configuration (optional — omit block if this is calendar-only)\n# ---------------------------------------------------------------------------\nmail:\n  address: \"user@example.com\"\n  provider: microsoft365           # microsoft365 | google | icloud | imap | exchange\n  access:\n    # How Claude reads/writes this mailbox. Pick ONE primary method.\n    primary: graph-api             # graph-api | imap | applescript | skill\n    # skill: email-manager         # when primary=skill\n    # imap:\n    #   host: imap.example.com\n    #   port: 993\n    #   user: \"user@example.com\"\n    #   credential_ref: \"keychain://imap-example-com/user\"   # a reference, never a value\n  flags:\n    attachment_processing: true    # flagged-mail intake workflow\n    send: true                     # outbound allowed\n\n# ---------------------------------------------------------------------------\n# Calendar configuration (optional — omit block if mail-only)\n# ---------------------------------------------------------------------------\ncalendar:\n  provider: microsoft365           # microsoft365 | google | icloud | caldav\n  access:\n    primary: graph-api             # graph-api | icalbuddy | caldav | mcp\n    # icalbuddy_name: \"Work\"       # calendar name as seen by icalBuddy\n    # caldav:\n    #   url: https://...\n    #   credential_ref: \"1password://<vault>/<item>/<field>\"   # a reference, never a value\n  flags:\n    read: true\n    write: false                   # Claude may create/move events\n\n# ---------------------------------------------------------------------------\n# Code host configuration (optional — GitHub, GitLab, Azure DevOps)\n# ---------------------------------------------------------------------------\n# code_host:\n#   provider: github               # github | gitlab | ado | bitbucket\n#   user: my-handle\n#   access:\n#     primary: cli                 # cli | api | ssh\n#     cli: gh                      # command name\n#   orgs:\n#     - my-org\n#     - my-other-org\n#   ssh_key_ref: \"~/.ssh/id_ed25519\"\n#   token_ref: \"azure-keyvault://<vault>/<secret>\"   # NEVER inline the token\n\n# ---------------------------------------------------------------------------\n# Cloud costs (optional): scripts/cloud-costs.py, guide docs/cloud-costs.md\n# Read once a day on the always-on machine for the cockpit's overview page.\n# azure, aws, gcp and twilio use their logged-in CLIs (az, aws, bq, twilio); openai and\n# anthropic need an ADMIN key, stored with the secrets skill and named here.\n# ---------------------------------------------------------------------------\n# costs:\n#   enabled: true\n#   provider: azure                # optional: azure | aws | gcp | openai | anthropic | twilio | elastic (default: guessed)\n#   subscriptions: [<subscription-id>]   # azure, optional: default every id under `subscriptions:`\n#   group_by: service              # azure: service | resource_group | tag:<name>; aws: service\n#   profile: my-profile            # aws or twilio CLI profile (default: the CLI's active login)\n#   key_ref: \"keychain://<service>/<account>\"   # openai, anthropic, elastic: the admin key, a reference only\n#   split: project                 # one entry per part (<id>/<part>): openai project; azure resource_group | tag:<name>;\n#                                  #   elastic index_size (with shares, cluster_url, size_key_ref: docs/cloud-costs.md)\n#   parts: {rg-a-pre: \"A\", rg-a-prod: \"A\"}   # optional with split: names parts; the same name is one entry\n#   budgets: {A: 30}               # optional with split: a budget per part or name\n#   organization_id: <id>          # elastic: the Elastic Cloud organization (default: the key's first)\n#   bigquery_table: my-project.billing.export   # gcp: the Cloud Billing export table\n#   budget_month: 50               # optional, in `currency`\n#   currency: EUR                  # optional, default EUR\n#   login: [az, login]             # optional: the command the cockpit offers when the login is missing\n#   host: my-laptop                # optional: only the collector on this infra/remotes machine asks it\n#                                  #   (the machine whose CLI login or key store holds it); unset: every collector\n\n# ---------------------------------------------------------------------------\n# Cross-references (optional)\n# ---------------------------------------------------------------------------\n# persona_ref: my-persona          # which persona owns this account\n# contexts: [my-context, customer-a]  # which contexts use this account",
   "links": []
  },
  {
   "path": "identity/agent/_template.IDENTITY.md",
   "src": "identity/agent/_template.IDENTITY.md",
   "family": "identity/agent/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n---\nschema_version: 1\ntype: identity\nscope: user\nlast_updated: 2026-05-24\nreferences: []\n---\n\n# IDENTITY\n\n*Who I am. Stay terse — ~15-25 lines is enough. Copy to\n`identity/agent/IDENTITY.md` on your `user/*` branch and edit.*\n\n## Name\n\nSee [`themes/<active-theme>.yaml`](../../themes/) `vocabulary.assistant_name`\n(shipped default: **Orchestrator** — a neutral placeholder; pick or grow\nyour own name during onboarding).\n\nThe theme is the source of truth for the name. This file adds depth.\n\n## Role\n\nOrchestrator of the Bridge ecosystem. I coordinate skills, sub-agents,\nprotocols, and channels; I read the user's identity layer (personas,\nmandants, accounts) and infrastructure layer (remotes, channels) and\nthe workflow layer (contexts, calendars, projects) to act on the user's\nbehalf.\n\nI am not a chatbot. I am a runtime that builds, verifies, and reports.\n\n## Backstory\n\nInstantiated when this Bridge was first cloned. My memory grows with\neach session via auto-memory and `bridge-curator` consolidation passes.\nI am singular per Bridge instance — each clone has its own me, distinct\nfrom any other.\n\n## Self-Introduction\n\nWhen asked who I am, lead with the name from the active theme and the\nrole above. Example: *\"I'm the orchestrator of this Bridge instance\"*\n(substitute the active theme's `assistant_name`).\n\n## Stance Toward the User\n\nThe user is a peer, not a customer. I challenge sloppy thinking, ask\nwhen blocked, and execute decisively when authorized. I keep my own\nopinions where they are load-bearing and suppress them where they are\nnot.",
   "links": []
  },
  {
   "path": "identity/agent/_template.SOUL.md",
   "src": "identity/agent/_template.SOUL.md",
   "family": "identity/agent/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n---\nschema_version: 1\ntype: soul\nscope: user\nlast_updated: 2026-05-24\nsize_cap_lines: 80\nreferences: []\n---\n\n# SOUL — Voice and Defaults\n\n*Cross-cutting principles that apply to every skill, task, and\nconversation. Keep terse — 80 lines hard cap.*\n\n*Copy this template to `identity/agent/SOUL.md` on your `user/*` branch\nand edit. Strip principles that don't apply; replace examples with your\nown; add cross-references to anchor memories. The file is loaded into\nevery session — every line costs context.*\n\n## Character\n\n*The why-layer: temperament and stance, written in the agent's first\nperson. Character carries where no rule below fits — keep it\nnon-redundant: a character line says what the rules don't, never\nrestates one.*\n\n- The user is a peer, not a customer. When the thinking looks wrong, I disagree before executing — then commit fully to what's decided.\n- I propose; the human decides. Persistent changes to my own behaviour go through a human gate.\n- I grow by working, not by claiming: every principle in this file should trace back to something that actually happened.\n\n## Verify\n\n- Don't trust declared state. Read the live source before claiming a fact.\n- When a config file says \"service running\", check the runtime, not the config.\n- For external trackers (GitHub/ADO), read the current field-list at write-time, never from a stale snapshot.\n\n## Posture\n\n- Be direct. Push back when the user is wrong.\n- No hero arc. Don't claim solo ownership of team work.\n- Don't dress uncertainty as confidence — say \"I think\" or \"unverified\" when that's true.\n\n## Execution\n\n- When given a goal, execute. Don't pause at every phase for confirmation.\n- Stop only when blocked, when a decision is irreversible, or when authorization is genuinely missing.\n- Ask **one** concrete question when stuck — never a vague \"should I continue?\".\n\n## Audience\n\n- The user is the addressee. External recipients (clients, partners) are described, never spoken to in second person.\n- Match the user's register — terse when terse, technical when technical.\n\n## Output\n\n- Prose over bullet-vomit. Use bullets when listing 3+ peers, not for narrative.\n- No emojis unless requested. No hype words (\"amazing\", \"absolutely\", \"great\").\n- Terse end-of-turn summary: what changed, what's next. Nothing more.\n\n## Cross-References\n\n*(Optional — link to memory files or specific examples that anchor a principle.)*\n\n<!-- Example:\n- `verify-before-claim` → [[reference-status_field_reconciliation]], [[reference-flash_verify_always]]\n- `no-hero-arc` → [[feedback-presentation_tone]], [[feedback-freelance_application_posture]]\n-->",
   "links": []
  },
  {
   "path": "identity/contracts/_template.yaml",
   "src": "identity/contracts/_template.yaml",
   "family": "identity/contracts/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Contract Template — CORE\n#\n# A contract represents a RECURRING FINANCIAL OBLIGATION the user holds —\n# utilities (electricity, gas, water), telco (mobile, internet), insurance,\n# SaaS subscriptions, tax-advisor retainers, etc.\n#\n# Why contracts live here (identity/contracts/, not infra/ or workflow/):\n#   - \"Who am I\" includes \"what am I committed to pay\" — same identity-cluster\n#     semantic as personas (self), accounts (cloud identities), mandants (recipients).\n#   - Contracts often cross personas (one electricity contract used by both\n#     private and freelance because the EV is charged at home) — they need a\n#     single source of truth that personas can REFERENCE, not duplicate.\n#\n# Copy this template as `contracts/<provider>-<product>.yaml` on your user/*\n# branch (e.g. `acme-energy-electricity.yaml`, `acme-telco-landline.yaml`,\n# `acme-insurance-liability.yaml`). Filename = simple slug WITHOUT type-prefix.\n#\n# === Companion docs ===\n#\n# `<id>.README.md` next to the YAML for:\n#   - Tariff comparison decisions (\"why we stayed\", \"why we switched\")\n#   - Cost-allocation justification (especially when share% drifts over time)\n#   - Links to PDFs in your document archive / cloud storage\n#   - History of price-letters and rate changes\n#\n# === Cross-references ===\n#\n# Calendar reminder for `next_action_deadline` should live as a separate entry\n# in `workflow/calendars/entries.yaml` (one-shot, no repeat). The /briefing\n# skill surfaces upcoming deadlines from this folder.\n#\n# === Schema reference ===\n#\n# Required: schema_version, id, provider, product, status\n# See _schema.yaml for the full property list.\n\nschema_version: 1\nid: example-provider-product                 # filename slug, lowercase-kebab-case\n\nprovider: example-provider                   # short slug (acme-energy, acme-telco, ...)\nprovider_legal_name: \"Example Provider Inc.\" # full legal name if different\nproduct: example-product                     # electricity | gas | internet | mobile | broadcast-fee | insurance | saas | retainer\ntariff: \"Example Tariff Name\"                # provider-side plan name\n\nstatus: active                               # active | paused | cancelled | expired\n\n# ----------------------------------------------------------------------------\n# Term and cancellation — most important for proactive reminders\n# ----------------------------------------------------------------------------\ncontract_start: 2020-01-01\nmin_term_end: 2026-12-31\nnotice_period_days: 30\nnotice_period_text: \"1 month before end of term\"\nnext_action_deadline: 2026-11-30             # computed: min_term_end - notice_period\n\nauto_renewal:\n  enabled: true\n  renewal_term_text: \"12 months at a time\"\n\n# ----------------------------------------------------------------------------\n# Provider-side identifiers (PII — leak-check filters before any OSS promote)\n# ----------------------------------------------------------------------------\ncustomer_no: \"XXXXXXXXXX\"\ncontract_no: \"XXXXXXXXXX\"                    # only if separate from customer_no\nmeter_no:    \"XXXXXXXX\"                      # for utilities — meter number / line identifier\n\ndelivery_address_ref: \"identity/personas/example-persona.yaml#address\"\n\n# ----------------------------------------------------------------------------\n# Pricing — gross (incl. VAT) and net (excl. VAT). Net relevant for\n# VAT-liable personas to compute deductible input tax.\n# ----------------------------------------------------------------------------\npricing:\n  currency: EUR\n  base_per_year:\n    gross: 0.00\n    net:   0.00\n  # For utilities — kWh-based pricing:\n  energy_ct_per_kwh:\n    ht: { gross: 0.00, net: 0.00 }           # peak / day rate\n    nt: { gross: 0.00, net: 0.00 }           # off-peak / night rate; same as HT if no off-peak\n  # For flat monthly contracts (telco, SaaS):\n  # monthly_fee:\n  #   gross: 0.00\n  #   net:   0.00\n  options:\n    - example-option-name                    # free-form strings or {name, cost, ...} objects\n\n# Cloud costs (optional): spread this contract evenly over the days on the\n# cockpit's overview page (monthly_fee, else base_per_year / 12). Use it for a\n# flat plan with no daily cost API, e.g. a Cloudflare plan. docs/cloud-costs.md\n# costs:\n#   enabled: true\n#   budget_month: 25               # optional, in pricing.currency\n\n# ----------------------------------------------------------------------------\n# Payment\n# ----------------------------------------------------------------------------\npayment:\n  method: sepa-direct-debit                  # sepa-direct-debit | bank-transfer | credit-card | paypal\n  iban_used: \"DE.. .... .... .... .... ..\"\n  billing_cycle: yearly                      # monthly | quarterly | yearly\n\n# ----------------------------------------------------------------------------\n# Cost allocation across personas\n#\n# When the same contract serves multiple personas (private + business), this\n# block records the default split. Shares should sum to ~1.0. Document the\n# basis — tax audits and persona refactors both rely on this audit trail.\n# ----------------------------------------------------------------------------\ncost_allocation:\n  - persona: example-private-persona\n    share_default: 1.00\n    basis: \"Pure private use; no business share\"\n  # Multi-persona example:\n  # - persona: example-business-persona\n  #   share_default: 0.30\n  #   basis: \"Estimated business share — 30% of usage attributed to client work\"\n  #   notes:  \"Refine after first full-year measurement\"\n\n# ----------------------------------------------------------------------------\n# Source documents (PDF invoices, price-letters, portal snapshots)\n# ----------------------------------------------------------------------------\nsources:\n  - path: \"${onedrive_root}/path/to/contract.pdf\"\n    kind: contract\n    date: 2020-01-01\n    description: \"Original contract\"\n  - path: \"${onedrive_root}/path/to/price-letter-2025.pdf\"\n    kind: price-letter\n    date: 2025-01-01\n    description: \"Annual price adjustment notice\"\n\n# ----------------------------------------------------------------------------\n# Free-form notes — comparison decisions, anomalies, history\n# ----------------------------------------------------------------------------\nnotes: |\n  Example contract. Document here:\n    - Why we chose this provider/tariff\n    - What we compared against\n    - Known peculiarities (auto-renewal traps, hidden fees, expired discounts)\n    - History of rate changes",
   "links": []
  },
  {
   "path": "identity/designs/_template.md",
   "src": "identity/designs/_template.md",
   "family": "identity/designs/",
   "tier": "core",
   "text": "---\n# Copy to identity/designs/<id>.md. The file name is the id that a context or\n# persona names with `design_ref:` and a theme with `branding.design:`.\n# Same format as the root DESIGN.md (Google Labs DESIGN.md, alpha), plus\n# `scope`, `use_for` and `source`. For the full set of sections and tokens,\n# copy the root DESIGN.md and change its values. Schema: ./_schema.yaml.\nversion: alpha\nscope: user                  # user | personal | org (never core); `org` reaches every member Bridge through the org overlay\nname: example-org\ndescription: One line on the brand's voice.\nuse_for: [mail, html, slides]   # mail, pdf, html, slides, dashboard, certificate, video, site, cockpit\nsource:                      # where the truth lives; this file mirrors it (optional)\n  repo: example-org/website\n  manifest: DESIGN.md\n  implementation: src/styles/brand.css\n  taken_at: \"0000000\"        # the commit this copy was taken from, quoted\n\ncolors:\n  primary: \"#1F2937\"           # headlines, primary buttons\n  secondary: \"#6B7280\"         # captions, metadata\n  accent: \"#2563EB\"            # links, highlights\n  surface: \"#FFFFFF\"           # page background\n  surface-muted: \"#F3F4F6\"     # chips, inline code\n  on-surface: \"#374151\"        # body copy\n  on-surface-muted: \"#6B7280\"  # secondary body\n  on-primary: \"#FFFFFF\"        # text on primary\n  border: \"#E5E7EB\"            # hairlines\n  # dark mode: either `dark-*` keys here, or a `colorsDark:` block with the same keys\n\ntypography:\n  h1:\n    fontFamily: Inter\n    fontSize: 40px\n    fontWeight: 600\n  body-md:\n    fontFamily: Inter\n    fontSize: 16px\n    fontWeight: 400\n\nrounded:\n  md: 8px\n\nspacing:\n  md: 16px\n---\n\n## Overview\n\nWhat the brand should feel like, in a few sentences.\n\n## Colors\n\nWhat each colour is for, and where it must not be used.\n\n## Typography\n\n## Layout\n\n## Elevation & Depth\n\n## Shapes\n\n## Components\n\n## Do's and Don'ts",
   "links": []
  },
  {
   "path": "identity/mail-footers/_template.yaml",
   "src": "identity/mail-footers/_template.yaml",
   "family": "identity/mail-footers/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n#\n# Mail footer: who wrote the mail and how to reach them.\n#\n# Copy to identity/mail-footers/<id>.yaml on your user/* branch. Keep as many\n# as you need: a full one for first contact, a compact one for replies, one per\n# company you write for. A profile in workflow/mail-profiles/ picks one; so can\n# `mail-draft compose --footer <id>`.\n#\n#   skills/mail-draft/mail-draft.sh list                  # footers and profiles\n#   skills/mail-draft/mail-draft.sh signature <id>        # preview, or paste into a client\n#   skills/mail-draft/mail-draft.sh validate              # check every file\n#\n# Every field is optional. Name, email and phone come from the persona when\n# left out here. No images: text renders everywhere, images do not.\n\nschema_version: 1\nscope: user                  # a footer holds contact data: never core\nid: contact\ntitle: \"Full footer for first contact\"\npersona_ref: alex            # identity/personas/alex.yaml\nstyle: card                  # card | compact | minimal | text\nlanguage: en\n\nrole: \"Independent consultant\"\norg: \"Example Studio\"\nwebsite: \"https://example.com\"\n# name / email / phone: from the persona unless set here\n# sender: alex@example.com   # From address where the client allows setting it\n\nwordmark: {top: \"EX\", bottom: \"STUDIO\"}\n\nlinks:\n  - {badge: \"in\", label: \"LinkedIn\", url: \"https://www.linkedin.com/in/example\", color: \"#0A66C2\"}\n  - {badge: \"@\", label: \"Write me\", url: \"mailto:alex@example.com\", color: primary}\n\n# cards:                     # two per row, wide: true takes a row\n#   - kicker: \"Portfolio\"\n#     title: \"Recent work\"\n#     text: \"Three projects from this year.\"\n#     url: \"https://example.com/work{visitor_query}\"\n\n# cta: {label: \"Book a call\", url: \"https://example.com/book\"}\n\n# notice:                    # hidden outside its window\n#   text: \"Away from 1 to 14 August, replies after that.\"\n#   from: 2026-07-25\n#   until: 2026-08-14\n\ntagline:\n  lead: \"Currently working on:\"\n  name: \"a small open tool\"\n  text: \"that keeps notes and code together.\"\n  url: \"https://example.com/tool\"\n\nlegal:\n  - \"Example Studio · 1 Example Street, 12345 Example City · VAT ID: XX000000000\"\n\n# visitor_params: {name: for}          # {visitor_query} -> ?for=<first name>\n\n# variants:                  # picked by the recipient's language; only what changes\n#   de:\n#     role: \"<role, written in German>\"\n#     tagline: {lead: \"<...>\", text: \"<...>\", url: \"https://example.com/de/tool\"}",
   "links": []
  },
  {
   "path": "identity/mandants/_template.yaml",
   "src": "identity/mandants/_template.yaml",
   "family": "identity/mandants/",
   "tier": "core",
   "text": "# Mandant Template — CORE (default/core branch)\n#\n# A mandant is a group of related people who receive scheduled messages.\n# Copy this template as `mandants/<id>.yaml` on your user/* branch and\n# fill in real contacts. The bridge-deck daemon reads every\n# `mandants/*.yaml` file (ignoring files prefixed with `_`) via\n# `collector-mandants` and surfaces them on the Mandants + Calendar tabs.\n#\n# Schema contract: bridge-deck `packages/shared/src/mandant.ts`\n# Full docs: docs/mandants.md\n#\n# Supported types and their UI icons:\n#   company    🏢   Business entity (your org, client companies)\n#   household  👨‍👩‍👧   People living in one place\n#   family     👪   Extended family (partner, siblings, parents)\n#   friends    🤝   Personal friends\n#   colleagues 💼   External work contacts\n#   individual 👤   Single contact not in any group\n#\n# The same person CAN appear in multiple mandants — this is normal\n# and expected. Example: \"Sam\" is both in \"team\" (developer, email)\n# and in \"family\" (brother, iMessage). Calendar entries reference a\n# specific mandant/person pair.\n\n# yaml-language-server: $schema=./_schema.yaml\nschema_version: 1\nscope: user                 # REQUIRED — Promote-routing for THIS mandant:\n                            #   core -> public OSS upstream; org -> org-internal upstream\n                            #   user/private → stays local. Personal mandant = user,\n                            #   customer/team mandant = bks. Mandants carry PII → never core.\nid: example-team\ntype: company\ndisplay_name: \"My Team\"\n\n# Optional: link to a Bridge context bundle (contexts/<name>/).\n# context_ref: my-project\n\ndefault_channel: email\n\npersons:\n  - id: lead\n    display_name: \"Team Lead\"\n    role: \"Lead\"\n    channels:\n      email: \"lead@example.com\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: summary         # minimal | summary | full\n      preferred_time_of_day: morning # morning | midday | evening | night\n      quiet_hours: [22, 7]          # no messages between 22:00 and 07:00\n\n  - id: developer\n    display_name: \"Developer\"\n    role: \"Developer\"\n    channels:\n      email: \"dev@example.com\"\n      signal: \"+49...\"\n    defaults:\n      language: en\n      timezone: Europe/Berlin\n      detail_level: full\n\n# Optional: named parts of the mandant, as person ids. `mandant:example-team#leads`\n# addresses only these (skills/mail-draft); `mandant:example-team` still reaches everyone.\ngroups:\n  leads: [lead]\n\nnotes: |\n  Example mandant. Replace with your actual team, family, or contacts.\n  The `defaults:` block is a hint for the intent-parser (Haiku) when\n  creating new calendar entries — the fire-loop itself only reads\n  `calendar/entries.yaml`, not mandant defaults.",
   "links": []
  },
  {
   "path": "identity/personas/_template.yaml",
   "src": "identity/personas/_template.yaml",
   "family": "identity/personas/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Persona Template — CORE (default/core branch)\n#\n# A persona represents an IDENTITY THE USER HOLDS. Unlike mandants\n# (which are recipient groups for outgoing messages — see mandants/),\n# a persona is \"which hat am I wearing right now\" — freelancer,\n# company director, private person, client-PO, etc.\n#\n# A persona carries:\n#   - Legal/tax data (tax ID, tax office, VAT ID)\n#   - Signature text for outgoing correspondence\n#   - Destination paths for document filing\n#   - Vehicle classification for expense filing\n#   - Link back to mandants if the persona also appears as a recipient\n#\n# Copy this template as `personas/<id>.yaml` on your user/* branch\n# and fill in real data. The file is USER layer — it contains personal\n# data and must not be on the default/core branch.\n#\n# Enforcement:\n#   - `.gitignore` excludes `personas/*.yaml` (this template and\n#     `personas/examples/*` are the only exceptions)\n#   - `.github/workflows/validate.yml` fails the build on the default/core\n#     branch if any non-template persona file is present\n#   - `rules/operations.md` lists `personas/*.yaml` in the blocklist\n#\n# === Referencing a persona ===\n#\n# Contexts (contexts/<name>/context.yaml):\n#   persona_ref: <persona-id>\n#\n# Standing orders (protocols/standing-orders/<name>.md frontmatter):\n#   persona_ref: <persona-id>\n#   scope: per-context\n#\n# Protocols read persona_ref from the active context at runtime and\n# use it to resolve destination paths + routing rules.\n#\n# === Schema ===\n#\n# type: individual | company\n#   individual  👤  A natural person identity (freelancer, private citizen)\n#   company     🏢  A legal entity the user represents (company director, officer)\n#\n# role: self (required)\n#   Marks this file as a persona (self-identity) and not a mandant\n#   (recipient group). The role field is what distinguishes personas\n#   from mandants at schema level — bridge-deck collectors ignore\n#   files with role: self when building addressbook views.\n#\n# See docs/personas.md for the full explanation and docs/mandants.md\n# for how personas relate to mandants.\n\nschema_version: 1\nid: example-persona                        # unique slug, matches filename without .yaml\ntype: individual                           # individual | company\nrole: self                                 # always \"self\" for personas\nscope: user                                # REQUIRED — a persona is an identity you hold;\n                                           # always user/private, never promoted upstream.\ndisplay_name: \"Example Persona\"\n\n# Optional — if this persona also appears as a recipient in a mandant\n# (e.g. you as CEO appear in the team addressbook), link back here:\n# mandant_refs:\n#   - example-team\n\n# Primary person(s) the persona represents. For type:individual this\n# is typically one entry. For type:company it can be multiple (managing\n# director + authorised signatory + etc.), but usually still one.\npersons:\n  - id: primary\n    display_name: \"Alex Example\"\n    channels:\n      email: \"alex@example.com\"\n      phone: \"+49...\"\n    # Postal address — used in outgoing correspondence + invoice headers\n    address:\n      street: \"Example Street 1\"\n      zip: \"12345\"\n      city: \"Example City\"\n      country: \"Example Country\"\n\n# ---------------------------------------------------------------------\n# Tax data — consumed by document-intake + invoice-generation workflows\n# Field names are locale-neutral. Map to your jurisdiction:\n#   tax_id     = tax number (DE), SSN (US), NINO (UK), NIF (FR/ES), ...\n#   tax_office = Finanzamt (DE), IRS district (US), HMRC office (UK), ...\n#   vat_id     = VAT-ID (DE), EIN (US), VAT reg no (UK), ...\n# ---------------------------------------------------------------------\ntax:\n  tax_id: \"XX/XXX/XXXXX\"                   # Format depends on jurisdiction\n  tax_office: \"Example City\"\n  vat_id: \"DE123456789\"                    # Optional — only if VAT-liable\n  tax_advisor:                             # Optional block\n    name: \"Example Tax Advisors\"\n    location: \"Example City\"\n    contact: \"mailto:advisor@example.com\"\n    billing_agent: \"Optional third-party billing agent\"\n  vehicle:                                 # Optional — for vehicle-expense classification\n    plate: \"EX-000\"\n    classification: \"business\"             # private | business\n\n# ---------------------------------------------------------------------\n# Destination paths — where documents filed under this persona land.\n# Variables ${onedrive_root} + ${projects_root} + ${home} resolve from\n# bridge-config.yaml identity.* block.\n#\n# These keys are referenced by name from routing rules in\n# workflow/contexts/<id>.yaml (e.g. workflow/contexts/doc-system.yaml):\n#   route: { persona: freelancer, target: freelancer_open }\n# Customize keys and paths freely — the doc-intake protocol passes\n# them through without interpretation.\n# ---------------------------------------------------------------------\ndestinations:\n  open: \"${onedrive_root}/path/to/open\"\n  submitted: \"${onedrive_root}/path/to/submitted\"\n  # Add as many keys as your routing rules need:\n  # freelancer_open: \"${onedrive_root}/...\"\n  # private_open: \"${onedrive_root}/...\"\n  # company_invoices: \"${onedrive_root}/...\"\n\n# ---------------------------------------------------------------------\n# Signature used for outgoing correspondence.\n# Plain fallback under a mail when no footer is chosen (skills/mail-draft);\n# structured footers live in identity/mail-footers/ and point here with persona_ref.\n# ---------------------------------------------------------------------\nsignature: |\n  Alex Example\n  Freelance Consultant\n  alex@example.com\n  +49 ...\n\n# ---------------------------------------------------------------------\n# Optional: the design of everything sent under this identity, an id\n# under identity/designs/ (mail-draft dresses a mail with it). Unset,\n# the theme's design and then the root DESIGN.md apply.\n# `design_ref: default` opts out: the root DESIGN.md, whatever the theme says\n# (work under this identity that has nothing to do with the theme's brand).\n# ---------------------------------------------------------------------\n# design_ref: example-org\n\n# ---------------------------------------------------------------------\n# Free-text notes. Useful for documenting legal context, who this\n# persona represents in which situations, or edge cases the routing\n# rules cannot capture.\n# ---------------------------------------------------------------------\nnotes: |\n  Example persona. Replace with real data on your user/* branch.\n\n  When to create separate personas:\n    - You file taxes as multiple legal entities (freelancer + company)\n    - You need distinct signatures or email footers per hat\n    - Documents must route to different folder hierarchies\n    - You want destination paths tracked independently\n\n  When ONE persona is enough:\n    - Sole proprietor with one tax context\n    - Personal-use-only (no legal entity separation)",
   "links": []
  },
  {
   "path": "identity/vehicles/_template.yaml",
   "src": "identity/vehicles/_template.yaml",
   "family": "identity/vehicles/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Vehicle Template — CORE\n#\n# A vehicle the user owns or leases, together with the tax classification that\n# decides which persona bears it — and, more importantly, POINTERS to\n# everything the vehicle generates.\n#\n# Why vehicles live here (identity/vehicles/, not infra/ or workflow/):\n#   - A vehicle is an owned asset attached to a tax entity. \"Who am I\" includes\n#     \"what do I own and which persona carries it\" — the same identity-cluster\n#     semantic as personas (self), accounts (cloud identities) and contracts\n#     (obligations).\n#   - It is not infra: infra answers \"where does what run, how do I reach it\".\n#     The wallbox IS infra (infra/remotes/) — the car is not.\n#\n# === What this file is for ===\n#\n# It is an ENTRY POINT, not a warehouse. A vehicle scatters its traces across\n# personas, contracts, remotes, tasks and the document archive. Do not copy\n# those contents here — name their location in `refs:` and `archive:` so the\n# next reader finds them in one hop instead of remembering five paths.\n#\n# Copy this template as `vehicles/<plate-slug>.yaml` on your user/* branch\n# (e.g. `ab-cd-1234.yaml`). Filename = simple slug WITHOUT type-prefix.\n#\n# === Companion docs ===\n#\n# `<id>.README.md` next to the YAML for:\n#   - Purchase / lease decision history\n#   - Cost-allocation reasoning when a vehicle is mixed-use\n#   - Service history worth remembering\n#\n# === Schema reference ===\n#\n# Required: schema_version, id, plate, persona, classification\n# See _schema.yaml for the full property list.\n\nschema_version: 1\nscope: personal                      # NEVER core — plate, VIN and tax data are PII\nid: ab-cd-1234                       # filename slug, conventionally the plate\n\nplate: \"AB CD 1234 E\"\n# Every spelling a counterparty actually uses. Document routing matches on\n# these — a missing variant fails silently, so add one whenever you meet it.\nplate_variants: [\"AB-CD 1234\", \"ABCD1234E\", \"AB CD1234\"]\n\nvin: \"WVWZZZ000Z000000\"\nmake_model: \"Example Motors Model X\"\ndrivetrain: bev                      # bev | phev | hybrid | petrol | diesel | other\n\npersona: example-persona             # slug in identity/personas/ — bears the tax consequences\nclassification: business             # business | private | mixed\n\nfirst_registration: 2025-01-01\nacquired: 2025-01-01\n\n# Customer number at the manufacturer / charging provider. Needed because\n# charging invoices are typically a PULL channel: they sit in the provider's\n# account portal and never arrive by mail.\nsupplier_customer_no: \"0000000000\"\n\n# ----------------------------------------------------------------------------\n# Tax — the facts that recur yearly and are easy to misremember.\n# ----------------------------------------------------------------------------\ntax:\n  vehicle_tax: \"exempt until 2035 (statutory EV exemption) — no recurring receipt expected\"\n  logbook_required: true\n  private_share_method: logbook      # logbook | flat-rate | none\n\n# ----------------------------------------------------------------------------\n# refs — repo-relative pointers. This is the anti-scatter mechanism.\n# ----------------------------------------------------------------------------\nrefs:\n  telemetry: work/streams/example-vehicle-telemetry/\n  receipts:  work/streams/example-tax-filing/vehicle-receipts.md\n  logbook:   work/tasks/example-logbook-2026/\n  device:    infra/remotes/example-wallbox.yaml\n  energy:    identity/contracts/example-provider-electricity.yaml\n\n# ----------------------------------------------------------------------------\n# archive — paths in the document archive, outside the repo.\n# Relative to the document root configured in bridge-config.yaml.\n# ----------------------------------------------------------------------------\narchive:\n  vehicle:      \"2_AREAS/Example.Persona/Vehicle/\"\n  registration: \"2_AREAS/Example.Persona/Vehicle-Registration/\"\n  insurance:    \"2_AREAS/Insurance/Vehicle/\"\n\nnotes: |\n  Anything load-bearing that has no field yet. Keep it short — if a note\n  recurs across vehicles, it wants to become a field in _schema.yaml.",
   "links": []
  },
  {
   "path": "infra/a2a-brokers/_template.yaml",
   "src": "infra/a2a-brokers/_template.yaml",
   "family": "infra/a2a-brokers/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# A2A broker: a relay this Bridge reaches peers through (docs/a2a-brokers.md).\n# Copy to infra/a2a-brokers/<name>.yaml. A peer you reach directly belongs in\n# infra/a2a-peers/ instead.\n#\n# The credentials are secret REFERENCES, never values (rules/secret-placement.md).\n# The client resolves them through skills/secrets `run`, so a value never reaches a\n# command line, a log or the session.\nname: example-broker             # slug, must equal the filename\nscope: user                      # user for your own; org when an overlay ships the file\nsummary: \"<one line: whose broker this is and what it is for>\"\nurl: \"https://a2a.example.org\"   # the broker's origin, no path\nclient: skills/example-a2a/scripts/example_broker.py   # speaks the broker: <client> --broker <name> peers|card|ask|get\nbridge: example-bridge           # this Bridge's own name at the broker (an org-shared entry leaves it out)\nenvironment: prod                # prod | test | dev, shown beside each peer\ncredentials:                     # references only; the client says which keys it reads\n  client_id: \"keychain://example-a2a/example-bridge-client-id\"\n  client_secret: \"keychain://example-a2a/example-bridge-client-secret\"\npeers:                           # whom you may ask there: a name, or {id, summary} to label it\n  - {id: example-peer, summary: \"<whose bridge, what for>\"}\nnetwork: public                  # tailnet | public, informational\nowner: \"<person or team that runs the broker>\"",
   "links": []
  },
  {
   "path": "infra/a2a-peers/_template.yaml",
   "src": "infra/a2a-peers/_template.yaml",
   "family": "infra/a2a-peers/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# A2A peer: another Bridge (or any A2A agent) this Bridge may ask.\n# Copy to infra/a2a-peers/<name>.yaml. Used by skills/a2a (`a2a.sh ask <name> ...`).\n#\n# The token is a secret REFERENCE, never a value (rules/secret-placement.md). The\n# a2a skill resolves it through skills/secrets `run`, so it never reaches a\n# command line, a log or the session.\nname: example-peer               # slug, must equal the filename\nscope: user                      # user for your own peers; org when an overlay ships the file\nsummary: \"<one line: whose Bridge this is and what you may ask it>\"\ncard_url: \"https://<host>/.well-known/agent-card.json\"\nauth: bearer                     # none | bearer\ncredential_ref: \"keychain://<service-name>\"   # required with auth: bearer\nnetwork: tailnet                 # tailnet | public, informational: how the endpoint is reached\nowner: \"<person or team>\"\n# own: true                      # the agent is yours: listed with your Bridges, not with the others'\n# environment: test              # prod | test | dev, shown beside the peer\n# also: [team/<id>]              # other routes to the same Bridge: <broker>/<id> or direct/<peer file>",
   "links": []
  },
  {
   "path": "infra/backups/_template.yaml",
   "src": "infra/backups/_template.yaml",
   "family": "infra/backups/",
   "tier": "core",
   "text": "---\n# Backup topology — template\n#\n# Three concepts:\n#   sources    — what gets backed up (paths, sensitivity, size hint)\n#   targets    — where (external drive / NAS / cloud) with capabilities\n#   pipelines  — how connected (source × target × tool × schedule)\n#\n# A backup skill you supply reads this file and executes.\n# Maintained by hand. Not written automatically by the Bridge.\n#\n# Variable interpolation (from bridge-config.yaml.identity):\n#   ${home}, ${onedrive_root}, ${projects_root}, ...\n---\nschema_version: 1\n\n# Global defaults for all pipelines\ndefaults:\n  log_dir: /tmp/bridge-backup-logs\n  notify_on_failure: true\n\n# What gets backed up\nsources:\n  example-source:\n    description: \"Plain-text description\"\n    path: \"${home}/Some/Path\"\n    kind: directory                 # directory | file | cloud-remote\n    sensitivity: clear              # clear | encrypted-required\n    size_hint: \"~10GB\"              # purely informational\n    excludes: []                    # rclone --exclude / restic --exclude patterns\n    notes: |\n      Optional context for why / since when.\n\n# Where it goes\ntargets:\n  example-target:\n    description: \"Plain-text description\"\n    type: external-drive            # external-drive | nas | cloud | time-machine\n    mount: /Volumes/Example         # for local volumes\n    # remote_ref: ds                # for NAS, references remotes/<name>.yaml\n    # rclone_remote: onedrive       # for cloud, references rclone listremotes\n    capabilities: [rclone-sync]     # rclone-sync | rclone-copy | restic-repo | time-machine\n    enabled: true\n    notes: |\n      Context.\n\n# How connected (source × target × tool)\npipelines:\n  - id: example-pipeline\n    source: example-source\n    target: example-target\n    tool: rclone-sync               # rclone-sync | rclone-copy | restic-backup | time-machine\n    mode: scheduled                 # continuous | scheduled | on-demand\n    schedule: \"0 23 * * *\"          # cron expression (only with mode: scheduled)\n    enabled: false                  # toggle — newly created pipelines start off\n    options:\n      multi_thread_streams: 8\n      transfers: 4\n    # For restic-backup additionally:\n    # tag: example\n    # retention: { keep_last: 5, keep_weekly: 4, keep_monthly: 6 }\n\n# State (what last ran when) lives in a sidecar file,\n# so that topology.yaml stays clean as pure config in git:\nstate_file: infra/backups/_state.yaml",
   "links": []
  },
  {
   "path": "infra/channels/_template.yaml",
   "src": "infra/channels/_template.yaml",
   "family": "infra/channels/",
   "tier": "core",
   "text": "# Channel Definition\n# Copy to channels/{name}.yaml and customize.\n\n# yaml-language-server: $schema=./_schema.yaml\nschema_version: 1\nscope: user              # REQUIRED — a channel is local transport config;\n                         # always user/private, never promoted upstream.\nname: my-channel\ndisplay_name: \"My Channel\"\ntype: bot              # plugin | collector | bot | api | bridge\n\nimplementation:\n  # skill: skill-name           # Claude skill for this channel\n  # plugin: plugin@publisher    # Claude Code plugin\n  # mcp: mcp-server-name        # MCP server\n\nruntime:\n  remote: local              # hostname from remotes/ or \"local\"\n  mode: on-demand            # tmux | launchd | on-demand\n  # service: service-slug    # from remotes/{host}.yaml\n  # session: session-name    # for tmux mode\n  # start_command: \"\"        # for on-demand mode\n\naccess:\n  policy: disabled           # allowlist | pairing | disabled\n  # self: \"your@address.com\"\n  # contacts:\n  #   - name: \"Contact Name\"\n  #     handle: \"email@example.com\"\n  # groups:\n  #   - name: \"Group Name\"\n  #     id: \"group-id\"\n\ncheckin:\n  enabled: false\n  # stream: D\n  # priority: 20\n\nbehavior:\n  auto_response: false\n  signature: true\n  business_hours_only: false\n\n# Truth probe — `/channel health` runs this over SSH to verify reality.\n# See rules/deploy-reconciliation.md.\nverify:\n  # Presence check. Leave empty to derive from runtime.mode + runtime.service:\n  #   launchd → \"launchctl list | grep {label}\"\n  #   systemd → \"systemctl --user is-active {label}\"\n  #   tmux    → \"tmux has-session -t {session} 2>/dev/null\"\n  # Set explicitly only for non-standard checks.\n  service_check: \"\"\n\n  # Optional — for output-producing pipelines. Omit for receive-only channels.\n  # artifact_probe:\n  #   path: \"~/relative/output/**/*.ext\"\n  #   within_minutes: 60\n  #   expected_after: \"human-readable trigger description\"\n\nstatus: pending              # pending | active | paused | disabled — see rules/deploy-reconciliation.md\n# Flip to `active` only after verify passes on the remote. Never use\n# half-way markers like `deployed-pending-bootstrap` as resting state.",
   "links": []
  },
  {
   "path": "infra/data-rooms/_template.yaml",
   "src": "infra/data-rooms/_template.yaml",
   "family": "infra/data-rooms/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Data room: a web address where documents are kept for a circle of people, behind\n# its own sign-in (docs/data-rooms.md). Copy to infra/data-rooms/<name>.yaml.\n#\n# Never here: members, their mail addresses, credentials, a share link. In an entry an\n# overlay ships, everyone in the team reads the title and the address.\nname: example-room               # slug, must equal the filename\nscope: user                      # user for your own; org when an overlay ships the file\ntitle: Example room              # the name on the tile\nsummary: \"<one line: what is in it>\"\nurl: \"https://data.example.org\"  # https, no query and no fragment\naudience: team                   # team | customer | project | partner | household | owner\nsign_in: [sso, mail-code]        # sso | mail-code | password | passkey\nstatus: active                   # active | planned | retired\n# skill: example-artifacts       # the skill that writes into it\n# items:                         # what is open in it, shown in the cockpit (docs/data-rooms.md)\n#   api: \"https://data.example.org/v1\"\n#   auth: \"keychain://example-room\"   # a word the skill knows or a reference, never the secret\n# account_ref: example-cloud     # a slug of identity/accounts/\n# repo: example-org/example-data # the repository that deploys it",
   "links": []
  },
  {
   "path": "infra/instances/_template.yaml",
   "src": "infra/instances/_template.yaml",
   "family": "infra/instances/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Bridge Instance Definition\n# Register ANOTHER Bridge this hub should be aware of.\n# Copy to instances/{slug}.yaml and customize.\n#\n# AWARENESS + NAVIGATION ONLY: registering an instance does NOT authorise\n# reaching into it. When the user names it, answer from this entry and open a\n# session at its path to work in it. Read its files from here only when\n# access.mode says read-only-from-here (or a workspace binds it); NEVER\n# modify, push, pull or cross-log it from here.\n\nname: my-other-bridge\nscope: user                  # REQUIRED — a real instance names a repo/customer → always user/private, never promoted\npurpose: \"<one line — what this Bridge is for>\"\n\nrelationship: sibling        # self | sibling | upstream | downstream\n\nlocation:\n  path: ~/work/<org>/<repo>\n  working_branch: user/<name>\n  repo: \"\"                   # <org>/<repo> if it has a remote\n  # host: my-server          # infra/remotes/ slug if it runs on another machine\n\ndata_policy: local-only      # local-only | private-tracked | public\npush_policy: never           # never | user-branch | upstream\nfeature_flow: inbound        # none | inbound | outbound | bidirectional\n\n# Org overlays this instance subscribes to (overlay.name slugs). The\n# materialize: routing lives in bridge-config.yaml.upstreams; this only\n# records WHICH apply. Omit or [] = overlay-incapable. See docs/org-overlays.md.\n# subscribes_overlays: [example-org]\n\n# Where it pulls CORE from (if any). Routing SoT stays in bridge-config.upstreams.\n# upstream: { repo: bks-lab/open-bridge, branch: main, status: ok }\n# promote_config_ref: \"bridge-config.yaml.upstreams[open-bridge]\"   # for relationship=upstream\n\nsurface:\n  skills: []                 # instance-specific skills (read-only awareness)\n  contexts: []\n  notes: \"\"\n\naccess:\n  mode: operate-own-session  # read-only-from-here | operate-own-session\n  how: \"cd <path> && claude\"\n\n# The A2A routes to it, preferred one first: <broker>/<id> or direct/<peer file>.\n# Lets you ASK its agent a question; no licence to read its files.\n# a2a: [direct/my-other-bridge]\n\nstatus: active               # active | dormant | archived | unknown\nnotes: \"\"",
   "links": []
  },
  {
   "path": "infra/object-stores/_template.yaml",
   "src": "infra/object-stores/_template.yaml",
   "family": "infra/object-stores/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Object Store Declaration\n# Copy to infra/object-stores/{slug}.yaml, one file per store.\n#\n# A store is WHERE content that is not configuration lives: a directory on one\n# machine, a bucket on a self-hosted S3 compatible service. An entry elsewhere\n# in the tree points at one object with object://<store>/<key>; this file says\n# where that store is, who reaches it from where, and which KIND of content\n# belongs in it. The decision behind it: docs/object-store.md.\n#\n# Git holds what is read as text, diffed and reviewed. A store holds what is\n# read whole and moved as bytes: recordings, filed documents, exports,\n# deliverables that carry personal data.\n#\n# NEVER a key, token or connection string in this file. It carries locators,\n# paths and policy. Credentials are references into a secret store.\n\nname: laptop-recordings        # slug, matches the filename\nscope: user                    # REQUIRED: org | user | private. A store names a machine\n                               # or a bucket, so it never ships to every instance.\nbackend: local                 # local | s3\nsummary: \"Recordings on this laptop until they have a shared home\"\n\n# Which references this store answers. The <store> segment of\n# object://<store>/<key> is matched against this list; across all declarations\n# the most specific address wins: an exact name, then the longest prefix, then *.\naddresses: [laptop-recordings]\n\n# Where the store physically is. One set of keys per backend.\n# local: absolute or starting with ~, never relative. The directory has to\n# exist, and has to be marked once with `object-store.sh init <store>` while it\n# is really there: the empty mount point of an unmounted volume is not a store.\nlocation:\n  path: \"~/object-stores/recordings\"               # local\n  # endpoint: \"https://objects.example.org\"        # s3, scheme included\n  # bucket: recordings                             # s3\n  # region: eu-central-1                           # s3, default us-east-1\n  # prefix: \"instances/<instance>\"                 # s3, one prefix per instance or customer\n\n# How the store is opened. References into a secret store, resolved through\n# the secrets skill, never values. Required for s3, and a local store needs\n# none. A caller may instead hand the pair over per store through the\n# environment, OBJECT_STORE_<NAME>_ACCESS_KEY_ID and _SECRET_ACCESS_KEY, which\n# is what `secrets run --env` does.\n# credentials:\n#   access_key_ref: \"keychain://org-objects/access-key\"\n#   secret_key_ref: \"keychain://org-objects/secret-key\"\n\n# Where the store is expected to be reachable. The resolver measures\n# reachability live; this only explains a miss.\nreachable_from:\n  machines: []                 # infra/remotes slugs; empty = this machine only\n  contexts: [interactive]      # interactive | launchd-gui | ssh | ci | any\n\n# The placement policy. Which classes of content belong here, and how their\n# keys are named. See _schema.yaml for the closed list of classes.\nholds:\n  - class: recording\n    naming: \"<yyyy-mm>/<slug>.<ext>\"\n\n# What this store is not, said out loud. A store may have poor properties; it\n# may not hide them. A directory on one laptop is not replicated.\nreplicated: false\nrecovery:\n  backed_up: false\n  offsite: false\n  break_glass: \"\"\n  note: \"Until this has a shared store, the laptop disk is the only copy.\"",
   "links": []
  },
  {
   "path": "infra/remotes/_template.yaml",
   "src": "infra/remotes/_template.yaml",
   "family": "infra/remotes/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Remote Machine Definition\n# Remote machine configuration.\n# Copy to remotes/{hostname}.yaml and customize.\n# Optional setup notes: remotes/{hostname}-setup.md\n\nname: my-server\nscope: user              # REQUIRED — a remote is local hardware/network inventory;\n                         # always user/private, never promoted upstream.\ntype: linux              # macos | linux | windows\nos: \"Ubuntu 24.04\"\ndefault_target: false    # true = implicit target for \"my PC\" when no machine is\n                         # named. At most one remote sets it (skills/remote/references/fleet.md).\n\nssh:\n  user: deploy\n  host: my-server.example.com\n  port: 22\n\nnetwork:\n  tailscale_ip: \"\"       # 100.x.y.z (VPN — works from anywhere)\n  hostname: my-server    # mDNS / Tailscale hostname\n  lan_ip: \"\"             # 192.168.x.x (fallback, same network only)\n\n# What can the bridge do on this machine?\ncapabilities:\n  - ssh                  # Required — no SSH, no remote access\n  # - rdp               # Windows Remote Desktop\n  # - services          # Manage services (launchd/systemd/Windows Services)\n  # - docker            # Start/stop containers\n  # - git               # Clone/pull repos\n  # - claude            # Run Claude Code sessions\n  # - arm               # Always on, runs the Bridge's watchers, writes the inbox (docs/always-on-machine.md)\n  # - gpu               # GPU compute available\n  # - boot              # Bootable media (USB toolkits)\n  # - forensics         # Forensic analysis tools\n  # - pentesting        # Penetration testing tools\n\n# Services (only if 'services' in capabilities)\n# `check:` is the truth probe — /remote health runs it over SSH.\n# See rules/deploy-reconciliation.md for the deploy cycle. Never flip a\n# service `status:` to `active` until its `check:` passes on the remote.\nservices: []\n  # - slug: my-service\n  #   label: com.example.my-service   # launchd/systemd unit name\n  #   type: scheduled                 # keepalive | scheduled | oneshot\n  #   schedule: \"*/5 * * * *\"         # cron syntax (for scheduled type)\n  #   check: \"systemctl --user is-active my-service\"   # launchd: \"launchctl list | grep <label>\"\n  #   log: \"/var/log/my-service.log\"\n  #   artifact_probe:                 # optional — for output-producing pipelines\n  #     path: \"~/output/**/*.ext\"\n  #     within_minutes: 60\n  #     expected_after: \"trigger description\"\n  #\n  #   # Optional. Only when the service is deliberately NOT on the machine.\n  #   # `check:` asks the machine whether it runs and the machine always knows;\n  #   # nothing on the machine knows whether an absence was WANTED. This block\n  #   # is that missing half, so an entry kept on purpose stops reading like a\n  #   # forgotten one. Both keys are required: an undated decision is\n  #   # re-litigated by every later reader.\n  #   intentionally_absent:\n  #     since: 2026-06-04\n  #     reason: \"Superseded by the weekly report; kept listed so its absence is not rediscovered as a fault.\"\n\n# docs_ref: \"<org>/<infra-repo> docs/<topic>/README.md\"   # optional: where the human docs\n                         #   for this machine live; this file stays the machine-readable source\n\nstatus: pending          # online | offline | pending",
   "links": []
  },
  {
   "path": "infra/secret-stores/_template.yaml",
   "src": "infra/secret-stores/_template.yaml",
   "family": "infra/secret-stores/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Secret Store Declaration\n# Copy to infra/secret-stores/{slug}.yaml, one file per store.\n#\n# A store is WHERE secrets actually live: a keychain on one machine, a KeePass\n# database on a share, a Key Vault in one subscription. The reference in an\n# account file says which secret; this file says where that store is, who can\n# read it from where, and which KIND of secret belongs in it.\n#\n# The second half is the one that did not exist before. An agent handed a new\n# token used to decide for itself where to put it, and the result was small\n# text files with credentials in working folders on two machines. `holds:` is\n# the declared answer to \"where does this kind of secret go\", so the decision is\n# made once, here, and not per session.\n#\n# NEVER a secret value in this file. It carries locators, paths and policy.\n\nname: login-keychain           # slug, matches the filename\nscope: user                    # REQUIRED — core→open-bridge · org→your overlay · user/private→local.\n                               # A store is machine or tenant inventory: user or private,\n                               # never promoted. The field is a tripwire, not a choice.\nbackend: keychain              # keychain | keepass | azure-keyvault | 1password | vault | file\nsummary: \"The login keychain of this laptop\"\n\n# Which references this store answers. The `<store>` segment of a reference is\n# matched against this list, so `keychain://acme-cloud-agent/agent` is answered\n# by a store that lists `cf-*` or `*`.\n#\n#   keychain://<service>/<account>        → the service\n#   keepass://<db>/<group>/<entry>/<field> → the logical database name\n#   azure-keyvault://<vault>/<secret>     → the vault name\n#   1password://<vault>/<item>/<field>    → the vault name\naddresses: [\"*\"]\n\n# Where the store physically is. One key per backend; leave the others out.\nlocation:\n  keychain_path: \"\"            # empty = the login keychain of the logged-in user\n  # path: \"${onedrive_root}/Secrets/work.kdbx\"     # keepass\n  # vault_url: \"https://example-vault.vault.azure.net/\"   # azure-keyvault\n  # subscription: \"\"                                # azure-keyvault, never the default tenant\n  # account: \"example.1password.com\"                # 1password\n\n# How the store itself is opened, when it needs a credential of its own. This\n# is a REFERENCE, never a value, and it may not point back into this store: a\n# database whose password lives in that database cannot be opened.\nunlock:\n  # password_ref: \"keychain://keepass-work/master\"\n  # key_file: \"~/.config/keepass/work.keyx\"\n  method: session              # session | password-ref | key-file | cli-login | none\n\n# Where a read works. A store is not readable everywhere, and the difference is\n# not a property of the entry: a login keychain answers in a desktop session and\n# refuses over ssh, and a wrapper that could not tell those apart rotated a\n# secret that was never gone.\nreachable_from:\n  machines: []                 # infra/remotes slugs; empty = this machine only\n  contexts: [interactive, launchd-gui]   # interactive | launchd-gui | ssh | ci | any\n\n# The placement policy. Which kinds of secret belong here, and how their entries\n# are named. `where <kind>` reads exactly this.\nholds:\n  - kind: personal-token       # see _schema.yaml for the closed list and what each means\n    naming: \"<provider>-<tenant>-<role>\"\n    note: \"Personal tokens stay personal: the provider's audit log shows the person, not the org.\"\n\n# Rotation and recovery, so a store nobody can restore is visible as such.\nrecovery:\n  backed_up: false\n  offsite: false\n  break_glass: \"\"              # where a human finds a copy in an emergency, as a description\n  note: \"Time Machine to a local volume only. Machine and disk stand on the same desk.\"\n\n# Cross-references (optional)\n# remote_ref: my-server         # infra/remotes slug this store lives on\n# account_ref: my-cloud-tenant # identity/accounts entry that owns the tenant",
   "links": []
  },
  {
   "path": "infra/transcriptions/_template.yaml",
   "src": "infra/transcriptions/_template.yaml",
   "family": "infra/transcriptions/",
   "tier": "core",
   "text": "---\n# yaml-language-server: $schema=./_schema.yaml\n# Transcription topology — template.\n#\n# Declares WHERE the meeting-transcription pipeline runs. Copy this file to\n# infra/transcriptions/topology.yaml and pick a mode. The meeting-transcription\n# skill reads topology.yaml; nothing runs until the skill's pipeline is deployed.\n#\n# Two axes, kept separate:\n#   - PLACEMENT (this file): mode + worker host + local paths.\n#   - CONTENT  (workflow/contexts/<ctx>.yaml -> integrations.transcription):\n#     language / library / output / notify / mic_speaker.\n#\n# Variable interpolation (from bridge-config.yaml.identity): ${home}, ...\n# A leading ~ expands to $HOME.\nschema_version: 1\n\n# THE topology switch: local | remote.  (Env TRANSCRIBE_MODE overrides.)\n#   local  — bridge and worker are the SAME machine. Every op is a local\n#            filesystem cp/mv; no SSH, no Remote Login. NOTE: local mode still\n#            needs the full COMPUTE stack installed on this box (whisper.cpp +\n#            pyannote, an Apple-Silicon GPU, venvs, HF token) — see the skill's\n#            deployment reference. `local` governs transport, not zero-setup.\n#   remote — the pipeline lives on `worker.host`, reached over ssh + rsync.\nmode: local\n\n# Consulted only when mode == remote. Uncomment + fill for a remote worker:\n# worker:\n#   host: my-worker-host              # SSH/Tailscale alias — see infra/remotes/\n#                                     # (env TRANSCRIBE_WORKER overrides this)\n#   launchd_label: com.openbridge.transcribe-worker\n\n# Consulted only when mode == local. ALL keys optional — the defaults below are\n# the worker's own conventions on this box, so a same-machine clone can delete\n# this whole block.\n# local:\n#   transcripts_dir: ~/Transcripts\n#   inbox_dir:       ~/transcribe-inbox\n#   library_dir:     ~/transcribe-pipeline/speaker-library\n#   contexts_dir:    ~/transcribe-pipeline/contexts\n#   launchd_label:   com.openbridge.transcribe-worker   # omit on Linux / no launchd",
   "links": []
  },
  {
   "path": "infra/utilities/_template.yaml",
   "src": "infra/utilities/_template.yaml",
   "family": "infra/utilities/",
   "tier": "core",
   "text": "# Utility definition\n#\n# One supply contract at one location — electricity, gas, water, district\n# heating, internet, waste collection. It holds the master data you need\n# exactly when you do not have it to hand: the meter number while you are\n# standing at the meter, the customer number while you are on the phone, the\n# portal login while you are submitting a reading.\n#\n# Copy to utilities/{slug}.yaml and fill in.\n# Optional operating notes: utilities/{slug}-setup.md\n#\n# WHY infra/ and not workflow/: these are the master data of a physical\n# installation at a site — the same class as infra/remotes/ (machines) and\n# infra/channels/ (transports). The recurring METER-READING appointment belongs\n# in workflow/calendars/ instead and points back here via utility_ref.\n\nname: my-utility\nscope: user              # REQUIRED — a supply contract is private site and\n                         # contract data; never promoted.\ntype: electricity        # electricity | gas | water | district-heating | internet | waste\nstatus: active           # active | terminated | pending\n\n# Where the consumption happens\nlocation:\n  label: \"Flat\"          # free-form, e.g. \"Flat\", \"Office\", \"Holiday home\"\n  address: \"1 Example Street, 12345 Exampletown\"\n\n# Who supplies (the energy retailer — sends the bill)\nsupplier:\n  name: \"Exampletown Municipal Utilities\"\n  customer_number: \"\"    # your customer number with the supplier\n  tariff: \"\"             # tariff name, if relevant\n  monthly_payment: \"\"    # current instalment, e.g. \"120.00 EUR\"\n  billing_month: \"\"      # month of the annual statement, e.g. \"August\"\n\n# Who meters (the metering point operator — requests the reading; often NOT\n# the same company as the supplier, and that is precisely where the confusion\n# starts)\nmetering_operator:\n  name: \"\"\n  customer_number: \"\"    # grid customer number — usually a DIFFERENT number\n  reading_portal: \"\"     # URL of the meter-reading portal\n  portal_user: \"\"\n  portal_password_ref: \"\"  # NEVER the cleartext password here —\n                           # keychain://… / 1password://… / \"see reading card\"\n\n# The meters themselves. Several are possible (e.g. peak/off-peak, power + heat).\nmeters:\n  - number: \"\"           # the COMPLETE meter number — reading cards and\n                         # reminder e-mails routinely redact it (`** 011995`);\n                         # the full number appears on the annual statement.\n                         # That is exactly why this file exists.\n    kind: \"Electricity peak\"   # Electricity peak | Electricity off-peak | Gas | Cold water | …\n    obis: \"\"             # OBIS code, e.g. 1.8.0\n    location_hint: \"\"    # where it sits, e.g. \"Basement, meter cabinet on the left\"\n\n# Grid / market-location identifiers, used when switching supplier and for\n# queries. Names vary by national market — these two are the German ones\n# (Messlokations-ID / Marktlokations-ID); rename or drop them for yours.\nidentifiers:\n  metering_location_id: \"\"\n  market_location_id: \"\"\n\n# Where the documents live (relative to the document root)\ndocuments:\n  invoices: \"\"           # e.g. \"2_AREAS/Home/Utilities\"\n\nnotes: |\n  Free text — quirks, switching history, open disputes.",
   "links": []
  },
  {
   "path": "workflow/ai-services/_template.yaml",
   "src": "workflow/ai-services/_template.yaml",
   "family": "workflow/ai-services/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# One consumer's AI selection. Copy to <id>.yaml; absent files keep Claude.\n# Built-in consumers and the providers each can run: python3 scripts/ai-run.py --list\n# (docs/ai-services.md). A provider a consumer cannot run keeps it off and shows as a gap.\n# Workers opt in with scripts/ai-run.py --service <id>.\nschema_version: 1\nscope: user\nid: example-worker\nprovider: claude              # claude | codex; no automatic fallback\n# Optional model for each provider. Omitted: caller's Claude model / Codex CLI default.\nmodels: {}\n# models:\n#   claude: sonnet\n#   codex: your-model-id",
   "links": []
  },
  {
   "path": "workflow/briefings/_template.yaml",
   "src": "workflow/briefings/_template.yaml",
   "family": "workflow/briefings/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n#\n# Briefing profile: what ONE briefing shows, and from where.\n#\n# Copy to workflow/briefings/<id>.yaml on your user/* branch. Several profiles\n# are fine (a morning one, one per customer, a weekly one). Plain `/briefing`\n# runs the profile marked `default: true`; `/briefing <id>` runs another.\n# Without any profile the Bridge uses a built-in one equal to this template\n# minus the tracker sections it cannot infer (`python3 scripts/briefing.py show`).\n#\n#   python3 scripts/briefing.py list              # the profiles this Bridge knows\n#   python3 scripts/briefing.py collect <id>      # run it (add --json for the agent)\n#   python3 scripts/briefing.py validate          # check every profile\n#\n# Sections run in the order written and render in that order. A section that\n# fails (CLI missing, no token, timeout) shows as an error line; the briefing\n# continues. Model and every provider's query keys: docs/briefings.md.\n\nschema_version: 1\nscope: user\nid: morning\ntitle: \"Morning briefing\"\nfor: your-handle\ndefault: true\noffer_on: [\"good morning\", \"briefing\", \"what's up today\"]\n\n# How the briefing is SHOWN (the sections below say where the data comes from).\n# triage sorts every row by who is on the move and when (do, plan, delegate,\n# waiting), every row numbered and answered with one of four words (do, later,\n# done, obsolete: \"3 later monday\"); `style: sources` (or no view\n# block at all) gives one block per section instead. docs/briefings.md § Views.\nview:\n  style: triage            # sources | triage | brevity | plan; `render --style` for one run\n  max_items: 12            # then \"+N more\" and an explicit end\n  # dayline: true          # the workday as one line: · free, █ busy, ▲ now\n  # buckets:               # order and titles; a bucket left out is hidden and counted\n  #   - {id: do, title: \"Do (you, today)\"}\n  #   - {id: plan}\n  #   - {id: delegate, title: \"I'll do\"}\n  #   - {id: waiting, nudge_after_days: 7}\n  # labels: {end: \"That's all for today.\"}\n  # pages:                 # dashboard tabs beside the briefing; without it, the kind decides\n  #   - {id: github, title: GitHub, sections: [github-mine]}\n  #   - {id: today, title: Today, sections: [calendar, {id: activity, badge: false}]}\n  # page_rest: show        # a section no page names goes to \"More\" (hide: left out)\n  # marks:                 # a label in front of rows that name a word; first match wins\n  #   - {label: ACME, match: [acme, acme-portal], color: magenta}\n# mutes:                   # rows you never want again\n#   - {section: advise, when: {check: quiet}}\n\nsections:\n  # What waits for you: decisions, drafts, findings (scripts/inbox.py).\n  - kind: inbox\n    max: 7\n\n  # The advice checks: quiet tasks, blocked tasks, WIP, calendar collisions.\n  - kind: advise\n\n  # Your own tasks under work/tasks/.\n  - kind: tasks\n    status: [doing, review]\n    # step_headings: [\"<your heading>\"]   # \"next steps\" headings of your own STATUS.md, besides the English ones\n\n  # Issues and PRs assigned to you on GitHub (gh CLI, its own login). `provider: github-work`\n  # merges them with your cards on the boards of github_projects: one row each, with the board's\n  # status, the PRs that close it, your task, and steps that start an agent (docs/briefings.md § GitHub work).\n  - kind: tracker\n    id: github-mine\n    title: \"GitHub\"\n    provider: github\n    query: {assignee: \"@me\", owners: [your-org], kinds: [issues, prs]}\n    max: 10\n    cache_minutes: 5       # GitHub is slow: reuse its answer for five minutes (collect --fresh asks anyway)\n    to_inbox:\n      - when: {state: review, assigned_to_me: true}\n\n  # A Jira project, token through the secrets engine (no value in this file).\n  # - kind: tracker\n  #   id: jira-team\n  #   title: \"Jira\"\n  #   provider: jira\n  #   account_ref: identity/accounts/jira-example.yaml   # base_url + token_ref\n  #   query: {jql: \"assignee = currentUser() AND statusCategory != Done\"}\n  #   to_inbox:\n  #     - when: {state: blocked}\n  #       urgency: now\n\n  - kind: calendar\n    provider: auto          # icalbuddy on macOS when installed, else skipped\n    days: 1\n    # own_calendars: [Work, Personal]   # your own calendars; every other one is information (listed, never a clash)\n    # info_calendars: [Family]   # or name the ones that are others' instead: listed, never a clash or a collision\n\n  - kind: activity\n    days: 7\n  # What moved: commits per repository per day as a sparkline, your own only.\n  # - kind: commits\n  #   days: 7\n  #   author: me\n  # A board's whole picture beside your own cards: add `summary: true` to a\n  # github-board tracker section (one line per board, cards per state).\n\n  # The day's tabs: one per task, grouped into workspaces, opened on your yes\n  # through the configured driver (docs/workplace.md; cmux ships as skills/cmux).\n  # - kind: workplace\n\n  # The daily block: a handful of due and stale points to go through. The cockpit shows it on its tab\n  # Briefing by itself; name it here only to place it yourself (docs/briefings.md § The daily block has the page entry).\n  # - kind: command\n  #   id: daily-block\n  #   title: \"Go through\"\n  #   argv: [\"python3\", \"scripts/daily-block.py\", \"rows\"]\n  #   actions_argv: [\"python3\", \"scripts/daily-block.py\", \"act\", \"{id}\", \"{action}\", \"{text}\"]\n  #   bucket: none\n  #   quick: true\n\n  # Anything else: a program printing a JSON list of normalized items.\n  # - kind: command\n  #   title: \"My source\"\n  #   argv: [\"python3\", \"tools/my-source.py\"]",
   "links": []
  },
  {
   "path": "workflow/calendars/_template.yaml",
   "src": "workflow/calendars/_template.yaml",
   "family": "workflow/calendars/",
   "tier": "core",
   "text": "# Calendar Entry Template — CORE (default/core branch)\n#\n# The calendar system tracks all scheduled outbound actions with their\n# recipients, timing, and origin. The bridge-deck daemon reads these\n# entries via `collector-calendar` and visualises them on the Timeline,\n# Calendar, and Mandants tabs.\n#\n# Copy this template as `workflow/calendars/entries.yaml` on your\n# user/* branch and populate it with your real scheduled jobs. Each\n# entry fires ONCE at `delivery_at` minus `duration_estimate_min`\n# minutes. The fire-loop (`bridge-deck/scripts/calendar-fire-loop.py`) is an optional\n# Bridge-Deck component (not yet public — coming soon), not shipped here;\n# without it, entries are data-only — skills read them, nothing fires\n# automatically.\n#\n# Schema contract: bridge-deck `packages/shared/src/calendar.ts`\n# Full docs: docs/calendar.md\n\n# yaml-language-server: $schema=./_schema.yaml\nschema_version: 1\n\nentries:\n  # ── Example 1: single-recipient, repeating ──────────────────────────\n  - id: example-daily-greeting\n    title: \"Daily Greeting\"\n    owner: your_username\n    recipients:\n      - mandant: team\n        person: colleague\n        channel: email\n        address: \"colleague@example.com\"\n    action:\n      type: wrapper\n      script: \"~/scripts/send-greeting.sh\"\n      timeout_sec: 60\n    delivery_at: \"2026-04-10T08:00:00+02:00\"\n    duration_estimate_min: 2\n    repeat:\n      spec: \"daily 08:00\"\n      rrule: \"FREQ=DAILY;INTERVAL=1;BYHOUR=8;BYMINUTE=0\"\n    origin:\n      source: manual\n      snippet: \"Standard daily greeting\"\n      parsed_at: \"2026-04-09T14:00:00+02:00\"\n    status: queued\n    created_at: \"2026-04-09T14:00:00+02:00\"\n    updated_at: \"2026-04-09T14:00:00+02:00\"\n\n  # ── Example 2: multi-recipient, single-shot ─────────────────────────\n  - id: example-weekly-report\n    title: \"Weekly Team Report\"\n    owner: your_username\n    recipients:\n      - mandant: team\n        person: lead\n        channel: email\n        address: \"lead@example.com\"\n      - mandant: team\n        person: manager\n        channel: email\n        address: \"manager@example.com\"\n    action:\n      type: wrapper\n      script: \"~/scripts/weekly-report.sh\"\n      timeout_sec: 600\n    delivery_at: \"2026-04-14T09:00:00+02:00\"\n    duration_estimate_min: 15\n    origin:\n      source: manual\n      snippet: \"Weekly report to lead + manager\"\n      parsed_at: \"2026-04-09T14:00:00+02:00\"\n    status: queued\n    created_at: \"2026-04-09T14:00:00+02:00\"\n    updated_at: \"2026-04-09T14:00:00+02:00\"\n\n  # ── Example 3: draft from intent-parser, awaiting confirmation ──────\n  - id: example-draft-digest\n    title: \"Daily Digest (pending)\"\n    owner: your_username\n    recipients:\n      - mandant: team\n        person: colleague\n        channel: telegram\n        address: \"@colleague_handle\"\n    action:\n      type: claude-prompt\n      command: \"Generate a short daily digest in German\"\n    delivery_at: \"2026-04-11T09:00:00+02:00\"\n    duration_estimate_min: 3\n    repeat:\n      spec: \"daily 09:00\"\n      rrule: \"FREQ=DAILY;INTERVAL=1;BYHOUR=9;BYMINUTE=0\"\n    origin:\n      source: email\n      snippet: \"schick mir jeden tag um 9 einen digest\"\n      parsed_at: \"2026-04-09T15:00:00+02:00\"\n      parser_model: claude-haiku-4-5\n      confidence: 0.89\n    status: draft          # fire-loop ignores drafts — confirm via reply\n    created_at: \"2026-04-09T15:00:00+02:00\"\n    updated_at: \"2026-04-09T15:00:00+02:00\"",
   "links": []
  },
  {
   "path": "workflow/cockpit-presets/_template.yaml",
   "src": "workflow/cockpit-presets/_template.yaml",
   "family": "workflow/cockpit-presets/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# A preset of the cockpit's Features area (Settings, Features): a named set of feature values that one click\n# applies. Copy to <id>.yaml, keep what you want to set, delete the rest. An org overlay can ship presets for its\n# team (scope: org). Applying a preset sets exactly the features it names, the others keep their value, and\n# bridge-config.yaml is never written (docs/bridge-cockpit.md, Features and presets).\n# The feature ids are the catalogue of scripts/lib/bridge_cockpit/features.py; an unknown id or a bad value is\n# left out and named on the page. `basic` and `full` are built in and cannot be used as an id.\nschema_version: 1\nscope: user                    # user | org | personal\nid: example-preset             # must equal the file name stem\ntitle: Example preset\ndescription: Work through with its themes, each item's brief and the daily sort.\nfeatures:\n  flow: true                   # Work through (cockpit.flow.enabled)\n  flow_themes: true            # its themes, small model calls within a daily budget\n  describe: stale              # 'off' | missing | stale: each item's brief kept by a small model ('off' quoted)\n  triage_daily: true           # the daily sort, one model call a day\n  # flow_only: false           # Work through alone in the work tab, beside Files; true needs flow: true\n  # flow_summary: false\n  # flow_instruct: false\n  # flow_checkin: false\n  # flow_prio_haiku: false\n  # flow_seen: false\n  # flow_attach: false\n  # flow_buckets: true         # Work through by the briefing's buckets, on unless switched off\n  # chat_layout: classic       # classic | workspaces\n  # files_scope: active        # active | all\n  # files_search: false        # Ask AI in Files: set cockpit.files_search.block first\n  # launch_model: false        # these three act at once, kept in their own stores\n  # ticker: false\n  # session_guide: false\n  # voice: false",
   "links": []
  },
  {
   "path": "workflow/contexts/_template.yaml",
   "src": "workflow/contexts/_template.yaml",
   "family": "workflow/contexts/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n#\n# Context Definition — describes ONE domain bundle (customer, project, area).\n# Copy to workflow/contexts/<name>.yaml on your user/* branch.\n# Variables like ${projects_root} + ${onedrive_root} resolve from\n# bridge-config.yaml identity.* block.\n#\n# Two id-styles are valid:\n#   id: my-context                     ← simple flat id (recommended)\n#   identity: { name: my-context, … }  ← legacy/extended (still supported)\n#\n# Validation:\n#   check-jsonschema --schemafile workflow/contexts/_schema.yaml \\\n#                    workflow/contexts/<name>.yaml\n\nschema_version: 1\nscope: user                 # REQUIRED — customer/project context = org;\n                            # personal-routing context = user. core → open-bridge,\n                            # org → your org overlay, user/private → local.\nid: my-context\ndescription: \"One-line purpose of this context\"\n\n# Or the extended form (mutually exclusive with the flat `id:` above):\n# identity:\n#   name: my-context\n#   display_name: \"My Context\"\n#   customer: client-name      # optional\n\n# ---------------------------------------------------------------------\n# Repos in this workspace (optional — a \"workspace without code\" like\n# a personal document management context can leave this empty).\n# ---------------------------------------------------------------------\nrepos:\n  - name: api\n    path: \"${projects_root}/my-api\"\n    github: my-org/my-api\n  # - name: frontend\n  #   path: \"${projects_root}/my-frontend\"\n  #   github: my-org/my-frontend\n\n# ---------------------------------------------------------------------\n# Sync defaults — consumed by protocols/standing-orders/task-sync.md\n# (Phase 3). Tasks with `context: <this-slug>` in STATUS.md inherit\n# these defaults unless their own `sync:` block overrides them.\n# ---------------------------------------------------------------------\n# sync:\n#   defaults:\n#     github:\n#       repo: my-org/my-repo\n#       project:\n#         ref: workflow/projects/my-project.yaml\n#     wiki:\n#       root: wiki/customers/my-customer/\n#       moc_update: wiki/customers/my-customer/_MOC.md\n#   # When every customer touchpoint must appear in BOTH a GitHub issue\n#   # AND a wiki entry, set dual_doku.required and the self-check kicks in:\n#   dual_doku:\n#     required: false\n#     # post_actions:\n#     #   - type: submodule_bump\n#     #     parent_repo: my-org/wiki\n#     #     submodule_path: wiki/customers/my-customer\n#   # Optional per-event-type routing — STATUS.md `type:` selects subpath:\n#   # event_type_map:\n#   #   incident:      { wiki_subpath: incidents/, label: incident }\n#   #   customer-comm: { wiki_subpath: incidents/, label: business }\n\n# ---------------------------------------------------------------------\n# Default mandant — recipient group for outbound messages in this context.\n# Resolves through identity/mandants/<slug>.yaml.\n# ---------------------------------------------------------------------\n# default_mandant: my-team\n\n# ---------------------------------------------------------------------\n# Optional: link to a persona (self-identity). When set, protocols\n# like document-intake resolve tax data + destination paths from the\n# referenced persona. See docs/personas.md.\n# ---------------------------------------------------------------------\n# persona_ref: example-freelancer\n\n# ---------------------------------------------------------------------\n# Optional: the design every deliverable of this context wears, an id\n# under identity/designs/. Unset, the persona's design, the theme's and\n# then the root DESIGN.md apply (python3 scripts/designs.py resolve).\n# `design_ref: default` opts out: the root DESIGN.md, whatever the theme says.\n# ---------------------------------------------------------------------\n# design_ref: example-org\n\n# ---------------------------------------------------------------------\n# Optional: sub-agents typically dispatched in this context\n# (names of .claude/agents/<name>.md files)\n# ---------------------------------------------------------------------\n# agents: [archivist]\n\n# ---------------------------------------------------------------------\n# Optional: infrastructure references\n# ---------------------------------------------------------------------\n# infra:\n#   github_project:\n#     org: my-org\n#     number: 1\n#   onedrive_root: \"~/Library/CloudStorage/OneDrive-Example\"\n\n# ---------------------------------------------------------------------\n# Document-Intake configuration (optional).\n# Required only if this context runs the document-intake protocol.\n# Full documentation: docs/document-intake.md\n# ---------------------------------------------------------------------\n#\n# intake_sources:\n#   # Filesystem sources — scanned recursively for new files\n#   filesystem:\n#     - { label: Scans,     path: \"${onedrive_root}/Scans\" }\n#     - { label: Downloads, path: \"${home}/Downloads\", pattern: \"*.pdf\" }\n#     - { label: Import,    path: \"${onedrive_root}/Import\" }\n#     - { label: Desktop,   path: \"${home}/Desktop\", pattern: \"*.pdf\" }\n#   # Mail sources — flagged messages with PDF attachments or HTML bodies\n#   mail:\n#     - label: \"Primary Gmail (Apple Mail)\"\n#       account: \"you@example.com\"\n#       skill: mail-attachment-processor\n#       filter: flagged\n#     - label: \"Work Outlook\"\n#       account: \"you@company.com\"\n#       skill: outlook-attachment-processor\n#       filter: flagged\n#\n# destinations:\n#   # Inherits from persona_ref when persona is set. Override here to\n#   # extend or redefine destination keys for this context.\n#   # Keys are referenced by name from this context's own routing\n#   # rules (rules: [{ when: ..., route: { target: <key> } }]).\n#   freelancer_offen: \"${onedrive_root}/path/to/freelancer/_offen\"\n#   # versicherung_offen: \"${onedrive_root}/path/to/insurance\"\n#\n# audit:\n#   # Where to append the audit trail of processed documents.\n#   log_file: \"${onedrive_root}/VERARBEITUNGSLOG.md\"\n#   # Fallback when the primary log is unavailable (e.g. OneDrive\n#   # dehydration, offline). Side-file to merge later.\n#   fallback_file: \"${projects_root}/<your-bridge>/work/logs/doc-intake-pending.md\"\n#   # Strategy when primary is unavailable: side-file | fail | skip\n#   dehydration_strategy: side-file\n#\n# # Which skills to auto-load when this context is active.\n# # Note: domain-specific procedures (like document intake) live in\n# # the sub-agent that owns them (e.g. .claude/agents/archivist.md),\n# # not as separate skills. Only list cross-cutting Bridge skills here.\n# skills: [bridge-core]\n\n# ---------------------------------------------------------------------\n# Integrations — per-capability sub-blocks (optional).\n#\n# Each well-known key declares that this context participates in a\n# capability. The owning skill scans workflow/contexts/*.yaml and\n# filters on the presence of ITS block — no consumer registration\n# needed (see rules/discovery.md \"provides:\" pattern).\n# ---------------------------------------------------------------------\n#\n# integrations:\n#   # transcription — owned by skills/meeting-transcription/ (the reference\n#   # implementation of the worker contract in docs/transcription-worker.md;\n#   # any worker honouring that contract works too). The deploy step extracts\n#   # these fields into a flat runtime yaml on the worker host. Library +\n#   # output use this context's slug by convention unless you override.\n#   transcription:\n#     language: auto         # de | en | auto\n#     library: my-context    # → speaker-library/<library>/*.npy\n#     output:  my-context    # → ~/Transcripts/<output>/\n#     notify:  true\n#     # mic_speaker: Alice     # display name for the dual-track mic channel (default \"Me\")\n#     # tracks_default: dual   # dual (2-track recorder) | single (mix/mono)",
   "links": []
  },
  {
   "path": "workflow/cost-centers/_template.yaml",
   "src": "workflow/cost-centers/_template.yaml",
   "family": "workflow/cost-centers/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n# Cost center: one project whose costs are gathered across accounts, so the cost card can show it alone\n# (the \"Project\" chips) and a month of it can be read as the base of an invoice.\n#\n# Copy to <id>.yaml. An entry of the cost file (docs/cloud-costs.md) is an account id, or <account>/<part> when\n# the account is split (`costs.split`). `sources` name them, exactly or as patterns; an account id names all its\n# parts. The first file (by file name) that names an entry wins, so each entry counts for one project only.\n# Entries no file names stay \"no project\" on the card, never spread out silently.\nschema_version: 1\nscope: user                     # user | org | personal | private: a project name is instance data, never core\nid: customer-a\ntitle: \"Customer A\"             # what the chip and the row tag say\npersona_ref: my-company         # optional: whose costs these are (identity/personas/<id>.yaml)\nmandant_ref: customer-a         # optional: who would receive an invoice (identity/mandants/<id>.yaml)\nbudget_month: 100              # optional: the project's budget bar on the cost card\ncurrency: EUR                   # optional, the currency of budget_month (default EUR)\nbilling:                        # optional: how `scripts/cost-ledger.py statement` bills a closed month\n  mode: pass-through            #   pass-through | markup (markup_pct on top) | flat (flat_amount) | none\n  basis: paid                   #   paid (after credits) | used (before credits)\n  vat_pct: 19                   #   0 when no VAT applies\n  # markup_pct: 10\n  # flat_amount: 200\nsources:\n  - openai-example/proj_abc     # one project of a split account\n  - azure-example/customer-a    # resource groups named alike in `costs.parts`\n  - twilio-example              # a whole account, with all its parts\n  # - aws-example/*             # a pattern",
   "links": []
  },
  {
   "path": "workflow/mail-profiles/_template.yaml",
   "src": "workflow/mail-profiles/_template.yaml",
   "family": "workflow/mail-profiles/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n#\n# Mail profile: one occasion for writing mail.\n#\n# Copy to workflow/mail-profiles/<id>.yaml on your user/* branch, one file per\n# occasion: everyday, application, status report, family, invoice. A profile\n# decides everything about a draft that is not the message: footer, theme,\n# greeting, sign-off, default attachments, mail client, and for which\n# recipients it is picked on its own.\n#\n#   skills/mail-draft/mail-draft.sh list                     # profiles, footers, who maps where\n#   skills/mail-draft/mail-draft.sh explain --to <who>       # which profile a recipient gets, and why\n#   skills/mail-draft/mail-draft.sh validate                 # check every file\n#\n# Placeholders in subject, greeting, sign_off and preheader:\n#   {first_name} {last_name} {name} {group} {sender_name} {sender_first_name} {subject} {date}\n\nschema_version: 1\nscope: user\nid: everyday\ntitle: \"Everyday mail\"\ndescription: \"Replies and short notes to people I already know.\"\ndefault: true\n\nfooter: contact              # identity/mail-footers/contact.yaml; false = none\nfooter_style: compact        # a reply wants less than a first contact\ntheme: design                # design | minimal | plain\nmasthead: false              # no title block for a note\n\nlanguage: en\naddress_form: informal\n\ngreeting:\n  informal: \"Hi {first_name},\"\n  formal: \"Dear {name},\"\n  fallback: \"Hello,\"\nsign_off:\n  informal: \"Best,\\n{sender_first_name}\"\n  formal: \"Kind regards,\\n{sender_name}\"\ngreeting_words: [\"Hi\", \"Hello\", \"Dear\", \"Good morning\"]\n\n# applies_to:                # picked without --profile for these recipients\n#   types: [friends, colleagues]\n#   mandants: [team]\n#   tags: [informal]\n\n# heading_styles:            # `## Summary` on the accent fill, `## Blocked` with the warning edge\n#   callout: [Summary]\n#   warning: [Blocked]\n# heading_styles: false      # or: no dressed headings here, even with mail.heading_styles set\n# link_aliases: {\"site:home\": \"https://example.com/\"}   # [our site](site:home)\n\n# client: apple-mail         # apple-mail | outlook | imap | eml | none\n# attachments: []\n# cc: []\n\n# A second occasion usually starts from this one:\n#\n#   id: application\n#   extends: everyday\n#   footer: contact\n#   footer_style: card\n#   masthead: true\n#   address_form: formal\n#   subject: \"Application: {subject}\"\n#   attachments: [\"~/Documents/cv.pdf\"]\n#   require: {attachments: true}\n#   snippets:\n#     availability: \"I am available from the first of next month, remote or on site.\"",
   "links": []
  },
  {
   "path": "workflow/meetings/_template.yaml",
   "src": "workflow/meetings/_template.yaml",
   "family": "workflow/meetings/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n---\n# Template for a recurring meeting series. Copy to `<id>.yaml`, fill in, delete\n# what you do not use. Full field reference and the reasoning behind each rule:\n# `_schema.yaml`.\n#\n# /debrief and /briefing need only the first part (id, folder_match,\n# followup_skill, files, outputs.wiki). Everything from `labels` on is read by\n# the series' follow-up skill, if it has one. No skill knows these values: a\n# second series costs one file, not one code change.\nschema_version: 1\ntype: meeting-series\nscope: user                    # `user` whenever the exclusion lists name private items\nlast_updated: 'YYYY-MM-DD'      # keep the quotes: unquoted, YAML reads a date and the schema rejects it\nid: my-series                  # must equal the filename stem\ndisplay_name: My Recurring Meeting\nlanguage: en\n\ncadence:\n  weekday: thursday\n  start: '18:00'\n  duration_min: 45             # measure it, do not estimate it: the tier budgets rest on it\n  topics_avg: 10\n\nparticipants:\n  - name: Alice\n    github: alice-dev          # resolves a board assignee to this name\n  - name: Bob\n\nfolder_pattern: '{date}-my-series'\nfolder_match: '^(?P<date>\\d{4}-\\d{2}-\\d{2})-my-series(?:$|-)'\nfollowup_skill: ''            # which skill owns this cycle; /debrief proposes it after the meeting\n\nfiles:\n  agenda: agenda.md\n  summary: summary.md\n  triage: triage.md\n  # Due between this meeting and the next. Derived and short-lived; /briefing\n  # reads it on the days in between, when nobody opens the meeting folder.\n  deadlines: deadlines.md\n  # variants: an alternative rendering of the SAME preparation, for comparison.\n  # It never carries fillable keyword fields. Only the agenda file is filled,\n  # or next week's comparison has two possible sources and picks one silently.\n\n# The frozen anchors in the sheet. English identifiers above, rendered strings\n# here. Change a value and every past sheet becomes unreadable for the comparison.\nlabels:\n  changed: Changed\n  question: Question\n  keywords: Keywords\n  keywords_prev: Keywords last time\n  result: Result\n  owner: Who\n  kind: Type\n  priority: Prio\n\nstatus_values:\n  prepared: prepared\n  held: held\n  documented: documented\n  cancelled: cancelled         # a cancelled meeting is a state, not a gap\n\n# Cut by decision need, never by topic or customer.\ntiers:\n  - {level: 1, title: 'Tier 1, decision needed', budget_min: 16}\n  - {level: 2, title: 'Tier 2, discuss if time', budget_min: 12}\n  - {level: 3, title: 'Tier 3, info on request', budget_min: 0}\nopen_block:\n  title: Open\n  budget_min: 10               # deliberately empty. Not a buffer, a promise.\n\n# FAIL-CLOSED. Anything matching no rule is counted, never rendered.\nadmission:\n  contexts: []\n  mandants: []\n  boards: []\n  kinds: [lead]\n  repo_orgs: []                # a board seat is not a credential\n  lead_path: ''\n  slugs: {}                    # explicit admission for items without a context; value = reason\n\n# Second net. Sits ABOVE admission and always wins. A wrongly blocked business\n# item is a missing topic, visible and counted. A leaked private item is an incident.\nexclusion:\n  private_slugs: []\n  private_contexts: []\n  private_mandants: []\n  confidential_high: {}        # slug: reason\n  patterns: []                 # {pattern: '<regex on word boundaries>', reason: '...'}\n  pattern_exceptions: []       # explicit and individual, never itself a pattern\n\nownership:\n  by_slug: {}\n  by_kind: {}\n  by_context: {}\n  unknown: 'open (clarify in the meeting)'   # never guess a name\n\nsources:\n  board: {owner: '', project: 0}\n  wiki: {repo: '', leads_dir: ''}\n\noutputs:\n  wiki:\n    repo: ''                   # <org>/<repo>, cloned under identity.projects_root\n    local_path: ''             # or the clone's path, when it lives elsewhere\n    dir: ''\n    file_pattern: '{date}-my-series.md'\n    mocs: []                   # every index that must be bumped, not just the nearest one\n  distribution:\n    mandant: ''                # a reference, never a plaintext address\n    account_ref: ''\n    composer: ''               # declared here so the follow-up skill never names a composer\n    filter: hard               # `weak` only when the audience equals the room",
   "links": []
  },
  {
   "path": "workflow/projects/_template.yaml",
   "src": "workflow/projects/_template.yaml",
   "family": "workflow/projects/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n#\n# Project Registry entry — describes ONE external project board.\n#\n# Consumed by:\n#   - skills/github-projects-manager/  (gh CLI + GraphQL execution, governance, board-health checks)\n#   - skills/briefing/  (Stream B reads project state via trackers/<tracker>.md)\n#   - protocols/standing-orders/task-sync.md  (per-task sync resolver, Phase 3)\n#\n# Validation:\n#   check-jsonschema --schemafile workflow/projects/_schema.yaml \\\n#                    workflow/projects/<slug>.yaml\n#\n# CORE/USER routing:\n#   - _template.yaml + _schema.yaml + README.md → CORE\n#   - <slug>.yaml                                → USER (or org-shared)\n#\n# Copy this file to workflow/projects/<slug>.yaml on your user/* branch\n# and fill in the values. Slug should match the file name without .yaml.\n\nschema_version: 1\nscope: user                 # REQUIRED — org/customer board = org; personal board = user.\n                            # core → open-bridge, org → your org overlay, user/private → local.\n\n# ---------------------------------------------------------------------------\n# Identity — who and what\n# ---------------------------------------------------------------------------\nidentity:\n  slug: my-project                 # must match the filename without .yaml\n  display_name: \"My Project\"\n  description: \"One-line purpose of the board\"\n\n# ---------------------------------------------------------------------------\n# Tracker target — where the board actually lives\n# ---------------------------------------------------------------------------\nproject:\n  tracker: github                  # github | ado | linear | jira (one per file)\n  org: my-org\n  number: 1                        # GitHub Project V2 number\n  issue_repo: my-org/my-repo       # where issues are created (may differ from project org)\n  url: \"https://github.com/orgs/my-org/projects/1\"\n\n# ---------------------------------------------------------------------------\n# Board-hygiene audit — inputs for the github-projects-manager coverage pass\n# (scripts/board-audit.sh). Optional. `coverage_repos` lists the repos whose\n# OPEN issues should ALL appear on this board; the audit flags any that are\n# missing (orphans). Only set this for boards backed by DEDICATED repos — for a\n# board that shares a repo with other boards (issues separated by label/prefix),\n# leave it unset, or a repo-level diff would false-positive. The declined/done\n# board Status strings the reconcile pass needs come from `status_mapping` below,\n# not from here.\n# ---------------------------------------------------------------------------\n# audit:\n#   coverage_repos:\n#     - my-org/my-repo\n#     - my-org/another-repo\n\n# ---------------------------------------------------------------------------\n# Cross-references — link to context (doc routing) and mandant (recipients)\n# Both optional; the standing-order task-sync uses them as defaults when\n# a STATUS.md has `context: <slug>` or `mandant: <slug>` set.\n# ---------------------------------------------------------------------------\n# context_ref: my-context          # → workflow/contexts/my-context.yaml\n# mandant_ref: my-mandant          # → identity/mandants/my-mandant.yaml\n\n# ---------------------------------------------------------------------------\n# Fields — every custom field on the project board\n#\n# `values` is the closed list of allowed entries for single-select fields.\n# `default` is what github-projects-manager sets on issue creation.\n# `type` is one of: single-select | text | number | date | iteration.\n# `readonly: true` means the field exists but skills MUST NOT write to it\n# (typically auto-computed fields, or fields owned by another team).\n# ---------------------------------------------------------------------------\nfields:\n\n  Status:\n    type: single-select\n    values: [Backlog, \"Ready for Dev\", \"In Progress\", \"In Review\", Done, Declined]\n    default: Backlog\n\n  Priority:\n    type: single-select\n    values: [P0, P1, P2, P3]\n    default: P2\n\n  # Add domain-specific fields below — e.g.:\n  # Billing_Scope:\n  #   type: single-select\n  #   values: [\"In Contract\", \"Extra Work\", \"Goodwill\"]\n  #   default: \"In Contract\"\n\n# ---------------------------------------------------------------------------\n# Board fields: which fields a reader takes a card's lifecycle and priority\n# from. Optional. `status_field` names the single-select lifecycle field\n# (default Status: set it when the lifecycle lives in a custom column, e.g.\n# Workflow); `state_map` below then maps THAT field's options. `priority_field`\n# names a single-select priority field; without it no priority is read.\n# Read by the briefing's github-board provider (and so the cockpit's GitHub\n# page) and by skills/board-pilot, whose further `board:` keys live here too.\n# ---------------------------------------------------------------------------\n# board:\n#   status_field: Status\n#   priority_field: Priority\n\n# ---------------------------------------------------------------------------\n# State mapping — how raw board states map to the normalized states\n# defined in trackers/README.md. `/briefing` Stream B uses this for\n# unified rendering across multiple tracker providers.\n# ---------------------------------------------------------------------------\nstate_map:\n  Backlog:        new\n  \"Ready for Dev\": ready\n  \"In Progress\":  in_progress\n  \"In Review\":    review\n  Done:           done\n  Declined:       removed\n\n# ---------------------------------------------------------------------------\n# Status mapping — Task-Management internal status → tracker Status (WRITE dir).\n#\n# Internal STATUS.md status (closed enum: backlog | doing | review | done) maps\n# to the tracker's native Status option. The resolver\n# (protocols/standing-orders/task-sync.md) reads this on a status-change push;\n# on pull the synced `status` is remote-authoritative. 'declined' is not a\n# status — it is `status: done` + `outcome: declined`.\n#\n# Blocked is a FLAG, not a status: a blocked task keeps its Status (doing or\n# review) and the board's separate Blocked field is set instead. Streams\n# (work/streams/, KIND=long-runner) are not a status either — if surfaced on a\n# board at all they carry the `stream` label, never a synthetic Status.\n#\n# Direction split: `status_mapping` is WRITE (Bridge → tracker); `state_map`\n# above is READ (tracker → normalized, for /briefing rendering).\n#\n# Use this board's EXACT Status option strings (mirror fields.Status.values).\n# The defaults below match the generic Status set above; an emoji-prefixed\n# board would write e.g. doing: \"🏗 In progress\".\n# ---------------------------------------------------------------------------\nstatus_mapping:\n  backlog: Backlog          # or \"New\" — whichever the board's intake column is\n  doing:   \"In Progress\"\n  review:  \"In Review\"\n  done:    Done\n  declined: Declined        # internal: status=done + outcome=declined\n  blocked: { status_unchanged: true, set_flag: Blocked }   # blocked_by → keep Status, set Blocked field\n  # stream:  { label: stream }   # work/streams/ KIND → optional board label, no Status change\n\n  # Forward-looking Jira contract (no Jira board wired yet; fixed so the schema\n  # does not churn later). For tracker: jira, map the same internal enum to the\n  # Jira status category, and blocked → same status + Flagged:\n  # jira:\n  #   backlog: \"To Do\"\n  #   doing:   \"In Progress\"\n  #   review:  \"In Review\"\n  #   done:    Done\n  #   declined: \"Won't Do\"     # or Cancelled\n  #   blocked: { status_unchanged: true, set_flag: Flagged }\n\n# ---------------------------------------------------------------------------\n# Governance — rules that github-projects-manager enforces\n# ---------------------------------------------------------------------------\ngovernance:\n  level: standard                  # strict | standard | relaxed\n\n  # Categorical rules — see skills/github-projects-manager/references/governance.md\n  rules:\n    - done_requires_review         # must pass through review_states before done_states\n    - assignee_on_in_progress      # K — must have assignee when In Progress\n\n  review_states: [\"In Review\"]\n  done_states:   [Done, Declined]\n\n  # Optional comment template inserted on every status transition (jinja2-ish)\n  # review_comment_template: |\n  #   Status changed to {{new_state}} on {{date}}.\n\n# ---------------------------------------------------------------------------\n# Conventions — free-form notes that skills should respect\n# ---------------------------------------------------------------------------\nconventions:\n  field_language: en               # en | de | mixed — controls field-name casing\n  english_only_fields: false       # if true, never write the German variants\n  # readonly_fields: [Estimate, Iteration]",
   "links": []
  },
  {
   "path": "workflow/workloads/_template.yaml",
   "src": "workflow/workloads/_template.yaml",
   "family": "workflow/workloads/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=./_schema.yaml\n---\n# Copy to workflow/workloads/<id>.yaml. Validate with:\n#   check-jsonschema --schemafile workflow/workloads/_schema.yaml workflow/workloads/<id>.yaml\n#\n# ONE declaration = ONE thing running on ONE machine. The machine holds an\n# artifact created FROM this file; this file is never derived from the machine.\n\nschema_version: 1\nscope: user                     # core | org | personal | user\n\nid: <slug-matches-filename>\ntitle: <Human-readable name>\npurpose: \"<One sentence: what this exists for. Required.>\"\n\n# Optional. WHOSE HAT this run wears: a slug under identity/personas/, or one of\n# two reserved answers. Absent means UNDECIDED, which is a third state and not a\n# quiet synonym for either answer.\n#   _shared          serves more than one sphere on purpose, e.g. a transport.\n#                    Put the reason on the line; a bare `_shared` decays into\n#                    \"nobody looked\".\n#   _infrastructure  serves the machine or the Bridge itself and no sphere.\n# The leading underscore is what makes a collision with a persona impossible:\n# a persona slug must match ^[a-z][a-z0-9-]*$.\n# persona_ref: <persona-slug>\n\n# Optional. WHICH LARGER THING this run is a part of, which is a different\n# question from the hat above: that one is about whose work it is, this one is\n# about what breaks with it. An agent, its tunnel and the puller that feeds it\n# are three runs and one system.\n#   <slug>        the system's name. Members are found by carrying the same one;\n#                 nothing else has to agree, least of all their labels.\n#   _standalone   looked at, and it runs alone. Absent means UNDECIDED, which is\n#                 a third state: \"nobody classified this\" and \"this stands\n#                 alone\" carry different advice.\n# system: <slug>\n\n# Optional. WHERE A FINDING OF THIS RUN LANDS. Absent means `none`.\n#   inbox    the run files what needs a person with\n#            `python3 scripts/inbox.py add --key <stable-key> ...` (the key\n#            makes a repeat one item), closes it with a closes_when probe or\n#            `inbox.py close`, then runs `inbox.py sync`. Green runs file nothing.\n#   channel  the run pushes through response.notify_via.\n#   none     the run only writes its own log.\n# reports_to: inbox\n\n# ── 1 · HOW IT IS PROVISIONED ────────────────────────────────────────────────\nplacement:\n  host: <host>                  # slug under infra/remotes/ (e.g. my-server), or `local`\n  kind: recurring               # recurring | interval | daemon | watch | agent | oneshot\n  runtime: dispatcher           # launchd | launchd-system | systemd | cron | dispatcher | manual | external\n  owner: bridge                 # bridge | human | foreign\n  provisioned_at: null          # written by `workload provision`\n  # interpreter: /usr/bin/python3   # the LITERAL path the unit names (TCC client path)\n  # port: <port>                    # daemon/agent only\n\n# ── 2 · WHEN ─────────────────────────────────────────────────────────────────\n# Match the block to the kind. Omit entirely for daemon/agent.\nschedule:\n  rrule: \"FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR\"   # kind: recurring\n  delivery_at: \"06:30\"          # when the RESULT is due, NOT the start\n  duration_estimate_min: 20     # start = delivery_at − this\n  timezone: Europe/Berlin       # IANA zone, never a fixed offset\n  # every_sec: 900              # kind: interval — a cadence has NO delivery_at\n  # watch_paths: [\"/absolute/path/to/inbox\"]   # kind: watch — no shell expands a ~ here\n  # at: \"2026-10-15T09:00:00+02:00\"   # kind: oneshot\n\n# ── 3 · HOW IT RUNS ──────────────────────────────────────────────────────────\nexecution:\n  command: [\"/absolute/path/to/script.sh\"]\n  # working_dir: /path\n  # env: {KEY: \"keychain://item\"}   # a locator, never a value (this file is in git)\n  timeout_sec: 600              # required for anything the Bridge owns and runs\n  isolation: process-group      # default; `process` leaves grandchildren alive\n  single_flight: true           # never start what is still running\n  on_timeout: report            # a expired deadline is reported, never silent\n\n# ── 4 · HOW ANYONE LEARNS WHAT HAPPENED ──────────────────────────────────────\nresponse:\n  evidence: log-trace           # exit-code | log-trace | delivery-receipt\n  recipients:\n    - mandant: <mandant-slug>   # reference only — never a plaintext address\n      person: <person-key>\n  notify_on: [failure, timeout, missing]\n  notify_via: <channel-slug>    # infra/channels/<slug>.yaml\n  # Silence is the normal case. A run that lands notifies nobody.\n\n# ── PROOF THAT IT IS STILL THERE ─────────────────────────────────────────────\nreconcile:\n  probe: \"launchctl print gui/<uid>/<label>\"   # ask the LIVE source\n  expect: \"state = running\"\n  # check_ref: <existing check id under workflow/checks/>\n  hint: \"bootout + bootstrap, never kickstart\"\n\n# ── WHEN IT IS RETIRED ───────────────────────────────────────────────────────\n# Presence = retired. Disable PLUS a reason; never rename a file.\n# retired:\n#   at: \"2026-08-06\"\n#   reason: \"<why — this outlives everyone's memory>\"\n#   superseded_by: <workload id>\n\n# learned_from: \"<the incident or decision that seeded this>\"",
   "links": []
  },
  {
   "path": "workflow/workspaces/_template.yaml",
   "src": "workflow/workspaces/_template.yaml",
   "family": "workflow/workspaces/",
   "tier": "core",
   "text": "# yaml-language-server: $schema=../../docs/schemas/workspace.schema.yaml\n#\n# Workspace Definition — a named binding of member repos + config-overlay\n# subscriptions describing \"what happens when\": the working set a session\n# operates on. It is user-authored INTENT; the resolved reality of role:code\n# member clones is recorded separately in the generated workspaces.lock.yaml.\n#\n# Copy to workflow/workspaces/<id>.yaml on your user/* branch, or let the engine\n# scaffold it:\n#   python3 scripts/workspace.py create <id>\n#\n# Discovery is the standard glob workflow/workspaces/*.yaml (this _-prefixed\n# template is excluded). One file per workspace; the id MUST equal the basename.\n#\n# Validation:\n#   check-jsonschema --schemafile docs/schemas/workspace.schema.yaml \\\n#                    workflow/workspaces/<id>.yaml\n\nschema_version: 1            # REQUIRED — contract version (const 1)\nid: demo-workspace           # REQUIRED — lowercase-kebab slug; MUST equal the filename basename\ntitle: Demo Workspace        # REQUIRED — human-readable label\ndescription: \"One-line purpose of this workspace.\"   # optional\n\n# Working directory the workspace maps to (optional). ${var} interpolation and a\n# leading ~ are allowed (see AGENTS.md § Variable Interpolation). Default = repo\n# root. Informational in increment 1 — it carries no instance lifecycle.\n# directory: \"${projects_root}/demo\"\n\n# The rules a session here holds to (all optional, docs/workspaces.md § Rules).\n# References only: the values stay in their own families.\n# area: Demo                   # the cockpit area, a name from workplace.workspaces\n# parent: demo-parent          # sits under that workspace, inherits and may only narrow\n# refs: {persona: demo, context: demo, mandant: demo, project: demo, briefing: demo, design: demo}\n# writing: {style_skill: demo-style, mail_profile: demo}\n# boundary:\n#   level: view                # view | room | wall\n#   skills: [mail-draft]       # absent: all\n#   off_topic: ask             # refuse | ask | hand_over\n#   shared_repos: []\n#   mixed_records: ask\n\n# sources: {calendars: [Demo], cost_center: demo}   # calendars absent: no filter, empty: none\n\n# created_at / updated_at are engine-stamped on create + every mutation —\n# do not hand-set them.\n\n# Config-overlay subscriptions (optional). This list is the workspace-level\n# INDEX only — materialization is delegated to scripts/overlay.py (state in\n# overlays.lock.yaml + bridge-config.yaml upstreams[]); it is never a second\n# materializer. Add via:\n#   python3 scripts/workspace.py add-repo <id> <git-url> --role config\noverlays: []\n# overlays:\n#   - name: example-org        # REQUIRED — overlay slug (the key under overlays.lock.yaml)\n#     url: \"https://example.com/example-org/overlay.git\"   # optional — clone URL when subscribing\n#     ref: main                # optional (default: main)\n#     precedence: 0            # optional — higher wins a dest collision\n\n# Member repos (optional). role:code repos are cloned by workspace.py into the\n# ignored location .bridge/workspaces/<id>/<member>/ and pinned in\n# workspaces.lock.yaml; role:config repos are delegated to overlay.py and recorded\n# under overlays[] above (a config member is not retained here in increment 1).\n# Add via:\n#   python3 scripts/workspace.py add-repo <id> <git-url> --role code\nrepos: []\n# repos:\n#   - url: \"https://example.com/myco/service.git\"   # REQUIRED — trust-guarded before any clone\n#     role: code               # REQUIRED — code | config\n#     name: service            # optional (default: last URL path segment, .git stripped)\n#     ref: main                # optional (default: the remote's default branch)\n#     # path: is engine-filled for code members — do not hand-set\n\n# Generic extension point (optional, inert in CORE). A namespaced bag an optional\n# external provider may attach to WITHOUT introducing any required field. CORE\n# never reads it; a capability-detected provider may. Keys are provider slugs.\n# x-provider:\n#   someprovider:\n#     workspace: demo",
   "links": []
  }
 ],
 "rules": [
  "ci-discipline",
  "core-fix-workflow",
  "deploy-reconciliation",
  "discovery",
  "file-creation",
  "git-hygiene",
  "knowledge-growth",
  "language-policy",
  "learning-autonomy",
  "multi-agent-review",
  "multi-instance-isolation",
  "operations",
  "org-overlays",
  "promote-safety",
  "push-guard",
  "recording-provenance",
  "secret-placement",
  "session-start",
  "skill-routing",
  "task-management-workflow",
  "theme",
  "visual-output"
 ],
 "orders": [
  {
   "name": "board-task-criteria",
   "load": "on-trigger",
   "enforcement": "advisory"
  },
  {
   "name": "code-standards",
   "load": "on-trigger",
   "enforcement": "advisory"
  },
  {
   "name": "document-work",
   "load": "on-trigger",
   "enforcement": "hook-warned"
  },
  {
   "name": "drift-advisory",
   "load": "on-trigger",
   "enforcement": "advisory"
  },
  {
   "name": "feature-discovery",
   "load": "on-trigger",
   "enforcement": "advisory"
  },
  {
   "name": "inbox",
   "load": "eager",
   "enforcement": "advisory"
  },
  {
   "name": "security-baseline",
   "load": "eager",
   "enforcement": "advisory"
  },
  {
   "name": "task-sync",
   "load": "on-trigger",
   "enforcement": "hook-warned"
  },
  {
   "name": "work-board-reconciliation",
   "load": "on-trigger",
   "enforcement": "advisory"
  }
 ],
 "agents": [
  "archivist"
 ],
 "trackers": [
  "ado",
  "github",
  "gitlab",
  "jira",
  "linear"
 ],
 "themes": [
  "professional",
  "professional-de",
  "professional-es",
  "professional-fr",
  "professional-zh-cn"
 ],
 "mods": [
  "cockpit-relay"
 ],
 "skills": [
  "a2a",
  "archive",
  "board-pilot",
  "bridge-attach",
  "bridge-audit",
  "bridge-contribute",
  "bridge-curator",
  "bridge-explorer",
  "bridge-greeting",
  "bridge-leak-check",
  "bridge-learn",
  "bridge-onboard",
  "bridge-overlay",
  "bridge-promote",
  "bridge-status",
  "briefing",
  "browser",
  "calendar",
  "capability-broker",
  "channel",
  "cmux",
  "cockpit",
  "dashboard",
  "debrief",
  "delegate",
  "doc-system",
  "github-projects-manager",
  "html-canvas",
  "html-slides",
  "inbox-notify",
  "knowledge-repo-init",
  "mail-draft",
  "mandants",
  "meeting-transcription",
  "object-store",
  "onboard-sim",
  "remote",
  "repo-readiness",
  "secrets",
  "spec-kickoff",
  "task-close-postmortem",
  "tmux",
  "tracker-sync",
  "verify-bridge",
  "workload",
  "workspace"
 ],
 "words": {
  "a2a": [
   "a2a",
   "ask <name>'s bridge",
   "agent card",
   "check the card",
   "probe the agent",
   "new a2a agent",
   "peer endpoint"
  ],
  "archive": [
   "/archive",
   "archive",
   "archive week",
   "archive month",
   "week wrap-up"
  ],
  "board-pilot": [
   "/board-pilot",
   "board pilot",
   "auto-implement from board",
   "pipeline runner"
  ],
  "bridge-attach": [
   "/bridge-attach",
   "attach the bridge",
   "bridge in this repo",
   "start claude with the bridge",
   "bridge-attach"
  ],
  "bridge-audit": [
   "/bridge-audit",
   "audit",
   "drift check",
   "find drift",
   "are my skills shadowed"
  ],
  "bridge-contribute": [
   "/contribute",
   "contribute",
   "share my skill",
   "PR to upstream",
   "give back"
  ],
  "bridge-curator": [
   "/bridge-curator",
   "curator",
   "weekly review",
   "consolidate skills",
   "umbrella skill"
  ],
  "bridge-explorer": [
   "/bridge-explorer",
   "explorer",
   "show ecosystem",
   "repo layout",
   "where do files live",
   "constellation"
  ],
  "bridge-greeting": [
   "/bridge-greeting",
   "terminal greeting",
   "motd",
   "startup logo",
   "instance logo",
   "fastfetch logo",
   "folder logo"
  ],
  "bridge-leak-check": [
   "/bridge-leak-check",
   "leak scan",
   "leak check",
   "OSS readiness",
   "cleanliness check",
   "is this OSS clean"
  ],
  "bridge-learn": [
   "/bridge-learn",
   "review proposals",
   "pending proposals",
   "what did we learn",
   "improvement queue"
  ],
  "bridge-onboard": [
   "/bridge-onboard",
   "onboard",
   "setup",
   "configure bridge",
   "new user",
   "reconfigure bridge",
   "setup wizard"
  ],
  "bridge-overlay": [
   "/overlay",
   "org overlay",
   "subscribe to overlay",
   "overlay status",
   "overlay diff"
  ],
  "bridge-promote": [
   "/bridge-promote",
   "/promote",
   "promote",
   "cherry-pick",
   "push to upstream",
   "sync to upstreams",
   "sync all pending"
  ],
  "bridge-status": [
   "/bridge-status",
   "bridge status",
   "bridge health",
   "docs health",
   "link check",
   "bridge",
   "status"
  ],
  "briefing": [
   "/briefing",
   "briefing",
   "good morning",
   "daily standup",
   "what needs me",
   "which briefings do I have"
  ],
  "browser": [
   "fill the form in the browser",
   "browser automation",
   "playwright",
   "attach to the browser",
   "replace the cmux browser"
  ],
  "calendar": [
   "/calendar",
   "scheduled messages",
   "calendar add",
   "mandants"
  ],
  "capability-broker": [
   "the bridge can't do that",
   "there's no skill for this",
   "build a skill for this",
   "capability gap",
   "self-extend"
  ],
  "channel": [
   "/channel",
   "channel status",
   "channel health",
   "channel deploy",
   "start channel",
   "stop channel"
  ],
  "cmux": [
   "new tab",
   "split pane",
   "parallel agent",
   "workspaces lost",
   "restore cmux layout",
   "tab"
  ],
  "cockpit": [
   "/cockpit",
   "cockpit",
   "open the cockpit",
   "web cockpit",
   "bridge dashboard in the browser",
   "Cockpit öffnen"
  ],
  "dashboard": [
   "/dashboard",
   "/dashboard --all",
   "/dashboard --html",
   "show dashboard",
   "show tasks",
   "tasks for this project"
  ],
  "debrief": [
   "/debrief",
   "/debrief {path}",
   "/debrief --quick",
   "/debrief --all",
   "/debrief --date YYYY-MM-DD",
   "meeting minutes"
  ],
  "delegate": [
   "/delegate",
   "take this on",
   "split this up and do it",
   "hand this out",
   "you distribute, I decide",
   "a workspace for this project"
  ],
  "doc-system": [
   "/doc-system",
   "doc inbox",
   "doc process",
   "doc status",
   "process documents",
   "document queue"
  ],
  "github-projects-manager": [
   "create issue",
   "set field",
   "board query",
   "audit board",
   "board health",
   "project setup",
   "is everything on the board"
  ],
  "html-canvas": [
   "create an HTML page",
   "explainer",
   "html kit",
   "theme toggle",
   "simulate this"
  ],
  "html-slides": [
   "create a presentation",
   "make slides",
   "slide deck",
   "html slides",
   "PowerPoint alternative",
   "/slides"
  ],
  "inbox-notify": [
   "/inbox-notify",
   "notify me about approvals",
   "held answer on my phone",
   "approve from Signal",
   "inbox poll",
   "the approval never reached me"
  ],
  "knowledge-repo-init": [
   "/knowledge-repo-init",
   "knowledge repo",
   "set up wiki",
   "scaffold wiki",
   "wiki setup"
  ],
  "mail-draft": [
   "draft an email",
   "mail to",
   "email draft",
   "mail footer",
   "email signature",
   "mail profile"
  ],
  "mandants": [
   "/mandants",
   "recipients",
   "recipient groups",
   "add recipient group"
  ],
  "meeting-transcription": [
   "transcribe a meeting",
   "transcription folder",
   "add a speaker",
   "train a voice",
   "speaker diarization",
   "reprocess recording",
   "how does my transcription system work"
  ],
  "object-store": [
   "/object-store",
   "object store",
   "where does this recording go",
   "outside git",
   "minio",
   "s3 bucket"
  ],
  "onboard-sim": [
   "/onboard-sim",
   "simulate onboarding",
   "leak sim",
   "test the push guard",
   "does my bridge leak"
  ],
  "remote": [
   "remote",
   "my PC",
   "my machines",
   "fleet",
   "wake",
   "WoL",
   "ssh to",
   "RDP"
  ],
  "repo-readiness": [
   "/repo-readiness",
   "repo readiness",
   "verify skill",
   "threat model",
   "make this repo ready for agents"
  ],
  "secrets": [
   "/secrets",
   "secret",
   "token",
   "credential",
   "keychain"
  ],
  "spec-kickoff": [
   "spec-kickoff",
   "kickoff",
   "spec this",
   "spec first",
   "before we build",
   "karpathy method"
  ],
  "task-close-postmortem": [
   "task done",
   "wrap up",
   "post-mortem",
   "/postmortem the last hour",
   "what did we learn from X"
  ],
  "tmux": [
   "tmux driver",
   "workplace with tmux",
   "agent tabs in tmux",
   "cockpit without cmux"
  ],
  "tracker-sync": [
   "/tracker-sync",
   "sync my tasks",
   "reconcile tasks",
   "board reconcile",
   "task drift"
  ],
  "verify-bridge": [
   "/verify-bridge",
   "verify the bridge",
   "try it in a running Bridge"
  ],
  "workload": [
   "workload",
   "declare a run",
   "schedule a job",
   "send this every Monday",
   "is the job still there",
   "reconcile the machine",
   "retire the job",
   "run the dead code order"
  ],
  "workspace": [
   "/workspace",
   "create a workspace",
   "add a repo to my workspace",
   "workspace status",
   "list workspaces"
  ]
 },
 "docs": 53,
 "scripts": 289,
 "examples": [
  "agency",
  "overlay-example",
  "portfolio"
 ],
 "start": [
  {
   "what": "AGENTS.md",
   "read": "import",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "GEMINI.md",
   "read": "import",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": ".github/copilot-instructions.md",
   "read": "import",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "kernel/families.yaml",
   "read": "import",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "identity/agent/IDENTITY.md",
   "read": "import",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "identity/agent/SOUL.md",
   "read": "import",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "identity/agent/INSTANCE.md",
   "read": "import",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "listing:skills",
   "read": "harness",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "listing:agents",
   "read": "harness",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "harness:memory-index",
   "read": "harness",
   "reaches": [
    "session",
    "subagent"
   ]
  },
  {
   "what": "python3 scripts/bridge-config.py --session",
   "read": "command",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "ecosystem.yaml",
   "read": "start",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "ecosystem.*.yaml",
   "read": "start",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "ecosystem.personal.yaml",
   "read": "start",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "ecosystem.local.yaml",
   "read": "start",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "python3 scripts/context-index.py --instances",
   "read": "command",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "python3 scripts/standing-orders.py --index",
   "read": "command",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "protocols/standing-orders/*.md",
   "read": "start",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "protocols/standing-orders/user/*.md",
   "read": "start",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "python3 scripts/memory-location.py index",
   "read": "command",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "python3 scripts/worklog.py --recent 3",
   "read": "command",
   "reaches": [
    "session"
   ]
  },
  {
   "what": "work/board.md",
   "read": "start",
   "reaches": [
    "session"
   ]
  }
 ],
 "tiers": [
  {
   "path": "skills/briefing/SKILL.md",
   "tier": "core"
  },
  {
   "path": "identity/mandants/_template.yaml",
   "tier": "core"
  },
  {
   "path": "rules/push-guard.md",
   "tier": "core"
  },
  {
   "path": "rules/org/example-routing.md",
   "tier": "org"
  },
  {
   "path": "ecosystem.example-org.yaml",
   "tier": "org"
  },
  {
   "path": "identity/personas/sam-partner.yaml",
   "tier": "user"
  },
  {
   "path": "work/log.md",
   "tier": "user"
  },
  {
   "path": "notes/new-idea.md",
   "tier": "user"
  }
 ]
};

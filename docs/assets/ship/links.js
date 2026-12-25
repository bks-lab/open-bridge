// Links to GitHub that no file list can give. What an instance writes for itself has no public copy, so its link leads to the template or the guide.
export const OWN = {
  'identity/agent/IDENTITY.md': 'identity/agent/_template.IDENTITY.md', 'identity/agent/SOUL.md': 'identity/agent/_template.SOUL.md', 'identity/agent/INSTANCE.md': 'identity/agent/README.md',
  'work/memory/MEMORY.md': 'docs/memory.md', 'agents/<name>/': 'agents/_template/',
};
// Rooms whose folder is not in open-bridge under the same path. '' is the repo itself, null has no public address at all.
export const FOLDER = {
  bridge: 'AGENTS.md', upstream: '', origin: null, 'work/memory/': 'docs/memory.md', 'work/log': 'examples/portfolio/work/',
  'work/tasks/': 'examples/portfolio/work/tasks/', 'work/streams/': 'examples/portfolio/work/streams/', 'work/done/': 'examples/portfolio/work/done/', 'work/inbox/': 'examples/portfolio/work/inbox/',
};

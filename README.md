# agent-skills

Portable agent skills. Install the packages you need and keep your own project rules.

[Change history · merged pull requests](https://github.com/Jlosev/agent-skills/pulls?q=is%3Apr+is%3Amerged)

## Install

**Skills in this repository**

```bash
npx skills add Jlosev/agent-skills -g -y
```

**Optional community tools**

```bash
npx skills add kepano/obsidian-skills -g -y
npx skills add obra/superpowers -g -y
npx skills add vercel-labs/skills -g -y -s find-skills
npx skills add incubyte/ai-plugins -g -y -s product-discovery
npx skills add derrickgong87/product-idea-excavator -g -y
npx skills add mattpocock/skills -g -y -s grill-me -s grilling
git clone --single-branch --depth 1 https://github.com/garrytan/gstack.git ~/.claude/skills/gstack && cd ~/.claude/skills/gstack && ./setup
```

Catalog: [skills.sh/jlosev/agent-skills](https://skills.sh/jlosev/agent-skills). Listing appears after someone runs `npx skills add Jlosev/agent-skills`.

## Owned skills

| Skill | What it does |
| --- | --- |
| `human-doc-voice` | Any text a person will read. Cut slop, keep facts, edit the file in place and report |
| `critic` | Manual artifact review by independent critics whose roles fit the document |
| `canvas-to-html` | Export a Cursor Canvas to static HTML |
| `tool-market-scout` | Find an existing tool before building: own knowledge base first, then GitHub, npm, Homebrew, skills, MCP, SaaS; shortlist, or Buy / Build / Hybrid / Pilot / Defer when something is at stake |
| `prompt-engineer` | Lint/review agent instruction files (SKILL.md, agent, CLAUDE.md, protocol); not scaffold or chat-prompt |
| `local-llm` | Fail-closed structured complete on a local LM Studio model (Shell, not Task) |
| `herdr-update` | Herdr update review: patch notes since the last review vs your mod clones, own mods, keys and settings; merge clones, swap custom code for shipped features, recommend what fits how you work |
| `pipeline` | Choose a development workflow by scope and risk. Resume multi-step tasks from disk. |

## Pipeline routing

Invoke `/pipeline` for one task. To enable automatic routing, add this optional rule to your project or user instructions where your agent reads them.

> Before planning or editing an authorized development task, use the installed pipeline skill. Include small fixes, tests, builds and automation. Resume the current run instead of starting another. Skip read-only requests, planning without implementation and delegated steps. Preserve project restrictions and permissions.

Small reversible changes use S. New behavior starts at M. Migrations, access control and cross-system changes require L even for a one-line patch. Split XL milestones into independently verifiable tasks. See the [routing examples](skills/pipeline/evals/routing.md).

The full workflow needs Python 3 and Git for repositories. Superpowers and gstack are optional. The [Stop hook](skills/pipeline/references/hooks.md) is optional and only resumes active runs. The [prompt-engineer](skills/prompt-engineer/SKILL.md) metrics use Bash and Python 3.

## Reviewing skill instructions

Use `prompt-engineer` to review an existing SKILL.md. The bundled evaluation examples use `SKILL.md.in` so agents discover only the installed skill. If you run the [evaluation cases](skills/prompt-engineer/evals/evals.json) yourself, resolve their file paths from the repository root.

## Publishing

Submit every change to `main` through a pull request. Include the affected versions, user impact and test results. Follow [the release checklist](AGENTS.md) before sharing changes. It covers privacy, review of outgoing commits, portability and clean installation.

## LICENSE

MIT – see [LICENSE](LICENSE).

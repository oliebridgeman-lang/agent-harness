# Adapting and maintaining skills

## Create deliberately

1. Define the recurring task, its triggers, and an outcome that would make the skill useful.
2. Choose public references and record their repositories, relevant paths, and exact commits.
3. For an upstream import, copy the selected canonical skill and its runtime resources into `skills/<lowercase-kebab-name>/`, applying only requested naming changes. For independently authored skills, start from `templates/skill/SKILL.md.tmpl`. Only runtime instructions and supporting files belong in that directory.
4. Preserve the imported baseline. Propose further customizations separately, including any tool or environment assumptions that need changing. Apply instruction or behavior changes only after agreeing them with the user; a goal of eventually owning customized skills does not authorize immediate rewrites.
5. Add an entry keyed by the skill name to `registry/skills.json`, using `templates/registry-entry.json.tmpl`. Record each source as `adapted` or `inspired`, using `templates/source.json.tmpl` and the conventions in [registry.md](registry.md). Independently authored work can have an empty sources list.
6. Run the checks and review the diff before committing. Verify behavior relevant to the change and describe actual evidence and limitations in the PR.

## Metadata convention

The checker accepts `name` followed by `description`, then supported optional fields. The name must match its directory and may be unquoted or double-quoted. Descriptions may be single-line plain YAML text or nonempty JSON-quoted strings. Plain text must start with a letter and avoid reserved boolean/null values, YAML comment markers, and colon-space sequences. Preserve supported upstream formatting.

Use unquoted `true` or `false` for `mode`. This fork's checker rejects `disable-model-invocation` (see below). Use nonempty JSON-quoted strings for `argument-hint`, `icon`, `color`, and `reminder`. The checker rejects duplicate and unknown fields. The host decides how to use this metadata.

For explicit-only Codex skills, provide `agents/openai.yaml` with `policy.allow_implicit_invocation: false`. A skill routed by another skill needs implicit invocation enabled so Codex can discover it, or the user must invoke it explicitly too. Harness stays explicit-only in Codex; its routed engineering, investigation, coordination, and writing skills enable implicit invocation. Upstream sets `disable-model-invocation` on these skills; this fork removes it and records that in the registry. Route to separate skills by name through the host's skill catalog. Use relative paths for resources bundled in the same skill package. Document dependency availability and missing-skill behavior because the Skills CLI does not automatically install other skills. Repository links identify source locations rather than installed instructions.

The upstream `disable-model-invocation` flag alone does not declare a Codex explicit-only contract. Codex invocation intent is set independently in `agents/openai.yaml`; the routed engineering, investigation, coordination, and writing skills deliberately use a different policy from the upstream flag. Do not require Codex's policy to be false solely because the upstream flag is true. This fork removes the flag, and the Codex policies stay unchanged.

Each active skill must have a nonempty `SKILL.md` and a matching registry entry. The checker validates runtime boundaries, source fields, and revision formats. It also requires every bold lowercase name in the Harness package (`**name**`, outside inline code and non-Markdown code fences) to be an owned skill or the documented external `tdd`. The checker does not validate Codex invocation policies, verify that commits exist remotely, assess instruction quality, or test agent behavior. The installation integration test checks the intended Codex policies for Harness and its current routed skills; it is not a generic policy validator for future skills.

The checker also scans every text file under `skills/<name>/`, including imported ones, and fails on a relative `.md` link whose target does not exist (links in code are ignored), a user home path (`/Users/<name>`, `/home/<name>`, `C:\Users\<name>`; placeholders such as `/Users/<you>/` and CI roots such as `/home/runner` and system homes such as `/home/linuxbrew`, `/home/node`, `/home/ubuntu` and `/home/coder` pass), a credential-shaped token (AWS, GitHub, GitLab, Hugging Face, Google, Slack and common `sk-`, `xai-` and `gsk_` API keys, and private key headers), and a `SKILL.md` description over 1024 characters. It also fails on a `disable-model-invocation` key in any owned skill's frontmatter, so the fork's removal cannot silently return through an upstream import. An imported skill that trips one of these needs a separately agreed edit, recorded in the registry, rather than a weaker check.

## Maintain intentionally

Review upstream changes against the source's `last_reviewed_revision`. Compare useful changes with your current customized skill. Record consequential adoption decisions in optional `reviews/<skill-name>/` records using `templates/review.md.tmpl`. Keep routine changes in Git and PRs. Advance the last reviewed revision even when keeping your skill unchanged. Advance the last incorporated revision only when incorporating changes from that commit; partial adoption does not imply that your skill matches upstream.

Update maintenance notes and the review date, and verify behavior affected by the change. Do not replace customized instructions wholesale. Retire unused skills through a reviewed Git change that also removes their registry entries. History preserves previous versions and review decisions.

Assess instruction cuts by what they change in task outcomes. An upstream result for one model does not establish that another model needs the same instructions. For consequential cuts, compare the current and candidate packages on representative tasks using the configured host models and settings. Record the cases, observed failures, and limits of that comparison. Retain local facts, tool bindings, and user preferences; give each additional reminder a concrete reason to remain.

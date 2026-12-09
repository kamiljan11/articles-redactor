# ADR-0001: Portal and author live in config.json, not in code

Date: 2026-12-09 | Status: accepted | Door: two-way | Review: 2027-06-01

**Context:** The skill started as an internal tool for one author and one portal. Names, links, the editor's rules,
the CMS endpoint and the way its key was fetched were written straight into the skill and scripts. We now want to give
the process to other people (first a colleague, then anyone) without giving away access or another portal's internals.
Context at the time: prototype shared by one maintainer, a handful of users, no server, everything runs on the user's machine.

**Criteria:**
1. Safe to publish: no keys, endpoints, e-mails or third-party internals in the repo (hard veto).
2. A new user runs it in under 15 minutes from the README, with no help from us.
3. One person maintains it; Python standard library only, no services to run.

**Veto (step 0):** keeping the original files with values masked fails criterion 1: the CMS client, its tool whitelist and
the editor's notes describe another company's admin system even without the key, so this option was not scored.

| Criterion (weight %) | A: nothing changes (share the internal repo privately) | B: config.json + generic code (chosen) | C: separate fork per portal |
|---|---|---|---|
| Safe to publish (40 %) | 1: internal endpoint, e-mails and editor rules stay in files | 5: only placeholders; CI greps for token patterns | 4: safe if each fork is cleaned by hand, easy to slip |
| Onboarding time (30 %) | 2: paths and keys are ours, a new user must rewrite them | 4: `setup.sh` + one JSON file | 3: someone has to make the fork first |
| Maintenance by one person (30 %) | 4: no extra work today | 4: one codebase, rules in config and checklist | 1: N copies drift apart |
| **Weighted sum (max 5)** | 2.2 | 4.4 | 2.8 |
| Cost | 0 zł | 0 zł; about 2 h to generalise once | 0 zł; about 1 h per new portal, forever |

**Decision:** B. Everything that differs between portals and authors (portal name, author, reader profile, banned
sources, form limits) is data in `config.json`. Code and `SKILL.md` stay generic. Keys and CMS access are never in the
repo: environment variables or a password manager only. The tool never publishes; a human does.

**Related small decisions in the same change (two-way doors):**
- CI on GitHub Actions (public repo, free minutes): ruff + offline unit tests + a grep for token patterns, actions pinned
  to SHA. Rejected: no CI (a contributor could push a token or a broken script unnoticed); a self-hosted runner (needs our
  machine, pointless for a public stdlib project).
- Lint rules are pinned in `pyproject.toml` (`select = E4, E7, E9, F, I`, `target-version = "py39"`) so the same rules run
  locally and in CI. Rejected: relying on each developer's global ruff config (CI failed on the first push because of
  exactly that). `py39` matches the minimum Python stated in the README and checked in `setup.sh`.
- Grammar check runs a local LanguageTool (Java, ~250 MB, optional, verified by a pinned tree hash in `setup.sh`).
  Rejected: the public LanguageTool API (article drafts would leave the machine, rate limits); no grammar check at all
  (the newsroom asked for clean Polish). Cost: one-off download and Java on the user's machine, 0 zł per month.
- Photo search uses the Pexels API with the user's own free key, optional. Rejected: scraping stock sites (terms of
  service), bundling our key (a shared secret in a public repo). Cost: 0 zł; without a key the user picks photos by hand.

**Consequences:**
- (+) The same repo works for any author and any portal and can be public.
- (+) A new rule from an editor usually means editing config or `checklist/cold-reader.md`, not code.
- (-) CMS upload is not automated here: every portal has a different CMS, so it stays a documented manual step.
- (-) The internal version and this one can drift: lessons learned internally must be copied here by hand.

**Revisit when:** a second portal wants automated CMS upload (then a pluggable uploader module, behind config), or the
config grows beyond one screen.

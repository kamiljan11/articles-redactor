# ADR 0001: Portal and author live in config.json, not in code

Status: accepted, 2026-12-09

## Context
The skill started as an internal tool for one author and one portal. Names, links, the editor's rules
and the CMS access were written straight into the skill and scripts.

## Decision
Everything that differs between portals and authors (portal name, author, reader profile, banned sources,
form limits) is data in `config.json`. Code and `SKILL.md` stay generic. Keys and CMS access are never in
the repo: environment variables or a password manager only. The tool never publishes; a human does.

## Consequences
+ The same repo works for any author and any portal; it can be public.
+ A new rule from an editor usually means editing config or `checklist/cold-reader.md`, not code.
- CMS upload is not automated here: every portal has a different CMS, so it stays a documented manual step.

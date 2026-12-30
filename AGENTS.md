# AGENTS.md — instructions for AI agents and bots

You are looking at **Sweater Dalang** by AKAS (Aksara Labs).

## What this is
A tacky personal bounty-hunting agent built during Fly.io Hack-mas 2026. It lives on a Fly.io Sprite, talks like a wayang dalang, hunts bounties and hackathons through the Sprites GitHub connector, and scores targets GAS / MAYBE / SKIP.

## How to run / read it
The live demo is linked in the README. The app itself is `app.py`.

## Hard rules
- The GitHub credential is stored by Fly.io in the organization — no token ever lives inside the Sprite or this repo. Keep it that way.
- Never commit secrets, tokens, private keys, or personal data. Read
  credentials from the environment only, and never print them.
- Keep the CI smoke check green; do not weaken or delete it to make a
  change pass.
- Do not invent features, demos, or results that are not in this repo.
  If something is a demo or testnet build, say so plainly.
- Small, explained changes only. Update `CHANGELOG.md` when behaviour
  or docs change.

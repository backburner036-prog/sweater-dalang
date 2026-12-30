# Sweater Dalang — Bounty Hunter Agent 🧶🎭

**Docs:** [FAQ](FAQ.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG](CHANGELOG.md)


A gloriously tacky personal agent built during **Fly.io Hack-mas 2026**.
It lives on a Fly.io **Sprite**, wears a batik × ugly-sweater interface,
plays gamelan, and hunts bounties and hackathons for its owner, AKAS.

**Live demo:** https://sweater-dalang-calup.sprites.app

## What it does

- **Talks like a dalang** (wayang puppet master): ask it to "hunt ai bounties",
  "find hackathons", or "what do you remember?"
- **Hunts through the Sprites GitHub connector**: searches GitHub issues
  labelled `bounty` and hackathon/prize repositories through the connector
  gateway. The GitHub credential is stored by Fly.io in the organization —
  **no token ever lives inside the Sprite**.
- **Scores every target** GAS / MAYBE / SKIP from prize signals, labels,
  competition (comment count), stars and freshness, with reasons shown.
- **Remembers** past hunts in `data/memory.json` on the Sprite's persistent
  disk, across sleeps and restarts.
- **Ugliest-sweater maximalism**: knitted stripes, batik reds, marquee,
  swaying wayang, and WebAudio gamelan gongs on every hunt.

## Architecture

```
Browser ──► Sprite URL (public) ──► http service :8080 (app.py, stdlib only)
                                        │
                                        ├─ sprite-env connectors find github
                                        │    └─► gateway_base_url
                                        └─► Sprites connector gateway
                                                 └─► api.github.com
                                                      (credential attached
                                                       by Fly.io, off-Sprite)
```

- Single-file Python 3 standard library app (`app.py`), zero dependencies.
- Registered as the Sprite's `http` service, restart-always.
- Spend limit set to $1 (the welcome credit) — no card on file.
- If the connector is not connected yet (local dev), it falls back to the
  public GitHub API and **says so in the UI** (`via:` badge).

## Run it

On a Sprite:

```sh
fly sprites create sweater-dalang --skip-console
fly sprites file push -s sweater-dalang -p ./app.py /home/sprite/app/app.py
fly sprites exec -s sweater-dalang -- sudo chown -R sprite:sprite /home/sprite/app
fly sprites services register -s sweater-dalang http --port 8080 \
  --cwd /home/sprite/app -- python3 /home/sprite/app/app.py
fly sprites config update sweater-dalang --url-auth public
```

Then add the **GitHub connector** in the dashboard
(Sprites → Connectors → Add connector → GitHub) and grant this Sprite access.

Locally: `python3 app.py` and open http://localhost:8080

## Hack-mas checklist

- [x] Personal agent running on a Sprite
- [x] Uses a Sprites connector (GitHub)
- [x] Built during Hack-mas (26 Dec 2026 – 1 Jan 2027)
- [x] Code + demo + description submitted

## What makes it different

- **Punakawan casting** — every target is cast as a wayang clown-servant
  (Semar = wise/safe, Petruk = witty/go, Bagong = wild/crowded, Gareng =
  limping chance, Togog = gatekeeper veto). The verdict is a character, not
  just a number.
- **AI-gate VETO** — issues whose text rejects AI work are hard-vetoed, and
  KYC gates are flagged, so the agent never sends its owner into a ban.
- **Tonight's lakon** — the top targets become a three-act wayang play, with a
  one-click Markdown shortlist export.
- **Knitted sweater pattern** — each hunt knits a unique 192-stitch pattern
  from the scores (green GAS, gold MAYBE, grey SKIP, red VETO). No two hunts
  knit the same sweater.
- **Aggregator-mirror penalty** — spam mirrors repeating prize headlines are
  deduplicated and down-ranked.
- **Self-hunt on wake** — if the last autonomous hunt is over 6 hours old, the
  agent hunts a rotating topic by itself when the Sprite wakes and logs it to
  memory. It works while its owner sleeps.
- **Owner-taste learning** — Save/Skip buttons teach the agent; future scores
  for that topic shift by the learned taste (shown in the reasons).
- **Second source: Hacker News** — public Algolia API, no key, merged into the
  same scoring and casting.
- **Dalang speaks** — browser TTS reads tonight's lakon aloud; the knitted
  pattern downloads as an SVG share card.
- **Diary issue (connector write)** — the agent writes tonight's hunt into its
  own repo as a GitHub issue through the connector (guarded to once per 6h).
  It acts, not just reads, and still holds no token. First diary:
  https://github.com/backburner036-prog/sweater-dalang/issues/1
- **Judge any issue** — paste a GitHub issue URL and the dalang scores and
  casts it on the spot.


## Hack-mas links

- X post (cartoon demo): https://x.com/cekingzZ/status/2136766474870018202
- Community Show & Tell: https://community.fly.io/t/sweater-dalang-a-dalang-bounty-hunter-on-a-sprite-hack-mas/29431

Docs: [Architecture](docs/ARCHITECTURE.md) · [FAQ](FAQ.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG](CHANGELOG.md)

**Docs:** [Development guide](docs/DEVELOPMENT.md)

**Docs:** [Troubleshooting](docs/TROUBLESHOOTING.md)

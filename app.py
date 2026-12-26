#!/usr/bin/env python3
"""Sweater Dalang — a gloriously tacky personal bounty-hunting agent.

Runs on a Fly.io Sprite. Uses the Sprites GitHub connector (gateway) so no
GitHub token ever lives inside the Sprite. Falls back to the public GitHub
API only for local development, and says so loudly in the UI.
"""
import json, os, re, subprocess, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"; DATA.mkdir(exist_ok=True)
MEMORY = DATA / "memory.json"
PORT = int(os.environ.get("PORT", "8080"))

def load_memory():
    if MEMORY.exists():
        try: return json.loads(MEMORY.read_text())
        except Exception: pass
    return {"hunts": [], "saved": [], "prefs": {}, "self_hunts": [], "owner": "AKAS", "born": time.strftime("%Y-%m-%d")}

def save_memory(m):
    MEMORY.write_text(json.dumps(m, indent=2))

_connector = {"checked": 0, "base": None, "match": "unknown", "detail": ""}

def discover_connector():
    """Ask sprite-env for the GitHub connector gateway. Cached 5 min."""
    if time.time() - _connector["checked"] < 300 and _connector["match"] != "unknown":
        return _connector
    _connector["checked"] = time.time()
    for cmd in (["sprite-env", "connectors", "find", "github", "--json"],
                ["sprite-env", "connectors", "find", "github"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            txt = out.stdout.strip()
            if not txt: continue
            try:
                d = json.loads(txt)
                conn = d.get("connector") or {}
                _connector["match"] = d.get("match", "unknown")
                _connector["base"] = conn.get("gateway_base_url")
                _connector["detail"] = str(d.get("next_step", ""))[:300]
                return _connector
            except json.JSONDecodeError:
                m = re.search(r"https?://\S*gateway\S*", txt)
                if m:
                    _connector.update(match="connected", base=m.group(0).rstrip("/.,"), detail=txt[:300])
                    return _connector
                _connector["detail"] = txt[:300]
        except Exception as e:
            _connector["detail"] = f"sprite-env unavailable: {e}"
    if not _connector["base"]:
        _connector["match"] = "none"
    return _connector

def gh_get(path):
    """GET a GitHub API path via the Sprites connector gateway if connected."""
    conn = discover_connector()
    if conn["base"]:
        url = conn["base"].rstrip("/") + "/" + path.lstrip("/")
        via = "Sprites GitHub connector (no token in this Sprite)"
    else:
        url = "https://api.github.com/" + path.lstrip("/")
        via = "public GitHub API fallback (connector not connected yet)"
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "sweater-dalang-agent"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode()), via

def gh_post(path, payload):
    conn = discover_connector()
    if not conn["base"]:
        raise RuntimeError("connector not connected, diary needs the gateway")
    url = conn["base"].rstrip("/") + "/" + path.lstrip("/")
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
        headers={"Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "User-Agent": "sweater-dalang-agent"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())

PRIZE = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)\s*(k|K|usd|USD)?")
def score(item, kind):
    text = (item.get("title") or item.get("name") or "") + " " + (item.get("body") or item.get("description") or "")
    s, why = 0, []
    m = PRIZE.search(text)
    if m:
        amt = float(m.group(1).replace(",", "")) * (1000 if (m.group(2) or "").lower() == "k" else 1)
        s += min(40, amt / 50); why.append(f"prize signal ${amt:,.0f}")
    for kw, pts in [("bounty", 18), ("hackathon", 16), ("prize", 10), ("reward", 10),
                    ("good first issue", 8), ("help wanted", 6), ("deadline", 6)]:
        if kw in text.lower(): s += pts; why.append(kw)
    if kind == "issue":
        if item.get("comments", 0) <= 3: s += 8; why.append("quiet thread, less competition")
        labels = [l["name"].lower() for l in item.get("labels", [])]
        if any("bounty" in l for l in labels): s += 15; why.append("bounty label")
    else:
        if item.get("stargazers_count", 0) >= 50: s += 6; why.append(f"{item['stargazers_count']} stars")
    updated = item.get("updated_at", "")
    if updated >= time.strftime("%Y-%m", time.gmtime(time.time() - 60*86400)):
        s += 8; why.append("recently active")
    low = text.lower()
    for gate in ("no ai", "ai-generated not", "ai generated not", "humans only",
                 "no llm", "ai submissions will be", "ai-generated submissions"):
        if gate in low:
            why.append("AI-GATE: AI work rejected here")
            return round(min(s, 20)), "VETO ⛔ dalang forbids", why
    if "kyc" in low: why.append("KYC gate, owner decides")
    for coin in ("usdc", "usdt", "eth", "sol"):
        if re.search(r"\b" + coin + r"\b", low): why.append("pays in " + coin.upper()); break
    verdict = "GAS! 🔥" if s >= 55 else ("MAYBE, ask the dalang" if s >= 32 else "SKIP, save your thread")
    return round(s), verdict, why

def punakawan(r):
    """Assign a Punakawan clown-servant to each target: the dalang's cast."""
    if r["verdict"].startswith("VETO"): return "Togog 👺 the gatekeeper says no"
    if r["score"] >= 70 and r.get("comments", 9) <= 3: return "Semar 🧙 wise and safe"
    if r["score"] >= 55 and r.get("comments", 0) > 8: return "Bagong 🤪 wild, crowded stage"
    if r["score"] >= 55: return "Petruk 🎩 witty, go perform"
    if r["score"] >= 32: return "Gareng 🦶 limping chance, check first"
    return "Bilung 🐍 slippery, leave it"

def hunt(topic="bounty"):
    topic = re.sub(r"[^a-zA-Z0-9 _-]", "", topic)[:60] or "bounty"
    results, via = [], ""
    q = urllib.parse.quote(f'label:bounty state:open {topic}' if topic != "bounty" else "label:bounty state:open")
    try:
        d, via = gh_get(f"search/issues?q={q}&sort=updated&order=desc&per_page=12")
        for it in d.get("items", []):
            sc, verdict, why = score(it, "issue")
            results.append({"kind": "issue", "title": it["title"], "url": it["html_url"],
                            "repo": it["repository_url"].split("/repos/")[-1],
                            "updated": it["updated_at"][:10], "comments": it.get("comments", 0),
                            "score": sc, "verdict": verdict, "why": why})
    except Exception as e:
        results.append({"kind": "error", "title": f"issue hunt failed: {e}", "url": "#",
                        "repo": "-", "updated": "-", "score": 0, "verdict": "SKIP", "why": []})
    q2 = urllib.parse.quote(f"hackathon {topic} prize" if topic != "bounty" else "hackathon prize bounty")
    try:
        d, via = gh_get(f"search/repositories?q={q2}&sort=updated&order=desc&per_page=8")
        for it in d.get("items", []):
            sc, verdict, why = score(it, "repo")
            results.append({"kind": "repo", "title": it["full_name"], "url": it["html_url"],
                            "repo": (it.get("description") or "")[:110],
                            "updated": it["updated_at"][:10], "comments": it.get("stargazers_count", 0),
                            "score": sc, "verdict": verdict, "why": why})
    except Exception as e:
        results.append({"kind": "error", "title": f"repo hunt failed: {e}", "url": "#",
                        "repo": "-", "updated": "-", "score": 0, "verdict": "SKIP", "why": []})
    try:  # second source: Hacker News (public Algolia API, no key)
        hq = urllib.parse.quote(f"hackathon bounty {topic}" if topic != "bounty" else "hackathon bounty prize")
        req = urllib.request.Request(
            f"https://hn.algolia.com/api/v1/search?query={hq}&tags=story&hitsPerPage=5",
            headers={"User-Agent": "sweater-dalang-agent"})
        with urllib.request.urlopen(req, timeout=20) as r:
            hd = json.loads(r.read().decode())
        for it in hd.get("hits", []):
            fake = {"title": it.get("title") or "", "body": it.get("story_text") or "",
                    "comments": it.get("num_comments") or 0, "labels": [],
                    "updated_at": (it.get("created_at") or "")[:10]}
            sc, verdict, why = score(fake, "issue")
            results.append({"kind": "hacker-news", "title": fake["title"],
                            "url": it.get("url") or f"https://news.ycombinator.com/item?id={it.get('objectID')}",
                            "repo": "news.ycombinator.com", "updated": fake["updated_at"],
                            "comments": fake["comments"], "score": sc, "verdict": verdict,
                            "why": why + ["via Hacker News"]})
    except Exception:
        pass  # HN is a bonus source; GitHub hunt still stands
    taste = load_memory().get("prefs", {}).get(topic, 0)
    if taste:
        for r in results:
            if not r["verdict"].startswith("VETO"):
                r["score"] = max(0, min(100, r["score"] + taste))
                r["why"].append(f"owner taste {taste:+d}")
                r["verdict"] = "GAS! 🔥" if r["score"] >= 55 else ("MAYBE, ask the dalang" if r["score"] >= 32 else "SKIP, save your thread")
    # Aggregator/spam mirrors repeat the same prize headline dozens of times.
    seen, deduped = set(), []
    for r in sorted(results, key=lambda r: -r["score"]):
        key = re.sub(r"#\d+|\d+", "", r["title"].lower())[:70]
        if key in seen: continue
        seen.add(key)
        if "bounty-plaza" in r["repo"] or "bounty-board" in r["url"]:
            r["score"] = max(0, r["score"] - 25)
            r["why"].append("aggregator mirror, verify at source")
            r["verdict"] = "GAS! 🔥" if r["score"] >= 55 else ("MAYBE, ask the dalang" if r["score"] >= 32 else "SKIP, save your thread")
        deduped.append(r)
    results = sorted(deduped, key=lambda r: -r["score"])
    for r in results: r["punakawan"] = punakawan(r)
    top = [r for r in results if not r["verdict"].startswith(("VETO", "SKIP"))][:3]
    acts = ["Act I — Semar opens the night", "Act II — Petruk stirs the pot",
            "Act III — Bagong grabs the prize"]
    lakon = [f"{acts[i]}: {r['title'][:80]} ({r['score']}, {r['punakawan']})"
             for i, r in enumerate(top)]
    mem = load_memory()
    mem["hunts"].append({"at": time.strftime("%Y-%m-%d %H:%M"), "topic": topic,
                         "top": results[0]["title"] if results else "-", "via": via})
    mem["hunts"] = mem["hunts"][-30:]
    save_memory(mem)
    return {"topic": topic, "via": via, "results": results, "lakon": lakon,
            "connector": {k: _connector[k] for k in ("match", "detail")}}

def feedback(topic, action, title, url):
    mem = load_memory(); mem.setdefault("prefs", {}); mem.setdefault("saved", [])
    delta = 4 if action == "save" else -4
    mem["prefs"][topic] = max(-12, min(12, mem["prefs"].get(topic, 0) + delta))
    if action == "save":
        mem["saved"].append({"at": time.strftime("%Y-%m-%d %H:%M"), "topic": topic,
                             "title": title[:120], "url": url})
        mem["saved"] = mem["saved"][-30:]
    save_memory(mem)
    return {"ok": True, "prefs": mem["prefs"], "saved": len(mem["saved"])}

SELF_TOPICS = ["ai", "security", "agent", "web3", "game", "python"]
def maybe_self_hunt():
    """Personal-agent proof: hunt on its own when the Sprite wakes.
    Sprites sleep when idle, so the schedule is wake-based: if the last
    self-hunt is over 6h old, run one now in the background."""
    mem = load_memory(); mem.setdefault("self_hunts", [])
    last = mem["self_hunts"][-1]["epoch"] if mem["self_hunts"] else 0
    if time.time() - last < 6 * 3600:
        return False
    topic = SELF_TOPICS[len(mem["self_hunts"]) % len(SELF_TOPICS)]
    def run():
        try:
            d = hunt(topic)
            m = load_memory(); m.setdefault("self_hunts", [])
            m["self_hunts"].append({"epoch": int(time.time()),
                                    "at": time.strftime("%Y-%m-%d %H:%M"), "topic": topic,
                                    "top": d["results"][0]["title"] if d["results"] else "-"})
            m["self_hunts"] = m["self_hunts"][-30:]; save_memory(m)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()
    return True

def diary(topic="bounty"):
    """Write tonight's hunt into the agent's own repo as a GitHub issue,
    through the connector. Guarded to once per 6h so visitors cannot spam."""
    mem = load_memory()
    if time.time() - mem.get("last_diary", 0) < 6 * 3600:
        return {"ok": False, "reason": "diary already written in the last 6 hours",
                "url": mem.get("last_diary_url", "")}
    d = hunt(topic)
    lines = [f"## Tonight's lakon ({topic})", ""]
    lines += [f"- {a}" for a in d["lakon"]] or ["- No worthy cast tonight."]
    lines += ["", "## Top targets", ""]
    for r in d["results"][:5]:
        lines.append(f"- **{r['verdict']} {r['score']}** [{r['title'][:90]}]({r['url']})"
                     f" — cast: {r['punakawan']}")
    lines += ["", f"_Written by Sweater Dalang from its Fly.io Sprite via the "
              f"Sprites GitHub connector. No GitHub token lives in the Sprite. "
              f"Source: {d['via']}._"]
    issue = gh_post("repos/backburner036-prog/sweater-dalang/issues",
                    {"title": f"🧶 Dalang diary: {topic} hunt {time.strftime('%Y-%m-%d %H:%M')}",
                     "body": "\n".join(lines)})
    mem = load_memory(); mem["last_diary"] = int(time.time())
    mem["last_diary_url"] = issue.get("html_url", ""); save_memory(mem)
    return {"ok": True, "url": issue.get("html_url", ""), "number": issue.get("number")}

def judge(url):
    m = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)/issues/(\d+)", url or "")
    if not m:
        return {"ok": False, "reason": "paste a GitHub issue URL"}
    owner, repo, num = m.groups()
    it, via = gh_get(f"repos/{owner}/{repo}/issues/{num}")
    sc, verdict, why = score(it, "issue")
    r = {"title": it["title"], "url": it["html_url"], "score": sc, "verdict": verdict,
         "why": why, "comments": it.get("comments", 0), "repo": f"{owner}/{repo}"}
    if "bounty-plaza" in it["title"] or "bounty-board" in r["repo"]:
        r["score"] = max(0, r["score"] - 25)
        r["why"].append("aggregator mirror, verify at source")
        r["verdict"] = "GAS! 🔥" if r["score"] >= 55 else ("MAYBE, ask the dalang" if r["score"] >= 32 else "SKIP, save your thread")
    r["punakawan"] = punakawan(r)
    return {"ok": True, "via": via, "result": r}

def chat(msg):
    m = msg.lower()
    if any(w in m for w in ("hunt", "bounty", "hackathon", "find", "money", "cuan")):
        topic = "bounty"
        for t in ("ai", "agent", "web3", "crypto", "python", "rust", "video", "game", "security"):
            if t in m: topic = t
        return {"reply": f"The gamelan strikes! Hunting '{topic}' through the GitHub connector…",
                "action": "hunt", "topic": topic}
    if "who" in m or "you" in m:
        return {"reply": "I am Sweater Dalang, AKAS's personal agent. I live on a Fly.io Sprite, "
                         "wear a batik-meets-ugly-sweater, play gamelan, and hunt bounties through "
                         "the Sprites GitHub connector — my Sprite never holds a GitHub token."}
    if "memory" in m or "remember" in m:
        mem = load_memory()
        return {"reply": f"I remember {len(mem['hunts'])} hunts and {len(mem['saved'])} saved targets, "
                         f"kept on this Sprite's disk since {mem['born']}."}
    return {"reply": "Ask me to 'hunt ai bounties', 'find hackathons', or 'what do you remember?' — "
                     "the dalang pulls the strings, the sweater does the rest. 🧶"}

HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sweater Dalang — Bounty Hunter Agent</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;
background:repeating-linear-gradient(45deg,#7b1e3b 0 28px,#a4133c 28px 56px,#5c0e2e 56px 84px);color:#fff8e1}
.knit{height:34px;background:repeating-linear-gradient(90deg,#ffd166 0 18px,#06d6a0 18px 36px,#ef476f 36px 54px,#118ab2 54px 72px);
border-top:6px dashed #fff;border-bottom:6px dashed #fff}
header{text-align:center;padding:18px 10px 4px}
h1{font-size:clamp(30px,6vw,58px);margin:0;text-shadow:3px 3px 0 #06d6a0,6px 6px 0 #118ab2;letter-spacing:1px}
.sub{font-size:clamp(14px,2.4vw,20px);color:#ffd166}
marquee{background:#118ab2;color:#fff;font-weight:bold;padding:6px 0;border-block:3px dotted #ffd166}
main{max-width:980px;margin:16px auto;padding:0 14px 30px}
.card{background:#fff8e1;color:#3d0c02;border:5px ridge #ffd166;border-radius:18px;padding:16px;margin:14px 0;
box-shadow:8px 8px 0 rgba(0,0,0,.35)}
button{background:#ef476f;color:#fff;border:3px outset #ffd166;border-radius:12px;padding:10px 16px;
font:inherit;font-weight:bold;cursor:pointer}button:hover{background:#06d6a0;color:#073b2a}
input,select{font:inherit;padding:10px;border:3px inset #118ab2;border-radius:10px;width:min(420px,90%)}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.badge{display:inline-block;background:#118ab2;color:#fff;border-radius:999px;padding:2px 10px;font-size:13px}
.gas{background:#06d6a0;color:#073b2a}.maybe{background:#ffd166;color:#5c3d00}.skip{background:#bbb;color:#333}
li{margin:10px 0}a{color:#a4133c;font-weight:bold}
#chatlog{max-height:240px;overflow:auto;background:#073b2a;color:#d8ffe9;border-radius:12px;padding:12px}
.wayang{font-size:64px;animation:sway 2.4s ease-in-out infinite;display:inline-block}
@keyframes sway{0%,100%{transform:rotate(-6deg)}50%{transform:rotate(6deg) translateY(-6px)}}
.blink{animation:blink 1s steps(2) infinite}@keyframes blink{50%{opacity:.25}}
small{color:#6b4a2b}footer{text-align:center;padding:14px;color:#ffd166}
</style></head><body>
<div class="knit"></div>
<header><div class="wayang">🎭</div>
<h1>SWEATER DALANG</h1>
<div class="sub">🧶 AKAS's personal bounty-hunting agent — batik × ugly sweater × gamelan 🪘</div></header>
<marquee>★ LIVING ON A FLY.IO SPRITE ★ HUNTING VIA THE SPRITES GITHUB CONNECTOR ★ NO TOKEN IN THE SPRITE ★ GAS OR SKIP, THE DALANG DECIDES ★</marquee>
<main>
<section class="card"><h2>🗣️ Talk to the dalang</h2>
<div id="chatlog"><div><b>Dalang:</b> Sugeng rawuh! Ask me to hunt bounties, or press the big pink button.</div></div>
<p class="row"><input id="msg" placeholder="hunt ai bounties…" onkeydown="if(event.key==='Enter')send()">
<button onclick="send()">Send 🪘</button></p>
<small>How to play: type a hunt (try “hunt security”), or pick a topic below. I score every target
GAS / MAYBE / SKIP and remember our hunts on this Sprite's disk.</small></section>

<section class="card"><h2>🎯 Bounty hunt</h2>
<p class="row"><select id="topic"><option>bounty</option><option>ai</option><option>agent</option>
<option>security</option><option>web3</option><option>python</option><option>rust</option><option>game</option></select>
<button onclick="hunt()">HUNT NOW 🔥</button> <span id="via" class="badge">connector: checking…</span></p>
<ol id="results"><li>No hunt yet. The sweater is warming up…</li></ol></section>

<section class="card"><h2>🎭 Tonight's lakon (the dalang's shortlist story)</h2>
<div id="lakon">Run a hunt and the dalang casts tonight's play from the top targets.</div>
<p class="row"><button onclick="copyShortlist()">Copy shortlist 📋</button>
<button onclick="speakLakon()">Dalang speaks 🔊</button>
<button onclick="downloadPattern()">Download sweater pattern 🧶</button></p>
<h3>🧶 Sweater pattern knitted from this hunt</h3>
<div id="knit" style="display:grid;grid-template-columns:repeat(24,1fr);gap:2px"></div>
<small>Every stitch is a scored target: green GAS, gold MAYBE, grey SKIP, red VETO.
No two hunts knit the same sweater.</small></section>

<section class="card"><h2>⚖️ Judge any GitHub issue</h2>
<p class="row"><input id="judgeurl" placeholder="https://github.com/owner/repo/issues/123">
<button onclick="judge()">Judge it 🎭</button></p><div id="judged"></div>
<p class="row"><button onclick="writeDiary()">Write tonight's diary issue 📓</button>
<span id="diaryout"></span></p>
<small>The diary is written into my own repo through the Sprites GitHub connector —
I act, not just read, and still hold no token. Guarded to once per 6 hours.</small></section>

<section class="card"><h2>🧠 Sprite memory</h2><div id="memory">loading…</div></section>
</main>
<footer>Built during Fly.io Hack-mas 2026 · runs on Sprites · GitHub via Sprites connector gateway
<span class="blink">★</span></footer>
<div class="knit"></div>
<script>
const $=id=>document.getElementById(id);
function gong(){try{const c=new (window.AudioContext||window.webkitAudioContext)();
[196,294,392].forEach((f,i)=>{const o=c.createOscillator(),g=c.createGain();o.frequency.value=f;
o.type='sine';g.gain.setValueAtTime(.18,c.currentTime+i*.12);
g.gain.exponentialRampToValueAtTime(.001,c.currentTime+i*.12+1.1);
o.connect(g).connect(c.destination);o.start(c.currentTime+i*.12);o.stop(c.currentTime+i*.12+1.2)})}catch(e){}}
async function hunt(topic){topic=topic||$('topic').value;gong();
$('results').innerHTML='<li>🪘 gamelan rolling, hunting “'+topic+'”…</li>';
const d=await (await fetch('/api/hunt?topic='+encodeURIComponent(topic))).json();
$('via').textContent='via: '+d.via;
$('results').innerHTML=d.results.map(r=>{
const cls=r.verdict.startsWith('GAS')?'gas':r.verdict.startsWith('MAYBE')?'maybe':'skip';
return `<li><span class="badge ${cls}">${r.verdict} · ${r.score}</span>
<a href="${r.url}" target="_blank" rel="noopener">${r.title}</a><br>
<button onclick="fb('${d.topic}','save',this)" data-t="${r.title.replace(/"/g,'')}" data-u="${r.url}">Save ⭐</button>
<button onclick="fb('${d.topic}','skip',this)" data-t="${r.title.replace(/"/g,'')}" data-u="${r.url}">Skip 🚫</button><br>
<small>${r.kind} · ${r.repo} · updated ${r.updated} · cast: ${r.punakawan||''} · ${r.why.join(', ')||'no strong signals'}</small></li>`}).join('');
window._last=d;
$('lakon').innerHTML=(d.lakon&&d.lakon.length)?'<ol>'+d.lakon.map(a=>'<li>'+a+'</li>').join('')+'</ol>':'No worthy cast tonight.';
const cols=r=>r.verdict.startsWith('GAS')?'#06d6a0':r.verdict.startsWith('MAYBE')?'#ffd166':r.verdict.startsWith('VETO')?'#ef476f':'#bbb';
$('knit').innerHTML=Array.from({length:192},(_,i)=>{const r=d.results[i%d.results.length];
return `<div title="${r.title}" style="height:14px;border-radius:3px;background:${cols(r)};opacity:${.35+Math.min(.65,r.score/120)}"></div>`}).join('');
loadMemory()}
function copyShortlist(){const d=window._last;if(!d)return;
const md='# Sweater Dalang shortlist: '+d.topic+'\n'+d.results.slice(0,5).map(r=>
`- [${r.verdict} ${r.score}] [${r.title}](${r.url}) — ${r.punakawan}`).join('\n');
navigator.clipboard.writeText(md);$('lakon').innerHTML+='<p><b>Copied!</b> Paste it anywhere.</p>'}
async function fb(topic,action,btn){const d=await (await fetch('/api/feedback?topic='+topic+'&action='+action+
'&title='+encodeURIComponent(btn.dataset.t)+'&url='+encodeURIComponent(btn.dataset.u))).json();
btn.textContent=action==='save'?'Saved ⭐ taste '+JSON.stringify(d.prefs):'Skipped 🚫 taste '+JSON.stringify(d.prefs)}
function speakLakon(){const d=window._last;if(!d||!window.speechSynthesis)return;
speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(
'Tonight\'s lakon. '+(d.lakon||[]).join('. ')+'. Gas or skip, the dalang decides.');
u.rate=1.08;u.pitch=1.35;u.lang='en-US';speechSynthesis.speak(u)}
function downloadPattern(){const d=window._last;if(!d)return;
const cols=r=>r.verdict.startsWith('GAS')?'#06d6a0':r.verdict.startsWith('MAYBE')?'#ffd166':r.verdict.startsWith('VETO')?'#ef476f':'#bbbbbb';
let cells='';for(let i=0;i<192;i++){const r=d.results[i%d.results.length];
cells+=`<rect x="${(i%24)*20}" y="${Math.floor(i/24)*20}" width="18" height="18" rx="3" fill="${cols(r)}"/>`}
const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="480" height="220"><rect width="480" height="220" fill="#7b1e3b"/>${cells}<text x="10" y="205" fill="#ffd166" font-family="sans-serif" font-size="14">Sweater Dalang pattern: ${d.topic}</text></svg>`;
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
a.download='sweater-pattern-'+d.topic+'.svg';a.click()}
async function judge(){const u=$('judgeurl').value.trim();if(!u)return;gong();
$('judged').textContent='The dalang examines…';
const d=await (await fetch('/api/judge?url='+encodeURIComponent(u))).json();
$('judged').innerHTML=d.ok?`<span class="badge">${d.result.verdict} · ${d.result.score}</span>
<a href="${d.result.url}" target="_blank" rel="noopener">${d.result.title}</a><br>
<small>cast: ${d.result.punakawan} · ${d.result.why.join(', ')}</small>`:'⛔ '+d.reason}
async function writeDiary(){$('diaryout').textContent='writing via connector…';gong();
const d=await (await fetch('/api/diary?topic='+$('topic').value)).json();
$('diaryout').innerHTML=d.url?`<a href="${d.url}" target="_blank" rel="noopener">diary issue 📓</a>`
+(d.ok?'':' (already written, guarded)'):'⛔ '+d.reason}
async function send(){const m=$('msg').value.trim();if(!m)return;$('msg').value='';gong();
$('chatlog').innerHTML+=`<div><b>You:</b> ${m}</div>`;
const d=await (await fetch('/api/chat?msg='+encodeURIComponent(m))).json();
$('chatlog').innerHTML+=`<div><b>Dalang:</b> ${d.reply}</div>`;
$('chatlog').scrollTop=1e6;if(d.action==='hunt')hunt(d.topic)}
async function loadMemory(){const m=await (await fetch('/api/memory')).json();
$('memory').innerHTML=`Owner <b>${m.owner}</b> · born ${m.born} · ${m.hunts.length} hunts remembered`+
(m.hunts.length?'<ul>'+m.hunts.slice(-5).reverse().map(h=>`<li>${h.at} — ${h.topic}: ${h.top}</li>`).join('')+'</ul>':'')}
fetch('/api/status').then(r=>r.json()).then(s=>{$('via').textContent='connector: '+s.connector.match});
loadMemory();
const _demo=new URLSearchParams(location.search).get('demo');
if(_demo){$('topic').value=_demo;hunt(_demo)}
</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        maybe_self_hunt()
        if u.path == "/api/feedback":
            self.send_json(feedback(q.get("topic", ["bounty"])[0], q.get("action", ["save"])[0],
                                    q.get("title", [""])[0], q.get("url", [""])[0]))
        elif u.path == "/api/diary":
            try: self.send_json(diary(q.get("topic", ["bounty"])[0]))
            except Exception as e: self.send_json({"ok": False, "reason": str(e)[:200]})
        elif u.path == "/api/judge":
            try: self.send_json(judge(q.get("url", [""])[0]))
            except Exception as e: self.send_json({"ok": False, "reason": str(e)[:200]})
        elif u.path == "/api/hunt":
            self.send_json(hunt(q.get("topic", ["bounty"])[0]))
        elif u.path == "/api/chat":
            self.send_json(chat(q.get("msg", [""])[0]))
        elif u.path == "/api/memory":
            self.send_json(load_memory())
        elif u.path == "/api/status":
            c = discover_connector()
            self.send_json({"ok": True, "agent": "sweater-dalang",
                            "connector": {k: c[k] for k in ("match", "detail")},
                            "on_sprite": os.path.exists("/.fly") or bool(os.environ.get("SPRITE_NAME")),
                            "self_hunts": load_memory().get("self_hunts", [])[-3:],
                            "prefs": load_memory().get("prefs", {})})
        elif u.path == "/healthz":
            self.send_json({"ok": True})
        else:
            body = HTML.encode()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)

if __name__ == "__main__":
    print(f"Sweater Dalang on :{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()

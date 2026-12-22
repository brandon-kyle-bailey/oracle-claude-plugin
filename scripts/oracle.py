#!/usr/bin/env python3
"""SDLC gate engine. Python standard library only. Works with any language."""
import argparse, base64, datetime, fnmatch, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent


def place(var, new, old):
    """Continue to use the directory of the earlier name (sdlc) if only that directory exists."""
    if os.environ.get(var): return Path(os.environ[var])
    return Path.home() / old if (Path.home() / old).is_dir() and not (Path.home() / new).exists() else Path.home() / new


HOME, DIR = place("ORACLE_PLUGIN_HOME", ".oracle", ".sdlc"), place("ORACLE_PLUGIN_DIR", "Documents/oracle", "Documents/sdlc")
GATES = ["G1", "G2", "G3", "G4", "G6", "G7"]  # phase 5 has no gate: the person reviews each code PR
# The policy can override each role: "models": {"engineer": {"model": "opus", "effort": "high"}}
MODELS = {r: {"model": m, "effort": e} for m, e, rs in (
    ("opus", "xhigh", "proof-engineer"),
    ("opus", "high", "architect planner spec-author spec-critic reviewer approver incident-lead escalation"),
    ("sonnet", "high", "product-lead designer qa-lead test-author engineer"),
    ("sonnet", "medium", "release-lead"),
    ("haiku", "low", "clerk")) for r in rs.split()}
DEFAULT_CONFIG = {
    "version": 1,
    "models": {},
    "wip_limit": 3,
    "max_changed_lines": 400,
    "max_repair_attempts": 2,
    "enforce_code_gate": True,
    "required_signatures": 1,
    "review_lenses": ["correctness", "security"],
    "ste_paths": [".oracle/**/*.md", "docs/**/*.md"],
    # A ticket can change these files without ownership. An entry that ends with / is a directory at any depth.
    "test_paths": ["test_*", "*_test.*", "*.test.*", "*.spec.*", "*_spec.*", "*Test.*", "*Tests.*", "conftest.py",
                   "test/", "tests/", "__tests__/", "spec/", "testdata/", "fixtures/", "__snapshots__/"],
    "command_timeout_seconds": 1800,
    "default_branch": "",
    "branch": "oracle/{initiative}/{ticket}",
    "pr_command": ["gh", "api", "-X", "POST", "repos/{repo}/pulls", "-f", "title={title}", "-f", "head={branch}",
                   "-f", "base={base}", "-F", "body=@{body}", "-F", "draft=true", "--jq", ".html_url"],
    "assignee": "@me",
    "phases": {
        "G1": {"name": "Ideation", "docs": ["opportunity-brief.md"], "optional": ["spike-report.md"],
               "advisors": ["Product", "Engineering lead"]},
        "G2": {"name": "Definition", "docs": ["prd.md"], "optional": ["design-spec.md"],
               "advisors": ["Product manager", "Tech lead", "Design"]},
        "G3": {"name": "Architecture", "docs": ["rfc.md", "properties.json"],
               "optional": ["adr/*.md", "api-contract.*"],
               "advisors": ["Principal engineer", "Architecture board"]},
        "G4": {"name": "Planning", "docs": ["tickets.json", "micro-specs.md", "test-matrix.md"],
               "optional": ["specs/**/*"], "advisors": ["Tech lead", "Product manager", "QA"]},
        "G6": {"name": "Release", "docs": ["prr-checklist.md", "runbook.md", "release-notes.md"], "optional": [],
               "advisors": ["Tech lead", "SRE"]},
        "G7": {"name": "Post-delivery", "docs": ["pdr.md"], "optional": ["postmortem.md"],
               "advisors": ["Product manager", "Engineering lead"]},
    },
    "tiers": {"T1": [], "T2": ["G3", "G4", "G6"], "T3": ["G1", "G2", "G3", "G4", "G6", "G7"]},
}
BYPASS = [r"\bsorry\b", r"\badmit\b", r"\bAdmitted\b", r"\baxiom\b", r"\{:axiom\}", r"\bassume\b", r"\bASSUME\b",
          r"\{:verify\s+false\}", r"\{:extern\b", r"external_body", r"assume_specification", r"\bPROOF\s+OMITTED\b",
          r"\{:only\b", r"__CPROVER_assume", r"__ESBMC_assume"]
UNAPPROVED = {"utilize": "use", "utilise": "use", "leverage": "use", "commence": "start", "terminate": "stop",
              "facilitate": "help", "prior to": "before", "subsequent to": "after", "in order to": "to",
              "due to the fact that": "because", "in the event that": "if", "a number of": "some",
              "ascertain": "find", "endeavor": "try", "aforementioned": "(name the thing)", "via": "through",
              "e.g.": "for example", "i.e.": "that is", "etc.": "(complete the list)", "should": "must (or can)"}
CONTRACTION = re.compile(r"\b(?:\w+n't|(?:it|that|there|what|who|here|let)'s|\w+'(?:re|ve|ll)|I'm)\b", re.I)
IRREGULAR = "done made sent written read run built kept held set put cut shown given taken known found lost seen".split()
PASSIVE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?(?:\w+ed|" + "|".join(IRREGULAR) + r")\b", re.I)


class Fail(Exception):
    pass


def sh(args, cwd=None, check=True, timeout=None, env=None):
    p = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
    if check and p.returncode:
        raise Fail(f"Command failed: {' '.join(map(str, args))}\n{(p.stderr or p.stdout).strip()[-1500:]}")
    return p


def git(root, *a, check=True):
    return sh(["git", "-C", root, *a], check=check).stdout.strip()


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except FileNotFoundError:
        if default is not None:
            return default
        raise Fail(f"Missing file: {p}")
    except json.JSONDecodeError as e:
        raise Fail(f"Invalid JSON in {p}: {e}")


def save(p, o):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, indent=2, sort_keys=False) + "\n")


class Ctx:
    """Where the code is, and where the process files are.
    desk mode: process files are in ~/Documents/oracle, and the code repository stays clean.
    repo mode: process files are in .oracle in the code repository."""
    def __init__(self, code, store, key=None):
        self.code, self.store, self.key = code, Path(store), key  # key is empty in repo mode


def toplevel(p):
    r = sh(["git", "-C", p, "rev-parse", "--show-toplevel"], check=False)
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 and r.stdout.strip() else None


def slug(root):
    """owner/repo from the origin URL. It also works with a cloud Git proxy URL."""
    u = git(root, "remote", "get-url", "origin", check=False)
    m = re.search(r"([^/:]+)/([^/]+?)(?:\.git)?/?$", u)
    if not m: raise Fail(f"{root} has no origin remote with the form owner/repository.")
    return f"{m[1]}/{m[2]}"


def repo_key(root): return re.sub(r"[^a-z0-9._-]", "-", slug(root).lower().replace("/", "--"))


def context(cwd=None, repo=None):
    """Return the context of a registered repository, or None."""
    code = toplevel(cwd or os.getcwd())
    if code and (code / ".oracle/config.json").is_file(): return Ctx(code, code / ".oracle")
    k = repo
    if not k and code and git(code, "remote", "get-url", "origin", check=False):
        try: k = repo_key(code)
        except Fail: return None
    if not k:  # inside the process directory
        here = Path(cwd or os.getcwd()).resolve(); base = (DIR / "repos").resolve()
        if base in here.parents: k = here.relative_to(base).parts[0]; code = None
    return Ctx(code, DIR / "repos" / k, k) if k and (DIR / "repos" / k / "config.json").is_file() else None


def need_code(x):
    if not x.code: raise Fail("Run this command in the code repository or in the ticket worktree.")
    return x.code


def config(x):
    c = json.loads(json.dumps(DEFAULT_CONFIG)); c.update(load(x.store / "config.json"))
    return c


def models(c):
    bad = [k for k, v in c["models"].items() if k not in MODELS or not isinstance(v, dict) or not v.get("model") or set(v) - {"model", "effort"}
           or v.get("effort", "high") not in ("low", "medium", "high", "xhigh", "max")]
    if bad: raise Fail(f"The policy has an incorrect model entry: {', '.join(bad)}. Roles: {', '.join(sorted(MODELS))}")
    return {r: {**d, **c["models"].get(r, {})} for r, d in MODELS.items()}


def idir(x, i):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", i or ""):
        raise Fail("The initiative ID must contain only lower-case letters, digits, and hyphens.")
    d = x.store / "initiatives" / i
    if not (d / "state.json").is_file(): raise Fail(f"Unknown initiative: {i}")
    return d


def show(root, ref, path):
    p = subprocess.run(["git", "-C", str(root), "show", f"{ref}:{path}"], capture_output=True)
    return p.stdout.decode() if p.returncode == 0 else None


def ref_exists(root, r): return bool(git(root, "rev-parse", "-q", "--verify", r, check=False))


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---------- STE lint ----------
def ste_blocks(text):
    """Yield (line, kind, prose). Code, front matter, quotes, and comments are excluded."""
    lines, fence, front = text.splitlines(), None, False
    buf, start, kind = [], 0, "text"
    def flush():
        nonlocal buf
        r = (start, kind, " ".join(buf)) if buf else None
        buf = []
        return r
    comment = False
    for n, raw in enumerate(lines, 1):
        s = raw.strip()
        if n == 1 and s == "---":
            front = True; continue
        if front:
            front = s != "---"; continue
        m = re.match(r"(`{3,}|~{3,})", s)
        if m:
            r = flush()
            if r: yield r
            fence = None if fence and s.startswith(fence) else (fence or m.group(1)); continue
        if fence: continue
        if s.startswith("<!--"): comment = True
        if comment:
            comment = "-->" not in s; continue
        if not s or s.startswith((">", "#")) or raw.startswith("    ") and not buf:
            r = flush()
            if r: yield r
            continue
        if s.startswith("|"):
            r = flush()
            if r: yield r
            if not re.fullmatch(r"[|\s:\-]+", s):
                for cell in s.strip("|").split("|"):
                    if cell.strip(): yield (n, "text", cell.strip())
            continue
        li = re.match(r"(?:([-*+])|(\d+[.)]))\s+(?:\[[ xX]\]\s*)?(.*)", s)
        if li:
            r = flush()
            if r: yield r
            start, kind, buf = n, ("step" if li.group(2) else "text"), [li.group(3)]
        else:
            if not buf: start, kind = n, "text"
            buf.append(s)
    r = flush()
    if r: yield r


def ste_lint(text):
    out = []
    for line, kind, prose in ste_blocks(text):
        p = re.sub(r"`[^`]*`", "CODE", prose)
        p = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", p)
        p = re.sub(r"https?://\S+", "LINK", p)
        p = re.sub(r"\"[^\"]*\"|“[^”]*”", "QUOTE", p)
        p = re.sub(r"[*_]{1,3}", "", p)
        low = p.lower()
        for bad, good in UNAPPROVED.items():
            if re.search(r"(?<!\w)" + re.escape(bad) + (r"(?!\w)" if bad[-1] != "." else ""), low):
                out.append((line, "error", f'Do not use "{bad}". Use "{good}".'))
        for m in CONTRACTION.finditer(p):
            out.append((line, "error", f'Do not use the contraction "{m.group(0)}".'))
        limit = 20 if kind == "step" else 25
        for s in re.split(r"(?<=[.!?:])\s+(?=[A-Z0-9])", p):
            w = len(re.findall(r"[A-Za-z0-9][\w'./-]*", s))
            if w > limit:
                out.append((line, "error", f"The sentence has {w} words. The limit is {limit}."))
            if PASSIVE.search(s):
                out.append((line, "warning", f'Possible passive voice: "{PASSIVE.search(s).group(0)}".'))
    return out


# ---------- Git ----------
def default_branch(root, name=""):
    if name: return name
    r = git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False)
    if r: return r.split("/", 1)[1]
    for b in ("main", "master"):
        if ref_exists(root, f"refs/remotes/origin/{b}") or ref_exists(root, f"refs/heads/{b}"): return b
    raise Fail(f"Cannot find the default branch of {root}. Set default_branch in the config.")


def main_ref(root, name=""):
    b = default_branch(root, name)
    return f"origin/{b}" if ref_exists(root, f"refs/remotes/origin/{b}") else b


def fetch(root):
    if git(root, "remote", check=False):
        p = sh(["git", "-C", root, "fetch", "-q", "origin", "+refs/heads/*:refs/remotes/origin/*"], check=False)
        if p.returncode: print(f"Warning: cannot fetch {root}. The state can be old.", file=sys.stderr)


def assign_pr(repo, url, who):
    """Assign a new PR. "@me" is the GitHub account of `gh`. A failure gives a warning, because the PR is already open."""
    if not who: return
    try:
        n = re.search(r"/pull/(\d+)", url)
        if not n: raise Fail("the PR number is not known")
        login = sh(["gh", "api", "user", "--jq", ".login"], check=False, timeout=20).stdout.strip() if who == "@me" else who
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", login): raise Fail("gh did not give the login of a person")
        # GitHub accepts the request and ignores a login that has no access, so examine the result.
        p = sh(["gh", "api", "-X", "POST", f"repos/{repo}/issues/{n[1]}/assignees", "-f", f"assignees[]={login}", "--jq", ".assignees[].login"], check=False, timeout=20)
        if login.lower() not in p.stdout.lower().split(): raise Fail(f"GitHub did not assign {login}")
    except (Fail, OSError, subprocess.SubprocessError) as e:
        print(f"WARNING: The PR is open, but it has no assignee: {e}. Assign the PR to the person with a GitHub tool.", file=sys.stderr)


def open_pr(root, cfg, title, body, base, branch, draft):
    """Create a PR, or update the open PR of this branch."""
    f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False); f.write(body); f.close()
    repo = slug(root); own = repo.split("/")[0]
    v = {"title": title, "body": f.name, "base": base, "branch": branch, "repo": repo}
    cmd = [re.sub(r"\{(\w+)\}", lambda m: v.get(m[1], m[0]), c) for c in cfg["pr_command"]]
    if not draft: cmd = ["draft=false" if c == "draft=true" else c for c in cmd if c != "--draft"]
    try:
        if cmd[:2] == ["gh", "api"]:
            q = sh(["gh", "api", f"repos/{repo}/pulls?state=open&head={own}:{branch}", "--jq", ".[0].number // empty"], check=False).stdout.strip()
            if q.isdigit():
                return sh(["gh", "api", "-X", "PATCH", f"repos/{repo}/pulls/{q}", "-F", f"body=@{f.name}", "--jq", ".html_url"]).stdout.strip()
        url = sh(cmd, cwd=root).stdout.strip()
    except (Fail, FileNotFoundError) as e:
        raise Fail(f"The branch is on the remote, but the PR was not created: {e}\nCreate it with a GitHub tool: repository {repo}, "
                   f"head {branch}, base {base}, draft {str(draft).lower()}, title '{title}', body from {f.name}. Then assign the PR to the person.")
    assign_pr(repo, url, cfg["assignee"]); return url


# ---------- documents, gates, approvals ----------
def matches(rel, pats): return any(fnmatch.fnmatch(rel, p.replace("**/", "")) for p in pats)


def gate_patterns(cfg, gate): return cfg["phases"][gate]["docs"] + cfg["phases"][gate]["optional"]


def gate_files(d, cfg, gate):
    pats = gate_patterns(cfg, gate)
    return sorted(p for p in d.rglob("*") if p.is_file() and matches(p.relative_to(d).as_posix(), pats))


def blob(b): return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
def digest(m): return sha("".join(f"{k}\0{v}\n" for k, v in sorted(m.items())).encode())



def waivers(d, cfg, gate):
    """The documents of this gate that do not apply, with the reasons."""
    na = load(d / "state.json").get("not_applicable", {})
    return {k: v for k, v in sorted(na.items()) if k in cfg["phases"][gate]["optional"]}


def gate_hash(d, cfg, gate):
    """A waiver is part of the decision, so a new waiver also removes the approval."""
    m = {p.relative_to(d).as_posix(): blob(p.read_bytes()) for p in gate_files(d, cfg, gate)}
    return digest({**m, **{f"not applicable: {k}": blob(v.encode()) for k, v in waivers(d, cfg, gate).items()}})


def tree_map(root, ref, path):
    out = {}
    for l in git(root, "ls-tree", "-r", ref, "--", path, check=False).splitlines():
        meta, f = l.split("\t", 1); out[f] = meta.split()[2]
    return out


def approvals(d):
    p = d / "approvals.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.is_file() else []


def required_gates(d, cfg): return cfg["tiers"][load(d / "state.json")["tier"]]


def doc_problems(x, d, cfg, gate):
    st, out = load(d / "state.json"), []
    files = [p.relative_to(d).as_posix() for p in gate_files(d, cfg, gate)]
    for pat in cfg["phases"][gate]["docs"]:
        if not any(matches(f, [pat]) for f in files): out.append(f"Missing document: {pat}")
    for pat in cfg["phases"][gate]["optional"]:
        if pat.startswith(("specs", "postmortem")): continue
        if not any(matches(f, [pat]) for f in files) and pat not in st.get("not_applicable", {}):
            out.append(f"Missing document: {pat}. Write it, or record why it does not apply: oracle na {d.name} '{pat}' --reason ...")
    for f in files:
        if not f.endswith(".md"): continue
        t = (d / f).read_text()
        if "{{" in t: out.append(f"{f} contains unfilled {{{{placeholders}}}}")
        if f != "micro-specs.md": out += [f"{f}:{l}: STE: {m}" for l, sev, m in ste_lint(t) if sev == "error"]
    if gate == "G3": out += property_problems(d)
    if gate == "G4": out += ticket_problems(d, cfg)
    if gate == "G6":
        for t in tickets(d):
            if not is_merged(x, d, t["id"], cfg): out.append(f"{t['id']} is not merged with passing evidence")
    return out


def gate_status(x, d, cfg, gate):
    h, rec = gate_hash(d, cfg, gate), [a for a in approvals(d) if a["gate"] == gate]
    return status_of(rec, h, load(d / "gates" / f"{gate}.json", {}).get("hash") == h, 1 if x.key else cfg["required_signatures"])


def status_of(rec, h, submitted, need=1):
    last = max([i for i, a in enumerate(rec) if a["action"] == "reopen"], default=-1); rec = rec[last + 1:]
    cur = [a for a in rec if a["hash"] == h]
    if cur and cur[-1]["action"] == "changes": return "changes requested: " + (cur[-1]["note"] or "no note")
    n = len({a["by"] for a in cur if a["action"] == "approve"})
    if n >= need: return "approved"
    if n: return f"signed {n}/{need}"
    if submitted: return "waits for your decision"
    return "changed after approval" if any(a["action"] == "approve" for a in rec) else "pending"


def need_prior(x, d, cfg, gate, include=False):
    req = required_gates(d, cfg)
    if gate not in req: raise Fail(f"{gate} is not a gate for this tier. Gates: {', '.join(req)}")
    for g in req[:req.index(gate) + include]:
        s = gate_status(x, d, cfg, g)
        if s != "approved": raise Fail(f"{g} is not approved ({s}).")


def record_decision(z):
    """Record a decision that a hook read from the desk page."""
    s = DIR / "repos" / re.sub(r"[^\w.-]", "", str(z["repo"])); d = s if z["gate"] == "SETUP" else s / "initiatives" / re.sub(r"[^\w-]", "", str(z["initiative"]))
    if not (s / "config.json").is_file() or z["gate"] not in GATES + ["SETUP"] or z["action"] not in ("approve", "changes"): raise Fail("The decision is for work that is not on this machine")
    if any(a.get("decided") == z["at"] for a in approvals(d)): return None
    return record_approval(Ctx(None, s, s.name), z["initiative"], z["gate"], z.get("note", ""), z["action"], want=z["hash"], by="desk page", decided=z["at"])


def record_approval(x, i, gate, note, action="approve", want=None, by=None, decided=None):
    """Only the approval hooks call this function: for a command that the person types, or for a button on the desk page."""
    cfg = config(x)
    if gate == "SETUP": d, h, name = x.store, setup_hash(x), x.key or "this repository"
    else:
        d, name = idir(x, i), i
        if gate not in required_gates(d, cfg): raise Fail(f"{gate} is not a gate for {i}. Gates: {', '.join(required_gates(d, cfg)) or 'none'}")
        h = gate_hash(d, cfg, gate)
    if want and want != h: raise Fail(f"{gate} for {name}: the documents changed after the page was published. Publish the page again.")
    if action == "approve":
        if gate == "SETUP": bad = setup_problems(x)
        else: need_prior(x, d, cfg, gate); bad = doc_problems(x, d, cfg, gate)
        if bad: raise Fail(f"{gate} is not ready:\n- " + "\n- ".join(bad[:20]))
    by = by or (git(x.code, "config", "user.email", check=False) if x.code else "") or os.environ.get("USER", "user")
    with open(d / "approvals.jsonl", "a") as f:
        f.write(json.dumps({"gate": gate, "action": action, "by": by, "at": now(), "hash": h, "note": note, **({"decided": decided} if decided else {})}) + "\n")
    return f"{gate} for {name}: {setup_status(x) if gate == 'SETUP' else gate_status(x, d, cfg, gate)} (recorded for {by})."


def setup_hash(x):
    """The gate policy and the contract scripts also need approval."""
    return digest({p.name: blob(p.read_bytes()) for p in [x.store / "config.json", *(x.store / "bin").iterdir()] if p.is_file()})


def setup_problems(x):
    models(config(x))  # stops if an entry is not correct
    return [f"Complete the script {n}" for n in ("check", "test") if "Complete .oracle/bin/" in (x.store / "bin" / n).read_text()]


def setup_status(x):
    if not x.key: return "approved"  # repo mode: the scripts come from the default branch
    h = setup_hash(x); return status_of(approvals(x.store), h, load(x.store / "setup.json", {}).get("hash") == h)


# ---------- properties and tickets ----------
def properties(d):
    p = d / "properties.json"
    return load(p)["properties"] if p.is_file() else []


def property_problems(d):
    out, seen = [], set()
    if not (d / "properties.json").is_file(): return out
    for p in properties(d):
        i = p.get("id", "?")
        if not re.fullmatch(r"P\d+", i) or i in seen: out.append(f"Property ID is invalid or repeated: {i}")
        seen.add(i)
        for k in ("statement", "requirement", "assurance"):
            if not p.get(k): out.append(f"{i}: missing {k}")
        if p.get("assurance") not in ("F0", "F1", "F2", "F3"): out.append(f"{i}: assurance must be F0, F1, F2, or F3")
        out += [f"{i}: STE: {m}" for _, s, m in ste_lint(p.get("statement", "")) if s == "error"]
    return out


def tickets(d):
    p = d / "tickets.json"
    return load(p)["tickets"] if p.is_file() else []


def ticket(d, tid):
    for t in tickets(d):
        if t["id"] == tid: return t
    raise Fail(f"Unknown ticket: {tid}")


def ticket_problems(d, cfg):
    ts, props, out = tickets(d), {p["id"]: p for p in properties(d)}, []
    ids = [t.get("id", "?") for t in ts]
    tier = load(d / "state.json")["tier"]
    if not ts: return ["tickets.json contains no tickets"]
    covered = set()
    for t in ts:
        i = t.get("id", "?")
        e = lambda m: out.append(f"{i}: {m}")
        if not re.fullmatch(r"T-\d{3,}", i) or ids.count(i) > 1: e("ID is invalid or repeated")
        for k in ("title", "goal", "acceptance", "files", "assurance", "assurance_reason"):
            if not t.get(k): e(f"missing {k}")
        for x in t.get("depends_on", []):
            if x not in ids: e(f"unknown dependency {x}")
        if t.get("tdd", True) is False and not t.get("tdd_reason"): e("tdd is false, but tdd_reason is missing")
        lv = t.get("assurance")
        if lv not in ("F0", "F1", "F2", "F3"): e("assurance must be F0, F1, F2, or F3"); continue
        for p in t.get("properties", []):
            covered.add(p)
            if p not in props: e(f"unknown property {p}")
            elif props[p]["assurance"] > lv: e(f"{p} requires {props[p]['assurance']}, but the ticket has {lv}")
        if lv != "F0":
            if tier == "T1": e("a T1 initiative permits only F0. Use T2 or T3")
            if not t.get("properties"): e(f"{lv} requires at least one property")
            if not t.get("specs"): e(f"{lv} requires specs")
            for s in t.get("specs", []):
                if not s.startswith("specs/") or not (d / s).is_file(): e(f"spec not found below specs/: {s}")
            for p in t.get("properties", []):
                m = (t.get("mutants") or {}).get(p)
                if props.get(p, {}).get("assurance") == "F0": continue
                if not m or not m.startswith("specs/") or not (d / m).is_file():
                    e(f"{p} has no mutant. Add a deliberately broken implementation below specs/mutants/")
            if lv in ("F2", "F3") and not t.get("proof_files"): e(f"{lv} requires proof_files")
            if lv == "F2" and not t.get("differential_test"): e("F2 requires differential_test")
    # branches
    for t in ts:
        br = t.get("branch")
        if not br: continue
        if not isinstance(br, str) or br.startswith("-") or sh(["git", "check-ref-format", "--branch", br], check=False).returncode: out.append(f"{t.get('id')}: the branch name is not valid: {br}")
        elif br in ("main", "master", cfg["default_branch"]): out.append(f"{t.get('id')}: the branch must not be the default branch: {br}")
    names = [str(t["branch"]) for t in ts if t.get("branch")]
    out += [f"More than one ticket uses the branch {n}. Add a suffix, for example {n}-t-002" for n in sorted(set(names)) if names.count(n) > 1]
    # cycles
    left = {t["id"]: set(t.get("depends_on", [])) & set(ids) for t in ts if "id" in t}
    while left:
        free = [k for k, v in left.items() if not v]
        if not free: out.append("Dependency cycle: " + ", ".join(sorted(left))); break
        for k in free: left.pop(k)
        for v in left.values(): v.difference_update(free)
    out += [f"Property {p} has no ticket" for p in props if p not in covered]
    return out


def render_micro_specs(d):
    o = ["# Micro-specs", "", "The engine generates this file from `tickets.json`. Do not edit it.", ""]
    for t in tickets(d):
        o += [f"## {t.get('id')}: {t.get('title')}", "", t.get("goal", ""), "", "**Acceptance criteria**", ""]
        o += [f"- {a}" for a in t.get("acceptance", [])]
        o += ["", f"- **Files:** {', '.join(f'`{f}`' for f in t.get('files', []))}",
              f"- **Depends on:** {', '.join(t.get('depends_on', [])) or 'none'}",
              f"- **Assurance:** {t.get('assurance')}: {t.get('assurance_reason')}",
              f"- **Properties:** {', '.join(t.get('properties', [])) or 'none'}", ""]
    (d / "micro-specs.md").write_text("\n".join(o))


# ---------- implementation evidence ----------
def branch_name(cfg, i, t):
    """The branch that the tracker gives for the ticket, or a name from the policy."""
    return t.get("branch") or cfg["branch"].replace("{initiative}", i).replace("{ticket}", t.get("id", "?"))


def branch_owner(x, cfg, branch):
    """Return the initiative and the ticket of a branch, or None."""
    hits = [(p.parent.name, t["id"]) for p in sorted((x.store / "initiatives").glob("*/state.json")) for t in tickets(p.parent)
            if t.get("id") and branch_name(cfg, p.parent.name, t) == branch]
    if len(hits) > 1: raise Fail(f"More than one ticket uses the branch {branch}: {', '.join(' '.join(h) for h in hits)}. Give each ticket a different branch.")
    return hits[0] if hits else None


def branch_ref(root, br): return next((r for r in (f"refs/heads/{br}", f"refs/remotes/origin/{br}") if ref_exists(root, r)), None)


def branch_work(root, ref, old):
    """Who made the commits on an existing branch: "none", "oracle", or "other"."""
    log = git(root, "log", "--format=commit%n%B", f"{ref}..{old}")
    return "none" if not log else "oracle" if re.search(r"^(?:Oracle|SDLC)-Phase:", log, re.M) else "other"


def worktree_dir(x, root, i, tid): return HOME / "worktrees" / (x.key or repo_key(root)) / f"{i}-{tid}"


def proof_path(x, d, p): return d / p if p.startswith("proofs/") else x.code / p


def code_hash(x, d, tid, rev="HEAD"):
    """Hash of the committed code and the proofs, without the evidence and reviews that refer to it."""
    skip = tuple(f".oracle/initiatives/{d.name}/{n}/" for n in ("evidence", "reviews"))
    rows = [l for l in git(x.code, "ls-tree", "-r", rev).splitlines() if not l.split("\t", 1)[1].startswith(skip)]
    if x.key: rows += [f"{p.name} {blob(p.read_bytes())}" for p in sorted((d / "proofs").rglob("*")) if p.is_file()]
    return sha("\n".join(rows).encode())


def changed(root, a, b="HEAD"):
    return [f for f in git(root, "diff", "--name-only", "--no-renames", a, b).splitlines() if f]


def run_contract(tree, scripts, name, *args, timeout, env=None):
    s = Path(scripts) / name
    if not s.is_file(): raise Fail(f"Missing contract script: {name}. Use /oracle:init to write it.")
    try:
        p = sh([s, *args], cwd=tree, check=False, timeout=timeout, env={**os.environ, **(env or {})})
        return p.returncode, (p.stdout + p.stderr)[-3000:]
    except subprocess.TimeoutExpired: return 124, f"Timeout after {timeout} seconds"
    except OSError as e: return 126, f"Cannot run the script: {e}"


def export_scripts(x, base, to):
    """A ticket cannot weaken its own checks. Desk mode: plan_approval fails if the scripts changed. Repo mode: use the base commit."""
    if x.key: shutil.copytree(x.store / "bin", to); return to
    to.mkdir()
    for f in tree_map(x.code, base, ".oracle/bin"):
        q = to / Path(f).name
        q.write_bytes(subprocess.run(["git", "-C", str(x.code), "show", f"{base}:{f}"], capture_output=True, check=True).stdout); q.chmod(0o755)
    return to


class Tree:
    """Temporary clean checkout of one commit."""
    def __init__(self, root, rev): self.root, self.rev = root, rev
    def __enter__(self):
        self.tmp = tempfile.mkdtemp(prefix="oracle-"); self.p = Path(self.tmp) / "tree"
        git(self.root, "worktree", "add", "--detach", "-f", str(self.p), self.rev)
        return self.p
    def __exit__(self, *a):
        git(self.root, "worktree", "remove", "--force", str(self.p), check=False); shutil.rmtree(self.tmp, ignore_errors=True)


def owns(pats, f):
    """An entry in `files` is a path, a directory, or a pattern."""
    return any(f == p or f.startswith(p.rstrip("/") + "/") or fnmatch.fnmatch(f, p.replace("**/", "")) for p in pats)


def overlap(a, b): return any(owns([p], q) or owns([q], p) for p in a for q in b)


def is_test(cfg, f):
    """Files below a directory such as .github are never test files, because they can control the checks."""
    *dirs, name = f.split("/")
    if f.startswith("."): return False
    return any(p[:-1] in dirs if p.endswith("/") else fnmatch.fnmatchcase(name, p) for p in cfg["test_paths"])


def check_files(root, cfg, t, base):
    mine = [*t["files"], *t.get("proof_files", []), *filter(None, [t.get("differential_test")])]
    bad = [f for f in changed(root, base) if not f.startswith(".oracle/") and not owns(mine, f) and not is_test(cfg, f)]
    return [f"The ticket does not own this file: {f}. Remove the change, or ask for a different scope" for f in bad], {}


def check_protected(x, d, t, base):
    pre = f".oracle/initiatives/{d.name}/"
    allowed = (pre + "evidence/", pre + "reviews/", pre + "proofs/")
    if not x.key and load(d / "state.json")["tier"] == "T1" and not git(x.code, "ls-tree", base, pre + "state.json"):
        allowed += (pre + "state.json", pre + "tickets.json", pre + "micro-specs.md")  # a T1 ticket travels with its PR
    if x.key: allowed = ("\0",)
    bad = [f for f in changed(x.code, base) if f.startswith(".oracle/") and not f.startswith(allowed)
           or f.startswith(".claude/") and not owns(t["files"], f)]
    return [f"The ticket branch changes a protected file: {f}" for f in bad]


def check_tdd(root, t, base, scripts, timeout):
    if t.get("tdd", True) is False: return [], {"skipped": t["tdd_reason"]}
    red, locked = None, {}
    for c in git(root, "rev-list", "--reverse", f"{base}..HEAD").splitlines():
        if re.search(r"^(?:Oracle|SDLC)-Phase:\s*red\s*$", git(root, "show", "-s", "--format=%B", c), re.M):
            red = c
            locked.update({f: c for f in changed(root, f"{c}^", c) if not f.startswith(".oracle/")})
    if not red: return ["No commit has the trailer 'Oracle-Phase: red'"], {}
    if red == git(root, "rev-parse", "HEAD"): return ["There is no implementation commit after the red commit"], {}
    tests = [f for f in changed(root, f"{red}^", red) if not f.startswith(".oracle/")]
    out = [] if tests else ["The red commit contains no test files"]
    out += [f"A test changed after the red commit: {f}" for f, c in sorted(locked.items()) if f in changed(root, c)]
    res = {}
    for name, rev, want in (("base", base, True), ("red", red, False), ("head", "HEAD", True)):
        with Tree(root, rev) as tr: rc, log = run_contract(tr, scripts, "test", timeout=timeout)
        res[name] = rc
        if rc in (124, 126, 127): out.append(f"Tests could not run at {name} (exit {rc}): {log[-400:]}")
        elif want and rc: out.append(f"Tests fail at {name} (exit {rc}): {log[-600:]}")
        elif not want and not rc: out.append("The new tests pass before the implementation. They do not prove the change")
    return out, {"red_commit": red, "tests": tests, "exit_codes": res}


C_LIKE, ML_LIKE = r"//[^\n]*|/\*.*?\*/", r"\(\*.*?\*\)"
COMMENT = {**dict.fromkeys("dfy rs c h cc cpp hpp java kt go js jsx ts tsx cs swift scala".split(), C_LIKE), **dict.fromkeys("v ml mli".split(), ML_LIKE),
           "lean": r"--[^\n]*|/-.*?-/", "tla": r"\\\*[^\n]*|" + ML_LIKE, "cfg": r"\\\*[^\n]*|" + ML_LIKE}


def strip_comments(s, suffix):
    """Remove comments. Text in a string stays, so a comment marker in a string cannot hide code.
    An unknown language keeps its comments. A comment that contains a bypass word then needs approval."""
    k = suffix.lstrip(".")
    if k not in COMMENT: return s
    text = [r'"(?:\\.|[^"\\])*"', r"'(?:\\[^\n']+|[^'\\\n])'"]
    if k in ("dfy", "cs"): text.insert(0, r'@"(?:[^"]|"")*"')
    if k == "rs": text.insert(0, r'r(?P<n>#*)".*?"(?P=n)')
    if k in ("v", "ml", "mli"): text = [r'"[^"]*"']
    return re.sub(f"(?P<keep>{'|'.join(text)})|{COMMENT[k]}", lambda m: m[0] if m["keep"] else " ", s, flags=re.S)


def references(x, d, p, text):
    """The local files that a proof file uses. Return the files and the problems."""
    files, bad, near = [], [], [p.parent, d / "proofs", d / "specs"]
    if p.suffix == ".dfy":
        for q in re.findall(r'\binclude\s+@?"([^"]+)"', text):
            hit = next((c for c in [n / q for n in [*near, x.code]] if c.is_file()), None)
            if hit: files.append(hit)
            else: bad.append(f"{p.name} includes a file that the engine cannot find: {q}")
        return files, bad
    imports = " ".join(re.findall(r"(?m)^.*\b(?:include|import|EXTENDS|INSTANCE|Require|mod|use)\b.*$", text))
    for n, words in ((p.parent, set(re.findall(r"\w+", imports))), *((n, set(re.findall(r"\w+", text))) for n in near[1:])):
        files += [q for q in sorted(n.rglob("*" + p.suffix) if n != p.parent else n.glob("*" + p.suffix)) if q.stem in words and "mutants" not in q.relative_to(n).parts] if p.suffix else []
    return files, bad


def proof_sources(x, d, named):
    """Add each file that the named files use, directly or through a different file."""
    out, bad, seen, todo = dict(named), [], {p.resolve() for p in named.values()}, [p for p in named.values() if p.is_file()]
    while todo:
        p = todo.pop(); fs, b = references(x, d, p, strip_comments(p.read_text(), p.suffix)); bad += b
        for q in map(Path.resolve, fs):
            if q in seen: continue
            seen.add(q); todo.append(q); root = next((r.resolve() for r in (d, x.code) if q.is_relative_to(r.resolve())), None)
            if root: out[q.relative_to(root).as_posix()] = q
            else: bad.append(f"{p.name} uses a file outside the repository and the initiative: {q}")
    return out, bad


def check_assurance(x, d, t, scripts, timeout):
    lv = t["assurance"]
    if lv == "F0": return [], {"level": lv, "reason": t["assurance_reason"]}
    out, res, allow = [], {}, set(t.get("approved_assumptions", []))
    specs = {s: d / s for s in t["specs"]}
    proofs = {p: proof_path(x, d, p) for p in t.get("proof_files", [])}
    targets = proofs or {s: p for s, p in specs.items() if not s.endswith((".cfg", ".json", ".md"))}
    if not targets: out.append("There is no file to prove")
    sources, bad = proof_sources(x, d, {**specs, **proofs}); out += bad
    # Dafny does not verify an included file, so verify each helper that is not an approved spec.
    targets = {**targets, **{n: p for n, p in sources.items() if n not in specs and n not in proofs and p.suffix == ".dfy" and not n.startswith("specs/")}}
    for name, p in sources.items():
        if not p.is_file(): out.append(f"Missing file: {name}"); continue
        text = strip_comments(p.read_text(), p.suffix)
        for pat in BYPASS:
            for m in re.finditer(pat, text):
                if f"{name}:{m[0]}" not in allow: out.append(f"Unapproved proof bypass in {name}: {m[0]}")
    for name, p in proofs.items():
        if p.is_file() and not any(Path(s).stem in p.read_text() for s in specs): out.append(f"{name} does not refer to an approved spec")
    if t.get("differential_test") and not (x.code / t["differential_test"]).is_file():
        out.append(f"Missing differential test: {t['differential_test']}")
    if out: return out, {"level": lv}
    prove = lambda p: run_contract(x.code, scripts, "prove", p, timeout=timeout, env={"ORACLE_PLUGIN_SPECS": str(d / "specs")})
    for name, p in targets.items():
        rc, log = prove(p); res[name] = rc
        if rc == 1: out.append(f"The verifier rejected {name}: {log[-800:]}")
        elif rc: out.append(f"No proof result for {name} (exit {rc}). This is not a pass: {log[-500:]}")
    for pid, m in (t.get("mutants") or {}).items():
        rc, log = prove(d / m); res[m] = rc
        if rc == 0: out.append(f"{pid}: the spec accepts a broken implementation ({m}). The spec is too weak")
        elif rc != 1: out.append(f"{pid}: the verifier could not examine {m} (exit {rc}): {log[-400:]}")
    return out, {"level": lv, "properties": t["properties"], "exit_codes": res, "approved_assumptions": sorted(allow)}


def lenses(cfg, t): return list(cfg["review_lenses"]) + (["specification"] if t["assurance"] != "F0" else [])


def check_reviews(x, d, t, cfg):
    out, h, summary = [], code_hash(x, d, t["id"]), {}
    for l in lenses(cfg, t):
        p = d / "reviews" / f"{t['id']}.{l}.json"
        if not p.is_file(): out.append(f"Missing review: {l}"); continue
        r = load(p)
        if r["code_hash"] != h: out.append(f"The {l} review is for different code. Do the review again")
        out += [f"Open blocking finding ({l}): {f['claim']}" for f in r["findings"] if f["severity"] == "blocking"]
        summary[l] = {k: sum(f["severity"] == k for f in r["findings"]) for k in ("blocking", "major", "minor")}
    return out, summary


def check_size(root, cfg, base):
    n = 0
    for l in git(root, "diff", "--numstat", "--no-renames", base, "HEAD").splitlines():
        a, _, rest = l.partition("\t"); b, _, f = rest.partition("\t")
        if a != "-" and not f.startswith(".oracle/"): n += int(a) + int(b)
    m = cfg["max_changed_lines"]
    return ([f"The diff has {n} changed lines. The limit is {m}. Split the ticket"] if n > m else []), {"changed_lines": n}


def merge_base(root, base):
    r = git(root, "merge-base", base, "HEAD", check=False)
    if not r: raise Fail(f"Cannot find a merge base with {base}")
    return r


def need_clean(x, i):
    """Evidence and review files can change, because they describe the committed code."""
    skip = [f".oracle/initiatives/{i}/{n}/" for n in ("evidence", "reviews")]
    dirty = [l for l in git(x.code, "status", "--porcelain", "--untracked-files=all").splitlines() if not any(s in l for s in skip)]
    if dirty: raise Fail("Commit all code changes first:\n" + "\n".join(dirty[:10]))


def plan_problems(x, d, cfg):
    if setup_status(x) != "approved": return [f"The setup of this repository is not approved ({setup_status(x)})"]
    if "G4" not in required_gates(d, cfg): return ticket_problems(d, cfg)
    try: need_prior(x, d, cfg, "G4", include=True); return []
    except Fail as e: return [str(e)]


def verify(x, i, tid, base, ci=False):
    root, cfg, d = need_code(x), config(x), idir(x, i)
    t = ticket(d, tid); need_clean(x, i); b = merge_base(root, base); to = cfg["command_timeout_seconds"]
    fails, det = {}, {}
    def add(name, r): fails[name], det[name] = r
    add("protected_files", (check_protected(x, d, t, b), {}))
    add("file_ownership", check_files(root, cfg, t, b))
    add("plan_approval", (plan_problems(x, d, cfg), {}))
    add("size", check_size(root, cfg, b))
    with tempfile.TemporaryDirectory() as tmp:
        scripts = export_scripts(x, b, Path(tmp) / "bin")
        add("tdd", check_tdd(root, t, b, scripts, to))
        rc, log = run_contract(root, scripts, "check", timeout=to)
        add("checks", ([] if rc == 0 else [f"check failed (exit {rc}): {log[-1200:]}"], {"exit_code": rc}))
        add("assurance", check_assurance(x, d, t, scripts, to))
    add("reviews", check_reviews(x, d, t, cfg))
    now_blobs, files, old = tree_map(root, "HEAD", "."), changed(root, b), load(d / "evidence" / f"{tid}.json", {})
    ev = {"ticket": tid, "passed": not any(fails.values()), "code_hash": code_hash(x, d, tid), "base": b, "at": now(),
          "assurance": t["assurance"], "files": {f: now_blobs.get(f) for f in files},
          "changes": {f: change_hash(root, b, "HEAD", f) for f in files},
          "failures": {k: v for k, v in fails.items() if v}, "details": det}
    if old.get("pr"): ev["pr"] = old["pr"]
    if not ci: save(d / "evidence" / f"{tid}.json", ev)
    return ev


def change_hash(root, a, b, f):
    """Hash of the changed lines of one file, without line numbers and context. It is the same after a squash merge onto a newer base."""
    p = subprocess.run(["git", "-C", str(root), "diff", "-U0", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", a, b, "--", f":(literal){f}"], capture_output=True)
    lines = p.stdout.split(b"\n"); start = next((n for n, l in enumerate(lines) if l.startswith(b"@@")), None)
    if p.returncode or start is None: return None  # an error, a binary file, or only a mode change
    return sha(b"\n".join(l for l in lines[start:] if not l.startswith(b"@@")))


def file_landed(root, ev, ref, cur, f, b):
    """True if the default branch contains the verified change to this file."""
    if cur.get(f) == b: return True
    span = f"{ev['base']}..{ref}"
    if b and git(root, "log", "-1", "--format=%H", f"--find-object={b}", span, check=False): return True
    want = ev.get("changes", {}).get(f)
    return bool(want) and any(change_hash(root, f"{c}^", c, f) == want for c in git(root, "rev-list", "--no-merges", span, "--", f":(literal){f}", check=False).splitlines())


def pr_merged(x, ev, cfg):
    """Ask GitHub. This finds a PR that the person changed before the merge."""
    m = re.fullmatch(r"https://[^/]+/([^/]+/[^/]+)/pull/(\d+)/?", ev.get("pr") or "")
    if not m: return False
    try: p = sh(["gh", "api", f"repos/{m[1]}/pulls/{m[2]}", "--jq", '[.merged_at // "", .base.ref] | join(" ")'], cwd=x.code, check=False, timeout=20)
    except (OSError, subprocess.TimeoutExpired): return False
    r = re.fullmatch(r"\d{4}-\d\d-\d\dT\S+ (\S+)", p.stdout.strip())
    return p.returncode == 0 and bool(r) and r[1] == default_branch(x.code, cfg["default_branch"])


def is_merged(x, d, tid, cfg):
    if not x.key:
        t = show(x.code, main_ref(x.code, cfg["default_branch"]), f".oracle/initiatives/{d.name}/evidence/{tid}.json")
        return bool(t) and bool(json.loads(t).get("passed"))
    ev = load(d / "evidence" / f"{tid}.json", {})
    if ev.get("merged"): return True
    if not ev.get("passed") or not x.code: return False
    ref = main_ref(x.code, cfg["default_branch"])  # this also finds squash merges and rebases
    if not ev["files"] or git(x.code, "rev-parse", ref) == ev["base"]: return False
    cur = tree_map(x.code, ref, ".")
    if not all(file_landed(x.code, ev, ref, cur, f, b) for f, b in ev["files"].items()) and not pr_merged(x, ev, cfg): return False
    ev["merged"] = True; save(d / "evidence" / f"{tid}.json", ev); return True


# ---------- desk: one private artifact page for all repositories ----------
STATE_TAG = '<script type="application/json" id="oracle-state">'
PAGE_LIMIT = 16 * 1024 * 1024
SKIP = ("desk.html", "desk.json", "sync.json", ".DS_Store")


def desk_files():
    """All process files that a different machine needs, as bytes."""
    out = {}
    for p in sorted((DIR / "repos").rglob("*")):
        if p.is_file() and p.name not in SKIP: out[p.relative_to(DIR).as_posix()] = p.read_bytes()
    return out


def desk_view():
    """The gates and tickets that the page shows."""
    rows = []
    for c in sorted((DIR / "repos").glob("*/config.json")):
        k = c.parent.name; x = Ctx(None, c.parent, k); cfg = config(x); st = setup_status(x)
        repo = {"repo": k, "setup": {"gate": "SETUP", "status": st, "hash": setup_hash(x), "docs": sorted(f"repos/{k}/{q}" for q in ["config.json", *(f"bin/{b.name}" for b in (x.store / "bin").iterdir())])}, "initiatives": []}
        for sj in sorted((x.store / "initiatives").glob("*/state.json")):
            d, s = sj.parent, load(sj); gs = []
            for g in required_gates(d, cfg):
                q = load(d / "gates" / f"{g}.json", {})
                gs.append({"gate": g, "name": cfg["phases"][g]["name"], "status": gate_status(x, d, cfg, g), "hash": gate_hash(d, cfg, g), "brief": q.get("brief", ""),
                           "docs": [p.relative_to(DIR).as_posix() for p in gate_files(d, cfg, g)], "waivers": waivers(d, cfg, g)})
            ts = []
            for t in tickets(d):
                e = load(d / "evidence" / f"{t['id']}.json", {})
                ts.append({"id": t["id"], "title": t.get("title"), "level": t.get("assurance"), "source": t.get("source", ""), "pr": e.get("pr", ""),
                           "status": "merged" if e.get("merged") else "verified" if e.get("passed") else "failed" if e else "open"})
            repo["initiatives"].append({"id": s["id"], "title": s["title"], "tier": s["tier"], "tier_reason": s.get("tier_reason", ""), "source": s.get("source", ""), "gates": gs, "tickets": ts})
        rows.append(repo)
    return rows


def hashes(files): return {k: sha(v) for k, v in files.items()}
def render_id(h): return digest(h)[:12]


def read_page(t):
    """Return the state in a copy of the desk page."""
    m = re.search(re.escape(STATE_TAG).replace("oracle", "(?:oracle|sdlc)") + r"(.*?)</script>", t, re.S)
    if not m: raise Fail("This file is not a complete copy of the desk page. Save the full page source to a file, and do not retype it.")
    try: return json.loads(m[1])
    except json.JSONDecodeError: raise Fail("The copy of the desk page is not complete. Read all its parts, or save it to a file.")


def desk_write():
    """Render the page. The page contains all process files, so a different machine can restore them."""
    files, text, binary = desk_files(), {}, {}
    for k, v in files.items():
        try: text[k] = v.decode()
        except UnicodeDecodeError: binary[k] = base64.b64encode(v).decode()
    state = {"version": 1, "at": now(), "hashes": hashes(files), "files": text, "binary": binary, "view": desk_view()}
    page = (PLUGIN / "templates/desk.html").read_text(); assert page.count("__ORACLE_STATE__") == 1
    DIR.mkdir(parents=True, exist_ok=True); out = DIR / "desk.html"
    page = page.replace("__ORACLE_STATE__", json.dumps(state, ensure_ascii=False).replace("<", "\\u003c"))
    if len(page.encode()) > PAGE_LIMIT: raise Fail(f"The desk page is larger than 16 MiB. The largest file is {max(files, key=lambda k: len(files[k]))}. Move that file out of {DIR}.")
    out.write_text(page); return out, render_id(state["hashes"])


def desk_next(message=""):
    url = load(DIR / "desk.json", {}).get("url", ""); page, rid = desk_write()
    print(json.dumps({"publish_file": str(page), "url": url or "none: publish a new private artifact, then run: oracle desk --url <url> --slug <slug>", "slug": load(DIR / "desk.json", {}).get("slug", ""),
                      "capabilities": {"db": {"rules": [{"path": "decisions", "read": "owner", "write": "owner"}]}}, "after_publish": f"oracle desk --published {rid}",
                      "message": message, "notify": load(DIR / "desk.json", {}).get("notify", {})}, indent=1))


def cmd_desk(a):
    m = load(DIR / "desk.json", {})
    if a.url:
        if not re.match(r"https://claude\.ai/\S*artifact/[\w-]{16,}", a.url): raise Fail("Give the full https://claude.ai/ link of the artifact.")
        if m.get("url") and m["url"] != a.url: raise Fail(f"A desk is already set: {m['url']}. The person can remove {DIR / 'desk.json'} to change it.")
        m["url"] = a.url
        if a.slug: m["slug"] = a.slug
    if a.slack is not None: m["notify"] = {"slack": a.slack}
    if a.url or a.slack is not None: save(DIR / "desk.json", m)
    if a.published:
        # Record the files in the page, not the files on the disk. A file can change after the render.
        page = DIR / "desk.html"
        if not page.is_file(): raise Fail("There is no rendered page. Run: oracle desk")
        h = read_page(page.read_text())["hashes"]
        if a.published not in ("last", render_id(h)): raise Fail("A newer page was rendered after the page that you published. Run `oracle desk` and publish the page again.")
        save(DIR / "sync.json", h); new = hashes(desk_files())
        if new == h: print("Recorded. The page and this machine are the same.")
        else: print("Recorded. These files changed after the render, so publish the page again:\n- " + "\n- ".join(k for k in sorted(set(h) | set(new)) if h.get(k) != new.get(k)))
    elif a.url: print("Recorded the link of the desk page.")
    else: desk_next()


def cmd_pull(a):
    """Merge the files of a saved copy of the desk page into this machine."""
    st = read_page(Path(a.file).read_text())
    new = {**{k: v.encode() for k, v in st["files"].items()}, **{k: base64.b64decode(v) for k, v in st.get("binary", {}).items()}}
    base, bad, n = load(DIR / "sync.json", {}), [], 0
    for k in sorted({*new, *st["hashes"]}):
        if k not in new or sha(new[k]) != st["hashes"].get(k): raise Fail(f"{k} is damaged in this copy. Save the page source again.")
        if not k.startswith("repos/") or ".." in Path(k).parts: raise Fail(f"Path is not permitted: {k}")
    cur = desk_files(); h = lambda v: sha(v) if v is not None else None; todo = {}
    for k in sorted(set(cur) | set(new) | set(base)):
        l, w, b = h(cur.get(k)), h(new.get(k)), base.get(k)
        if l == w or w == b: continue               # same, or only this machine changed it
        if l == b: todo[k] = new.get(k)             # only the page changed it
        elif k.endswith(".jsonl") and l and w:      # both have new approvals, so keep all
            todo[k] = b"".join(sorted(set((cur[k] + new[k]).splitlines(True)), key=lambda y: json.loads(y)["at"]))
        else: bad.append(k)
    if bad and not a.prefer: raise Fail("Two machines changed the same files. Show the person both versions, then run again with --prefer desk or --prefer local:\n- " + "\n- ".join(bad))
    if a.prefer == "desk": todo.update({k: new.get(k) for k in bad})
    for k, v in todo.items():
        p = DIR / k; n += 1
        if v is None: p.unlink(missing_ok=True); continue
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(v)
        if p.parent.name == "bin": p.chmod(0o755)
    save(DIR / "sync.json", st["hashes"]); print(f"Updated {n} files in {DIR}. The page is from {st['at']}.")


def decisions(text):
    """Find decisions in the direct answer of the artifact tool."""
    for m in re.finditer(r'\{[^{}]*"oracle_decision"[^{}]*\}', text):
        try: yield json.loads(m[0])
        except json.JSONDecodeError: continue


def cmd_rules(a):
    """Install the language standard as a global rule for this user."""
    src, dst = PLUGIN / "rules/ste100.md", Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "rules/ste100.md"
    if dst.is_file() and dst.read_text() != src.read_text() and not a.force: print(f"{dst} is different from the version in the plugin. It was not changed. Use --force to replace it."); return
    dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy(src, dst); print(f"The global rule is in {dst}. It applies to each new session on this machine.")


# ---------- commands ----------
def cmd_init(a):
    code = toplevel(os.getcwd())
    if not code: raise Fail("Run this command in a Git repository.")
    if a.in_repo: x = Ctx(code, code / ".oracle")
    else: k = repo_key(code); x = Ctx(code, DIR / "repos" / k, k)
    s = x.store; (s / "bin").mkdir(parents=True, exist_ok=True); (s / "initiatives").mkdir(exist_ok=True)
    if not (s / "config.json").is_file(): save(s / "config.json", DEFAULT_CONFIG)
    for n in ("check", "test", "prove"):
        if not (s / "bin" / n).exists(): shutil.copy(PLUGIN / "templates/bin" / n, s / "bin" / n); (s / "bin" / n).chmod(0o755)
    if not x.key: (s / "engine").mkdir(exist_ok=True); shutil.copy(__file__, s / "engine/oracle.py")
    print(f"Process files: {s}\n" + ("This code repository was not changed." if x.key else "Commit .oracle to the default branch."))
    print(f"Next: complete {s / 'bin'}/check, test, and prove." + (" Then run: oracle submit --setup" if x.key else ""))


def cmd_doctor(a):
    x, m = context(), load(DIR / "desk.json", {})
    row = lambda n, ok, t: print(f"{'ok  ' if ok else 'FAIL'} {n}: {t}")
    row("git", bool(shutil.which("git")), sh(["git", "--version"]).stdout.strip())
    row("process directory", (DIR / "repos").is_dir(), DIR if (DIR / "repos").is_dir() else f"{DIR} is empty. If the desk page exists, use /oracle:remote to restore the files")
    row("desk page", bool(m.get("url")), m.get("url") or "not set. The first gate creates it")
    row("this repository", bool(x), (x.key or "process files in .oracle") if x else "not registered. Use /oracle:init")
    if x and x.key: row("setup", setup_status(x) == "approved", setup_status(x))
    rule = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "rules/ste100.md"
    row("STE100 global rule", rule.is_file(), rule if rule.is_file() else "not installed. The hook supplies it. To install it, run: oracle rules")
    f = os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "") not in ("", "0")
    row("models for each agent", not f, "CLAUDE_CODE_SUBAGENT_MODEL_FORCE is on, so all agents use one model" if f else "the policy applies")
    if x and x.code:
        g = sh(["gh", "api", f"repos/{slug(x.code)}", "--jq", ".full_name"], check=False) if shutil.which("gh") and git(x.code, "remote", check=False) else None
        row("GitHub access", bool(g) and g.returncode == 0, "the engine can create PRs" if g and g.returncode == 0 else "gh is missing or has no access. Use a GitHub tool to create PRs")
        for n in ("check", "test"):
            rc, log = run_contract(x.code, x.store / "bin", n, timeout=600)
            row(f"script {n}", rc == 0, f"exit {rc}" + ("" if rc == 0 else f": {log.strip()[-200:]}"))


def cmd_new(a, x):
    d = x.store / "initiatives" / a.id
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", a.id): raise Fail("Use lower-case letters, digits, and hyphens.")
    if d.exists(): raise Fail(f"{a.id} already exists")
    save(d / "state.json", {"id": a.id, "title": a.title, "tier": a.tier, "tier_reason": a.reason, "source": a.source or "", "created": now(), "not_applicable": {}})
    print(f"Created {d}\nTier {a.tier}. Gates: {', '.join(config(x)['tiers'][a.tier]) or 'none. The person reviews the PR'}")


def cmd_doc(a, x):
    src = PLUGIN / "templates/docs" / a.name
    if not src.is_file(): raise Fail("Templates: " + ", ".join(sorted(p.name for p in src.parent.iterdir())))
    dst = idir(x, a.id) / (a.to or a.name)
    if dst.exists(): raise Fail(f"{dst} already exists")
    dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy(src, dst); print(dst)


def cmd_na(a, x):
    d = idir(x, a.id); s = load(d / "state.json"); s["not_applicable"][a.doc] = a.reason; save(d / "state.json", s)
    print(f"Recorded: {a.doc} does not apply")


def cmd_tier(a, x):
    """An agent can add gates. Only the person can remove gates."""
    d = idir(x, a.id); s = load(d / "state.json")
    if a.tier <= s["tier"]: raise Fail(f"{a.id} has tier {s['tier']}. This command can only select a higher tier. Only the person can select a lower tier, in {d / 'state.json'}.")
    s.update(tier=a.tier, tier_reason=a.reason); save(d / "state.json", s); print(f"{a.id} has tier {a.tier}. Gates: {', '.join(required_gates(d, config(x)))}")


def cmd_path(a, x): print(idir(x, a.id) if a.id else x.store)
def cmd_policy(a, x):
    c = config(x); p = c["phases"].get(a.gate or "", {})
    print(json.dumps({"advisors": p.get("advisors", []), "docs": p.get("docs", []) + p.get("optional", []), "max_repair_attempts": c["max_repair_attempts"],
                      "review_lenses": c["review_lenses"], "max_changed_lines": c["max_changed_lines"], "test_paths": c["test_paths"], "wip_limit": c["wip_limit"], "models": models(c),
                      "notify": load(DIR / "desk.json", {}).get("notify", {})}))


def cmd_status(a, x):
    cfg = config(x)
    if x.key: print(f"Repository {x.key}. Setup: {setup_status(x)}. Desk: {load(DIR / 'desk.json', {}).get('url', 'not published')}")
    if x.key and load(DIR / "sync.json", {}) != hashes(desk_files()): print("The desk page is older than the files on this machine.")
    ds = [idir(x, a.id)] if a.id else sorted(p.parent for p in (x.store / "initiatives").glob("*/state.json"))
    if not ds: print("No initiatives.")
    for d in ds:
        s = load(d / "state.json"); print(f"{s['id']} [{s['tier']}] {s['title']}" + (f" ({s['source']})" if s.get("source") else ""))
        for g in required_gates(d, cfg):
            print(f"  {g} {cfg['phases'][g]['name']:<15} {gate_status(x, d, cfg, g)}")
            for k, v in waivers(d, cfg, g).items(): print(f"     {k} does not apply: {v}")
        for t in tickets(d):
            e = load(d / "evidence" / f"{t['id']}.json", {"passed": None})
            st = "merged" if x.code and is_merged(x, d, t["id"], cfg) else {True: "verified", False: "failed", None: "open"}[e["passed"]]
            print(f"    {t['id']} {t['assurance']} {st:<9} {t['title']}")


def cmd_gate(a, x):
    d, cfg = idir(x, a.id), config(x)
    need_prior(x, d, cfg, a.gate); bad = doc_problems(x, d, cfg, a.gate)
    print(f"{a.gate}: {gate_status(x, d, cfg, a.gate)}")
    if bad: raise Fail("Not ready:\n- " + "\n- ".join(bad))
    print(f"Ready. Next: oracle submit {a.id} {a.gate} --brief <file>")


def cmd_submit(a, x):
    cfg = config(x); brief = Path(a.brief).read_text() if a.brief else ""
    if a.setup:
        bad = setup_problems(x); d, gate, i, title = x.store, "SETUP", x.key, f"Setup of {x.key}"
        if not x.key: raise Fail("Repo mode has no setup gate. Merge .oracle to the default branch.")
    else:
        if not a.id or a.gate not in GATES: raise Fail("Usage: oracle submit <initiative> <gate>, or oracle submit --setup")
        d, gate, i = idir(x, a.id), a.gate, a.id; need_prior(x, d, cfg, gate); bad = doc_problems(x, d, cfg, gate)
        title = f"{gate} {cfg['phases'][gate]['name']}: {load(d / 'state.json')['title']}"
    if bad: raise Fail("Not ready:\n- " + "\n- ".join(bad))
    save(d / "setup.json" if a.setup else d / "gates" / f"{gate}.json",
         {"gate": gate, "hash": setup_hash(x) if a.setup else gate_hash(d, cfg, gate), "submitted": now(), "brief": brief})
    if x.key: desk_next(f"{title} is ready for your decision. Approve it on the desk page, or type: /oracle:approve {i} {gate}")
    else: print(f"Ready. The person types: /oracle:approve {i} {gate}")


def cmd_tickets(a, x):
    d = idir(x, a.id); bad = ticket_problems(d, config(x))
    if bad: raise Fail("\n".join(bad))
    render_micro_specs(d); print(f"{len(tickets(d))} tickets are valid. Wrote micro-specs.md")


def cmd_next(a, x):
    root = need_code(x); fetch(root); d, cfg = idir(x, a.id), config(x); ts = tickets(d)
    done, active = {t["id"] for t in ts if is_merged(x, d, t["id"], cfg)}, []
    ref = main_ref(root, cfg["default_branch"])
    for t in ts:
        old = branch_ref(root, branch_name(cfg, a.id, t))
        # A person can create the branch of the tracker before oracle starts the ticket. That ticket is not active.
        started = old and (not t.get("branch") or worktree_dir(x, root, a.id, t["id"]).exists() or branch_work(root, ref, old) == "oracle")
        if t["id"] not in done and started: active.append(t["id"])
    room, ready, owned = max(0, cfg["wip_limit"] - len(active)), [], []
    for t in ts: owned += t["files"] if t["id"] in active else []
    for t in ts:
        if t["id"] in done or t["id"] in active or set(t.get("depends_on", [])) - done or overlap(t["files"], owned): continue
        if len(ready) < room: ready.append(t["id"]); owned += t["files"]
    print(json.dumps({"ready": ready, "active": active, "merged": sorted(done), "wip_limit": cfg["wip_limit"]}))


def cmd_worktree(a, x):
    root, d, cfg = need_code(x), idir(x, a.id), config(x); t = ticket(d, a.ticket)
    fetch(root); bad = plan_problems(x, d, cfg)
    if bad: raise Fail("\n".join(bad))
    ref, rel, t1 = main_ref(root, cfg["default_branch"]), f".oracle/initiatives/{a.id}", load(d / "state.json")["tier"] == "T1"
    if not x.key:
        if not git(root, "ls-tree", ref, ".oracle/config.json"): raise Fail(f"Merge the .oracle setup into {ref} first.")
        for f in () if t1 else ("approvals.jsonl", "tickets.json", "specs"):
            if (d / f).exists() and (sh(["git", "-C", root, "diff", "--quiet", ref, "--", f"{rel}/{f}"], check=False).returncode
                                     or git(root, "ls-files", "--others", "--", f"{rel}/{f}")):
                raise Fail(f"{rel}/{f} is not the same on {ref}. Merge the approved plan first.")
    w, br = worktree_dir(x, root, a.id, a.ticket), branch_name(cfg, a.id, t)
    if br == default_branch(root, cfg["default_branch"]): raise Fail(f"{a.ticket} uses the default branch {br}. Give the ticket a different branch.")
    branch_owner(x, cfg, br)  # stops if a different ticket uses the branch
    if w.exists():
        on = git(w, "branch", "--show-current")
        if on != br: raise Fail(f"The worktree {w} is on the branch {on}, but the ticket has the branch {br}. Rename the branch in the worktree, or correct the ticket.")
    else:
        old = branch_ref(root, br)
        if old and t.get("branch") and not a.use_existing and branch_work(root, ref, old) == "other":
            raise Fail(f"The branch {br} already has commits that oracle did not make. Ask the person before you continue. To use these commits, run the command again with --use-existing.")
        w.parent.mkdir(parents=True, exist_ok=True); git(root, "worktree", "prune")
        if ref_exists(root, f"refs/heads/{br}"): git(root, "worktree", "add", str(w), br)
        else: git(root, "worktree", "add", "-b", br, str(w), f"origin/{br}" if ref_exists(root, f"refs/remotes/origin/{br}") else ref)
        if not x.key and t1 and not (w / rel).exists():
            (w / rel).mkdir(parents=True)
            for f in ("state.json", "tickets.json", "micro-specs.md"):
                if (d / f).is_file(): shutil.copy(d / f, w / rel / f)
            git(w, "add", rel); git(w, "commit", "-m", f"{a.ticket}: record the ticket\n\nOracle-Phase: plan")
        if t.get("source"): print(f"NOTE: Work on {a.ticket} starts. If the status of {t['source']} is before In Progress, move it to In Progress with the tool for that tracker.", file=sys.stderr)
    print(w)


def cmd_run(a, x):
    """Run a contract script from the draft files. Verification uses the approved files."""
    args = [str(Path(p).resolve()) if Path(p).exists() else p for p in a.args]
    rc, log = run_contract(need_code(x), x.store / "bin", a.script, *args, timeout=config(x)["command_timeout_seconds"],
                           env={"ORACLE_PLUGIN_SPECS": os.environ.get("ORACLE_PLUGIN_SPECS", "")})
    print(log, end=""); print(f"exit {rc}")
    if rc: raise Fail(f"{a.script} returned {rc}")


def cmd_review(a, x):
    need_code(x); d, cfg = idir(x, a.id), config(x); t = ticket(d, a.ticket)
    if a.lens not in lenses(cfg, t): raise Fail(f"Lenses: {', '.join(lenses(cfg, t))}")
    need_branch(x, cfg, a); need_clean(x, a.id)
    fs = json.loads(sys.stdin.read())
    if not isinstance(fs, list): raise Fail("Send a JSON array of findings")
    for f in fs:
        if f.get("severity") not in ("blocking", "major", "minor") or not f.get("claim") or not f.get("reproduction"):
            raise Fail("Each finding needs severity (blocking, major, minor), claim, and reproduction")
    save(d / "reviews" / f"{a.ticket}.{a.lens}.json", {"ticket": a.ticket, "lens": a.lens, "code_hash": code_hash(x, d, a.ticket), "at": now(), "findings": fs})
    print(f"Recorded {len(fs)} findings for {a.lens}")


def need_branch(x, cfg, a):
    if git(x.code, "branch", "--show-current") != branch_name(cfg, a.id, ticket(idir(x, a.id), a.ticket)): raise Fail(f"Run this command in the worktree of {a.ticket}")


def cmd_verify(a, x):
    root, cfg = need_code(x), config(x); need_branch(x, cfg, a)
    ev = verify(x, a.id, a.ticket, a.base or main_ref(root, cfg["default_branch"]))
    print(json.dumps({"passed": ev["passed"], "failures": ev["failures"]}, indent=2))
    if not ev["passed"]: raise Fail("Verification failed")


def ticket_key(source, tid):
    """The key of the source ticket, for example ENG-123. A Linear link has the title after the key."""
    parts = [p for p in re.split(r"[/?&#=]", source or "") if p]
    return next((p for p in parts if re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+", p)), (source or tid).split("?")[0].split("#")[0].rstrip("/").split("/")[-1])


def pr_body(d, t, ev, cfg):
    o = ["## Goal", "", t["goal"], ""] + ([f"Ticket: {t['source']}", ""] if t.get("source") else []) + [ "## Acceptance criteria", ""] + [f"- {c}" for c in t["acceptance"]]
    o += ["", "## Evidence", "", "| Check | Result |", "|---|---|"]
    o += [f"| {k.replace('_', ' ')} | {'fail' if k in ev['failures'] else 'pass'} |" for k in ev["details"]]
    o += ["", f"- **Assurance:** {t['assurance']}. {t['assurance_reason']}", f"- **Code hash:** `{ev['code_hash'][:16]}`"]
    st = load(d / "state.json", {})
    if st.get("tier") == "T1": o.append(f"- **Tier:** T1, which has no approval gates. Reason: {st.get('tier_reason') or 'not recorded'}")
    if t.get("tdd", True) is False: o.append(f"- **TDD was not used.** Reason: {t['tdd_reason']}")
    o += [f"- **{p['id']}:** {p['statement']}" for p in properties(d) if p["id"] in t.get("properties", [])]
    o += ["", "## Assumptions", ""] + ([f"- {c}" for c in t.get("assumptions", [])] or ["- None recorded."])
    fs = [(l, f) for l in lenses(cfg, t) for f in load(d / "reviews" / f"{t['id']}.{l}.json", {"findings": []})["findings"] if f["severity"] != "blocking"]
    o += ["", "## Open review findings", ""] + ([f"- **{f['severity']}** ({l}): {f['claim']}" for l, f in fs] or ["- None."])
    return "\n".join(o) + "\n"


def pr_ready(x, d, cfg, tid, rev="HEAD"):
    ev = load(d / "evidence" / f"{tid}.json", {})
    if not ev.get("passed") or ev["code_hash"] != code_hash(x, d, tid, rev): raise Fail("The evidence is missing, failed, or for different code. Run: oracle verify")
    return ev


def cmd_pr(a, x):
    root, d, cfg = need_code(x), idir(x, a.id), config(x); t = ticket(d, a.ticket); need_branch(x, cfg, a)
    ev = pr_ready(x, d, cfg, a.ticket); need_clean(x, a.id)
    if not x.key and git(root, "status", "--porcelain"): raise Fail("Commit the evidence and review files first.")
    br, base = branch_name(cfg, a.id, t), (a.base or default_branch(root, cfg["default_branch"])).removeprefix("origin/")
    if a.dry_run: print(pr_body(d, t, ev, cfg)); return
    git(root, "push", "-u", "origin", br)
    ref = ticket_key(t.get("source"), a.ticket)
    url = open_pr(root, cfg, f"{ref}: {t['title']}", pr_body(d, t, ev, cfg), base, br, draft=True)
    if x.key: ev["pr"] = url; save(d / "evidence" / f"{a.ticket}.json", ev)
    print(url)


def cmd_ste(a):
    bad = 0
    for f in a.files:
        for l, s, m in ste_lint(sys.stdin.read() if f == "-" else Path(f).read_text()):
            print(f"{f}:{l}: {s}: {m}"); bad += s == "error"
    if bad: raise Fail(f"{bad} STE errors")


def cmd_ci(a, x):
    if x.key: raise Fail("The CI check is for repo mode only.")
    b = merge_base(x.code, a.base); files = changed(x.code, b)
    m = branch_owner(x, config(x), a.branch)
    if not m:
        if files and all(f.startswith(".oracle/") for f in files): print("Process documents only. No code evidence is necessary."); return
        raise Fail("Code changes must come from a ticket branch.")
    ev = verify(x, *m, a.base, ci=True); print(json.dumps(ev, indent=2))
    if not ev["passed"]: raise Fail("Verification failed")


def main(argv=None):
    p = argparse.ArgumentParser(prog="oracle", description="SDLC gate engine")
    p.add_argument("--repo", help="repository key, for use outside the code repository")
    s = p.add_subparsers(dest="cmd", required=True)
    def c(name, *args, **kw):
        q = s.add_parser(name, **kw)
        for y in args: q.add_argument(y)
        return q
    q = c("desk", help="render the desk page"); q.add_argument("--url", help="record the URL of the page"); q.add_argument("--slug", help="the artifact ID, if the tool gives one"); q.add_argument("--published", nargs="?", const="last", metavar="ID", help="record that you published the page with this render ID"); q.add_argument("--slack")
    q = c("pull", "file", help="restore process files from a saved copy of the desk page"); q.add_argument("--prefer", choices=["desk", "local"])
    q = c("rules", help="install STE100 as a global rule for this user"); q.add_argument("--force", action="store_true")
    q = c("init", help="register this code repository"); q.add_argument("--in-repo", action="store_true")
    c("doctor", help="check that this session can do the work")
    q = c("new", "id", help="create an initiative"); q.add_argument("--title", required=True)
    q.add_argument("--tier", choices=["T1", "T2", "T3"], required=True); q.add_argument("--reason", required=True); q.add_argument("--source", help="link or key of an existing ticket")
    q = c("doc", "id", "name", help="copy a template"); q.add_argument("--to")
    q = c("na", "id", "doc", help="record that a document does not apply"); q.add_argument("--reason", required=True)
    q = c("tier", "id", help="select a higher tier"); q.add_argument("tier", choices=["T2", "T3"]); q.add_argument("--reason", required=True)
    q = c("path", help="print the directory of the process files"); q.add_argument("id", nargs="?")
    q = c("policy", help="print the policy as JSON"); q.add_argument("gate", nargs="?")
    q = c("status", help="show gates and tickets"); q.add_argument("id", nargs="?")
    c("gate", "id", "gate", help="check that a gate is ready")
    q = c("submit", help="ask the person to approve a gate"); q.add_argument("id", nargs="?"); q.add_argument("gate", nargs="?")
    q.add_argument("--setup", action="store_true"); q.add_argument("--brief")
    c("tickets", "id", help="validate tickets and write micro-specs.md")
    c("next", "id", help="list the tickets that can start")
    q = c("worktree", "id", "ticket", help="create the ticket worktree and print its path"); q.add_argument("--use-existing", action="store_true", help="use a branch that already has commits. The person must agree")
    q = c("run", help="run a contract script"); q.add_argument("script", choices=["check", "test", "prove"]); q.add_argument("args", nargs="*")
    c("review", "id", "ticket", "lens", help="record review findings from stdin")
    for n in ("verify", "pr"):
        q = c(n, "id", "ticket"); q.add_argument("--base")
        if n == "pr": q.add_argument("--dry-run", action="store_true")
    q = c("ste", help="lint STE"); q.add_argument("files", nargs="+")
    q = c("ci", help="check a pull request again in CI"); q.add_argument("--base", required=True); q.add_argument("--branch", required=True)
    a = p.parse_args(argv)
    try:
        if a.cmd in ("init", "ste", "doctor", "desk", "pull", "rules"): globals()["cmd_" + a.cmd](a); return 0
        x = context(repo=a.repo)
        if not x: raise Fail("This repository is not registered. Use /oracle:init. On a new machine, use /oracle:remote first.")
        globals()["cmd_" + a.cmd](a, x); return 0
    except Fail as e:
        print(f"FAIL: {e}", file=sys.stderr); return 1


if __name__ == "__main__":
    sys.exit(main())

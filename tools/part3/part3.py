#!/usr/bin/env python3
"""Pilot time and motion - Part 3: read a unit from QA/QC and publish it to the site.

The Part 3 generator app (a Claude desktop app) runs this script; it also runs on its
own from a terminal. Standard library only, Python 3.9+.

  part3.py signin              email and password as JSON on stdin; asks for a code
                               on stdout if the account has two-step sign-in
  part3.py status              who is signed in
  part3.py signout             forget the sign-in
  part3.py fetch LINK --out F  read one QA/QC project (timer, change log, snag list)
                               into the slim unit record the charts are drawn from
  part3.py published --out F   the units on the tab now: main, plus any not yet merged
  part3.py publish --unit F    put the unit into data/time-motion-part3.json on the
                               rolling data branch and print the pull request link
  part3.py serve               the generator page in this Mac's browser, run from the
                               repository: for when the Claude app cannot be given access

Each line on stdout is one JSON object: {"log": ...} for progress, {"need": "code"}
when a sign-in code is wanted (send it as a line on stdin), and finally
{"result": {...}} or {"error": "..."}.

What is kept from QA/QC: snag ids cut to 8 characters, statuses, creation times and
the non-material tag; for each change-log entry its time, the person's initials, the
action, the fields it changed, the photo count of a fix upload and the snag status a
fix review set; timer sessions with initials. No emails, IPs, notes, descriptions or
photos, because the site is public.

The QA/QC password goes only to QA/QC's sign-in service (Amazon Cognito, by SRP, so
not even Cognito receives it in clear). The sign-in's tokens are kept in
~/Library/Application Support/damac-part3/session.json, readable by this user only.
Publishing uses git with this Mac's own GitHub login.
"""

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

APP_DIR = os.environ.get("PART3_APP_DIR") or os.path.expanduser("~/Library/Application Support/damac-part3")
SESSION = os.path.join(APP_DIR, "session.json")
REPO_DIR = os.path.join(APP_DIR, "repo.git")

QAQC = "https://qaqc.conxai.ai"
COGNITO = "https://cognito-idp.eu-central-1.amazonaws.com/"
# Public settings of the QA/QC web app (they ship in its own JavaScript bundle).
POOL_ID = "eu-central-1_UEfGLiJTH"
CLIENT_ID = "3td7rnnnkj1m51e099n7smj7ip"
SNAGGING_USE_CASE = "88ed835e-ab0c-4dab-99f5-7f5f705011d5"

REPO_URL = "https://github.com/conxai-technologies/damac-activity-logs"
DATA_PATH = "data/time-motion-part3.json"
DATA_BRANCH = "part3-data"            # the generator's rolling pull request branch
FEATURE_BRANCH = "time-motion-part3"  # the branch that adds the tab, until it is merged
PAGE_URL = "https://conxai-technologies.github.io/damac-activity-logs/time-motion-part3.html"
ABOUT = ("Pilot time and motion - Part 3: one record per QA/QC project (unit), read from its "
         "timer, change log and snag list by tools/part3/part3.py. Snag ids cut to 8 characters; "
         "people as initials. Matterport captures are entered in the Part 3 generator.")

# Change-log actions named by the fields they change, where an entry lists none.
ACTION_FIELDS = {
    "change_priority": ["severity"], "change_trade": ["trade"], "change_type": ["type"],
    "change_category": ["category"], "edit_details": ["details"], "edit_description": ["reasoning"],
    "delete": ["status"], "move_location": ["location"],
}


# --------------------------------------------------------------- output ---

def say(**obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def log(text):
    say(log=text)


class Fail(Exception):
    pass


# ------------------------------------------------------------- helpers ---

def project_id(text):
    m = re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", str(text or ""), re.I)
    return m.group(0).lower() if m else None


def initials(email):
    """"Shivakumar.Ganapathi@..." as "SG", "QA1@..." as "QA1"."""
    if not email:
        return ""
    local = str(email).split("@")[0]
    parts = [p for p in re.split(r"[._\-\s]+", local) if p]
    return "".join(p[0] for p in parts).upper() if len(parts) > 1 else local.upper()[:6]


def unit_name(project):
    """"Damac Hills - Golf Gate 2 - 803" as "Golf Gate 2 – 803"."""
    parts = [p for p in re.split(r"\s+-\s+", str(project or "")) if p]
    return " – ".join(parts[1:] if len(parts) > 2 else parts)


def http_json(url, data=None, headers=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode() or "null")
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")
        try:
            j = json.loads(text)
        except ValueError:
            j = {"message": text[:200]}
        err = Fail(j.get("message") or j.get("detail") or "HTTP %s" % e.code)
        err.status, err.kind = e.code, j.get("__type", "")
        raise err
    except urllib.error.URLError as e:
        raise Fail("Could not reach %s (%s)" % (urllib.parse.urlparse(url).netloc, e.reason))


# ------------------------------------------------------ Cognito sign-in ---
# Secure Remote Password, as amazon-cognito-identity-js does it.

N_HEX = (
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DD"
    "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F"
    "83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA0510"
    "15728E5A8AAAC42DAD33170D04507A33A85521ABDF1CBA64ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7"
    "ABF5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6BF12FFA06D98A0864D87602733EC86A64521F2B18177B200C"
    "BBE117577A615D6C770988C0BAD946E208E24FA074E5AB3143DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF"
)
G = 2
N = int(N_HEX, 16)
INFO = b"Caldera Derived Key\x01"


def hex_hash(hex_str):
    return hashlib.sha256(bytes.fromhex(hex_str)).hexdigest().rjust(64, "0")


def pad_hex(n):
    s = format(n, "x")
    if len(s) % 2:
        s = "0" + s
    elif s[0] in "89abcdef":
        s = "00" + s
    return s


K = int(hex_hash(pad_hex(N) + pad_hex(G)), 16)


def srp_key(small_a, big_a, big_b, salt_hex, user_id, password):
    """The 16-byte key Cognito's password verifier is signed with."""
    u = int(hex_hash(pad_hex(big_a) + pad_hex(big_b)), 16)
    if u == 0:
        raise Fail("Sign-in failed (u = 0)")
    pool = POOL_ID.split("_")[1]
    up_hash = hashlib.sha256(("%s%s:%s" % (pool, user_id, password)).encode()).hexdigest().rjust(64, "0")
    x = int(hex_hash(pad_hex(int(salt_hex, 16)) + up_hash), 16)
    s = pow(big_b - K * pow(G, x, N), small_a + u * x, N)
    prk = hmac.new(bytes.fromhex(pad_hex(u)), bytes.fromhex(pad_hex(s)), hashlib.sha256).digest()
    return hmac.new(prk, INFO, hashlib.sha256).digest()[:16]


def srp_timestamp(now=None):
    now = now or dt.datetime.utcnow()
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return "%s %s %d %02d:%02d:%02d UTC %d" % (days[now.weekday()], months[now.month - 1], now.day,
                                              now.hour, now.minute, now.second, now.year)


def srp_signature(key, user_id, secret_block, timestamp):
    msg = POOL_ID.split("_")[1].encode() + user_id.encode() + base64.b64decode(secret_block) + timestamp.encode()
    return base64.b64encode(hmac.new(key, msg, hashlib.sha256).digest()).decode()


def cognito(target, payload):
    return http_json(COGNITO, payload, {
        "Content-Type": "application/x-amz-json-1.1",
        "X-Amz-Target": "AWSCognitoIdentityProviderService." + target,
    })


def save_session(email, result, refresh=None):
    os.makedirs(APP_DIR, exist_ok=True)
    data = {
        "email": email,
        "id_token": result["IdToken"],
        "refresh_token": result.get("RefreshToken") or refresh,
        "expires_at": time.time() + int(result.get("ExpiresIn", 3600)) - 120,
    }
    fd = os.open(SESSION, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.chmod(SESSION, 0o600)
    return data


def ask(prompt):
    say(need="code", prompt=prompt)
    line = sys.stdin.readline().strip()
    if not line:
        raise Fail("No code entered")
    return line


def sign_in(email, password):
    small_a = int.from_bytes(os.urandom(128), "big") % N
    big_a = pow(G, small_a, N)
    username = email
    try:
        r = cognito("InitiateAuth", {"AuthFlow": "USER_SRP_AUTH", "ClientId": CLIENT_ID,
                                     "AuthParameters": {"USERNAME": email, "SRP_A": format(big_a, "x")}})
        while "ChallengeName" in r:
            name, p = r["ChallengeName"], r.get("ChallengeParameters", {})
            resp = {"ChallengeName": name, "ClientId": CLIENT_ID}
            if r.get("Session"):
                resp["Session"] = r["Session"]
            if name == "PASSWORD_VERIFIER":
                user_id = p["USER_ID_FOR_SRP"]
                key = srp_key(small_a, big_a, int(p["SRP_B"], 16), p["SALT"], user_id, password)
                stamp = srp_timestamp()
                resp["ChallengeResponses"] = {
                    "USERNAME": user_id, "TIMESTAMP": stamp,
                    "PASSWORD_CLAIM_SECRET_BLOCK": p["SECRET_BLOCK"],
                    "PASSWORD_CLAIM_SIGNATURE": srp_signature(key, user_id, p["SECRET_BLOCK"], stamp),
                }
                username = user_id
            elif name == "SMS_MFA":
                resp["ChallengeResponses"] = {"USERNAME": username, "SMS_MFA_CODE": ask("Enter the code QA/QC sent you by text")}
            elif name == "SOFTWARE_TOKEN_MFA":
                resp["ChallengeResponses"] = {"USERNAME": username,
                                              "SOFTWARE_TOKEN_MFA_CODE": ask("Enter the code from your authenticator app")}
            elif name == "EMAIL_OTP":
                resp["ChallengeResponses"] = {"USERNAME": username, "EMAIL_OTP_CODE": ask("Enter the code QA/QC emailed you")}
            elif name == "NEW_PASSWORD_REQUIRED":
                raise Fail("QA/QC wants a new password for this account: set it on qaqc.conxai.ai first")
            else:
                raise Fail("QA/QC asked for a sign-in step this app does not handle (%s)" % name)
            r = cognito("RespondToAuthChallenge", resp)
    except Fail as e:
        if getattr(e, "kind", "") in ("NotAuthorizedException", "UserNotFoundException"):
            raise Fail("Wrong QA/QC email or password")
        raise
    return save_session(email, r["AuthenticationResult"])


def session(required=True):
    try:
        with open(SESSION) as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = None
    if s and s.get("expires_at", 0) < time.time() and s.get("refresh_token"):
        try:
            r = cognito("InitiateAuth", {"AuthFlow": "REFRESH_TOKEN_AUTH", "ClientId": CLIENT_ID,
                                         "AuthParameters": {"REFRESH_TOKEN": s["refresh_token"]}})
            s = save_session(s["email"], r["AuthenticationResult"], s["refresh_token"])
        except Fail:
            s = None
    if s and s.get("expires_at", 0) < time.time():
        s = None
    if required and not s:
        raise Fail("Sign in to QA/QC first")
    return s


# ------------------------------------------------------------ QA/QC read ---

def qaqc_get(path, token, params=None):
    url = QAQC + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    try:
        return http_json(url, headers={"Authorization": "Bearer " + token})
    except Fail as e:
        if getattr(e, "status", 0) in (401, 403):
            raise Fail("QA/QC refused this login for %s (%s): sign in again or check access" % (path, e.status))
        raise


def all_pages(path, token, params, key):
    out, cursor = [], None
    for _ in range(500):
        j = qaqc_get(path, token, dict(params, cursor=cursor))
        out.extend(j.get(key) or [])
        cursor = j.get("next_cursor")
        if not cursor:
            break
    return out


def changed(e):
    c = (e.get("payload") or {}).get("changes")
    if isinstance(c, dict):
        return list(c.keys())
    return ACTION_FIELDS.get(re.sub(r"^snag\.", "", e.get("event_type") or ""), [])


def slim_event(e):
    k = re.sub(r"^snag\.", "", e.get("event_type") or "")
    rec = {"t": e.get("occurred_at"), "u": initials(e.get("email")), "k": k,
           "i": str(e.get("item_id") or "")[:8], "f": changed(e)}
    if e.get("actor_kind") and e["actor_kind"] != "user":
        rec["a"] = e["actor_kind"]
    p = e.get("payload") or {}
    if k == "submit_fix" and p.get("photo_count") not in (None, ""):
        try:
            rec["p"] = int(p["photo_count"])
        except (TypeError, ValueError):
            pass
    if k == "review_fix" and not rec.get("a") and p.get("issue_status"):
        rec["o"] = p["issue_status"]
    return rec


def fetch_unit(pid, token):
    log("Reading the project")
    projects = qaqc_get("/api/customer/projects", token)
    p = next((x for x in (projects if isinstance(projects, list) else []) if x.get("uuid") == pid), None)
    if not p:
        raise Fail("This QA/QC login cannot see project %s" % pid)
    tz = ((p.get("settings") or {}).get("location") or {}).get("timezone_name") or "Asia/Dubai"

    uc = SNAGGING_USE_CASE
    try:
        ucs = qaqc_get("/api/var/projects/%s/use-cases" % pid, token)
        if isinstance(ucs, list) and ucs and not any(u.get("id") == uc for u in ucs):
            uc = next((u for u in ucs if re.search("snag", u.get("name") or "", re.I)), ucs[0])["id"]
    except Fail:
        pass

    log("Reading the snag list")
    caps = (qaqc_get("/api/var/qaqc/projects/%s/use-cases/%s/captures" % (pid, uc), token) or {}).get("captures") or []
    capture = max([1] + [c.get("number") or 1 for c in caps])
    issues_path = "/api/var/qaqc/projects/%s/use-cases/%s/%s" % (
        pid, uc, "captures/%d/issues" % capture if capture > 1 else "issues")
    issues = all_pages(issues_path, token, {}, "issues")

    log("Reading the change log")
    # Without from and to the change log answers the last 30 days only; it allows a
    # span of up to 366 days.
    today = dt.datetime.utcnow().date()
    events = all_pages("/api/var/qaqc/projects/%s/activity-log" % pid, token,
                       {"exclude_action": "read", "limit": 200,
                        "from": (today - dt.timedelta(days=364)).isoformat(),
                        "to": (today + dt.timedelta(days=1)).isoformat()}, "events")

    log("Reading the timer")
    timer, timer_error = None, None
    try:
        timer = (qaqc_get("/api/mw/user-activity", token, {"projectId": pid, "useCaseId": uc}) or {}).get("activities") or []
    except Fail as e:
        timer_error = str(e)

    events = [e for e in events if e.get("item_type") == "issue" or (e.get("event_type") or "").startswith("snag.")]
    events.sort(key=lambda e: e.get("occurred_at") or "")
    return {
        "id": pid,
        "project": p.get("name"),
        "name": unit_name(p.get("name")),
        "tz": tz,
        "use_case": uc,
        "capture_no": capture,
        "fetched_at": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        "captures": [{"minutes": None, "date": None}, {"minutes": None, "date": None}],
        "timer_error": timer_error,
        "timer": None if timer is None else [
            {"e": a.get("event"), "u": initials(a.get("email")), "s": a.get("start"), "f": a.get("end")}
            for a in timer if a.get("start") and a.get("end")],
        "issues": [{"i": str(i.get("issue_uuid") or "")[:8], "ai": 0 if i.get("created_by") else 1,
                    "s": i.get("status"), "c": i.get("created_at"),
                    "nm": 1 if "kind:non-material" in (i.get("tags") or []) else 0} for i in issues],
        "events": [slim_event(e) for e in events],
    }


# ----------------------------------------------------------- data file ---

def serialize(units):
    c = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    h = lambda x: json.dumps(x, ensure_ascii=False)
    parts = []
    for u in units:
        lines = ["    {"]
        for k in ("id", "project", "name", "tz", "use_case", "capture_no", "fetched_at", "captures", "timer_error"):
            lines.append("      %s: %s," % (h(k), c(u.get(k))))

        def block(name, rows, last=False):
            return ('      "%s": [\n' % name + ",\n".join("        " + c(r) for r in rows)
                    + "\n      ]" + ("" if last else ","))
        lines.append(block("timer", u["timer"]) if u.get("timer") is not None else '      "timer": null,')
        lines.append(block("issues", u.get("issues") or []))
        lines.append(block("events", u.get("events") or [], last=True))
        lines.append("    }")
        parts.append("\n".join(lines))
    return '{\n  "schema": 2,\n  "about": %s,\n  "units": [\n%s\n  ]\n}\n' % (h(ABOUT), ",\n".join(parts))


def merge(*lists):
    """Units by id, newest read wins, in the order first seen."""
    order, by_id = [], {}
    for units in lists:
        for u in units or []:
            if u["id"] not in by_id:
                order.append(u["id"])
                by_id[u["id"]] = u
            elif (u.get("fetched_at") or "") >= (by_id[u["id"]].get("fetched_at") or ""):
                by_id[u["id"]] = u
    return [by_id[i] for i in order]


# ------------------------------------------------------------------ git ---

def git(*args, check=True, input=None):
    exe = "/usr/bin/git" if os.path.exists("/usr/bin/git") else "git"
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    env["PATH"] = env.get("PATH", "/usr/bin:/bin") + ":/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin"
    r = subprocess.run([exe, "--git-dir", REPO_DIR] + list(args), capture_output=True, text=True, env=env, input=input)
    if check and r.returncode:
        raise Fail("git %s failed: %s" % (args[0], (r.stderr or r.stdout).strip().splitlines()[-1:] or "?"))
    return r


def sync():
    """Fetch main, the data branch and the feature branch into a small bare clone."""
    if not os.path.isdir(REPO_DIR):
        os.makedirs(APP_DIR, exist_ok=True)
        log("Setting up a small copy of the repository")
        git("init", "--bare", "--quiet")
        git("remote", "add", "origin", REPO_URL + ".git")
        git("config", "remote.origin.promisor", "true")
        git("config", "remote.origin.partialclonefilter", "blob:none")
    log("Reading the repository on GitHub")
    heads = git("ls-remote", "--heads", "origin").stdout
    have = {line.split("refs/heads/")[1] for line in heads.splitlines() if "refs/heads/" in line}
    for b in ("main", DATA_BRANCH, FEATURE_BRANCH):
        if b in have:
            git("fetch", "--quiet", "--filter=blob:none", "--depth", "1", "origin",
                "+refs/heads/%s:refs/remotes/origin/%s" % (b, b))
        else:
            git("update-ref", "-d", "refs/remotes/origin/" + b, check=False)
    return have


def units_at(ref):
    r = git("show", "%s:%s" % (ref, DATA_PATH), check=False)
    if r.returncode:
        return None
    return json.loads(r.stdout).get("units") or []


def published():
    have = sync()
    main = units_at("refs/remotes/origin/main")
    pending = units_at("refs/remotes/origin/" + DATA_BRANCH) if DATA_BRANCH in have else None
    feature = units_at("refs/remotes/origin/" + FEATURE_BRANCH) if FEATURE_BRANCH in have else None
    return have, main, pending, feature


def commit_on(parent, units, message):
    blob = git("hash-object", "-w", "--stdin", input=serialize(units)).stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        idx = os.path.join(tmp, "index")
        env_git = lambda *a, **k: subprocess.run(
            ["/usr/bin/git" if os.path.exists("/usr/bin/git") else "git", "--git-dir", REPO_DIR] + list(a),
            capture_output=True, text=True, env=dict(os.environ, GIT_INDEX_FILE=idx), **k)
        for a in (("read-tree", parent), ("update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, DATA_PATH))):
            r = env_git(*a)
            if r.returncode:
                raise Fail("git %s failed: %s" % (a[0], r.stderr.strip()))
        tree = env_git("write-tree").stdout.strip()
    return git("commit-tree", tree, "-p", parent, "-m", message).stdout.strip()


def publish(unit, dry_run=False):
    have, main, pending, feature = published()
    if main is not None:
        # Every publish is one commit on top of main, so the rolling pull request never
        # conflicts; units published earlier but not merged yet are carried over.
        units = merge(main, pending, [unit])
        if serialize(units) == serialize(main):
            raise Fail("Nothing new to publish: the tab already has this unit as it is")
        parent, branch = git("rev-parse", "refs/remotes/origin/main").stdout.strip(), DATA_BRANCH
        lease = "--force-with-lease=refs/heads/%s:%s" % (
            branch, git("rev-parse", "refs/remotes/origin/" + branch).stdout.strip() if branch in have else "")
    elif feature is not None:
        # The tab itself is not on main yet: add the unit to its pull request instead.
        units = merge(feature, [unit])
        parent, branch = git("rev-parse", "refs/remotes/origin/" + FEATURE_BRANCH).stdout.strip(), FEATURE_BRANCH
        lease = None
    else:
        raise Fail("The Part 3 tab is not in the repository yet (no %s on main or %s)" % (DATA_PATH, FEATURE_BRANCH))

    names = ", ".join(u["name"] for u in units if u["id"] == unit["id"])
    commit = commit_on(parent, units, "Pilot time and motion - Part 3: %s, read %s\n\nWritten by the Part 3 generator."
                       % (names, unit.get("fetched_at", "")[:10]))
    if dry_run:
        stat = git("diff", "--stat", parent, commit).stdout.strip()
        return {"branch": branch, "commit": commit[:7], "units": [u["name"] for u in units], "dry_run": True, "diff": stat}
    log("Pushing to GitHub (%s)" % branch)
    args = ["push", "--quiet", "origin", "%s:refs/heads/%s" % (commit, branch)]
    if lease:
        args.insert(1, lease)
    r = git(*args, check=False)
    if r.returncode:
        msg = (r.stderr or r.stdout).strip()
        if "Authentication" in msg or "could not read Username" in msg or "403" in msg:
            raise Fail("GitHub refused the push: sign in to GitHub with git on this Mac (or check write access)")
        raise Fail("git push failed: %s" % msg.splitlines()[-1:])
    compare = "%s/compare/main...%s?expand=1&title=%s" % (
        REPO_URL, branch, urllib.parse.quote("Pilot time and motion - Part 3: data update"))
    return {"branch": branch, "commit": commit[:7], "units": [u["name"] for u in units],
            "pull_request": compare if branch == DATA_BRANCH else REPO_URL + "/pulls?q=is%3Apr+head%3A" + branch,
            "page": PAGE_URL}


# ----------------------------------------------------------------- serve ---

SERVE_COMMANDS = {"signin", "status", "signout", "fetch", "published", "publish"}
APP_FILE = re.compile(r"^(?:(?:unit|publish)-[0-9a-f-]{36}|published)\.json$")


def serve(port, open_browser=True):
    """The generator page on 127.0.0.1, talking to this script: the Claude desktop app's
    route without the app. Only this Mac can reach it, and every call needs the token
    that is written into the page, so other sites open in the browser cannot use it."""
    import secrets
    import threading
    import webbrowser
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    here = os.path.abspath(__file__)
    root = os.path.dirname(os.path.dirname(os.path.dirname(here)))
    if not os.path.exists(os.path.join(root, "build_part3.py")):
        raise Fail("Run serve from the damac-activity-logs repository: python3 tools/part3/part3.py serve")
    sys.path.insert(0, root)
    import build_part3

    os.makedirs(APP_DIR, exist_ok=True)
    app_dir = os.path.abspath(APP_DIR)
    token = secrets.token_urlsafe(24)
    jobs, lock = {}, threading.Lock()

    def app_file(path, write=False):
        path = os.path.abspath(str(path or ""))
        name = os.path.basename(path)
        if os.path.dirname(path) != app_dir or not APP_FILE.match(name) or (write and not name.startswith("publish-")):
            raise Fail("That is not one of the generator's files")
        return path

    def start_job(args):
        args = [str(x) for x in args or []]
        if not args or args[0] not in SERVE_COMMANDS:
            raise Fail("Unknown command")
        for flag, value in zip(args, args[1:]):
            if flag in ("--out", "--unit"):
                app_file(value)
        p = subprocess.Popen([sys.executable, here] + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True, bufsize=1)
        job = {"p": p, "out": "", "err": "", "pumps": []}

        def pump(stream, key):
            for line in stream:
                with lock:
                    job[key] += line
        for stream, key in ((p.stdout, "out"), (p.stderr, "err")):
            t = threading.Thread(target=pump, args=(stream, key), daemon=True)
            t.start()
            job["pumps"].append(t)
        jid = secrets.token_hex(8)
        with lock:
            jobs[jid] = job
        return {"id": jid}

    def api(path, b):
        if path == "/api/read":
            f = app_file(b.get("path"))
            if not os.path.exists(f):
                raise Fail("No such file yet")
            with open(f) as fh:
                return {"data": fh.read()}
        if path == "/api/write":
            with open(app_file(b.get("path"), write=True), "w") as fh:
                fh.write(str(b.get("data", "")))
            return {}
        if path == "/api/start":
            return start_job(b.get("args"))
        with lock:
            job = jobs.get(str(b.get("id")))
        if not job:
            raise Fail("That run has finished")
        p = job["p"]
        if path == "/api/stdin":
            p.stdin.write(str(b.get("data", "")))
            p.stdin.flush()
            return {}
        if path == "/api/kill":
            p.kill()
            return {}
        if path == "/api/poll":
            done = p.poll() is not None and not any(t.is_alive() for t in job["pumps"])
            o, e = int(b.get("out") or 0), int(b.get("err") or 0)
            with lock:
                out, err = job["out"][o:], job["err"][e:]
            if done:
                with lock:
                    jobs.pop(str(b.get("id")), None)
                try:
                    p.stdin.close()
                except OSError:
                    pass
            return {"out": out, "err": err, "out_next": o + len(out), "err_next": e + len(err),
                    "done": done, "code": p.returncode if done else None}
        raise Fail("Unknown call")

    hosts = set()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") not in hosts:
                return self.send(403, {"error": "Open the generator at its own address"})
            if urllib.parse.urlsplit(self.path).path != "/":
                return self.send(404, {"error": "Not found"})
            cfg = json.dumps({"token": token, "app": app_dir}).replace("<", "\\u003c")
            page = build_part3.render_generator()  # read afresh, so a reload shows edits
            page = page.replace("</head>", "<script>window.PART3_LOCAL = %s;</script>\n</head>" % cfg, 1)
            self.send(200, page.encode("utf-8"), "text/html")

        def do_POST(self):
            if self.headers.get("Host") not in hosts or not hmac.compare_digest(
                    self.headers.get("X-Part3-Token", ""), token):
                return self.send(403, {"error": "Not allowed: reload the generator page"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                self.send(200, api(urllib.parse.urlsplit(self.path).path, json.loads(self.rfile.read(n) or b"{}")))
            except Fail as e:
                self.send(400, {"error": str(e)})
            except Exception as e:  # report, don't hang the page
                self.send(500, {"error": "%s: %s" % (type(e).__name__, e)})

    server = None
    for p in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            break
        except OSError:
            continue
    if server is None:
        raise Fail("No free port from %d to %d" % (port, port + 19))
    p = server.server_address[1]
    hosts.update({"127.0.0.1:%d" % p, "localhost:%d" % p})
    url = "http://127.0.0.1:%d/" % p
    print("Part 3 generator: %s\nKeep this window open while you use it; press Ctrl+C to stop." % url, flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


# ------------------------------------------------------------------ main ---

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("signin")
    sub.add_parser("status")
    sub.add_parser("signout")
    f = sub.add_parser("fetch")
    f.add_argument("link")
    f.add_argument("--out", required=True)
    pb = sub.add_parser("published")
    pb.add_argument("--out", required=True)
    pu = sub.add_parser("publish")
    pu.add_argument("--unit", required=True)
    pu.add_argument("--dry-run", action="store_true", help="make the commit but do not push it")
    sv = sub.add_parser("serve", help="the generator page in this Mac's browser")
    sv.add_argument("--port", type=int, default=8767)
    sv.add_argument("--no-open", action="store_true", help="do not open the browser")
    a = ap.parse_args()

    if a.cmd == "serve":
        try:
            serve(a.port, not a.no_open)
        except Fail as e:
            print(str(e), file=sys.stderr)
            sys.exit(1)
        return

    try:
        if a.cmd == "signin":
            creds = json.loads(sys.stdin.readline() or "{}")
            if not creds.get("email") or not creds.get("password"):
                raise Fail("Enter your QA/QC email and password")
            s = sign_in(creds["email"].strip(), creds["password"])
            say(result={"email": s["email"]})
        elif a.cmd == "status":
            s = session(required=False)
            say(result={"email": s and s["email"]})
        elif a.cmd == "signout":
            if os.path.exists(SESSION):
                os.remove(SESSION)
            say(result={"email": None})
        elif a.cmd == "fetch":
            pid = project_id(a.link)
            if not pid:
                raise Fail("That link has no QA/QC project id in it (.../projects/<id>/...)")
            rec = fetch_unit(pid, session()["id_token"])
            with open(a.out, "w") as fh:
                json.dump(rec, fh)
            ai = [i for i in rec["issues"] if i["ai"]]
            say(result={"out": a.out, "name": rec["name"], "ai": len(ai), "events": len(rec["events"]),
                        "timer": None if rec["timer"] is None else len(rec["timer"]), "timer_error": rec["timer_error"]})
        elif a.cmd == "published":
            have, main, pending, feature = published()
            units = merge(main if main is not None else feature, pending)
            with open(a.out, "w") as fh:
                json.dump({"units": units, "main": [u["id"] for u in main or []],
                           "pending": [u["id"] for u in pending or [] if u not in (main or [])],
                           "on_main": main is not None}, fh)
            say(result={"out": a.out, "units": [u["name"] for u in units], "on_main": main is not None})
        elif a.cmd == "publish":
            with open(a.unit) as fh:
                unit = json.load(fh)
            say(result=publish(unit, a.dry_run))
    except Fail as e:
        say(error=str(e))
        sys.exit(1)
    except Exception as e:  # report, don't hang the app
        say(error="%s: %s" % (type(e).__name__, e))
        sys.exit(2)


if __name__ == "__main__":
    main()

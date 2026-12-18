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
  part3.py stages --out F      read the workflow stage of every DAMAC unit, as the QA/QC
                               overview shows it, into the record the Workflow stages
                               tab is drawn from
  part3.py publish --unit F --stages F
                               put the unit (and/or the stages) into the site's data on
                               the rolling data branch and print the pull request link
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
import concurrent.futures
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
STAGES_PATH = "data/workflow-stages.json"
STAGES_PAGE_URL = "https://conxai-technologies.github.io/damac-activity-logs/workflow-stages.html"
ABOUT = ("Pilot time and motion - Part 3: one record per QA/QC project (unit), read from its "
         "timer, change log and snag list by tools/part3/part3.py. Snag ids cut to 8 characters; "
         "people as initials. Matterport captures are entered in the Part 3 generator.")

# The workflow at the top of the QA/QC overview, and Stage 1's substages, as QA/QC
# defines them. A unit's stage is its project's unit_stage metadata (QA/QC shows a
# missing or unknown one as Stage 1); the substages ticked are unit_substages.
WORKFLOW = [
    {"id": "0", "label": "Stage 0", "name": "Pre-Inspection", "method": "Manual"},
    {"id": "1", "label": "Stage 1", "name": "Snagging & De-Snag", "method": "AI-assisted"},
    {"id": "2", "label": "Stage 2", "name": "Pre-Viewing Prep", "method": "AI-assisted"},
    {"id": "3", "label": "Stage 3", "name": "Customer Viewing", "method": "AI-assisted"},
    {"id": "4", "label": "Stage 4", "name": "Key Handover", "method": "Manual"},
    {"id": "dlp", "label": "DLP", "name": "Defects Liability", "method": "3D twin reused"},
]
STEPS = [
    {"id": "auto_snagging", "name": "Auto snagging", "requires": []},
    {"id": "tactile_mep_snagging", "name": "Tactile & MEP snagging", "requires": []},
    {"id": "qa_review", "name": "QA review", "requires": ["auto_snagging", "tactile_mep_snagging"]},
    {"id": "first_fix_target", "name": "Capture 1 rectification", "requires": ["qa_review"], "fixed": 70},
    {"id": "second_auto_snagging", "name": "Auto desnagging", "requires": ["first_fix_target"]},
    {"id": "second_fix_target", "name": "Capture 2 rectification", "requires": ["second_auto_snagging"], "fixed": 80},
    {"id": "second_qa_review", "name": "QA report approved", "requires": ["second_fix_target"]},
]
# Once a unit has a second capture, QA/QC counts these as done whether ticked or not.
DONE_WITH_CAPTURE_2 = ("first_fix_target", "second_auto_snagging")
ORG_SLUG = "damac"
LEFT_OUT = re.compile(r"\b(test|testing|demo|sandbox)\b", re.I)
STATUSES = {"open", "attended", "fixed", "rectified", "verified", "accepted_needs_rework", "re_assigned",
            "re_opened", "re_opened_key_released", "in_dispute", "nis", "closed", "deleted"}
FIXED_STATUSES = {"fixed", "rectified", "verified", "closed"}
HIGH = "high"  # the first of DAMAC's severity labels: QA/QC's "high priority"
STAGES_ABOUT = ("Workflow stages: the stage of every DAMAC unit on the QA/QC overview, and where it is in "
                "Stage 1, read by tools/part3/part3.py with the same rules as QA/QC. Test, demo and "
                "sandbox projects are left out.")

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


def snag_use_case(pid, token):
    uc = SNAGGING_USE_CASE
    try:
        ucs = qaqc_get("/api/var/projects/%s/use-cases" % pid, token)
        if isinstance(ucs, list) and ucs and not any(u.get("id") == uc for u in ucs):
            uc = next((u for u in ucs if re.search("snag", u.get("name") or "", re.I)), ucs[0])["id"]
    except Fail:
        pass
    return uc


def fetch_unit(pid, token):
    log("Reading the project")
    projects = qaqc_get("/api/customer/projects", token)
    p = next((x for x in (projects if isinstance(projects, list) else []) if x.get("uuid") == pid), None)
    if not p:
        raise Fail("This QA/QC login cannot see project %s" % pid)
    tz = ((p.get("settings") or {}).get("location") or {}).get("timezone_name") or "Asia/Dubai"

    uc = snag_use_case(pid, token)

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


# ------------------------------------------------------ workflow stages ---

def development(p):
    """As the QA/QC overview groups units: the development metadata, else the name's first part."""
    meta = (p.get("settings") or {}).get("metadata") or {}
    return str(meta.get("development") or "").strip() or re.split(r"\s+-\s+", p.get("name") or "")[0].strip() or "Other"


def cluster(p):
    meta = (p.get("settings") or {}).get("metadata") or {}
    if str(meta.get("cluster") or "").strip():
        return str(meta["cluster"]).strip()
    parts = re.split(r"\s+-\s+", p.get("name") or "")
    second = parts[1].strip() if len(parts) > 1 else ""
    return second if len(parts) >= 3 and second and not re.match(r"^[a-z]{0,3}\d", second, re.I) else "Unassigned"


def fix_progress(issues):
    """QA/QC's fix target: material snags, deleted ones left out, NIS not in scope. Fixed,
    Rectified, Verified and Closed count as fixed; "Accepted. Need rework" as half."""
    def status(i):
        st = str(i.get("status") or "").strip().lower()
        return st if st in STATUSES else "open"

    def share(i):
        st = status(i)
        return 0.5 if st == "accepted_needs_rework" else 1.0 if st in FIXED_STATUSES else 0.0
    material = [i for i in issues if "kind:non-material" not in (i.get("tags") or []) and status(i) != "deleted"]
    fixed = sum(share(i) for i in material)
    scope = [i for i in material if status(i) != "nis"]
    high = [i for i in scope if str(i.get("severity") or "").strip().lower() == HIGH]
    hp_fixed = sum(share(i) for i in high)
    return {"percent": int(100 * fixed // len(scope)) if scope else 0, "snags": len(scope),
            "hp_fixed": int(hp_fixed) if hp_fixed == int(hp_fixed) else hp_fixed, "hp_total": len(high)}


def unit_stage(p, token):
    meta = (p.get("settings") or {}).get("metadata") or {}
    raw = str(meta.get("unit_stage") or "").strip().lower()
    known = raw in {w["id"] for w in WORKFLOW}
    rec = {"id": p["uuid"], "project": p.get("name"), "name": unit_name(p.get("name")),
           "development": development(p), "cluster": cluster(p), "stage": raw if known else "1", "stage_set": known}
    if rec["stage"] != "1":
        return rec
    ticked = [x.strip() for x in str(meta.get("unit_substages") or "").split(",") if x.strip()]
    uc = snag_use_case(p["uuid"], token)
    base = "/api/var/qaqc/projects/%s/use-cases/%s" % (p["uuid"], uc)
    caps = (qaqc_get(base + "/captures", token) or {}).get("captures") or []
    numbers = sorted({1} | {c.get("number") or 1 for c in caps})
    second = len(numbers) > 1
    done = {s["id"] for s in STEPS if s["id"] in ticked} | (set(DONE_WITH_CAPTURE_2) if second else set())
    states, gates = [], {}
    for s in STEPS:
        if s["id"] in done:
            states.append("done")
        elif not all(r in done for r in s["requires"]):
            states.append("locked")
        elif not s.get("fixed"):
            states.append("available")
        else:
            # The only fix target still open is measured on the latest capture: Capture 1
            # rectification counts as done once there is a second capture.
            n = numbers[-1]
            issues = all_pages(base + ("/captures/%d/issues" % n if n > 1 else "/issues"), token, {"limit": 200}, "issues")
            g = dict(fix_progress(issues), capture=n, required=s["fixed"])
            gates[s["id"]] = g
            met = g["percent"] >= s["fixed"] and g["hp_fixed"] >= g["hp_total"]
            states.append("available" if met else "awaiting_gate")
    rec.update(captures=len(numbers), steps=states,
               counted_done=[x for x in DONE_WITH_CAPTURE_2 if second and x not in ticked], gates=gates)
    return rec


def fetch_stages(token):
    log("Reading the DAMAC units")
    me = qaqc_get("/api/mw/organisations/me", token) or {}
    org = next((o for o in me.get("organisations") or [] if o.get("slug") == ORG_SLUG), None)
    if not org:
        raise Fail("This QA/QC login is not in the DAMAC organisation, so it cannot see its overview")
    ids = set(org.get("projectIds") or [])
    projects = [p for p in qaqc_get("/api/customer/projects", token) or []
                if p.get("uuid") in ids and "Linie" not in (p.get("name") or "")]
    keep = [p for p in projects if not LEFT_OUT.search(p.get("name") or "")]
    log("Reading the stage of %d units" % len(keep))
    units, done = [], 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for rec in pool.map(lambda p: unit_stage(p, token), keep):
            units.append(rec)
            done += 1
            if done % 8 == 0 and done < len(keep):
                log("Read %d of %d units" % (done, len(keep)))
    units.sort(key=lambda u: (u["development"], u["cluster"], u["project"] or ""))
    return {"schema": 1, "about": STAGES_ABOUT,
            "read_at": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            "organisation": org.get("name") or "DAMAC", "left_out": len(projects) - len(keep),
            "workflow": WORKFLOW, "steps": [{k: v for k, v in s.items() if k != "requires"} for s in STEPS],
            "units": units}


def stages_summary(rec):
    """One line for the log: units per stage, and how Stage 1 stands."""
    count = lambda pred: sum(1 for u in rec["units"] if pred(u))
    parts = ["%d in %s" % (n, w["label"]) for w in rec["workflow"]
             for n in [count(lambda u, i=w["id"]: u["stage"] == i)] if n]
    ones = [u for u in rec["units"] if u["stage"] == "1"]
    ready = sum(1 for u in ones if all(x == "done" for x in u.get("steps") or []))
    waiting = sum(1 for u in ones if "awaiting_gate" in (u.get("steps") or []))
    if ones:
        parts.append("%d with every Stage 1 step done, %d waiting for fixes" % (ready, waiting))
    if rec.get("left_out"):
        parts.append("%d test projects left out" % rec["left_out"])
    return "; ".join(parts)


def serialize_stages(rec):
    c = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    head = ["  %s: %s," % (json.dumps(k), c(rec.get(k))) for k in ("schema", "about", "read_at", "organisation", "left_out")]
    rows = lambda name, items, last=False: ('  "%s": [\n' % name + ",\n".join("    " + c(x) for x in items)
                                            + "\n  ]" + ("" if last else ","))
    return "\n".join(["{"] + head + [rows("workflow", rec["workflow"]), rows("steps", rec["steps"]),
                                    rows("units", rec["units"], last=True), "}"]) + "\n"


def newest(*recs):
    recs = [r for r in recs if r]
    return max(recs, key=lambda r: r.get("read_at") or "") if recs else None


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


def file_at(ref, path):
    r = git("show", "%s:%s" % (ref, path), check=False)
    return None if r.returncode else json.loads(r.stdout)


def published():
    """What main, the data branch and the feature branch hold: units and stages."""
    have = sync()
    out = {"have": have}
    for key, branch in (("main", "main"), ("pending", DATA_BRANCH), ("feature", FEATURE_BRANCH)):
        ref = "refs/remotes/origin/" + branch
        units = file_at(ref, DATA_PATH) if branch in have else None
        out[key] = None if units is None else units.get("units") or []
        out["stages_" + key] = file_at(ref, STAGES_PATH) if branch in have else None
    return out


def commit_on(parent, files, message):
    """One commit on parent that replaces the given files (path: text)."""
    blobs = {path: git("hash-object", "-w", "--stdin", input=text).stdout.strip() for path, text in files.items()}
    with tempfile.TemporaryDirectory() as tmp:
        idx = os.path.join(tmp, "index")
        env_git = lambda *a, **k: subprocess.run(
            ["/usr/bin/git" if os.path.exists("/usr/bin/git") else "git", "--git-dir", REPO_DIR] + list(a),
            capture_output=True, text=True, env=dict(os.environ, GIT_INDEX_FILE=idx), **k)
        steps = [("read-tree", parent)] + [("update-index", "--add", "--cacheinfo", "100644,%s,%s" % (b, path))
                                           for path, b in blobs.items()]
        for a in steps:
            r = env_git(*a)
            if r.returncode:
                raise Fail("git %s failed: %s" % (a[0], r.stderr.strip()))
        tree = env_git("write-tree").stdout.strip()
    return git("commit-tree", tree, "-p", parent, "-m", message).stdout.strip()


def publish(unit=None, stages=None, dry_run=False):
    if not unit and not stages:
        raise Fail("Read a unit or the workflow stages first")
    P = published()
    have, new = P["have"], [unit] if unit else []
    if P["main"] is not None:
        # Every publish is one commit on top of main, so the rolling pull request never
        # conflicts; what was published earlier but not merged yet is carried over.
        base_units, base_stages = P["main"], P["stages_main"]
        units = merge(P["main"], P["pending"], new)
        st = newest(P["stages_main"], P["stages_pending"], stages)
        parent, branch = git("rev-parse", "refs/remotes/origin/main").stdout.strip(), DATA_BRANCH
        lease = "--force-with-lease=refs/heads/%s:%s" % (
            branch, git("rev-parse", "refs/remotes/origin/" + branch).stdout.strip() if branch in have else "")
    elif P["feature"] is not None:
        # The tabs are not on main yet: add the data to their pull request instead.
        base_units, base_stages = P["feature"], P["stages_feature"]
        units = merge(P["feature"], new)
        st = newest(P["stages_feature"], stages)
        parent, branch = git("rev-parse", "refs/remotes/origin/" + FEATURE_BRANCH).stdout.strip(), FEATURE_BRANCH
        lease = None
    else:
        raise Fail("The Part 3 tab is not in the repository yet (no %s on main or %s)" % (DATA_PATH, FEATURE_BRANCH))

    files = {DATA_PATH: serialize(units)}
    if st:
        files[STAGES_PATH] = serialize_stages(st)
    if files[DATA_PATH] == serialize(base_units) and (
            not st or (base_stages and files[STAGES_PATH] == serialize_stages(base_stages))):
        raise Fail("Nothing new to publish: the tabs already show this as it is")
    what = []
    if unit:
        what.append("Pilot time and motion - Part 3: %s, read %s" % (
            ", ".join(u["name"] for u in units if u["id"] == unit["id"]), unit.get("fetched_at", "")[:10]))
    if stages:
        what.append("Workflow stages: %d units, read %s" % (len(stages["units"]), stages.get("read_at", "")[:10]))
    commit = commit_on(parent, files, "\n".join(what) + "\n\nWritten by the Part 3 generator.")
    if dry_run:
        stat = git("diff", "--stat", parent, commit).stdout.strip()
        return {"branch": branch, "commit": commit[:7], "units": [u["name"] for u in units],
                "stages": bool(stages), "dry_run": True, "diff": stat}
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
        REPO_URL, branch, urllib.parse.quote("Pilot time and motion - Part 3 and workflow stages: data update"))
    return {"branch": branch, "commit": commit[:7], "units": [u["name"] for u in units], "stages": bool(stages),
            "pull_request": compare if branch == DATA_BRANCH else REPO_URL + "/pulls?q=is%3Apr+head%3A" + branch,
            "page": PAGE_URL, "stages_page": STAGES_PAGE_URL}


# ----------------------------------------------------------------- serve ---

SERVE_COMMANDS = {"signin", "status", "signout", "fetch", "stages", "published", "publish"}
APP_FILE = re.compile(r"^(?:(?:unit|publish)-[0-9a-f-]{36}|published|stages|publish-stages)\.json$")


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
            if flag in ("--out", "--unit", "--stages"):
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
    sg = sub.add_parser("stages")
    sg.add_argument("--out", required=True)
    pb = sub.add_parser("published")
    pb.add_argument("--out", required=True)
    pu = sub.add_parser("publish")
    pu.add_argument("--unit")
    pu.add_argument("--stages")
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
        elif a.cmd == "stages":
            rec = fetch_stages(session()["id_token"])
            with open(a.out, "w") as fh:
                json.dump(rec, fh)
            say(result={"out": a.out, "units": len(rec["units"]), "left_out": rec["left_out"],
                        "summary": stages_summary(rec)})
        elif a.cmd == "published":
            P = published()
            main, pending, feature = P["main"], P["pending"], P["feature"]
            units = merge(main if main is not None else feature, pending)
            on_main = main is not None
            stages = newest(P["stages_main"], P["stages_pending"]) if on_main else P["stages_feature"]
            with open(a.out, "w") as fh:
                json.dump({"units": units, "main": [u["id"] for u in main or []],
                           "pending": [u["id"] for u in pending or [] if u not in (main or [])],
                           "on_main": on_main, "stages": stages,
                           "stages_pending": bool(on_main and stages and stages is not P["stages_main"])}, fh)
            say(result={"out": a.out, "units": [u["name"] for u in units], "on_main": on_main,
                        "stages_read_at": stages and stages.get("read_at")})
        elif a.cmd == "publish":
            load = lambda f: json.load(open(f)) if f else None
            say(result=publish(load(a.unit), load(a.stages), a.dry_run))
    except Fail as e:
        say(error=str(e))
        sys.exit(1)
    except Exception as e:  # report, don't hang the app
        say(error="%s: %s" % (type(e).__name__, e))
        sys.exit(2)


if __name__ == "__main__":
    main()

"""Run the HC-CP-03 demo against local Flask. Uses Python equivalents of the
14 Postman checks. A successful run leaves two synthetic encounters in MySQL.
"""
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

FILE = "HC-CP-03_Sprint2.postman_collection.json"
BASE = "http://127.0.0.1:5000/api/v1"
STATUSES = {1: 201, 10: 201, 11: 201, 12: 422}
STATES = {4: "accepted", 5: "rejected", 6: "accepted", 7: "final",
          13: "answered", 14: "closed"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]+", value),
            "Missing or invalid ID")
    return value


def validate(n, data, variables):
    if n in (1, 10):
        variables["demoEnc" if n == 1 else "demoQueryEnc"] = identifier(data["enc_id"])
    elif n == 2:
        require(isinstance(data, list), "Expected a list of suggestions")
        for code, key in [("K3530", "demoDx"), ("K659", "demoExtra"), ("0DTJ4ZZ", "demoPx")]:
            matches = [s for s in data if s.get("code") == code]
            require(len(matches) == 1, f"Expected one suggestion for {code}, got {len(matches)}")
            s = matches[0]
            require(s["enc_id"] == variables["demoEnc"], f"Wrong encounter for {code}")
            require(s["status"] == "pending", f"{code} is not pending")
            require(s["evidence_sentence_no"] > 0 and isinstance(s["evidence_text"], str)
                    and s["evidence_text"].strip(), f"Missing evidence for {code}")
            variables[key] = identifier(s["sugg_id"])
    elif n in STATES:
        require(data.get("status") == STATES[n], f"Expected status {STATES[n]}")
        if n == 14:
            require(data["unresolved_queries"] == 0, "Queries remain unresolved")
    elif n == 8:
        require(data["drg_code"] == "399" and data["drg_version"] == "FY2025-APR",
                "Expected DRG 399 with version FY2025-APR")
    elif n == 9:
        require(data["sample_percentage"] == 10, "Expected 10% audit sampling")
        require(isinstance(data["selected_ids"], list)
                and len(data["selected_ids"]) == data["selected_count"], "Audit count mismatch")
    elif n == 11:
        variables["demoQuery"] = identifier(data["query_id"])
    elif n == 12:
        require("quer" in data["error"].lower(), "422 was unrelated to an open query")
    # Request 03 checks HTTP 200 and valid JSON, as in the collection.


def send(method, url, body):
    require(url.startswith(BASE + "/"), "Expected the local Sprint 2 API")
    parts = urlsplit(url)
    target = parts.path + ("?" + parts.query if parts.query else "")
    conn = HTTPConnection("127.0.0.1", 5000, timeout=120)
    try:
        conn.request(method, target, body, {"Content-Type": "application/json"} if body else {})
        res = conn.getresponse()
        raw = res.read()
        try:
            return res.status, json.loads(raw)
        except ValueError:
            raise ValueError(f"HTTP {res.status}: response was not JSON") from None
    finally:
        conn.close()


def main():
    path = Path(FILE)
    if not path.is_file():
        path = Path(__file__).resolve().with_name(FILE)
    require(path.is_file(), f"Run from the project folder containing {FILE}")
    collection = json.loads(path.read_text(encoding="utf-8-sig"))
    items = [i for folder in collection["item"] for i in folder.get("item", [])]
    require(len(items) == 14, "Use the original Sprint 2 collection with two folders")
    for n, item in enumerate(items, 1):
        request = item["request"]
        require(item["name"].startswith(f"{n:02} "), "Unexpected collection order")
        require(request["method"] == ("GET" if n in (3, 9) else "POST"), "Wrong method")
        require(request["url"].startswith("{{baseUrl}}/"), "Unexpected collection URL")
    variables = {"baseUrl": BASE}
    print("Running 14 checks on local Flask. This creates two synthetic encounters.")
    for n, item in enumerate(items, 1):
        print(item["name"], end=" ... ", flush=True)
        request = item["request"]
        now = datetime.now(timezone.utc)
        variables.update(demoYear=str(now.year), demoMonth=str(now.month))
        url = re.sub(r"\{\{(\w+)\}\}", lambda m: variables[m[1]], request["url"])
        raw = request.get("body", {}).get("raw", "")
        body = raw.replace("{{$guid}}", str(uuid.uuid4())).encode() if raw else None
        status, data = send(request["method"], url, body)
        expected = STATUSES.get(n, 200)
        if status != expected:
            error = data.get("error", "") if isinstance(data, dict) else ""
            raise ValueError(f"Expected HTTP {expected}, got {status}. {str(error)[:200]}")
        validate(n, data, variables)
        print(f"PASS ({status})")
    print("14/14 passed")


if __name__ == "__main__":
    try:
        main()
    except ConnectionRefusedError:
        sys.exit("FAIL: Start python app.py on port 5000 in another terminal.")
    except Exception as exc:
        sys.exit(f"FAIL: {exc}. Stopped before sending further requests.")

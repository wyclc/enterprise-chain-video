#!/usr/bin/env python3
"""Post due Instagram Reels from queue/*.json (run by GitHub Actions).

Each queue file:
  {"id": "15_Circle", "video": "videos/15_Circle.mp4", "cover": "ig/15.jpg",
   "caption": "...", "comment": "...", "publish_at": "2026-12-15T18:00:00+08:00",
   "status": "pending"}

For each due pending item: create a REELS container from the public raw URL of
the video, wait until Meta finishes processing, publish, post the first comment,
then mark the item posted and delete the video file from the repo.

Env: IG_ACCESS_TOKEN (required), IG_USER_ID (optional), GITHUB_REPOSITORY,
     IG_DRY_RUN=1 (create + process the container, but do not publish).
"""
import datetime as dt
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API_VERSION = "v23.0"
HOSTS = ["https://graph.instagram.com", "https://graph.facebook.com"]
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
MAX_ATTEMPTS = 3
PROCESS_TIMEOUT_S = 15 * 60


def raw_url(path):
    repo = os.environ.get("GITHUB_REPOSITORY", "wyclc/enterprise-chain-video")
    return f"https://raw.githubusercontent.com/{repo}/{BRANCH}/{urllib.parse.quote(path)}"


def call(method, url, params):
    data = None
    if method == "GET":
        url = f"{url}?{urllib.parse.urlencode(params)}"
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {body[:500]}") from None


class Api:
    def __init__(self, token, user_id):
        self.token = token
        self.base, self.user_id = self._detect(user_id)

    def _detect(self, user_id):
        errors = []
        for host in HOSTS:
            base = f"{host}/{API_VERSION}"
            try:
                if user_id:
                    r = call("GET", f"{base}/{user_id}", {"fields": "id,username", "access_token": self.token})
                elif host.endswith("instagram.com"):
                    r = call("GET", f"{base}/me", {"fields": "user_id,username", "access_token": self.token})
                    r["id"] = r.get("user_id") or r.get("id")
                else:
                    continue
                print(f"API ok via {host} as @{r.get('username')}")
                return base, r["id"]
            except RuntimeError as e:
                errors.append(str(e))
        raise RuntimeError("Token check failed on every host:\n" + "\n".join(errors))

    def get(self, path, **p):
        return call("GET", f"{self.base}/{path}", {**p, "access_token": self.token})

    def post(self, path, **p):
        return call("POST", f"{self.base}/{path}", {**p, "access_token": self.token})


def already_posted(api, caption):
    """Guard against double posting if a previous run published but crashed before saving."""
    head = caption.strip()[:60]
    recent = api.get(f"{api.user_id}/media", fields="id,caption,permalink", limit=10).get("data", [])
    for m in recent:
        if (m.get("caption") or "").strip()[:60] == head:
            return m
    return None


def post_item(api, item, dry_run):
    found = already_posted(api, item["caption"])
    if found:
        print(f"{item['id']}: already on IG ({found.get('permalink')}), marking posted")
        return found["id"], found.get("permalink")

    params = {
        "media_type": "REELS",
        "video_url": raw_url(item["video"]),
        "caption": item["caption"],
        "share_to_feed": "true",
    }
    if item.get("cover"):
        params["cover_url"] = raw_url(item["cover"])
    container = api.post(f"{api.user_id}/media", **params)["id"]
    print(f"{item['id']}: container {container}, waiting for processing")

    deadline = time.time() + PROCESS_TIMEOUT_S
    while True:
        st = api.get(container, fields="status_code,status")
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {code}: {st.get('status')}")
        if time.time() > deadline:
            raise RuntimeError(f"container still {code} after {PROCESS_TIMEOUT_S}s")
        time.sleep(15)

    if dry_run:
        print(f"{item['id']}: DRY RUN, processed OK, not published")
        return None, None

    media = api.post(f"{api.user_id}/media_publish", creation_id=container)["id"]
    link = api.get(media, fields="permalink").get("permalink")
    print(f"{item['id']}: published {link}")
    if item.get("comment"):
        try:
            api.post(f"{media}/comments", message=item["comment"])
            print(f"{item['id']}: first comment posted")
        except RuntimeError as e:
            print(f"{item['id']}: WARNING comment failed: {e}")
    return media, link


def main():
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        sys.exit("IG_ACCESS_TOKEN secret is not set")
    dry_run = os.environ.get("IG_DRY_RUN") == "1"
    now = dt.datetime.now(dt.timezone.utc)

    due = []
    for path in sorted(glob.glob("queue/*.json")):
        item = json.load(open(path, encoding="utf-8"))
        if item.get("status") != "pending":
            continue
        if dt.datetime.fromisoformat(item["publish_at"]) <= now or dry_run:
            due.append((path, item))
    api = None
    if dry_run or due:
        api = Api(token, os.environ.get("IG_USER_ID", "").strip())
    if not due:
        print("Nothing due.")
        return

    failed = False
    # One post per run keeps IG activity spaced out.
    path, item = due[0]
    try:
        media, link = post_item(api, item, dry_run)
        if dry_run:
            return
        item.update(status="posted", media_id=media, permalink=link,
                    posted_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if item.get("video") and os.path.exists(item["video"]):
            os.remove(item["video"])
    except RuntimeError as e:
        failed = True
        item["attempts"] = item.get("attempts", 0) + 1
        item["last_error"] = str(e)[:500]
        if item["attempts"] >= MAX_ATTEMPTS:
            item["status"] = "failed"
        print(f"{item['id']}: FAILED attempt {item['attempts']}: {e}")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(item, f, ensure_ascii=False, indent=1)
        f.write("\n")
    if failed and item["status"] == "failed":
        sys.exit(1)


if __name__ == "__main__":
    main()

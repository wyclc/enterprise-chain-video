#!/usr/bin/env python3
"""Queue an episode's Short for Instagram in the public repo wyclc/enterprise-chain-video.

GitHub Actions in that repo posts it at --at (Taipei time), with our cover,
the IG caption from Short_上架資料.md, AI label (automatic) and the ending
question as first comment.

  python3 範本_自動/ig_enqueue.py 影片/11_Circle_打錯一個字 --at "2026-12-15 18:00" \
      [--repo /home/user/enterprise-chain-video] [--short Short_v1.mp4] [--push]

Needs a clone of the repo (add_repo wyclc/enterprise-chain-video, push access).
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys

TPE = dt.timezone(dt.timedelta(hours=8))


def block(md, heading, label):
    sec = md.split(heading, 1)
    if len(sec) < 2:
        return None
    m = re.search(re.escape(label) + r"[：:]\s*```\n(.*?)```", sec[1], re.S)
    return m.group(1).strip() if m else None


def main():
    a = argparse.ArgumentParser()
    a.add_argument("folder")
    a.add_argument("--at", required=True, help='Taipei time, e.g. "2026-12-15 18:00"')
    a.add_argument("--repo", default="/home/user/enterprise-chain-video")
    a.add_argument("--short", help="Short file name (default: newest Short_v*.mp4)")
    a.add_argument("--id", help="queue id (default: folder name)")
    a.add_argument("--push", action="store_true")
    o = a.parse_args()

    folder = os.path.abspath(o.folder)
    base = os.path.basename(folder)
    m = re.match(r"(\d+)_", base)
    name = o.id or (f"ep{m.group(1)}" if m else base)  # ASCII names keep raw URLs simple
    md = open(os.path.join(folder, "Short_上架資料.md"), encoding="utf-8").read()
    caption = block(md, "## Instagram Reels", "文案")
    comment = block(md, "## YouTube Shorts", "置頂留言")
    if not caption:
        sys.exit("No IG caption block in Short_上架資料.md")
    short = o.short or sorted(glob.glob(os.path.join(folder, "Short_v*.mp4")))[-1]
    short = os.path.join(folder, os.path.basename(short))
    cover = os.path.join(folder, "封面_直式_1080x1920.jpg")
    for f in (short, cover):
        if not os.path.exists(f):
            sys.exit(f"Missing {f}")
    if os.path.getsize(short) > 95 * 1024 * 1024:
        sys.exit("Short is over 95 MB; GitHub limit is 100 MB")

    when = dt.datetime.strptime(o.at, "%Y-%m-%d %H:%M").replace(tzinfo=TPE)
    qpath = os.path.join(o.repo, "queue", f"{name}.json")
    if os.path.exists(qpath) and json.load(open(qpath, encoding="utf-8")).get("status") == "posted":
        sys.exit(f"{name} is already posted")

    os.makedirs(os.path.join(o.repo, "videos"), exist_ok=True)
    os.makedirs(os.path.join(o.repo, "ig"), exist_ok=True)
    shutil.copy(short, os.path.join(o.repo, "videos", f"{name}.mp4"))
    shutil.copy(cover, os.path.join(o.repo, "ig", f"{name}.jpg"))
    item = {"id": name, "video": f"videos/{name}.mp4", "cover": f"ig/{name}.jpg",
            "caption": caption, "comment": comment, "publish_at": when.isoformat(),
            "status": "pending"}
    with open(qpath, "w", encoding="utf-8") as f:
        json.dump(item, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"Queued {name} for {when.isoformat()} (comment: {'yes' if comment else 'no'})")

    if o.push:
        g = ["git", "-C", o.repo]
        subprocess.run(g + ["add", "-A"], check=True)
        subprocess.run(g + ["commit", "-m", f"Queue IG {name} at {o.at} Taipei"], check=True)
        subprocess.run(g + ["pull", "--rebase", "origin", "main"], check=True)
        subprocess.run(g + ["-c", "push.negotiate=true", "push", "origin", "HEAD:main"], check=True)


if __name__ == "__main__":
    main()

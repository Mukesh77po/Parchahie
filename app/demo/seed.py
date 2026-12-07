"""Validate and summarise the offline demo corpus.

    python app/demo/seed.py            # structure + file checks, fast
    python app/demo/seed.py --faces    # also run the face detector on each post

This never writes anything. Cases are created by POST /scan, not here.
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    # Allow "python app/demo/seed.py" from the repository root.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app import feed  # noqa: E402

REQUIRED_KEYS = ("id", "platform", "post_url", "image", "intimate", "label_present", "still_live")
EXPECTED_POSTS = 8


def validate(posts: list[dict], raw_posts: list[dict]) -> list[str]:
    problems: list[str] = []
    if len(posts) != EXPECTED_POSTS:
        problems.append(f"expected {EXPECTED_POSTS} posts, found {len(posts)}")

    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    for raw, post in zip(raw_posts, posts):
        label = str(raw.get("id", "<no id>"))
        for key in REQUIRED_KEYS:
            if key not in raw:
                problems.append(f"{label}: missing key {key!r}")
        if post["id"] in seen_ids:
            problems.append(f"{label}: duplicate id")
        seen_ids.add(post["id"])
        if post["post_url"] in seen_urls:
            problems.append(f"{label}: duplicate post_url")
        seen_urls.add(post["post_url"])
        if not post["post_url"].startswith("https://example.invalid/"):
            problems.append(f"{label}: demo URLs must stay on example.invalid")
        if not post["image_path"].is_file():
            problems.append(f"{label}: image not found at {post['image_path']}")
    return problems


def summarise(posts: list[dict], check_faces: bool) -> None:
    width = max(len(p["id"]) for p in posts) if posts else 4
    print(f"{'id':<{width}}  {'platform':<10}{'intimate':<9}{'label':<7}{'live':<6}image")
    print("-" * (width + 48))
    for post in posts:
        size = ""
        if post["image_path"].is_file():
            size = f"{post['image_path'].stat().st_size / 1024:.0f} KB"
        print(
            f"{post['id']:<{width}}  {post['platform']:<10}"
            f"{str(post['intimate']):<9}{str(post['label_present']):<7}"
            f"{str(post['still_live']):<6}{post['image_path'].name} ({size})"
        )

    print()
    print(f"posts            : {len(posts)}")
    print(f"still live       : {sum(1 for p in posts if p['still_live'])}")
    print(f"intimate flag    : {sum(1 for p in posts if p['intimate'])}")
    print(f"label present    : {sum(1 for p in posts if p['label_present'])}")
    print(f"synthetic images : {len(posts)} (no real people, see DEMO_CONSENT.md)")
    print()
    print("expected scan result: 2 cases")
    print("  case A = post-01 + post-02 (same picture, cluster_size 2, still_live=true, label_present=false)")
    print("  case B = post-03 (label_present=true, still_live=false)")
    print("  post-04..post-08 do not match the enrolled face")

    if check_faces:
        from app import face

        print()
        print("face detector (this loads the model)")
        try:
            for post in posts:
                embedding = face.embed(post["image_path"].read_bytes())
                state = "face" if embedding is not None else "no face"
                print(f"  {post['id']:<{width}}  {state}")
        except face.FaceModelUnavailable as exc:
            print(f"  unavailable: {exc}")


def main(argv: list[str]) -> int:
    check_faces = "--faces" in argv
    source = feed.get_source()
    raw = source._load_raw()
    posts = source.posts()

    print(f"corpus: {source.corpus_path}")
    print()
    summarise(posts, check_faces)

    problems = validate(posts, raw)
    print()
    if problems:
        print(f"INVALID ({len(problems)} problem(s))")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("corpus is valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

"""Render only the Product with Attitude library block from verified public metadata."""
import argparse
import datetime as dt
import json
from pathlib import Path
import re

START = "<!-- pwa-article-library:start -->"
END = "<!-- pwa-article-library:end -->"
URL = re.compile(r"https://karozieminski\.substack\.com/p/[a-z0-9][a-z0-9-]*\Z")


def escape(value):
    value = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\\[\]*_\`|])", r"\\\1", value)


def checked(value):
    if not isinstance(value, dict) or value.get("version") != 1:
        raise ValueError("Unexpected catalog schema")
    groups = value.get("collections", {})
    if not isinstance(groups, dict) or set(groups) != {"building", "design", "seo"}:
        raise ValueError("Unexpected collection keys")
    expected = {"building": "s/build-with-attitude", "design": "t/design", "seo": "s/ai-seo"}
    for kind, group in groups.items():
        if group["url"] != "https://karozieminski.substack.com/" + expected[kind]:
            raise ValueError("Unexpected collection source")
    seen = set()
    for item in value.get("entries", []):
        if set(item) - {"title", "url", "type", "publishedAt", "collections", "description", "featured", "collectionUrl", "order"}:
            raise ValueError("Unexpected entry field")
        url = item.get("url", "")
        if not URL.fullmatch(url) or url in seen:
            raise ValueError("Duplicate or noncanonical Substack link")
        seen.add(url)
        title = item.get("title", "")
        if not title or any(ord(c) < 32 for c in title):
            raise ValueError("Invalid public title")
        description = item.get("description")
        if description is not None and (len(description) > 400 or any(ord(c) < 32 for c in description)):
            raise ValueError("Invalid public description")
        if item.get("type") == "post":
            membership = item.get("collections", [])
            if not membership or set(membership) - groups.keys() or len(membership) != len(set(membership)):
                raise ValueError("Missing or repeated membership")
            dt.datetime.fromisoformat(item["publishedAt"].replace("Z", "+00:00"))
        elif item.get("type") not in {"page", "resource"}:
            raise ValueError("Unknown content type")
        if item.get("collectionUrl") and (not URL.fullmatch(item["collectionUrl"]) or item["collectionUrl"] == url):
            raise ValueError("Invalid parent")
    for item in value["entries"]:
        if item.get("collectionUrl") and item["collectionUrl"] not in seen:
            raise ValueError("Missing linked collection parent")
    return value


def line(item, *, dated=False):
    date = " (" + item["publishedAt"][:10] + ")" if dated else ""
    desc = " · " + escape(item["description"]) if item.get("description") else ""
    return f"- [{escape(item['title'])}]({item['url']}){date}{desc}"


def render(value):
    value = checked(value)
    p = [i for i in value["entries"] if i["type"] == "post"]
    p.sort(key=lambda i: (i["publishedAt"], i["url"]), reverse=True)
    lines = ["## Product with Attitude article library", "", value["description"], "",
             "Browse below or use the [machine-readable article index](pwa-articles.json). Posts that belong to multiple collections are listed in each. All links go to the original Substack page. Some articles or skills require a subscription.", ""]
    for key in ("building", "design", "seo"):
        g = value["collections"][key]
        lines += [f"### [{g['label']}]({g['url']})", "", g["description"], ""]
        matches = [i for i in p if key in i["collections"]]
        if key == "design":
            matches.sort(key=lambda i: bool(i.get("featured")), reverse=True)
        lines.extend(line(i, dated=True) for i in matches)
        lines.append("")
    lines += ["### Recent Substack pages and resources", ""]
    non_posts = [i for i in value["entries"] if i["type"] != "post"]
    for parent in (i for i in non_posts if not i.get("collectionUrl")):
        lines.append(line(parent))
        children = [i for i in non_posts if i.get("collectionUrl") == parent["url"]]
        if children:
            lines += ["", "<details>", f"<summary>Open the {len(children)} individual skill pages</summary>", ""]
            lines.extend(line(i) for i in sorted(children, key=lambda x: (x.get("order", 9999), x["title"])))
            lines += ["", "</details>", ""]
    return "\n".join(lines).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    readme = root / "README.md"
    original = readme.read_bytes().decode("utf-8")
    if original.count(START) != 1 or original.count(END) != 1:
        raise SystemExit("Expected one managed README block")
    before, remainder = original.split(START)
    if END not in remainder:
        raise SystemExit("Managed README markers are out of order")
    _, after = remainder.split(END)
    updated = before + START + "\n\n" + render(json.loads((root / "pwa-articles.json").read_bytes())) + "\n\n" + END + after
    if updated != original:
        if args.check:
            raise SystemExit("Run python3 tools/render-pwa-library.py to refresh the article library")
        readme.write_bytes(updated.encode("utf-8"))


if __name__ == "__main__":
    main()

"""Pull The Dragons of Agorae from Notion and write data/*.json + assets/notion/.

Runs in the GitHub Action with NOTION_TOKEN set. Standard library only.
Notion is the source of truth; the site reads the JSON this writes.
"""
import json, os, re, sys, urllib.request, urllib.error, mimetypes, hashlib

TOKEN = os.environ.get("NOTION_TOKEN")
if not TOKEN:
    print("NOTION_TOKEN is not set yet; nothing to sync.")
    sys.exit(0)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ART = os.path.join(ROOT, "assets", "notion")
OWN = "https://raw.githubusercontent.com/abratica/dragons-of-agorae-dashboard/main/"

DB = {
    "todos": "42db18b1baa4816b9df4caf76ebd2cd8",
    "canon": "42db18b1baa48165ad32e5eb16042ac5",
    "characters": "42db18b1baa481d3992eca5e480be223",
    "world": "42db18b1baa481039b90d0a0ddb5e288",
    "history": "42db18b1baa481ac8c9af537f323962b",
    "seasons": "42db18b1baa481ee99fee8e4658aaa3a",
    "episodes": "42db18b1baa4810381a3d56ec60121b7",
    "art": "42db18b1baa48169b1a1f12d56c14f27",
    "style": "42db18b1baa481fc9806fb385a96e4d3",
    "workflow": "42db18b1baa4816ebd07e26ec965b7a4",
    "shots": "42db18b1baa48183a241f14905a1797c",
    "inbox": "42db18b1baa4813e9e1ac94e8c7c7470",
    "resources": "42db18b1baa4812bb0d6f0a34e5de297",
}


def api(method, path, body=None):
    req = urllib.request.Request(
        "https://api.notion.com/v1/" + path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Notion {method} {path} failed: {e.code} {e.read().decode()[:400]}")


def rows(name):
    out, cursor = [], None
    while True:
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        r = api("POST", f"databases/{DB[name]}/query", body)
        out += r["results"]
        if not r.get("has_more"):
            return [p for p in out if not p.get("archived") and not p.get("in_trash")]
        cursor = r["next_cursor"]


def text(rich):
    return "".join(t.get("plain_text", "") for t in rich or [])


def prop(page, name):
    p = page["properties"].get(name)
    if not p:
        return None
    t = p["type"]
    v = p[t]
    if t in ("title", "rich_text"):
        return text(v)
    if t == "select":
        return v["name"] if v else None
    if t == "number":
        return v
    if t == "checkbox":
        return v
    if t == "url":
        return v
    if t == "files":
        return [picture(page["id"], i, f) for i, f in enumerate(v)]
    return None


def picture(page_id, i, f):
    """External links stay links (our own repo becomes a relative path); Notion-hosted files are downloaded, since their URLs expire."""
    if f["type"] == "external":
        url = f["external"]["url"]
        return url[len(OWN):] if url.startswith(OWN) else url
    url = f["file"]["url"]
    ext = os.path.splitext(f.get("name") or "")[1].lower() or mimetypes.guess_extension(
        urllib.request.urlopen(urllib.request.Request(url, method="HEAD")).headers.get_content_type()) or ".bin"
    name = f"{page_id.replace('-', '')}-{i}{ext}"
    os.makedirs(ART, exist_ok=True)
    with urllib.request.urlopen(url) as r:
        data = r.read()
    path = os.path.join(ART, name)
    if not os.path.exists(path) or hashlib.sha1(open(path, "rb").read()).digest() != hashlib.sha1(data).digest():
        open(path, "wb").write(data)
    KEEP.add(name)
    return "assets/notion/" + name


KEEP = set()


def page_text(page_id):
    """Body text of a page (the episode script), skipping the 'Script' heading."""
    parts, cursor = [], None
    while True:
        r = api("GET", f"blocks/{page_id}/children?page_size=100" + (f"&start_cursor={cursor}" if cursor else ""))
        for b in r["results"]:
            t = b["type"]
            if t.startswith("heading"):
                continue
            rich = b.get(t, {}).get("rich_text")
            if rich is not None and text(rich).strip():
                parts.append(text(rich))
        if not r.get("has_more"):
            return "\n\n".join(parts)
        cursor = r["next_cursor"]


low = lambda s: (s or "").lower()
num = lambda v, d=0: v if v is not None else d
first = lambda l: l[0] if l else ""


def main():
    # Home: decisions + tasks
    decisions, tasks = [], []
    for p in rows("canon"):
        decisions.append({"id": p["id"], "title": prop(p, "Name"), "detail": prop(p, "Details") or "",
                          "status": "locked", "area": low(prop(p, "Area")) or "story", "next_up": False,
                          "sort": num(prop(p, "Sort"))})
    for p in rows("todos"):
        typ = prop(p, "Type") or "Do"
        base = {"id": p["id"], "title": prop(p, "Name"), "detail": prop(p, "Details") or "",
                "area": low(prop(p, "Area")) or "story", "sort": num(prop(p, "Sort"), 999)}
        if typ == "Do":
            tasks.append({**base, "status": "done" if prop(p, "Status") == "Done" else "todo"})
        else:
            status = {"Decide": "open", "Idea": "idea", "Dropped": "dropped"}[typ]
            if typ == "Decide" and prop(p, "Status") == "Done":
                continue  # a settled decision should move to Canon
            decisions.append({**base, "status": status, "next_up": bool(prop(p, "Next up"))})

    # Characters, World, and style images from the Art library
    world = []
    for p in rows("characters"):
        world.append({"id": p["id"], "kind": "dragon" if prop(p, "Kind") == "Dragon" else "character",
                      "name": prop(p, "Name"), "summary": prop(p, "Summary") or "", "details": prop(p, "Details") or "",
                      "image": first(prop(p, "Picture")), "status": low(prop(p, "Status")) or "open",
                      "sort": num(prop(p, "Sort"), 50)})
    for p in rows("world"):
        world.append({"id": p["id"], "kind": low(prop(p, "Kind")) or "place",
                      "name": prop(p, "Name"), "summary": prop(p, "Summary") or "", "details": prop(p, "Details") or "",
                      "image": first(prop(p, "Picture")), "status": low(prop(p, "Status")) or "open",
                      "sort": num(prop(p, "Sort"), 50)})
    rank = {"Final": 0, "Draft": 1, "Rejected": 2}
    art = [p for p in rows("art") if prop(p, "Kind") in ("Storyboard", "Style test")]
    art.sort(key=lambda p: (rank.get(prop(p, "Status"), 3), p["created_time"]))
    for i, p in enumerate(art):
        world.append({"id": p["id"], "kind": "style", "name": prop(p, "Name"),
                      "summary": prop(p, "Shows") or "", "details": prop(p, "Notes") or "",
                      "image": first(prop(p, "Picture")),
                      "status": "locked" if prop(p, "Status") == "Final" else "idea", "sort": 100 + i})

    history = [{"id": p["id"], "era": prop(p, "Era") or "", "title": prop(p, "Name"), "detail": prop(p, "Details") or "",
                "status": low(prop(p, "Status")) or "open", "sort": num(prop(p, "Sort"))} for p in rows("history")]

    seasons = [{"id": p["id"], "number": int(num(prop(p, "Number"))), "title": prop(p, "Name") or "Not yet named",
                "dragon": prop(p, "Dragon") or "", "continent": prop(p, "Where") or "", "logline": prop(p, "Logline") or "",
                "episode_count": int(num(prop(p, "Episode count"), 12))} for p in rows("seasons")]

    episodes = [{"id": p["id"], "season": int(num(prop(p, "Season"), 1)), "number": int(num(prop(p, "Episode"))),
                 "title": prop(p, "Name"), "beat": low(prop(p, "Beat")), "summary": prop(p, "Summary") or "",
                 "script": page_text(p["id"]), "stage": low(prop(p, "Stage")) or "outline", "shots": "",
                 "notes": prop(p, "Notes") or "", "posted_url": prop(p, "Posted link") or ""} for p in rows("episodes")]

    phases = [{"id": p["id"], "number": int(num(prop(p, "Number"))), "name": prop(p, "Name"),
               "description": prop(p, "Description") or "", "notes": prop(p, "Notes") or "",
               "status": {"Done": "done", "Current": "current"}.get(prop(p, "Status"), "todo")} for p in rows("workflow")]

    st = sorted(rows("style"), key=lambda p: num(prop(p, "Sort"), 999))
    sec = lambda *s: [p for p in st if prop(p, "Section") in s]
    style = {
        "palette": [{"name": prop(p, "Name"), "hex": prop(p, "Hex") or ""} for p in sec("Palette")],
        "palette_note": "Swatches are close matches to the locked storyboard, not sampled values.",
        "rules": [[prop(p, "Name"), prop(p, "Text") or ""] for p in sec("Look", "Drawing rule")],
        "format": [[prop(p, "Name"), prop(p, "Text") or ""] for p in sec("Format")],
    }

    # Drawings: every shot with its review status, plus unsorted pictures in the ChatGPT Images inbox
    link = lambda p: "https://www.notion.so/" + p["id"].replace("-", "")
    shots = [{"id": p["id"], "url": link(p), "code": prop(p, "Code") or "", "season": int(num(prop(p, "Season"), 1)),
              "episode": int(num(prop(p, "Episode"))), "shot": int(num(prop(p, "Shot"))),
              "who": prop(p, "Who's in it") or "", "moment": prop(p, "Moment") or "", "prompt": prop(p, "Prompt") or "",
              "status": low(prop(p, "Status")) or "to draw", "feedback": prop(p, "Feedback") or "",
              "pictures": prop(p, "Picture") or []} for p in rows("shots")]
    for s in shots:  # drawings pulled from Google Drive are committed as assets/shots/<code>.jpg
        local = f"assets/shots/{s['code']}.jpg"
        if not s["pictures"] and os.path.exists(os.path.join(ROOT, local)):
            s["pictures"] = [local]
            if s["status"] == "to draw":
                s["status"] = "drawn"
    inbox = [{"id": p["id"], "url": link(p), "code": prop(p, "Shot code") or "", "pictures": prop(p, "Picture") or [],
              "added": p["created_time"]} for p in rows("inbox") if not prop(p, "Sorted")]

    # Resources: writing courses and craft references, one row per lesson
    lines = lambda s: [l.strip(" -•\t") for l in (s or "").splitlines() if l.strip(" -•\t")]
    resources = [{"id": p["id"], "url": link(p), "title": prop(p, "Name") or "", "course": prop(p, "Course") or prop(p, "Name") or "",
                  "teacher": prop(p, "Teacher") or "", "kind": prop(p, "Kind") or "", "lesson": prop(p, "Lesson"),
                  "status": low(prop(p, "Status")), "summary": prop(p, "Summary") or "",
                  "lessons": lines(prop(p, "Key lessons")), "agorae": lines(prop(p, "For Agorae")),
                  "link": prop(p, "Link") or "", "added": p["created_time"]} for p in rows("resources")]

    out = {"decisions": sorted(decisions, key=lambda x: x["sort"]), "tasks": sorted(tasks, key=lambda x: x["sort"]),
           "world": sorted(world, key=lambda x: x["sort"]), "history": sorted(history, key=lambda x: x["sort"]),
           "seasons": sorted(seasons, key=lambda x: x["number"]),
           "episodes": sorted(episodes, key=lambda x: (x["season"], x["number"])),
           "phases": sorted(phases, key=lambda x: x["number"]), "style": style,
           "shots": sorted(shots, key=lambda x: (x["season"], x["episode"], x["shot"])),
           "inbox": sorted(inbox, key=lambda x: x["added"]),
           "resources": sorted(resources, key=lambda x: x["added"])}
    for name, val in out.items():
        with open(os.path.join(DATA, name + ".json"), "w") as f:
            json.dump(val, f, indent=1, ensure_ascii=False)
            f.write("\n")
    if os.path.isdir(ART):  # drop pictures that were removed in Notion
        for n in os.listdir(ART):
            if n not in KEEP:
                os.remove(os.path.join(ART, n))
    print({k: len(v) for k, v in out.items() if isinstance(v, list)})


if __name__ == "__main__":
    main()

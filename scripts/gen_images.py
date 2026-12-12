"""Generate images with the Gemini image API (Nano Banana) from a job file.

Job file (JSON): {"model": "...", "style": "text added to every prompt",
  "refs": ["shared reference images"], "shots": [{"id", "prompt", "refs": [], "aspect": "1:1",
  "size": "1K", "out": "art/review/<id>.png", "edit": "optional image to edit instead"}]}
Usage: python scripts/gen_images.py art/jobs/characters.json [id,id,...]
Needs GEMINI_API_KEY. Standard library only.
"""
import base64, json, mimetypes, os, sys, time, urllib.request, urllib.error

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def part_for(path):
    mime = mimetypes.guess_type(path)[0] or "image/jpeg"
    with open(path, "rb") as f:
        return {"inline_data": {"mime_type": mime, "data": base64.b64encode(f.read()).decode()}}


def generate(model, key, prompt, refs, aspect, size):
    parts = [part_for(r) for r in refs] + [{"text": prompt}]
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"],
                                 "imageConfig": {"aspectRatio": aspect, "imageSize": size}}}
    req = urllib.request.Request(API.format(model=model), data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    for attempt in range(3):  # network/5xx retries only; creative retries are decided by a person
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.load(r)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:800]
            if e.code < 500 or attempt == 2:
                raise SystemExit(f"API error {e.code}: {msg}")
            time.sleep(10 * (attempt + 1))
    for c in data.get("candidates", []):
        for p in c.get("content", {}).get("parts", []):
            blob = p.get("inline_data") or p.get("inlineData")
            if blob:
                return base64.b64decode(blob["data"]), data.get("usageMetadata", {})
    raise SystemExit("No image returned: " + json.dumps(data)[:800])


def main():
    job = json.load(open(sys.argv[1]))
    only = set(sys.argv[2].split(",")) if len(sys.argv) > 2 and sys.argv[2] else None
    key = os.environ["GEMINI_API_KEY"]
    model = job.get("model", "gemini-3.1-flash-image")
    for shot in job["shots"]:
        if only and shot["id"] not in only:
            continue
        if shot.get("edit"):  # edit an existing image: only that image + the instruction
            prompt, refs = shot["prompt"], [shot["edit"]] + shot.get("refs", [])
        else:
            prompt = shot["prompt"] + "\n\n" + job.get("style", "")
            refs = job.get("refs", []) + shot.get("refs", [])
        img, usage = generate(model, key, prompt, refs, shot.get("aspect", "1:1"), shot.get("size", "1K"))
        out = shot.get("out", f"art/review/{shot['id']}.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(img)
        print(f"{shot['id']}: saved {out} ({len(img)//1024} KB) usage={usage}")


if __name__ == "__main__":
    main()

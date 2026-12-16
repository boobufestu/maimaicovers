"""Fill covers/ with any maimai jackets that are missing.

Finds every song's image name (the 64-character hash) in:
  - dxrating's dxdata.json   (what the cab mod and the arcade site look songs up in)
  - the official maimai song list (maimai_songs.json, field "image_url")
then downloads each missing one from the official site, converts it to the same
format as the existing covers (190x190 JPEG) and saves covers/<hash>.jpg.

A cover that can't be downloaded or isn't a real image is skipped and listed in
the job summary; the next run tries again. Existing covers are never changed.
"""
import io, json, os, re, sys, time, urllib.request
from PIL import Image

DXDATA_URL = os.environ.get("DXDATA_URL", "https://cdn.jsdelivr.net/gh/gekichumai/dxrating@main/packages/dxdata/dxdata.json")
OFFICIAL_LIST_URL = os.environ.get("OFFICIAL_LIST_URL", "https://maimai.sega.jp/data/maimai_songs.json")
JACKET_URL = os.environ.get("JACKET_URL", "https://maimai.sega.jp/storage/DX_jacket/{hash}.png")
COVERS_DIR = os.environ.get("COVERS_DIR", "covers")
SIZE = 190
HASH_RX = re.compile(r"^[0-9a-f]{64}$")
UA = {"User-Agent": "maimaicovers-sync (github action)"}


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def strip(name):
    name = (name or "").strip().lower()
    return re.sub(r"\.(png|jpe?g|webp)$", "", name)


def wanted():
    """hash -> title, from every list we can read."""
    songs = {}
    try:
        for s in json.loads(get(DXDATA_URL, 60)).get("songs", []):
            h = strip(s.get("imageName"))
            if HASH_RX.match(h): songs.setdefault(h, s.get("title") or "")
        print(f"dxdata: {len(songs)} covers listed")
    except Exception as e:
        print(f"::warning::couldn't read dxdata ({e})")
    before = len(songs)
    try:
        for s in json.loads(get(OFFICIAL_LIST_URL, 60)):
            h = strip(s.get("image_url"))
            if HASH_RX.match(h): songs.setdefault(h, s.get("title") or "")
        print(f"official list: {len(songs) - before} more")
    except Exception as e:
        print(f"::warning::couldn't read the official song list ({e})")
    return songs


def main():
    os.makedirs(COVERS_DIR, exist_ok=True)
    have = {strip(f) for f in os.listdir(COVERS_DIR)}
    songs = wanted()
    if not songs:
        print("::error::no song list could be read; nothing to do")
        return 1
    missing = [(h, t) for h, t in songs.items() if h not in have]
    print(f"{len(have)} covers in the repo, {len(missing)} missing")

    added, failed = [], []
    for h, title in missing:
        try:
            raw = get(JACKET_URL.format(hash=h))
            im = Image.open(io.BytesIO(raw))
            im.load()
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                bg = Image.new("RGB", im.size, (255, 255, 255))
                bg.paste(im, mask=im.split()[-1])
                im = bg
            else:
                im = im.convert("RGB")
            if im.size != (SIZE, SIZE):
                im = im.resize((SIZE, SIZE), Image.LANCZOS)
            im.save(os.path.join(COVERS_DIR, f"{h}.jpg"), "JPEG", quality=90, optimize=True)
            added.append((h, title))
        except Exception as e:
            failed.append((h, title, str(e)[:80]))
        time.sleep(0.3)   # be gentle with the official site

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    lines = [f"### Covers: {len(added)} added, {len(failed)} not available yet", ""]
    lines += [f"- added: {t} (`{h}.jpg`)" for h, t in added]
    lines += [f"- not available: {t} (`{h}.jpg`): {e}" for h, t, e in failed]
    text = "\n".join(lines)
    print(text)
    if summary:
        with open(summary, "a", encoding="utf-8") as f: f.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

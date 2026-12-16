"""Fill covers/ with any maimai jackets that are missing.

The repo names covers by the 64-character image name used in dxrating's dxdata.json
(the list the cab mod and the arcade site look songs up in). Those names are NOT the
official site's file names, so for each missing cover this tries, in order:

  1. a mirror that serves covers under that same 64-character name;
  2. the official maimai song list: find the same song by title (and artist when two
     songs share a title), download its official jacket, and save it under the
     dxdata name so the site and the mod find it.

Every cover is saved as covers/<name>.jpg, 190x190 JPEG like the existing ones.
Existing covers are never changed. Anything not found is listed in the job summary
and tried again on the next run.
"""
import io, json, os, re, sys, time, unicodedata, urllib.request
from PIL import Image

DXDATA_URL = os.environ.get("DXDATA_URL", "https://cdn.jsdelivr.net/gh/gekichumai/dxrating@main/packages/dxdata/dxdata.json")
MIRROR_URL = os.environ.get("MIRROR_URL", "https://dp4p6x0xfi5o9.cloudfront.net/maimai/img/cover/{hash}.png")
OFFICIAL_LIST_URL = os.environ.get("OFFICIAL_LIST_URL", "https://maimai.sega.jp/data/maimai_songs.json")
OFFICIAL_JACKET_URL = os.environ.get("OFFICIAL_JACKET_URL", "https://maimai.sega.jp/storage/DX_jacket/{file}")
COVERS_DIR = os.environ.get("COVERS_DIR", "covers")
SIZE = 190
HASH_RX = re.compile(r"^[0-9a-f]{64}$")
UA = {"User-Agent": "Mozilla/5.0 (maimaicovers sync; GitHub Actions)"}


def get(url, timeout=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def strip_ext(name):
    return re.sub(r"\.(png|jpe?g|webp)$", "", (name or "").strip().lower())


def norm(text):
    """Title/artist key: width-folded, lowercased, no spaces or punctuation, no [宴]-style prefix."""
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = re.sub(r"^\s*\[[^\]]{1,4}\]\s*", "", t)
    return re.sub(r"[\s　・·\-–—_~'\"’“”!?！？.,:;()\[\]【】「」『』〜]", "", t)


def to_jpeg(raw):
    im = Image.open(io.BytesIO(raw)); im.load()
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA"); bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1]); im = bg
    else:
        im = im.convert("RGB")
    if im.size != (SIZE, SIZE): im = im.resize((SIZE, SIZE), Image.LANCZOS)
    return im


def load_official():
    """norm(title) -> list of (norm(artist), official file name)."""
    idx = {}
    try:
        songs = json.loads(get(OFFICIAL_LIST_URL, 60))
        for s in songs:
            f = (s.get("image_url") or "").strip()
            if not f: continue
            idx.setdefault(norm(s.get("title")), []).append((norm(s.get("artist")), f))
        print(f"official list: {len(songs)} songs")
    except Exception as e:
        print(f"::warning::couldn't read the official song list ({e}); only the mirror will be tried")
    return idx


def official_file(idx, title, artist):
    cands = idx.get(norm(title)) or []
    if len(cands) == 1: return cands[0][1]
    a = norm(artist)
    for ca, f in cands:
        if ca == a: return f
    return None   # not listed, or same title with an artist we can't tell apart


def main():
    os.makedirs(COVERS_DIR, exist_ok=True)
    have = {strip_ext(f) for f in os.listdir(COVERS_DIR)}
    songs = {}
    try:
        for s in json.loads(get(DXDATA_URL, 60)).get("songs", []):
            h = strip_ext(s.get("imageName"))
            if HASH_RX.match(h): songs.setdefault(h, (s.get("title") or "", s.get("artist") or ""))
    except Exception as e:
        print(f"::error::couldn't read dxdata ({e})"); return 1
    missing = [(h, t, a) for h, (t, a) in songs.items() if h not in have]
    print(f"{len(have)} covers in the repo, {len(missing)} missing")
    if not missing: return 0

    official = load_official()
    added, failed = [], []
    for h, title, artist in missing:
        tried = []
        for source, url in (("mirror", MIRROR_URL.format(hash=h)),
                            ("official", (lambda f: f and OFFICIAL_JACKET_URL.format(file=f))(official_file(official, title, artist)))):
            if not url: tried.append(f"{source}: not in list"); continue
            try:
                to_jpeg(get(url)).save(os.path.join(COVERS_DIR, f"{h}.jpg"), "JPEG", quality=90, optimize=True)
                added.append((h, title, source)); break
            except Exception as e:
                tried.append(f"{source}: {str(e)[:60]}")
            finally:
                time.sleep(0.2)
        else:
            failed.append((h, title, "; ".join(tried)))

    by = {s: sum(1 for *_, src in added if src == s) for s in ("mirror", "official")}
    lines = [f"### Covers: {len(added)} added ({by['mirror']} from the mirror, {by['official']} from the official site), {len(failed)} not found", ""]
    lines += [f"- added from {s}: {t} (`{h}.jpg`)" for h, t, s in added]
    lines += [f"- not found: {t} (`{h}.jpg`): {why}" for h, t, why in failed]
    text = "\n".join(lines); print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f: f.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

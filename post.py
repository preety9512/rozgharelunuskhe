"""Post the next unposted reel in queue/ to YouTube, Instagram and Facebook. Standard library only."""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
LOG = ROOT / "posted.json"
YT_CHANNEL = "UCn0a2PggOfrAnw3bHpSAafA"
IG_USERNAME = "rozgharelunuskhe"
FB_PAGE = "Roz Gharelu Nuskhe"
IG = "https://graph.facebook.com/v26.0"


def call(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            body = r.read()
            return (json.loads(body) if body else {}), r.headers
    except urllib.error.HTTPError as e:
        # The URL can hold a token, so only the service's answer is shown.
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:500]}") from None


def form(d):
    return urllib.parse.urlencode(d).encode()


def youtube(post, video):
    tok = call("https://oauth2.googleapis.com/token", form({
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}))[0]["access_token"]
    auth = {"Authorization": f"Bearer {tok}"}
    items = call("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true", headers=auth)[0].get("items", [])
    if [i["id"] for i in items] != [YT_CHANNEL]:
        raise RuntimeError("Signed in to a different YouTube channel, nothing posted")
    data = video.read_bytes()
    meta = {"snippet": {"title": post["youtube_title"], "description": post["youtube_description"],
                        "tags": post["youtube_tags"], "categoryId": "26",
                        "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    _, h = call("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                json.dumps(meta).encode(),
                {**auth, "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(data))})
    r, _ = call(h["Location"], data, {**auth, "Content-Type": "video/mp4"}, "PUT")
    return f"https://www.youtube.com/shorts/{r['id']}"


def instagram(post, video):
    tok = os.environ["IG_TOKEN"]
    auth = {"Authorization": f"Bearer {tok}"}
    accounts = call(f"{IG}/me/assigned_instagram_accounts?fields=id,username", headers=auth)[0].get("data", [])
    me = next((a["id"] for a in accounts if a.get("username") == IG_USERNAME), None)
    if me is None:
        raise RuntimeError(f"The Instagram key does not cover {IG_USERNAME}, nothing posted")
    path = urllib.parse.quote(video.relative_to(ROOT).as_posix())
    url = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ['GITHUB_SHA']}/{path}"
    box = call(f"{IG}/{me}/media", form({
        "media_type": "REELS", "video_url": url, "caption": post["instagram_caption"], "share_to_feed": "true"}), auth)[0]["id"]
    for _ in range(40):
        s = call(f"{IG}/{box}?fields=status_code,status", headers=auth)[0]
        if s["status_code"] == "FINISHED":
            break
        if s["status_code"] in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the video: {s.get('status')}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram took too long to process the video")
    mid = call(f"{IG}/{me}/media_publish", form({"creation_id": box}), auth)[0]["id"]
    try:
        return call(f"{IG}/{mid}?fields=permalink", headers=auth)[0]["permalink"]
    except Exception:
        return mid  # it is already public, so it must be recorded


def facebook(post, video):
    pages = call(f"{IG}/me/accounts?fields=id,name,access_token",
                 headers={"Authorization": f"Bearer {os.environ['FB_TOKEN']}"})[0].get("data", [])
    if [p["name"] for p in pages] != [FB_PAGE]:
        raise RuntimeError(f"The Facebook key must cover only the Page {FB_PAGE}, nothing posted")
    me, tok = pages[0]["id"], pages[0]["access_token"]
    auth = {"Authorization": f"Bearer {tok}"}
    data = video.read_bytes()
    vid = call(f"{IG}/{me}/video_reels", form({"upload_phase": "start"}), auth)[0]["video_id"]
    call(f"https://rupload.facebook.com/video-upload/v26.0/{vid}", data,
         {"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(len(data)),
          "Content-Type": "application/octet-stream"})
    call(f"{IG}/{me}/video_reels", form({"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                         "description": post.get("facebook_caption", post["instagram_caption"])}), auth)
    link = f"https://www.facebook.com/reel/{vid}"
    # From here the reel may already be public, so only a clear failure counts as one.
    for _ in range(30):
        time.sleep(10)
        try:
            s = call(f"{IG}/{vid}?fields=status", headers=auth)[0]["status"]
        except Exception:
            continue
        if s.get("video_status") == "error":
            raise RuntimeError(f"Facebook could not process the video: {json.dumps(s)[:400]}")
        if s.get("publishing_phase", {}).get("status") == "complete":
            break
    return link


def main():
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    posts = [d for d in sorted((ROOT / "queue").iterdir()) if (d / "post.json").exists() and (d / "reel.mp4").exists()]
    bad = 0
    # Each site keeps its own place in the queue, so a problem on one never stops the other.
    for name, fn in (("youtube", youtube), ("instagram", instagram), ("facebook", facebook)):
        key = {"instagram": "IG_TOKEN", "facebook": "FB_TOKEN"}.get(name)
        if key and not os.environ.get(key):
            print(f"::notice::{name}: not connected yet, skipped")
            continue
        d = next((d for d in posts if name not in log.get(d.name, {})), None)
        if d is None:
            print(f"::warning::{name}: the queue is empty, nothing to post today")
            continue
        try:
            link = fn(json.loads((d / "post.json").read_text(encoding="utf-8")), d / "reel.mp4")
        except Exception as e:
            bad = 1
            print(f"::error::{name}, {d.name}: {type(e).__name__}: {e}")
            continue
        log.setdefault(d.name, {})[name] = link
        LOG.write_text(json.dumps(log, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(name, link)
    return bad


if __name__ == "__main__":
    sys.exit(main())

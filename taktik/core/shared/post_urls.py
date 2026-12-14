"""Platform-specific canonical public post identities, including photo posts."""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING = {
    "igsh",
    "igshid",
    "fbclid",
    "share_app_id",
    "share_item_id",
    "share_link_id",
    "is_from_webapp",
    "sender_device",
    "web_id",
    "is_copy_url",
    "tt_from",
    "u_code",
    "timestamp",
    "_r",
    "_t",
    "lang",
    "refer",
    "referer_url",
    "referer_video_id",
    "enter_from",
}

INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com"}
TIKTOK_HOSTS = {"tiktok.com", "www.tiktok.com", "m.tiktok.com"}
# An Instagram link may carry the author before the kind; both spell the same post.
INSTAGRAM_PATH = (
    r"(?:/[A-Za-z0-9_.]+)?/(?P<kind>p|reel|reels|tv)/(?P<id>[A-Za-z0-9_-]+)/?"
)
TIKTOK_PATH = r"/@[A-Za-z0-9_.-]+/(?:video|photo)/(?P<id>\d+)/?"
REDDIT_HOSTS = {"reddit.com", "www.reddit.com", "old.reddit.com", "m.reddit.com"}
REDDIT_COMMUNITY = r"/r/(?P<community>[A-Za-z0-9_]{2,21})"
# A post's comments page, with or without the title slug Reddit appends; a comment's own link
# carries one more segment and is refused.
REDDIT_POST_PATH = REDDIT_COMMUNITY + r"/comments/(?P<id>[a-z0-9]{1,13})(?:/[^/]+)?/?"
# A share link names its post only through a redirect, so it carries no native ID here.
REDDIT_SHARE_PATH = REDDIT_COMMUNITY + r"/s/(?P<token>[A-Za-z0-9]{1,32})/?"
LINK = r"https://[^\s<>\"']+"


def canonicalize(platform, value):
    if (
        not isinstance(value, str)
        or len(value) > 4096
        or re.search(r"[\s\\\x00-\x1f]", value)
    ):
        raise ValueError("Invalid public post URL.")
    rule = RULES.get(platform)
    if rule is None:
        raise ValueError("No public post URL rules for this platform.")
    return rule(urlsplit(value))


def links_in(text):
    """The https links inside free text, without the punctuation that trails them in prose."""
    return [link.rstrip(".,)") for link in re.findall(LINK, text or "")]


def post_link_in(platform, text):
    """The canonical post URL of the first direct post link inside free text, or None."""
    for link in links_in(text):
        try:
            return canonicalize(platform, link)[0]
        except ValueError:
            continue
    return None


def _require_public_https(parsed, hosts):
    if (
        parsed.scheme != "https"
        or parsed.hostname not in hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
    ):
        raise ValueError("Post URL is outside the selected public platform.")


# The path alone names an Instagram or TikTok post, so the query is dropped.
def _instagram_url(parsed):
    _require_public_https(parsed, INSTAGRAM_HOSTS)
    found = re.fullmatch(INSTAGRAM_PATH, parsed.path)
    if not found:
        raise ValueError("Expected a direct Instagram post URL.")
    kind = "reel" if found["kind"] == "reels" else found["kind"]
    return f"https://www.instagram.com/{kind}/{found['id']}/", found["id"]


def _tiktok_url(parsed):
    _require_public_https(parsed, TIKTOK_HOSTS)
    found = re.fullmatch(TIKTOK_PATH, parsed.path)
    if not found:
        raise ValueError("Expected a direct TikTok post URL.")
    return "https://www.tiktok.com" + parsed.path.rstrip("/"), found["id"]


def _x_url(parsed):
    hosts = {
        "x.com",
        "www.x.com",
        "m.x.com",
        "twitter.com",
        "www.twitter.com",
        "mobile.twitter.com",
        "m.twitter.com",
    }
    if (
        parsed.scheme != "https"
        or parsed.hostname not in hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
    ):
        raise ValueError("Post URL is outside the selected public platform.")
    found = re.fullmatch(
        r"/([A-Za-z0-9_]{1,15})/status/([1-9][0-9]{0,19})/?", parsed.path
    )
    if not found or int(found[2]) > 2**64 - 1:
        raise ValueError("Expected a direct X post URL with an author and native ID.")
    author, post_id = found.groups()
    if author.lower() == "i":
        raise ValueError("An authorless X status URL cannot identify a post author.")
    return f"https://x.com/{author}/status/{post_id}", post_id


def _facebook_url(parsed):
    if (
        parsed.scheme != "https"
        or parsed.hostname not in {"facebook.com", "www.facebook.com", "m.facebook.com"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
    ):
        raise ValueError("Post URL is outside Facebook.")
    path = parsed.path.rstrip("/")
    query = parse_qsl(parsed.query, keep_blank_values=True)
    identity = {}
    for key, value in query:
        if key in {"id", "story_fbid", "fbid", "v", "set"}:
            if key in identity or not value:
                raise ValueError("Ambiguous Facebook link identity.")
            identity[key] = value
    native_id = None
    token = r"(?:[1-9][0-9]*|pfbid[A-Za-z0-9]+)"
    direct = re.fullmatch(r"/(?:reel|[A-Za-z0-9.]+/(?:posts|videos))/(" + token + r")", path)
    if direct:
        native_id = direct[1]
    elif re.fullmatch(r"/share/(?:[prv]/)?[A-Za-z0-9]+", path):
        pass
    elif path in {"/story.php", "/permalink.php"}:
        native_id = identity.get("story_fbid")
        if not re.fullmatch(r"[1-9][0-9]*", identity.get("id", "")):
            raise ValueError("Facebook story links require their owner ID.")
    elif path in {"/photo", "/photo.php"}:
        native_id = identity.get("fbid")
    elif path == "/watch":
        native_id = identity.get("v")
    else:
        raise ValueError("Unsupported Facebook post URL.")
    if not path.startswith("/share/") and (
        native_id is None or not re.fullmatch(token, native_id)
    ):
        raise ValueError("Facebook link has no valid native post identity.")
    query = [(k, v) for k, v in query if k not in TRACKING and not k.startswith("utm_")]
    return urlunsplit(("https", "www.facebook.com", path + ("/" if path.startswith("/share/") else ""), urlencode(query), "")), native_id


def _reddit_url(parsed):
    _require_public_https(parsed, REDDIT_HOSTS)
    post = re.fullmatch(REDDIT_POST_PATH, parsed.path)
    if post:
        url = f"https://www.reddit.com/r/{post['community']}/comments/{post['id']}/"
        return url, post["id"]
    share = re.fullmatch(REDDIT_SHARE_PATH, parsed.path)
    if share:
        return f"https://www.reddit.com/r/{share['community']}/s/{share['token']}", None
    raise ValueError("Expected a direct Reddit post URL or share link.")


RULES = {
    "x": _x_url,
    "facebook": _facebook_url,
    "instagram": _instagram_url,
    "tiktok": _tiktok_url,
    "reddit": _reddit_url,
}

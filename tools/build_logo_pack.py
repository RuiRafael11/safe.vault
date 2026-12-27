"""Build assets/logos.pack from pinned, openly licensed icon packages.

Development only. Needs resvg-py and Pillow; the application needs neither.
    python tools/build_logo_pack.py <empty download folder>
Every download is checked against the SHA-512 recorded here.
"""
from __future__ import annotations

import base64
import colorsys
import concurrent.futures
import hashlib
import io
import json
import re
import struct
import sys
import tarfile
import urllib.request
import zlib
from pathlib import Path
from urllib.parse import urlsplit

import resvg_py
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cofre_local.logos import MAGIC, normalise  # noqa: E402

SIZE = 80
PACKAGES = {
    "simple-icons": ("16.41.0", "29nOUWjDlGmcPn2IOPbYRsvDDPnQgtI3WHv2Fm/BD4eVe8rtdf+h07v4rAEco0B/jx9H3vsFjPbKZzrbzs/xbQ=="),
    "@iconify-json/logos": ("1.2.21", "iGTg0qaVfEvrmz7Cml9zDlv8S5wSOjn9Jg4MoTml9o/GKpMDbeF/tgtbPfR7/0UhzMnBfmmiKeyG6hlR3KpaaA=="),
    "@iconify-json/fa6-brands": ("1.2.6", "twL3X4KWcxAhbc1vz/mIDsVr+CAItk1/EIfxKUVQtpv6O4eydk5KNYqTZWdvJNHGInUgd6vKg21aWfVgb5DXEg=="),
}
# Hosts that publish other brands' artwork and say nothing about their owner.
SHARED_HOSTS = ("github.com", "wikipedia.org", "wikimedia.org", "githubusercontent.com", "google.com", "apple.com",
                "figma.com", "behance.net", "dribbble.com", "facebook.com", "twitter.com", "x.com", "linkedin.com",
                "medium.com", "youtube.com", "instagram.com", "gitlab.com", "npmjs.com", "archive.org", "notion.site",
                "notion.so", "dropbox.com", "amazonaws.com", "cloudfront.net", "github.io", "frontify.com",
                "brandfolder.com", "bynder.com", "microsoft.com", "gstatic.com", "googleusercontent.com", "pinterest.com")
# Sign-in addresses people really save, which the icon sources do not list.
DOMAINS = {
    "google": "google.com accounts.google.com", "gmail": "mail.google.com gmail.com", "github": "github.com",
    "googledrive": "drive.google.com", "googleplay": "play.google.com", "gitlab": "gitlab.com",
    "youtube": "youtube.com", "facebook": "facebook.com", "instagram": "instagram.com", "x": "x.com twitter.com",
    "microsoft": "microsoft.com live.com outlook.com hotmail.com office.com office365.com microsoftonline.com msn.com",
    "xbox": "xbox.com", "linkedin": "linkedin.com", "amazon": "amazon.com", "aws": "aws.amazon.com",
    "apple": "apple.com", "icloud": "icloud.com", "protonmail": "proton.me protonmail.com mail.proton.me",
    "steam": "steampowered.com steamcommunity.com", "figma": "figma.com", "notion": "notion.so notion.com",
    "dropbox": "dropbox.com", "netflix": "netflix.com", "spotify": "spotify.com", "paypal": "paypal.com",
    "discord": "discord.com discordapp.com", "twitch": "twitch.tv", "reddit": "reddit.com", "tiktok": "tiktok.com",
    "pinterest": "pinterest.com", "whatsapp": "whatsapp.com", "telegram": "telegram.org t.me", "slack": "slack.com",
    "zoom": "zoom.us zoom.com", "medium": "medium.com", "openai": "openai.com chatgpt.com", "claude": "claude.ai",
    "anthropic": "anthropic.com", "adobe": "adobe.com", "bitwarden": "bitwarden.com", "cloudflare": "cloudflare.com",
    "stripe": "stripe.com", "ebay": "ebay.com", "npm": "npmjs.com", "yahoo": "yahoo.com", "revolut": "revolut.com",
    "wise": "wise.com", "epicgames": "epicgames.com", "playstation": "playstation.com sonyentertainmentnetwork.com",
    "ea": "ea.com", "uber": "uber.com ubereats.com", "glovo": "glovoapp.com", "vinted": "vinted.com",
    "ikea": "ikea.com", "zara": "zara.com", "vodafone": "vodafone.com", "binance": "binance.com",
    "coinbase": "coinbase.com", "wordpress": "wordpress.com wordpress.org", "behance": "behance.net",
    "dribbble": "dribbble.com", "hbomax": "hbomax.com max.com", "n26": "n26.com", "ryanair": "ryanair.com",
}
# Brands that run the same service under country domains.
COUNTRIES = "pt es fr de it nl be ie eu ch at pl se co.uk com.br ca".split()
INTERNATIONAL = "google amazon ebay ikea zara vinted uber vodafone fnac yahoo pinterest".split()
NAMES = {"x": "twitter", "microsoft": "outlook hotmail office365 microsoft365 live", "protonmail": "proton protonmail",
         "gmail": "googlemail", "openai": "chatgpt", "aws": "amazonwebservices", "steam": "steam",
         "playstation": "psn playstationnetwork", "hbomax": "hbo max"}


def download(name: str, folder: Path) -> tarfile.TarFile:
    version, digest = PACKAGES[name]
    url = f"https://registry.npmjs.org/{name}/-/{name.split('/')[-1]}-{version}.tgz"
    data = urllib.request.urlopen(url, timeout=60).read()
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != digest:
        raise SystemExit(f"{name}: unexpected contents")
    (folder / f"{name.split('/')[-1]}.tgz").write_bytes(data)
    return tarfile.open(fileobj=io.BytesIO(data))


def render(svg: str) -> Image.Image:
    """Rasterise here, so the application never parses third-party SVG."""
    data = resvg_py.svg_to_bytes(svg_string=svg, width=SIZE * 2, skip_system_fonts=True)
    image = Image.open(io.BytesIO(bytes(data))).convert("RGBA")
    box = image.getchannel("A").getbbox()
    if box is None:
        raise ValueError("empty drawing")
    image = image.crop(box)
    image.thumbnail((SIZE, SIZE), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (SIZE, SIZE))
    canvas.paste(image, ((SIZE - image.width) // 2, (SIZE - image.height) // 2))
    return canvas


def encode(image: Image.Image, mask: bool) -> bytes:
    output = io.BytesIO()
    if mask:
        # 16 levels of coverage are indistinguishable at this size.
        alpha = image.getchannel("A").point(lambda value: round(value / 17))
        shape = Image.new("P", image.size)
        shape.putdata(list(alpha.getdata()))
        shape.putpalette([255] * 48)
        shape.save(output, "PNG", optimize=True, bits=4, transparency=bytes(level * 17 for level in range(16)))
    else:
        image.quantize(96, method=Image.Quantize.FASTOCTREE).save(output, "PNG", optimize=True)
    return output.getvalue()


def dominant(image: Image.Image) -> str:
    """The most present vivid colour, used as light behind the glass."""
    weights: dict[tuple[int, int, int], float] = {}
    for red, green, blue, alpha in image.resize((24, 24)).getdata():
        if alpha > 128:
            _, light, vivid = colorsys.rgb_to_hls(red / 255, green / 255, blue / 255)
            key = (red // 32 * 32 + 16, green // 32 * 32 + 16, blue // 32 * 32 + 16)
            weights[key] = weights.get(key, 0) + .05 + vivid * (1 - abs(2 * light - 1))
    return "#%02X%02X%02X" % max(weights, key=weights.get) if weights else "#565CD5"


def main() -> None:
    folder = Path(sys.argv[1])
    simple, logos, brands = (download(name, folder) for name in PACKAGES)
    drawings: dict[str, tuple[str, str | None]] = {}
    names: dict[str, str] = {}
    domains: dict[str, str] = {}

    for icon in json.load(simple.extractfile("package/data/simple-icons.json")):
        slug = icon["slug"]
        svg = simple.extractfile(f"package/icons/{slug}.svg").read().decode()
        path = re.search(r'<path d="([^"]+)"', svg)[1]
        drawings[slug] = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}"/></svg>',
                          "#" + icon["hex"].upper())
        alias = icon.get("aliases", {})
        for name in [slug, icon["title"], *alias.get("aka", []), *alias.get("old", []),
                     *(item["title"] for item in alias.get("dup", []))]:
            if len(normalise(name)) > 1 or name == slug:
                names.setdefault(normalise(name), slug)
        for link in (icon.get("source"), icon.get("guidelines")):
            host = (urlsplit(link).hostname or "") if isinstance(link, str) else ""
            parts = host.split(".")
            if len(parts) < 2 or any(host == item or host.endswith("." + item) for item in SHARED_HOSTS):
                continue
            tail = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in ("co", "com", "org", "net", "ac") else 2
            label, site = normalise(parts[-tail]), ".".join(parts[-tail:])
            title = normalise(icon["title"])
            if len(label) > 1 and (label in (slug, title) or len(label) > 4 and (slug.startswith(label) or label.startswith(slug))):
                if label == slug or site not in domains:
                    domains[site] = slug

    for package, colour in ((logos, None), (brands, "#")):
        icons = json.load(package.extractfile("package/icons.json"))
        for key in sorted(icons["icons"], key=lambda item: (not item.endswith("-icon"), item)):
            icon = icons["icons"][key]
            width, height = icon.get("width", icons.get("width", 16)), icon.get("height", icons.get("height", 16))
            slug = normalise(key.removesuffix("-icon"))
            if slug in names or not .55 < width / height < 1.8:
                continue  # Already covered, or a wordmark that would be unreadable.
            left, top = icon.get("left", 0), icon.get("top", 0)
            body = icon["body"].replace("currentColor", "#000000")
            drawings[slug] = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                              f'viewBox="{left} {top} {width} {height}">{body}</svg>', BRAND_COLOURS.get(slug, "#4A4F63") if colour else None)
            names[slug] = slug

    for slug, hosts in DOMAINS.items():
        if slug in drawings:
            domains.update((host, slug) for host in hosts.split())
        else:
            print("no logo for", slug)
    for slug in INTERNATIONAL:
        if slug in drawings:
            domains.update((f"{slug}.{country}", slug) for country in COUNTRIES)
    for slug, extra in NAMES.items():
        if slug in drawings:
            for name in extra.split():
                names.setdefault(name, slug)

    def draw(item):
        slug, (svg, colour) = item
        try:
            image = render(svg)
            return slug, encode(image, bool(colour)), colour or dominant(image), bool(colour)
        except Exception as error:  # A drawing resvg cannot read is left out.
            print("skipped", slug, str(error)[:80])
            return None

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        drawn = [item for item in pool.map(draw, sorted(drawings.items())) if item]
    records, blob = {}, bytearray()
    for slug, data, colour, mask in drawn:
        records[slug] = [len(blob), len(data), colour, int(mask)]
        blob += data
    index = {"logos": records, "domains": {k: v for k, v in sorted(domains.items()) if v in records},
             "names": {k: v for k, v in sorted(names.items()) if v in records}}
    packed = zlib.compress(json.dumps(index, separators=(",", ":")).encode(), 9)
    target = ROOT / "assets" / "logos.pack"
    target.write_bytes(MAGIC + struct.pack("<I", len(packed)) + packed + blob)
    print(len(records), "logos,", len(index["domains"]), "domains,", len(index["names"]), "names,",
          round(target.stat().st_size / 1e6, 2), "MB,", "index", len(packed) // 1000, "KB")


BRAND_COLOURS = {"amazon": "#E47911", "microsoft": "#0067B8", "xbox": "#107C10", "windows": "#0078D4",
                 "linkedin": "#0A66C2", "yahoo": "#6001D2", "skype": "#0078D7", "slack": "#4A154B",
                 "twitter": "#1D9BF0", "aws": "#232F3E"}

if __name__ == "__main__":
    main()

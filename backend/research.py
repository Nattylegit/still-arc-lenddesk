import asyncio
import ipaddress
import json
import re
import socket
from types import SimpleNamespace
import urllib3
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from db import db, new_id, now_iso

router = APIRouter(prefix="/api/research", dependencies=[Depends(current_user)])

USER_AGENT = "LendDeskResearchBot/1.0 (+https://stillarcfunding.com; single-page fetch on user request)"
MAX_BYTES = 2_000_000
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?1[\s.-]?)?\(?\b[2-9]\d{2}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b")
SOCIAL = {"linkedin": "linkedin.com", "facebook": "facebook.com", "instagram": "instagram.com",
          "x": ("twitter.com", "x.com"), "youtube": "youtube.com"}
IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")


class FetchIn(BaseModel):
    url: str = Field(..., min_length=4, max_length=2000)


class LinkIn(BaseModel):
    saved_entity: str
    saved_id: str


def _normalize(url: str) -> str:
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise HTTPException(status_code=422, detail="Enter a valid public web address")
    return url


def _assert_public(host: str):
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise HTTPException(status_code=422, detail=f"Could not resolve {host}")
    addresses = []
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise HTTPException(status_code=422, detail="Only public websites can be fetched")
        addresses.append(str(ip))
    return addresses


def _get(url: str):
    for _ in range(4):
        p = urlparse(url)
        if p.scheme not in ("https", "http") or not p.hostname or p.username or p.password:
            raise HTTPException(status_code=422, detail="Only public HTTP/HTTPS URLs without credentials are supported")
        if p.port not in (None, 80, 443):
            raise HTTPException(status_code=422, detail="Only standard website ports are supported")
        ip = _assert_public(p.hostname)[0]
        # Connect to the validated IP; TLS still verifies the original hostname.
        pool = (urllib3.HTTPSConnectionPool(ip, port=p.port or 443, assert_hostname=p.hostname,
                    server_hostname=p.hostname, cert_reqs="CERT_REQUIRED") if p.scheme == "https"
                else urllib3.HTTPConnectionPool(ip, port=p.port or 80))
        try:
            response = pool.urlopen("GET", (p.path or "/") + ("?" + p.query if p.query else ""),
                headers={"User-Agent": USER_AGENT, "Host": p.netloc}, timeout=10,
                redirect=False, retries=False, preload_content=False)
            content = response.read(MAX_BYTES + 1, decode_content=True)
            headers = dict(response.headers)
            status = response.status
            response.close()
        except urllib3.exceptions.HTTPError as exc:
            raise requests.RequestException(str(exc)) from exc
        finally:
            pool.close()
        if len(content) > MAX_BYTES:
            raise HTTPException(status_code=422, detail="Page exceeds the 2 MB limit")
        if status in (301, 302, 303, 307, 308) and headers.get("location"):
            next_url = urljoin(url, headers["location"])
            # Avoid crossing robots.txt policies through a page redirect.
            if not urlparse(url).path.endswith("/robots.txt") and next_url != url:
                allowed, _, _ = _robots_allows(next_url)
                if not allowed:
                    raise HTTPException(status_code=422, detail="Redirect destination disallowed by robots.txt")
            url = next_url
            continue
        encoding = requests.utils.get_encoding_from_headers(headers)
        return SimpleNamespace(status_code=status, headers=headers, encoding=encoding), url, content
    raise HTTPException(status_code=422, detail="Too many redirects")


def _robots_allows(url: str):
    p = urlparse(url)
    robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
    try:
        r, _, content = _get(robots_url)
    except requests.RequestException:
        return True, robots_url, "robots.txt unreachable – treated as allowed"
    if r.status_code in (401, 403):
        return False, robots_url, f"robots.txt returned {r.status_code} – treated as disallowed"
    if r.status_code >= 400:
        return True, robots_url, "No robots.txt found – allowed"
    rp = RobotFileParser()
    rp.parse(content.decode("utf-8", errors="ignore").splitlines())
    ok = rp.can_fetch(USER_AGENT, url)
    return ok, robots_url, "Allowed by robots.txt" if ok else "Disallowed by robots.txt"


def _jsonld_org(soup):
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (ValueError, TypeError):
            continue
        nodes = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for n in nodes:
            if not isinstance(n, dict):
                continue
            t = n.get("@type")
            types = t if isinstance(t, list) else [t]
            if any(x and ("Organization" in x or "Business" in x or x in ("ProfessionalService", "Store",
                                                                           "AccountingService")) for x in types):
                return n
    return None


def _extract(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    meta = lambda **kw: (soup.find("meta", attrs=kw) or {}).get("content")  # noqa: E731
    org = _jsonld_org(soup) or {}
    addr = org.get("address") if isinstance(org.get("address"), dict) else {}
    for s in soup(["script", "style", "noscript"]):
        s.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    links = [a.get("href", "") for a in soup.find_all("a")]
    emails = {h[7:].split("?")[0].strip() for h in links if h.lower().startswith("mailto:")}
    emails |= {e for e in EMAIL_RE.findall(text) if not e.lower().endswith(IMG_EXT)}
    phones = {h[4:].strip() for h in links if h.lower().startswith("tel:")}
    phones |= set(PHONE_RE.findall(text))
    socials = {}
    for key, dom in SOCIAL.items():
        doms = dom if isinstance(dom, tuple) else (dom,)
        hit = next((h for h in links if any(d in (urlparse(h).hostname or "") for d in doms)), None)
        if hit:
            socials[key] = hit
    p = urlparse(url)
    return {
        "page_title": (soup.title.string.strip() if soup.title and soup.title.string else None),
        "name": org.get("name") or meta(property="og:site_name"),
        "description": org.get("description") or meta(name="description") or meta(property="og:description"),
        "headings": [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2"])][:8],
        "emails": sorted(emails)[:10],
        "phones": sorted(phones)[:10],
        "address": addr.get("streetAddress"),
        "city": addr.get("addressLocality"),
        "state": addr.get("addressRegion"),
        "org_phone": org.get("telephone"),
        "org_email": org.get("email"),
        "social_links": socials,
        "website": f"{p.scheme}://{p.netloc}",
        "text_excerpt": text[:1500],
    }


def _fetch(url: str) -> dict:
    allowed, robots_url, robots_note = _robots_allows(url)
    result = {"url": url, "robots_url": robots_url, "robots_allowed": allowed, "robots_note": robots_note}
    if not allowed:
        return {**result, "status": "blocked_by_robots", "extracted": None}
    r, final_url, content = _get(url)
    ctype = r.headers.get("content-type", "")
    if r.status_code >= 400:
        return {**result, "status": f"http_{r.status_code}", "final_url": final_url, "extracted": None}
    if "html" not in ctype:
        return {**result, "status": "not_html", "final_url": final_url, "extracted": None}
    enc = r.encoding if "charset" in ctype.lower() else "utf-8"
    html = content.decode(enc or "utf-8", errors="ignore")
    return {**result, "status": "ok", "final_url": final_url, "extracted": _extract(html, final_url)}


@router.post("/fetch")
async def fetch_page(body: FetchIn, user: dict = Depends(current_user)):
    url = _normalize(body.url)
    try:
        result = await asyncio.to_thread(_fetch, url)
    except requests.RequestException as e:
        result = {"url": url, "status": "error", "error": type(e).__name__, "extracted": None,
                  "robots_allowed": None}
    doc = {"id": new_id(), **result, "fetched_at": now_iso(), "by": user["email"],
           "saved_entity": None, "saved_id": None}
    await db.research_logs.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.get("/logs")
async def list_logs(limit: int = 200):
    return await db.research_logs.find({}, {"_id": 0}).sort("fetched_at", -1).limit(min(limit, 1000)).to_list(None)


@router.post("/logs/{log_id}/link")
async def link_log(log_id: str, body: LinkIn):
    res = await db.research_logs.update_one({"id": log_id}, {"$set": body.model_dump()})
    if not res.matched_count:
        raise HTTPException(status_code=404, detail="Research log not found")
    return {"ok": True}


@router.delete("/logs/{log_id}")
async def delete_log(log_id: str):
    res = await db.research_logs.delete_one({"id": log_id})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="Research log not found")
    return {"ok": True}



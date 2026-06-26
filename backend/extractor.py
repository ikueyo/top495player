"""
網頁解析：從 QR Code 掃到的網址中，抽出「可播放的音檔清單 + 標題」。

支援三層（依序嘗試）：
  1. 站台專屬 — 康軒 top945 的 jPlayer 清單（音檔走 AJAX，靜態 HTML 抓不到）
  2. 通用 — <audio>/<source>/og:audio/指向音檔的 <a>
  3. 用戶端跳轉 — 若當頁沒音檔但有 JS `location.href` 或 meta refresh，
     跟著跳轉再解析（康軒短網址 qr.knsh.com.tw 屬此類）

設計：絕不把網域寫死，相對路徑一律用 urljoin 依「當頁網址」解析。
"""
from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import quote, urljoin, urlparse, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

from . import config
from .player import Track

log = logging.getLogger("kid_player.extractor")

_MAX_REDIRECT_HOPS = 3


def looks_like_audio(url: str) -> bool:
    path = urlparse(url).path.lower()
    return path.endswith(config.AUDIO_EXTENSIONS)


def encode_url(url: str) -> str:
    """把網址路徑中的非 ASCII（如中文檔名）做百分比編碼，確保 mpv/ffmpeg 能播。"""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, quote(p.path), quote(p.query, safe="=&"), p.fragment))


def extract_tracks(page_url: str, _hop: int = 0) -> list[Track]:
    """給網頁網址，回傳 Track 清單；解析不到回傳空清單。"""
    html = _fetch(page_url)
    if html is None:
        return []
    soup = BeautifulSoup(html, "html.parser")

    # 1) 站台專屬 → 2) 通用
    tracks = _extract_top945(html, page_url) or _extract_generic(soup, page_url)
    if tracks:
        return tracks

    # 3) 當頁沒音檔，才去跟隨用戶端跳轉（避免誤跟分析用的 location）
    if _hop < _MAX_REDIRECT_HOPS:
        nxt = _client_redirect_target(html, page_url)
        if nxt and nxt != page_url:
            log.info("跟隨用戶端跳轉：%s → %s", page_url, nxt)
            return extract_tracks(nxt, _hop + 1)

    log.warning("網頁 %s 內找不到任何音檔", page_url)
    return []


# ---------- 取得網頁 ----------

def _fetch(page_url: str) -> Optional[str]:
    try:
        resp = requests.get(
            page_url,
            headers={"User-Agent": config.HTTP_USER_AGENT},
            timeout=config.HTTP_TIMEOUT_SEC,
        )
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text
    except requests.RequestException as e:
        log.error("抓取網頁失敗 %s：%s", page_url, e)
        return None


# ---------- 1) 康軒 top945 jPlayer 專屬解析 ----------

_RE_GUID = re.compile(r"var\s+GUID_Mp3\s*=\s*'([^']*)'")
_RE_ID = re.compile(r"var\s+ID_Mp3\s*=\s*'([^']*)'")
# title:"…", mp3: mp3Play + "/檔名.mp3"
_RE_ITEMS = re.compile(
    r'title\s*:\s*"([^"]+)"\s*,\s*mp3\s*:\s*mp3Play\s*\+\s*"([^"]+)"'
)


def _extract_top945(html: str, page_url: str) -> list[Track]:
    if "jPlayerPlaylist" not in html or "GUID_Mp3" not in html:
        return []
    g, i = _RE_GUID.search(html), _RE_ID.search(html)
    items = _RE_ITEMS.findall(html)
    if not (g and i and items):
        return []
    guid, mp3_id = g.group(1), i.group(1)

    # mp3 基底路徑要再 POST 一個 AJAX 端點(GetUrl)拿，靜態 HTML 裡沒有
    try:
        base = requests.post(
            urljoin(page_url, "GetUrl"),
            headers={"User-Agent": config.HTTP_USER_AGENT},
            data={"GUID_Mp3": guid, "ID_Mp3": mp3_id},
            timeout=config.HTTP_TIMEOUT_SEC,
        ).text.strip()
    except requests.RequestException as e:
        log.error("top945 GetUrl 取得基底路徑失敗：%s", e)
        return []
    if not base:
        return []

    tracks = [
        Track(url=encode_url(urljoin(page_url, base + path)), title=_clean_title(title))
        for title, path in items
    ]
    log.info("top945 解析成功：%d 首（ID=%s）", len(tracks), mp3_id)
    return tracks


def _clean_title(raw: str) -> str:
    """'03_自然放大鏡_紅鶴捉迷藏' → '自然放大鏡 紅鶴捉迷藏'。"""
    return re.sub(r"^\d+_", "", raw).replace("_", " ").strip() or config.FALLBACK_TITLE


# ---------- 2) 通用解析 ----------

def _extract_generic(soup: BeautifulSoup, page_url: str) -> list[Track]:
    page_title = _page_title(soup)
    found: list[str] = []

    def add(src: Optional[str]):
        if not src:
            return
        full = urljoin(page_url, src.strip())
        if looks_like_audio(full) and full not in found:
            found.append(full)

    for audio in soup.find_all("audio"):
        add(audio.get("src"))
        for source in audio.find_all("source"):
            add(source.get("src"))
    for meta in soup.find_all("meta"):
        prop = (meta.get("property") or meta.get("name") or "").lower()
        if "audio" in prop:
            add(meta.get("content"))
    for a in soup.find_all("a", href=True):
        add(a["href"])

    if not found:
        return []
    return [
        Track(
            url=url,
            title=page_title if len(found) == 1 else f"{page_title}（{i}/{len(found)}）",
        )
        for i, url in enumerate(found, start=1)
    ]


def _page_title(soup: BeautifulSoup) -> str:
    if soup.title and soup.title.string and soup.title.string.strip():
        return soup.title.string.strip()
    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        return og["content"].strip()
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        return h1.get_text(strip=True)
    return config.FALLBACK_TITLE


# ---------- 3) 用戶端（JS / meta）跳轉偵測 ----------

_RE_JS_REDIRECT = re.compile(
    r"""location\.(?:href|replace)\s*(?:=|\()\s*["']([^"']+)["']""", re.I
)
_RE_META_REFRESH = re.compile(
    r"""<meta[^>]+http-equiv=["']?refresh["']?[^>]+content=["'][^"']*url=([^"'>]+)""",
    re.I,
)


def _client_redirect_target(html: str, page_url: str) -> Optional[str]:
    m = _RE_JS_REDIRECT.search(html) or _RE_META_REFRESH.search(html)
    if m:
        return urljoin(page_url, m.group(1).strip())
    return None

import logging
import requests
from config import TG_API, TG_TOKEN, CHAT_IDS

log = logging.getLogger(__name__)


def b(text: str) -> str:
    return f"<b>{text}</b>"


def c(text: str) -> str:
    return f"<code>{text}</code>"


def a(url: str, text: str) -> str:
    return f"<a href='{url}'>{text}</a>"


def dex_links(sym: str, addr: str, sell: bool = False) -> str:
    if sell:
        url = f"https://pancakeswap.finance{addr}&outputCurrency=USDT&chain=bsc"
        return f"🚨 {a(url, f'ПРОДАТЬ {sym} В USDT (PANCAKESWAP)')}"

    url = f"https://pancakeswap.finance{addr}&chain=bsc"
    mexc = f"https://mexc.com{sym.upper()}_USDT"
    return f"🥞 {a(url, f'КУПИТЬ {sym} ЗА USDT (PANCAKESWAP)')} | 📊 {a(mexc, 'MEXC')}"


def send_tg(session: requests.Session, text: str, reply_map: dict | None = None) -> dict:
    if not TG_TOKEN or not CHAT_IDS:
        return {}

    url = f"{TG_API}/bot{TG_TOKEN}/sendMessage"
    mids = {}
    for cid in CHAT_IDS:
        payload = {
            "chat_id": cid,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_map and cid in reply_map:
            payload["reply_to_message_id"] = reply_map[cid]

        try:
            r = session.post(url, json=payload, timeout=8.0)
            if r.ok:
                mids[cid] = r.json().get("result", {}).get("message_id")
            else:
                log.error("TG error (%s): %s", cid, r.text)
        except requests.RequestException as e:
            log.error("TG network error (%s): %s", cid, e)
    return mids

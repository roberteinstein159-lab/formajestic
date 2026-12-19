import time
import logging
import threading
import multiprocessing
from collections import deque
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config
from math_core import analyze_pair
from blockchain import get_block_number, is_safe_token, simulate_roundtrip_loss
from notifier import send_tg, b
from trade_manager import process_entry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(total=2, backoff_factor=0.3, status_forcelist=[429, 500, 502, 503, 504])
    adapter = HTTPAdapter(pool_connections=32, pool_maxsize=32, max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def fetch_json(session: requests.Session, url: str) -> dict | list | None:
    try:
        r = session.get(url, timeout=4.0)
        if r.status_code == 200:
            return r.json()
    except (requests.RequestException, ValueError):
        pass
    return None


def get_bsc_pairs(session: requests.Session, net_exec: ThreadPoolExecutor, addrs_cache: dict) -> dict:
    pmap = {}
    now = time.time()

    if now - addrs_cache["ts"] > 20.0 or not addrs_cache["list"]:
        addrs = set(addrs_cache["list"])
        queries = ["USDT", "WBNB", "PancakeSwap", "BSC", "USDC", "CAKE", "AI", "PEPE", "MEME"]
        urls = [
            f"{config.DEX_API}/token-boosts/top/v1",
            f"{config.DEX_API}/token-boosts/latest/v1",
            f"{config.DEX_API}/token-profiles/latest/v1",
        ] + [f"{config.DEX_API}/latest/dex/search?q={q}" for q in queries]

        for res in net_exec.map(lambda u: fetch_json(session, u), urls):
            if isinstance(res, list):
                for item in res:
                    if isinstance(item, dict) and item.get("chainId") == config.CHAIN and item.get("tokenAddress"):
                        addrs.add(item["tokenAddress"])
            elif isinstance(res, dict):
                for pair in res.get("pairs") or []:
                    if pair.get("chainId") == config.CHAIN and pair.get("pairAddress"):
                        pmap[pair["pairAddress"]] = pair
                        if pair.get("baseToken", {}).get("address"):
                            addrs.add(pair["baseToken"]["address"])

        if addrs:
            addrs_cache["list"] = list(addrs)
            addrs_cache["ts"] = now

    alist = addrs_cache["list"]
    batch_urls = [
        f"{config.DEX_API}/tokens/v1/{config.CHAIN}/{','.join(alist[i:i + 30])}"
        for i in range(0, len(alist), 30)
    ]
    for res in net_exec.map(lambda u: fetch_json(session, u), batch_urls):
        if isinstance(res, list):
            for pair in res:
                if pair.get("chainId") == config.CHAIN and pair.get("pairAddress"):
                    pmap[pair["pairAddress"]] = pair
    return pmap


def run_engine():
    session = make_session()
    net_exec = ThreadPoolExecutor(max_workers=32)
    sent_alerts: dict[str, float] = {}
    tick_buffers: dict[str, deque] = {}
    addrs_cache = {"ts": 0.0, "list": []}
    deal_counter = 0

    log.info("Запуск BSC DEX Scanner на %d ядрах CPU", config.CPU_WORKERS)
    send_tg(session, f"⚡ {b(f'BSC DEX Scanner запущен ({config.CPU_WORKERS} CPU workers)')}")

    with ProcessPoolExecutor(max_workers=config.CPU_WORKERS) as cpu_pool:
        cycle = 0
        last_block = 0
        while True:
            t0 = time.time()
            cur_block = get_block_number(session)
            if cur_block > last_block:
                last_block = cur_block

            pairs = get_bsc_pairs(session, net_exec, addrs_cache)
            ns = time.time()
            math_tasks = []
            valid_pairs = {}
            best_cand = "нет"
            best_edge = -999.0

            for pa, p in pairs.items():
                if p.get("chainId") != config.CHAIN:
                    continue
                qsym = (p.get("quoteToken", {}).get("symbol") or "").upper()
                if qsym not in config.QUOTES:
                    continue
                liq = float(p.get("liquidity", {}).get("usd", 0) or 0)
                if liq < config.MIN_LIQ:
                    continue

                base = p.get("baseToken", {})
                sym = (base.get("symbol") or "").upper()
                taddr = base.get("address", "")
                if not sym or sym in config.BANNED_COINS:
                    continue

                dex_p = float(p.get("priceUsd", 0) or 0)
                if dex_p <= 0:
                    continue

                v5 = float(p.get("volume", {}).get("m5", 0) or 0)
                tx = p.get("txns", {}).get("m5", {})
                b5, s5 = int(tx.get("buys", 0) or 0), int(tx.get("sells", 0) or 0)
                if v5 < config.MIN_VOL_5M or (b5 + s5) < config.MIN_TXNS_5M:
                    continue

                buf = tick_buffers.setdefault(pa, deque(maxlen=30))
                buf.append((ns, dex_p))
                valid_pairs[pa] = (p, sym, taddr, dex_p, liq, b5, s5)

                if len(buf) >= 3:
                    math_tasks.append((pa, list(buf), b5, s5, 0.25))

            for pa, jump, accel, rsi, ofi, raw_edge in cpu_pool.map(analyze_pair, math_tasks):
                p, sym, taddr, dex_p, liq, b5, s5 = valid_pairs[pa]
                c5 = float(p.get("priceChange", {}).get("m5", 0) or 0)
                v5 = float(p.get("volume", {}).get("m5", 0) or 0)

                if raw_edge > best_edge:
                    best_edge = raw_edge
                    best_cand = f"{sym} (ликв ${liq:,.0f}, 5м {c5:+.1f}%, рывок {jump:+.2f}%)"

                if ns - sent_alerts.get(pa, 0) < config.COOLDOWN:
                    continue
                if not (0.15 <= c5 <= 5.50) or not (0.18 <= jump <= 2.20) or b5 <= s5:
                    continue

                real_loss_rt = simulate_roundtrip_loss(session, taddr)
                if real_loss_rt > config.MAX_ROUNDTRIP_LOSS:
                    sent_alerts[pa] = ns
                    log.info("[SKIP %s] Потери круга %.2f%% > %.2f%%", sym, real_loss_rt, config.MAX_ROUNDTRIP_LOSS)
                    continue

                real_net_edge = (raw_edge + 0.25) - real_loss_rt
                if real_net_edge < config.MIN_NET_PROFIT_PCT:
                    continue

                if not is_safe_token(session, taddr):
                    sent_alerts[pa] = ns
                    continue

                deal_counter += 1
                did = deal_counter
                sent_alerts[pa] = ns
                dex_name = p.get("dexId", "dex").upper()
                durl = p.get("url") or f"https://dexscreener.com{config.CHAIN}/{pa}"
                exp_usd = config.DEPOSIT_USD * real_net_edge / 100.0

                title = f"⚡💵 {b(f'СДЕЛКА #{did} | {dex_name}: {sym}/USDT')}"
                info = f"📈 Рывок: {b(f'+{jump:.2f}%')} (5м: {b(f'+{c5:.1f}%')}) | Ожид. профит: {b(f'+${exp_usd:.2f}')}"
                t_info = f"Фиксация на +${config.TARGET_USD_PROFIT:.2f} USDT"

                log.info("[DEAL #%d] %s | Потери круга: %.2f%% | Ожид: +$%.2f", did, sym, real_loss_rt, exp_usd)
                threading.Thread(
                    target=process_entry,
                    args=(session, did, sym, taddr, pa, dex_p, liq, v5, b5, s5, real_loss_rt, title, info, t_info, durl),
                    daemon=True,
                ).start()

            cycle += 1
            dt = time.time() - t0
            if cycle % 10 == 0:
                log.info("Блок #%d | Активных: %d/%d | Топ: %s", last_block, len(valid_pairs), len(pairs), best_cand)
            time.sleep(max(0.5, 2.0 - dt))


if __name__ == "__main__":
    if multiprocessing.current_process().name == "MainProcess":
        run_engine()

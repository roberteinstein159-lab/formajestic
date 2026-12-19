import time
import logging
import requests
import config
from notifier import send_tg, b, c, a, dex_links

log = logging.getLogger(__name__)


def _fetch_pair(session: requests.Session, pair_addr: str) -> dict | None:
    try:
        r = session.get(f"{config.DEX_API}/latest/dex/pairs/{config.CHAIN}/{pair_addr}", timeout=4.0)
        if r.status_code == 200:
            pairs = (r.json() or {}).get("pairs") or []
            return pairs[0] if pairs else None
    except (requests.RequestException, ValueError):
        pass
    return None


def monitor_exit(session: requests.Session, did: int, sym: str, t_addr: str, p_addr: str,
                 ep: float, b0: int, s0: int, real_loss_rt: float, target_info: str, rmap: dict):
    pk, cp, start_ts = ep, ep, time.time()
    last_pk_ts = start_ts
    prev_sells, prev_buys = s0, b0

    while True:
        time.sleep(0.4)
        pd = _fetch_pair(session, p_addr)
        if not pd:
            continue

        cp = float(pd.get("priceUsd", cp) or cp)
        tx = pd.get("txns", {}).get("m5", {})
        cur_b = int(tx.get("buys", prev_buys) or prev_buys)
        cur_s = int(tx.get("sells", prev_sells) or prev_sells)
        now = time.time()

        if cp > pk:
            pk = cp
            last_pk_ts = now

        de = ((cp - ep) / ep * 100.0) if ep > 0 else 0.0
        net_pnl = de - real_loss_rt
        usd_profit = config.DEPOSIT_USD * net_pnl / 100.0
        elapsed_min = (now - start_ts) / 60.0
        elapsed_sec = now - start_ts
        stall_sec = now - last_pk_ts

        new_sells = max(0, cur_s - prev_sells)
        new_buys = max(0, cur_b - prev_buys)
        prev_sells, prev_buys = cur_s, cur_b

        reason, win = "", False
        if usd_profit >= config.TARGET_USD_PROFIT:
            reason, win = f"Цель +${config.TARGET_USD_PROFIT:.2f} выполнена (+${usd_profit:.2f} / +{net_pnl:.2f}%)", True
        elif elapsed_sec >= 65.0 and de <= 0.15 and stall_sec >= 30.0:
            reason, win = f"Нет импульса 65 сек ({de:+.2f}%) — выход", False
        elif elapsed_sec >= 18.0 and de <= -0.45 and new_sells > new_buys:
            reason, win = f"Разворот на старте ({de:.2f}%) — выход", False
        elif de <= config.STOP_LOSS_PCT:
            reason, win = f"Стоп-лосс ({de:.2f}% / ${usd_profit:+.2f})", False
        elif elapsed_min >= config.MAX_HOLD_MIN:
            reason, win = f"Лимит {config.MAX_HOLD_MIN} мин (${usd_profit:+.2f} / {net_pnl:+.2f}%)", usd_profit >= 0.80

        if reason:
            header = (
                f"💰✅ {b(f'ПРОФИТ +${usd_profit:.2f} | СДЕЛКА #{did} — {sym}')}"
                if win else
                f"🚨🛑 {b(f'ЗАКРЫТИЕ | СДЕЛКА #{did} — {sym}')}"
            )
            msg = (
                f"{header}\n\n"
                f"📌 Причина: {b(reason)}\n"
                f"💵 Вход: {b(f'${ep:.6f}')} → Выход: {b(f'${cp:.6f}')} ({b(f'{de:+.2f}%')})\n"
                f"🎯 {target_info}\n"
                f"📋 Контракт {sym}:\n{c(t_addr)}\n\n"
                f"{dex_links(sym, t_addr, sell=True)}"
            )
            send_tg(session, msg, rmap)
            log.info("[EXIT #%d %s] %s ($%+.2f)", did, sym, reason, usd_profit)
            return


def process_entry(session: requests.Session, did: int, sym: str, taddr: str, pa: str,
                  dex_p: float, liq: float, v5: float, b5: int, s5: int,
                  real_loss_rt: float, title: str, info: str, t_info: str, durl: str):
    msg = (
        f"{title}\n\n"
        f"🥞 Цена входа DEX: {b(f'${dex_p:.6f}')}\n"
        f"{info}\n"
        f"💧 Ликвидность: {b(f'${liq:,.0f}')} | Оборот 5м: {b(f'${v5:,.0f}')} ({b5} пок. / {s5} прод.)\n"
        f"🛡 Симуляция QuoterV2 (круг ${config.DEPOSIT_USD:.0f}): {b(f'{real_loss_rt:.2f}%')}\n\n"
        f"📋 Контракт {sym}:\n{c(taddr)}\n\n"
        f"🔗 {a(durl, f'График {sym}')}\n"
        f"{dex_links(sym, taddr, sell=False)}"
    )
    rmap = send_tg(session, msg)
    monitor_exit(session, did, sym, taddr, pa, dex_p, b5, s5, real_loss_rt, t_info, rmap)

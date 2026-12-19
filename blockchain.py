import time
import logging
import requests
from config import (
    BSC_RPCS, SEC_API, USDT_BSC, WBNB_BSC,
    PANCAKE_V2_ROUTER, PANCAKE_V3_QUOTER, DEPOSIT_USD
)

log = logging.getLogger(__name__)

_sec_cache: dict[str, bool] = {}
_sim_cache: dict[str, tuple[float, float]] = {}


def rpc_call(session: requests.Session, method: str, params: list) -> str | None:
    payload = {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
    for rpc in BSC_RPCS:
        try:
            r = session.post(rpc, json=payload, timeout=2.2)
            r.raise_for_status()
            res = r.json().get("result")
            if res and res != "0x":
                return res
        except requests.RequestException:
            continue
    return None


def get_block_number(session: requests.Session) -> int:
    res = rpc_call(session, "eth_blockNumber", [])
    return int(res, 16) if res else 0


def is_safe_token(session: requests.Session, addr: str) -> bool:
    low = addr.lower()
    if low in _sec_cache:
        return _sec_cache[low]
    try:
        r = session.get(f"{SEC_API}?contract_addresses={addr}", timeout=4.0)
        r.raise_for_status()
        res = r.json().get("result", {}).get(low)
        if not res:
            return True

        if str(res.get("is_honeypot", "0")) == "1" or str(res.get("cannot_sell_all", "0")) == "1":
            _sec_cache[low] = False
            return False

        buy_tax = float(res.get("buy_tax", 0) or 0) * 100
        sell_tax = float(res.get("sell_tax", 0) or 0) * 100
        ok = buy_tax <= 0.8 and sell_tax <= 0.8
        _sec_cache[low] = ok
        return ok
    except (requests.RequestException, ValueError) as e:
        log.warning("GoPlus check failed for %s: %s", addr, e)
        return True


def _quote_v3_single(session: requests.Session, token_in: str, token_out: str, amount_wei: int, fee: int) -> int:
    # quoteExactInputSingle((address,address,uint256,uint24,uint160)) -> selector 0xc6a5026a
    calldata = (
        "0xc6a5026a"
        + token_in[2:].lower().zfill(64)
        + token_out[2:].lower().zfill(64)
        + hex(amount_wei)[2:].zfill(64)
        + hex(fee)[2:].zfill(64)
        + "0" * 64
    )
    res = rpc_call(session, "eth_call", [{"to": PANCAKE_V3_QUOTER, "data": calldata}, "latest"])
    if res and len(res) >= 66:
        return int(res[2:66], 16)
    return 0


def simulate_roundtrip_loss(session: requests.Session, token_addr: str) -> float:
    low = token_addr.lower()
    now = time.time()
    if low in _sim_cache and now - _sim_cache[low][0] < 120:
        return _sim_cache[low][1]

    # Предполагаем 18 decimals; для токенов с нестандартным decimals V3 квотер вернет некорректный масштаб и отсеется
    amt_wei = int(DEPOSIT_USD * (10 ** 18))
    best_back_usd = 0.0

    for fee in (100, 500, 2500, 10000):
        tok_out = _quote_v3_single(session, USDT_BSC, low, amt_wei, fee)
        if tok_out <= 0:
            continue
        usdt_back = _quote_v3_single(session, low, USDT_BSC, tok_out, fee)
        back_usd = usdt_back / (10 ** 18)
        if best_back_usd < back_usd <= DEPOSIT_USD * 1.01:
            best_back_usd = back_usd

    if best_back_usd < DEPOSIT_USD * 0.992:
        wbnb_out = _quote_v3_single(session, USDT_BSC, WBNB_BSC, amt_wei, 100)
        if wbnb_out > 0:
            for fee in (100, 500):
                tok_out = _quote_v3_single(session, WBNB_BSC, low, wbnb_out, fee)
                if tok_out <= 0:
                    continue
                wbnb_back = _quote_v3_single(session, low, WBNB_BSC, tok_out, fee)
                if wbnb_back <= 0:
                    continue
                usdt_back = _quote_v3_single(session, WBNB_BSC, USDT_BSC, wbnb_back, 100)
                back_usd = usdt_back / (10 ** 18)
                if best_back_usd < back_usd <= DEPOSIT_USD * 1.01:
                    best_back_usd = back_usd

    # getAmountsOut(uint256,address[]) -> selector 0xd06ca61f, путь: USDT -> TOKEN -> USDT
    calldata_v2 = (
        "0xd06ca61f"
        + hex(amt_wei)[2:].zfill(64)
        + hex(64)[2:].zfill(64)
        + hex(3)[2:].zfill(64)
        + USDT_BSC[2:].lower().zfill(64)
        + low[2:].zfill(64)
        + USDT_BSC[2:].lower().zfill(64)
    )
    res_v2 = rpc_call(session, "eth_call", [{"to": PANCAKE_V2_ROUTER, "data": calldata_v2}, "latest"])
    if res_v2 and len(res_v2) >= 2 + 64 * 5:
        back_usd = int(res_v2[-64:], 16) / (10 ** 18)
        if best_back_usd < back_usd <= DEPOSIT_USD * 1.01:
            best_back_usd = back_usd

    if best_back_usd > 10.0:
        loss_pct = max(0.05, ((DEPOSIT_USD - best_back_usd) / DEPOSIT_USD) * 100.0 + 0.06)
        _sim_cache[low] = (now, loss_pct)
        return loss_pct

    _sim_cache[low] = (now, 3.00)
    return 3.00

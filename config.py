import os
from dotenv import load_dotenv

load_dotenv()

TG_TOKEN = os.getenv("TG_TOKEN", "")
CHAT_IDS = [c.strip() for c in os.getenv("CHAT_IDS", "").split(",") if c.strip()]

CHAIN = "bsc"
DEPOSIT_USD = 97.0
MIN_LIQ = 20000.0
MIN_VOL_5M = 1000.0
MIN_TXNS_5M = 8
MAX_ROUNDTRIP_LOSS = 0.85
MIN_NET_PROFIT_PCT = 0.75
TARGET_USD_PROFIT = 1.05
STOP_LOSS_PCT = -0.65
MAX_HOLD_MIN = 2.5

CPU_WORKERS = max(4, os.cpu_count() or 4)
COOLDOWN = 480

BANNED_COINS = {"BLUAI", "SKYAI", "RATS", "AIOT", "AT", "BLESS"}
QUOTES = {"USDT", "WBNB", "BNB", "USDC", "USD1"}

USDT_BSC = "0x55d398326f99059fF775485246999027B3197955"
WBNB_BSC = "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"
PANCAKE_V2_ROUTER = "0x10ED43C718714eb63d5aA57B78B54704E256024E"
PANCAKE_V3_QUOTER = "0xB048Bbc1Ee6b733FFfCFb9e9CeF7375518e25997"

TG_API = "https://telegram.org"
DEX_API = "https://dexscreener.com"
SEC_API = "https://gopluslabs.io"

BSC_RPCS = [
    "https://binance.org",
    "https://defibit.io",
    "https://ninicoin.io",
]

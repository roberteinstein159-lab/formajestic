# BSC DEX Real-Time Scanner 


## Структура проекта
```text
bsc-dex-scanner/
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
├── config.py
├── math_core.py
├── blockchain.py
├── notifier.py
├── trade_manager.py
└── main.py
```

## Ключевые особенности
* **Математическая фильтрация (`math_core.py`):** Сглаживание тиковых котировок одномерным фильтром Калмана, расчёт линейного наклона тренда (slope), ускорения цены, RSI и дисбаланса ордеров (Order Flow Imbalance).
* **Ончейн-проверка комиссий и ликвидности (`blockchain.py`):** Прямые JSON-RPC запросы (`eth_call`) с ручной ABI-кодировкой параметров к контрактам `PancakeSwap V3 QuoterV2` (все тарифные тиры) и `V2 Router` для расчёта реальных потерь на полный круг сделки (покупка + продажа).
* **Аудит безопасности токенов:** Интеграция с GoPlus Security API и кэширование результатов для отсева honeypot-контрактов и токенов с высокими налогами на транзакции.
* **Сопровождение сигналов (`trade_manager.py`):** Отдельные фоновые потоки для отслеживания открытых позиций в реальном времени (фиксация прибыли по цели, стоп-лосс, выход при затухании импульса).
* **Гибридная параллельность (`main.py`):** `ThreadPoolExecutor` для параллельного опроса REST API и RPC-нод, а также `ProcessPoolExecutor` для CPU-bound расчётов по пулу пар.

## Стек технологий
* Python 3.10+
* `requests`, `python-dotenv`
* `concurrent.futures` (Multithreading / Multiprocessing)
* Ethereum JSON-RPC (`eth_call`, `eth_blockNumber`)

## Установка и запуск

1. Клонируйте репозиторий и установите зависимости:
   ```bash
   git clone https://github.com
   cd bsc-dex-scanner
   pip install -r requirements.txt
   ```

2. Создайте файл `.env` на основе шаблона `.env.example` и укажите токен Telegram-бота и ID чата:
   ```bash
   cp .env.example .env
   ```

3. Запустите сканер:
   ```bash
   python main.py
   ```

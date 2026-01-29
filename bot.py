"""
Telegram-бот для учёта криптопортфеля.
Пока всё в одном файле — так проще начать.
"""

import asyncio
import logging
import os
import sqlite3
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

# Логирование — чтобы видеть что происходит
logging.basicConfig(level=logging.INFO)

# Токен бота (потом вынесем в переменные окружения)
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


# === База данных ===

def init_db():
    """Создаём таблицу для хранения монет, если её нет."""
    conn = sqlite3.connect("portfolio.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS coins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            coin_id TEXT NOT NULL,
            amount REAL NOT NULL
        )
    """)
    conn.commit()
    conn.close()


# === Хендлеры ===

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    """Приветствие и список команд."""
    await message.answer(
        "Привет! Я бот для учёта криптопортфеля.\n\n"
        "Команды:\n"
        "/add <монета> <количество> — добавить монету\n"
        "/portfolio — показать портфель\n\n"
        "Пример: /add bitcoin 0.5"
    )


@dp.message(Command("add"))
async def cmd_add(message: types.Message):
    """Добавить монету в портфель."""
    # Парсим аргументы: /add bitcoin 0.5
    args = message.text.split()[1:]  # убираем саму команду

    if len(args) != 2:
        await message.answer("Формат: /add <монета> <количество>\nПример: /add bitcoin 0.5")
        return

    coin_id = args[0].lower()

    try:
        amount = float(args[1])
    except ValueError:
        await message.answer("Количество должно быть числом!")
        return

    if amount <= 0:
        await message.answer("Количество должно быть больше нуля!")
        return

    # Сохраняем в базу
    conn = sqlite3.connect("portfolio.db")
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO coins (user_id, coin_id, amount) VALUES (?, ?, ?)",
        (message.from_user.id, coin_id, amount)
    )
    conn.commit()
    conn.close()

    await message.answer(f"Добавлено: {amount} {coin_id}")


async def get_prices(coin_ids: list[str]) -> dict:
    """Получить цены монет из CoinGecko API."""
    if not coin_ids:
        return {}

    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {
        "ids": ",".join(coin_ids),
        "vs_currencies": "usd"
    }

    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=params) as response:
            if response.status == 200:
                return await response.json()
            return {}


@dp.message(Command("portfolio"))
async def cmd_portfolio(message: types.Message):
    """Показать портфель с актуальными ценами."""
    user_id = message.from_user.id

    # Получаем монеты пользователя из базы
    conn = sqlite3.connect("portfolio.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT coin_id, SUM(amount) FROM coins WHERE user_id = ? GROUP BY coin_id",
        (user_id,)
    )
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        await message.answer("Портфель пуст. Добавьте монеты командой /add")
        return

    # Получаем актуальные цены
    coin_ids = [row[0] for row in rows]
    prices = await get_prices(coin_ids)

    # Формируем ответ
    lines = []
    total_usd = 0

    for coin_id, amount in rows:
        price = prices.get(coin_id, {}).get("usd")

        if price:
            value = amount * price
            total_usd += value
            lines.append(f"• {coin_id}: {amount} × ${price:,.2f} = ${value:,.2f}")
        else:
            lines.append(f"• {coin_id}: {amount} (цена не найдена)")

    lines.append(f"\n💰 Итого: ${total_usd:,.2f}")

    await message.answer("\n".join(lines))


# === Запуск ===

async def main():
    """Точка входа."""
    init_db()
    logging.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

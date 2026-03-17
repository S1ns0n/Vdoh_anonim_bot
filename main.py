import os
import asyncio
import logging
from datetime import datetime
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message
from aiogram.client.default import DefaultBotProperties
from aiogram.enums.parse_mode import ParseMode
import gspread
from oauth2client.service_account import ServiceAccountCredentials

load_dotenv()

BOT_TOKEN = os.getenv('BOT_TOKEN')
if not BOT_TOKEN:
    raise ValueError("Не задан BOT_TOKEN в .env файле")

# Название таблицы (можно изменить в .env или использовать по умолчанию)
SHEET_TITLE = os.getenv('SHEET_TITLE', 'Вопросы для Вдохновителя')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
creds = ServiceAccountCredentials.from_json_keyfile_name("creds.json", scope)
client = gspread.authorize(creds)


def init_google_sheet():
    try:
        # Пробуем открыть по названию
        spreadsheet = client.open(SHEET_TITLE)
        logging.info(f"Таблица найдена по названию: {SHEET_TITLE}")
    except gspread.SpreadsheetNotFound:
        # Если таблицы нет - создаём новую
        spreadsheet = client.create(SHEET_TITLE)
        logging.info(f"Создана новая таблица: {SHEET_TITLE}")

        # Даём доступ себе (нужно указать свой email)
        # spreadsheet.share('ваш.email@gmail.com', perm_type='user', role='writer')

    # Работаем с первым листом
    worksheet = spreadsheet.sheet1

    # Если лист пустой - добавляем заголовки
    if not worksheet.get_all_values():
        worksheet.update('A1:D1', [['tg_id', 'вопрос', 'ответ', 'дата']])

    return worksheet


worksheet = init_google_sheet()


class QuestionStates(StatesGroup):
    waiting_for_question = State()


storage = MemoryStorage()
bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher(storage=storage)


def add_to_google_sheets(user_id, question_text):
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        all_records = worksheet.get_all_values()
        next_row = len(all_records) + 1
        worksheet.update(f'A{next_row}:D{next_row}', [[str(user_id), question_text, '', timestamp]])
        logging.info(f"Вопрос добавлен в Google Sheets, строка {next_row}")
        return True
    except Exception as e:
        logging.error(f"Ошибка при добавлении в Google Sheets: {e}")
        return False


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    print("ааа")
    user_name = message.from_user.first_name
    await state.set_state(QuestionStates.waiting_for_question)
    await message.answer(
        f"Привет! Здесь ты можешь задать анонимный вопрос вдохновителям о том, что тебя реально волнует или о том, что тебя интересует. Ты можешь указать конкретного вдохновителя, чей ответ тебе нуден или обратить его ко всем желающим.\n\nОтветы от вдохновителей мы будем публиковать в сообществе мечтателей.\n\nЖдем твоих вопросов!")


@dp.message(QuestionStates.waiting_for_question)
async def process_question(message: Message, state: FSMContext):
    user_id = message.from_user.id
    question_text = message.text

    if not question_text or question_text.strip() == "":
        await message.answer("Пожалуйста, напиши текст вопроса")
        return

    try:
        sheet_success = add_to_google_sheets(user_id, question_text)

        if sheet_success:
            await message.answer(
                "🙏 Спасибо за вопрос!\n\n"
                "Он уже передан Вдохновителю!\n"
                "Если хочешь задать еще один вопрос, просто отправь команду /start"
            )
        else:
            await message.answer(
                "❌ Произошла ошибка при сохранении"
                "Пожалуйста, попробуй позже или напиши @Gllushkoff"
            )

        await state.clear()

    except Exception as e:
        logging.error(f"Ошибка при обработке вопроса: {e}")
        await message.answer(
            "❌ Произошла ошибка при отправке вопроса. "
            "Пожалуйста, попробуй позже или напиши @Gllushkoff"
        )


@dp.message(StateFilter(None))
async def handle_other_messages(message: Message):
    await message.answer(
        "Чтобы задать вопрос, сначала отправь команду /start"
    )


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("Ты и так не задаешь вопрос")
        return

    await state.clear()
    await message.answer(
        "❌ Задание вопроса отменено.\n"
        "Если захочешь задать вопрос, просто отправь /start"
    )


@dp.message(Command("state"))
async def cmd_state(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state:
        await message.answer(f"Ты в состоянии: {current_state}")
    else:
        await message.answer("Ты не в состоянии ожидания вопроса")


async def main():
    logging.info("Бот запущен...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
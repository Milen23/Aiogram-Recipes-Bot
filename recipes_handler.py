from googletrans import Translator
import aiohttp

from datetime import datetime

from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from aiogram.utils.keyboard import ReplyKeyboardBuilder
from aiogram.utils.formatting import (
   Bold, as_list, as_marked_section
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram import Router, types, F
from random import choices

translator = Translator()
router = Router()

class RecipeStates(StatesGroup):
    waiting_for_category = State()
    waiting_for_recipes_show = State()

@router.message(Command("category_search_random"))
async def search(message: Message, command: CommandObject, state: FSMContext):
    if command.args is None:
        await message.answer(
            "Ошибка: не переданы аргументы"
        )
        return
    elif not command.args.isdigit():
       await message.answer(
          "Ошибка: неверный формат ввода. Необходимо ввести число."
       )
       return
    elif command.args.isdigit():
        number = command.args
        await state.set_data({'value': number})
        await state.set_state(RecipeStates.waiting_for_category)

        # Получаем список категорий
        async with aiohttp.ClientSession() as session:
            async with session.get('https://www.themealdb.com/api/json/v1/1/list.php?c=list') as response:
                if response.status == 200:
                    data = await response.json()
                    categories = [category['strCategory'] for category in data['meals']]

                    # Создаем клавиатуру с категориями
                    builder = ReplyKeyboardBuilder()
                    for category in categories:
                        builder.add(types.KeyboardButton(text=category))
                    builder.adjust(2)  # 2 кнопки в ряду

                    await message.answer("Выберите категорию:", reply_markup=builder.as_markup(resize_keyboard=True))
                else:
                    await message.answer("Ошибка при получении списка категорий")


@router.message(RecipeStates.waiting_for_category)
async def process_category(message: Message, state: FSMContext):
    category = message.text
    data = await state.get_data()
    number = int(data.get('value'))
    async with aiohttp.ClientSession() as session:
        async with session.get(f'https://www.themealdb.com/api/json/v1/1/filter.php?c={category}') as response:
            if response.status == 200:
                data = await response.json()
                meals = data.get('meals', [])
                if number > len(meals):
                    await message.answer('Ошибка: запрашиваемых блюд больше, чем есть в категории')
                else:
                    selected_meals = choices(meals, k=number)
                    meal_ids = [meal['idMeal'] for meal in selected_meals]

                    # Сохраняем ID рецептов и текущий индекс
                    await state.update_data({
                        'meal_ids': meal_ids,
                        'current_index': 0,
                        'category': category
                    })

                    # Переводим названия блюд
                    translated_names = []
                    for meal in selected_meals:
                        try:
                            translation = translator.translate(meal['strMeal'], dest='ru')
                            translated_names.append(translation.text)
                        except:
                            translated_names.append(meal['strMeal'])  # Если перевод не удался, оставляем оригинал

                    # Формируем ответ
                    response_text = f"Как Вам такие варианты: "
                    response_text += ", ".join(f"{name}" for name in translated_names)

                    builder = ReplyKeyboardBuilder()
                    builder.add(types.KeyboardButton(text="Покажи рецепты"))
                    await message.answer(
                        response_text,
                        reply_markup=builder.as_markup(resize_keyboard=True)
                    )

                    await state.set_state(RecipeStates.waiting_for_recipes_show)
            else:
                await message.answer("Ошибка при получении списка блюд")

@router.message(RecipeStates.waiting_for_recipes_show, F.text.lower() == "покажи рецепты")
async def show_recipes(message: Message, state: FSMContext):
    data = await state.get_data()
    meal_ids = data.get('meal_ids', [])

    full_response = ""

    async with aiohttp.ClientSession() as session:
        for meal_id in meal_ids:
            async with session.get(f'https://www.themealdb.com/api/json/v1/1/lookup.php?i={meal_id}') as response:
                if response.status == 200:
                    data = await response.json()
                    meal = data['meals'][0]

                    # Переводим название, инструкцию и ингредиенты
                    try:
                        meal_name = translator.translate(meal['strMeal'], dest='ru').text
                        instructions = translator.translate(meal['strInstructions'], dest='ru').text
                    except:
                        meal_name = meal['strMeal']
                        instructions = meal['strInstructions']

                    # Собираем ингредиенты
                    ingredients = []
                    for i in range(1, 21):
                        ingredient = meal.get(f'strIngredient{i}')
                        if ingredient and ingredient.strip():
                            try:
                                translated_ing = translator.translate(ingredient, dest='ru').text
                                ingredients.append(f"{translated_ing}")
                            except:
                                ingredients.append(f"{ingredient}")

                    # Формируем часть сообщения для текущего рецепта
                    recipe_text = (
                            f"{meal_name}\n\n"
                            f"Рецепт: \n{instructions}\n"
                            f"Ингредиенты: \n" + ", ".join(ingredients)
                    )

                    await message.answer(recipe_text, parse_mode="HTML", reply_markup=types.ReplyKeyboardRemove())

    await state.clear()
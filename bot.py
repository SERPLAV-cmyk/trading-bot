import os
import threading
from flask import Flask
import pandas as pd
import pandas_ta as ta
import requests
import telebot
from telebot import types

# Сюди вставте ваші реальні ключі або додайте їх у налаштуваннях Render (Environment)
TG_TOKEN = os.environ.get('TG_TOKEN', '9041060500:AAHgRR8VWoI9C8manRTB6JV-HPIM9kN8of4')
TD_API_KEY = os.environ.get('TD_API_KEY', '05e301ead17648c4923030178b2269b6')

bot = telebot.TeleBot(TG_TOKEN)
app = Flask(__name__)


@app.route('/')
def home():
  return 'Bot is running!'


def run_web():
  port = int(os.environ.get('PORT', 8080))
  app.run(host='0.0.0.0', port=port)


PAIRS = [
    'EUR/USD',
    'GBP/USD',
    'USD/JPY',
    'USD/CHF',
    'AUD/USD',
    'USD/CAD',
    'NZD/USD',
    'EUR/GBP',
    'EUR/JPY',
    'EUR/CHF',
    'EUR/AUD',
    'EUR/CAD',
    'EUR/NZD',
    'GBP/JPY',
    'GBP/CHF',
    'GBP/AUD',
    'GBP/CAD',
    'GBP/NZD',
    'AUD/JPY',
    'AUD/CHF',
    'AUD/CAD',
    'AUD/NZD',
    'CAD/JPY',
    'CAD/CHF',
    'CHF/JPY',
    'NZD/JPY',
    'NZD/CHF',
    'NZD/CAD',
]

TIMEFRAMES = {
    '1 мин': '1min',
    '3 мин': '3min_custom',
    '5 мин': '5min',
    '10 мин': '10min_custom',
    '15 мин': '15min',
}

user_pair = {}


def analyze_market(symbol, tf_code):
  if tf_code == '3min_custom':
    api_interval = '1min'
    output_size = 150
  elif tf_code == '10min_custom':
    api_interval = '5min'
    output_size = 100
  else:
    api_interval = tf_code
    output_size = 60

  url = (
      f'https://twelvedata.com{symbol}'
      f'&interval={api_interval}&outputsize={output_size}&apikey={TD_API_KEY}'
  )

  try:
    response = requests.get(url, timeout=10).json()

    if 'values' not in response:
      err_msg = response.get('message', 'Неизвестная ошибка API')
      if 'API credits' in err_msg:
        return (
            '⏳ Слишком много запросов в минуту (лимит 8/мин). Подождите 30'
            ' секунд и нажмите снова.'
        )
      return f'⚠️ Ошибка получения данных: {err_msg}'

    df = pd.DataFrame(response['values'])
    df = df.iloc[::-1].reset_index(drop=True)
    df['datetime'] = pd.to_datetime(df['datetime'])
    for col in ['open', 'high', 'low', 'close']:
      df[col] = df[col].astype(float)

    # Ресемплинг для нестандартных таймфреймов (3 мин и 10 мин)
    if tf_code in ['3min_custom', '10min_custom']:
      rule = '3min' if tf_code == '3min_custom' else '10min'
      df.set_index('datetime', inplace=True)
      df = (
          df.resample(rule)
          .agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'})
          .dropna()
          .reset_index()
      )

    if len(df) < 30:
      return (
          '⚠️ Недостаточно свечей для глубокого анализа. Попробуйте другой'
          ' таймфрейм.'
      )

    # --- РАСЧЕТ ИНДИКАТОРОВ ---
    df['RSI'] = ta.rsi(df['close'], length=14)
    df['EMA_9'] = ta.ema(df['close'], length=9)
    df['EMA_21'] = ta.ema(df['close'], length=21)
    df['EMA_50'] = ta.ema(df['close'], length=50)
    df['CCI'] = ta.cci(df['high'], df['low'], df['close'], length=14)
    df['WILLR'] = ta.willr(df['high'], df['low'], df['close'], length=14)

    stoch = ta.stoch(df['high'], df['low'], df['close'], k=14, d=3)
    macd = ta.macd(df['close'], fast=12, slow=26, signal=9)
    bb = ta.bbands(df['close'], length=20, std=2)
    adx = ta.adx(df['high'], df['low'], df['close'], length=14)

    last = df.iloc[-1]
    prev = df.iloc[-2]
    prev2 = df.iloc[-3]

    bull_score = 0
    bear_score = 0
    reasons_up = []
    reasons_down = []

    # 1. RSI (14)
    if last['RSI'] < 35:
      bull_score += 2
      reasons_up.append(f"RSI перепродан ({round(last['RSI'], 1)})")
    elif last['RSI'] < 48:
      bull_score += 1
    elif last['RSI'] > 65:
      bear_score += 2
      reasons_down.append(f"RSI перекуплен ({round(last['RSI'], 1)})")
    elif last['RSI'] > 52:
      bear_score += 1

    # 2. Stochastic
    if stoch is not None and not stoch.empty:
      k_val = stoch.iloc[-1, 0]
      if k_val < 25:
        bull_score += 2
        reasons_up.append('Stochastic в зоне покупок')
      elif k_val > 75:
        bear_score += 2
        reasons_down.append('Stochastic в зоне продаж')

    # 3. MACD
    if macd is not None and not macd.empty:
      macd_line = macd.iloc[-1, 0]
      macd_hist = macd.iloc[-1, 1]
      if macd_hist > 0 and macd_line > 0:
        bull_score += 2
        reasons_up.append('MACD бычий импульс')
      elif macd_hist < 0 and macd_line < 0:
        bear_score += 2
        reasons_down.append('MACD медвежий импульс')

    # 4. Bollinger Bands (Отбой от границ)
    if bb is not None and not bb.empty:
      bb_low = bb.iloc[-1, 0]
      bb_high = bb.iloc[-1, 2]
      if last['low'] <= bb_low:
        bull_score += 2
        reasons_up.append('Отбой от нижней границы Bollinger')
      elif last['high'] >= bb_high:
        bear_score += 2
        reasons_down.append('Отбой от верхней границы Bollinger')

    # 5. EMA Тренд (9 / 21 / 50)
    if last['EMA_9'] > last['EMA_21']:
      bull_score += 1
      if last['close'] > last['EMA_50']:
        bull_score += 1
        reasons_up.append('Восходящий тренд (EMA)')
    else:
      bear_score += 1
      if last['close'] < last['EMA_50']:
        bear_score += 1
        reasons_down.append('Нисходящий тренд (EMA)')

    # 6. CCI и Williams %R
    if last['CCI'] < -100:
      bull_score += 1
      reasons_up.append('CCI сигнал вверх')
    elif last['CCI'] > 100:
      bear_score += 1
      reasons_down.append('CCI сигнал вниз')

    if last['WILLR'] < -80:
      bull_score += 1
    elif last['WILLR'] > -20:
      bear_score += 1

    # 7. Имбаланс (Fair Value Gap - FVG)
    fvg_up = last['low'] > prev2['high']
    fvg_down = last['high'] < prev2['low']
    if fvg_up:
      bull_score += 2
      reasons_up.append('Бычий имбаланс (FVG)')
    elif fvg_down:
      bear_score += 2
      reasons_down.append('Медвежий имбаланс (FVG)')

    # 8. Уровни поддержки / сопротивления (локальные за 25 свечей)
    support = df['low'].tail(25).min()
    resistance = df['high'].tail(25).max()
    price = last['close']

    if abs(price - support) <= (resistance - support) * 0.12:
      bull_score += 2
      reasons_up.append('Отбой от уровня поддержки')
    elif abs(resistance - price) <= (resistance - support) * 0.12:
      bear_score += 2
      reasons_down.append('Отбой от уровня сопротивления')

    # 9. Свечные паттерны (все)
    patterns = df.ta.cdl_pattern(name='all')
    bull_patterns = []
    bear_patterns = []
    if patterns is not None and not patterns.empty:
      last_patterns = patterns.iloc[-1]
      for name, val in last_patterns.items():
        clean_name = name.replace('CDL_', '')
        if val > 0:
          bull_patterns.append(clean_name)
        elif val < 0:
          bear_patterns.append(clean_name)

    if bull_patterns:
      bull_score += 2
      reasons_up.append(f"Паттерн: {', '.join(bull_patterns[:2])}")
    if bear_patterns:
      bear_score += 2
      reasons_down.append(f"Паттерн: {', '.join(bear_patterns[:2])}")

    # 10. ADX (Фильтр силы тренда / флэта)
    adx_val = adx.iloc[-1, 0] if (adx is not None and not adx.empty) else 20

    # --- ПОДСЧЕТ РЕЗУЛЬТАТА ---
    total_score = bull_score + bear_score
    if total_score == 0:
      win_prob = 50
    else:
      win_prob = int((max(bull_score, bear_score) / total_score) * 100)
      # Корректировка процента в реалистичный диапазон 62% - 92% при наличии сигнала
      win_prob = min(92, max(55, win_prob))

    tf_label = {
        '1min': '1 мин',
        '3min_custom': '3 мин',
        '5min': '5 мин',
        '10min_custom': '10 мин',
        '15min': '15 мин',
    }.get(tf_code, tf_code)

    # Определение направления и точки входа
    diff = abs(bull_score - bear_score)

    if diff < 2 or adx_val < 15:
      direction = '⏸ ПАУЗА (Флэт / Нет четкого входа)'
      entry_point = 'Ожидайте выхода цены из диапазона'
      win_prob = 50
      active_reasons = ['Рынок в боковике, высокий риск ложного пробоя']
    elif bull_score > bear_score:
      direction = '⬆️ ВВЕРХ (CALL)'
      # Оптимальная точка входа: текущая цена или небольшой откат к EMA9 / поддержке
      optimal_entry = min(price, round((price + last['EMA_9']) / 2, 5))
      entry_point = f'Вход от {optimal_entry} (или по рынку {price})'
      active_reasons = reasons_up if reasons_up else ['Перевес бычьих индикаторов']
    else:
      direction = '⬇️ ВНИЗ (PUT)'
      optimal_entry = max(price, round((price + last['EMA_9']) / 2, 5))
      entry_point = f'Вход от {optimal_entry} (или по рынку {price})'
      active_reasons = (
          reasons_down if reasons_down else ['Перевес медвежьих индикаторов']
      )

    reasons_text = '\n'.join([f'• {r}' for r in active_reasons[:5]])

    msg = (
        f'📊 **PRO-АНАЛИЗ: {symbol} ({tf_label})**\n'
        f'━━━━━━━━━━━━━━━━━━━━\n'
        f'1️⃣ **Направление:** {direction}\n'
        f'2️⃣ **Вероятность плюса:** `{win_prob}%`\n'
        f'3️⃣ **Точка входа:** `{entry_point}`\n'
        f'━━━━━━━━━━━━━━━━━━━━\n'
        f'📈 **Подтверждения ({bull_score} 🟢 / {bear_score} 🔴):**\n'
        f'{reasons_text}\n\n'
        f'⚠️ _Индикаторы: RSI, MACD, Stoch, BB, EMA, CCI, WillR, ADX, FVG, Свечи_'
    )
    return msg

  except Exception as e:
    return f'❌ Ошибка анализа: {e}'


@bot.message_handler(commands=['start'])
def start(message):
  markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
  markup.add(*[types.KeyboardButton(p) for p in PAIRS])
  bot.send_message(
      message.chat.id,
      '👋 Выберите валютную пару Forex для PRO-анализа:',
      reply_markup=markup,
  )


@bot.message_handler(func=lambda m: m.text in PAIRS)
def choose_tf(message):
  user_pair[message.chat.id] = message.text
  markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
  markup.add(
      types.KeyboardButton('1 мин'),
      types.KeyboardButton('3 мин'),
      types.KeyboardButton('5 мин'),
      types.KeyboardButton('10 мин'),
types.KeyboardButton('15 мин'),
types.KeyboardButton('⬅️ Все пары'),
)
bot.send_message(
message.chat.id,
f'✅ Выбрана пара {message.text}.\nВыберите время экспирации:',
parse_mode='Markdown',
reply_markup=markup,
)
@bot.message_handler(func=lambda m: m.text == '⬅️ Все пары')
def go_back(message):
  start(message)


@bot.message_handler(func=lambda m: m.text in TIMEFRAMES)
def get_signal(message):
    pair = user_pair.get(message.chat.id)
    if not pair:
        return start(message)
    bot.send_message(
        message.chat.id,
        f'⏳ Сканирую {pair} ({message.text}) по 10+ индикаторам...',
        parse_mode='Markdown',
    )
    result = analyze_market(pair, TIMEFRAMES[message.text])
    bot.send_message(message.chat.id, result, parse_mode='Markdown')
if __name__ == '__main__':
     threading.Thread(target=run_web, daemon=True).start()
     bot.polling(none_stop=True)

import os
import threading
from flask import Flask
import pandas as pd
import requests
import telebot
from telebot import types

# Сюди вставте ваші реальні ключі або додайте їх у налаштуваннях Render (Environment)
TG_TOKEN = os.environ.get('TG_TOKEN', 'ВАШ_TELEGRAM_ТОКЕН')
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


def calc_indicators(df):
    close = df['close']
    high = df['high']
    low = df['low']

    # EMA 9, 21, 50
    df['EMA_9'] = close.ewm(span=9, adjust=False).mean()
    df['EMA_21'] = close.ewm(span=21, adjust=False).mean()
    df['EMA_50'] = close.ewm(span=50, adjust=False).mean()

    # RSI 14
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, 1e-10)
    df['RSI'] = 100 - (100 / (1 + rs))

    # Stochastic (14, 3)
    low14 = low.rolling(14).min()
    high14 = high.rolling(14).max()
    df['STOCH_K'] = 100 * (close - low14) / (high14 - low14).replace(0, 1e-10)
    df['STOCH_D'] = df['STOCH_K'].rolling(3).mean()

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_SIGNAL'] = df['MACD'].ewm(span=9, adjust=False).mean()
    df['MACD_HIST'] = df['MACD'] - df['MACD_SIGNAL']

    # Bollinger Bands (20, 2)
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df['BB_HIGH'] = sma20 + 2 * std20
    df['BB_LOW'] = sma20 - 2 * std20

    # CCI (14)
    tp = (high + low + close) / 3
    sma_tp = tp.rolling(14).mean()
    mad = tp.rolling(14).apply(lambda x: abs(x - x.mean()).mean(), raw=True)
    df['CCI'] = (tp - sma_tp) / (0.015 * mad.replace(0, 1e-10))

    # Williams %R (14)
    df['WILLR'] = -100 * (high14 - close) / (high14 - low14).replace(0, 1e-10)

    # ADX (14)
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    atr14 = tr.ewm(alpha=1 / 14, adjust=False).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1 / 14, adjust=False).mean() / atr14.replace(0, 1e-10))
    minus_di = 100 * (minus_dm.ewm(alpha=1 / 14, adjust=False).mean() / atr14.replace(0, 1e-10))
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, 1e-10)
    df['ADX'] = dx.ewm(alpha=1 / 14, adjust=False).mean()

    return df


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
    api_url = 'https://api.twelvedata.com/time_series'
    params = {
        'symbol': symbol,
        'interval': api_interval,
        'outputsize': output_size,
        'apikey': TD_API_KEY,
    }

    try:
        response = requests.get(api_url, params=params, timeout=10).json()

    

        if 'values' not in response:
            err_msg = response.get('message', 'Неизвестная ошибка API')
            if 'API credits' in err_msg:
                return '⏳ Слишком много запросов в минуту (лимит 8/мин). Подождите 30 секунд и нажмите снова.'
            return f'⚠️ Ошибка получения данных: {err_msg}'

        df = pd.DataFrame(response['values'])
        df = df.iloc[::-1].reset_index(drop=True)
        df['datetime'] = pd.to_datetime(df['datetime'])
        for col in ['open', 'high', 'low', 'close']:
            df[col] = df[col].astype(float)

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
            return '⚠️ Недостаточно свечей для глубокого анализа. Попробуйте другой таймфрейм.'

        df = calc_indicators(df)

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
        if last['STOCH_K'] < 25:
            bull_score += 2
            reasons_up.append('Stochastic в зоне покупок')
        elif last['STOCH_K'] > 75:
            bear_score += 2
            reasons_down.append('Stochastic в зоне продаж')

        # 3. MACD
        if last['MACD_HIST'] > 0 and last['MACD'] > 0:
            bull_score += 2
            reasons_up.append('MACD бычий импульс')
        elif last['MACD_HIST'] < 0 and last['MACD'] < 0:
            bear_score += 2
            reasons_down.append('MACD медвежий импульс')

        # 4. Bollinger Bands (Отбой от границ)
        if last['low'] <= last['BB_LOW']:
            bull_score += 2
            reasons_up.append('Отбой от нижней границы Bollinger')
        elif last['high'] >= last['BB_HIGH']:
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

        # 7. Имбаланс (FVG - текущий и тест исторического FVG)
        fvg_up = last['low'] > prev2['high']
        fvg_down = last['high'] < prev2['low']
        if fvg_up:
            bull_score += 2
            reasons_up.append('Бычий имбаланс (FVG)')
        elif fvg_down:
            bear_score += 2
            reasons_down.append('Медвежий имбаланс (FVG)')

        # Проверка возврата цены в недавний FVG (за последние 12 свечей)
        for i in range(len(df) - 12, len(df) - 3):
            if i >= 2:
                gap_low = df.iloc[i - 2]['high']
                gap_high = df.iloc[i]['low']
                if gap_high > gap_low and gap_low <= last['low'] <= gap_high:
                    bull_score += 2
                    reasons_up.append('Тест зоны бычьего имбаланса (FVG)')
                    break
                bear_gap_high = df.iloc[i - 2]['low']
                bear_gap_low = df.iloc[i]['high']
                if bear_gap_high > bear_gap_low and bear_gap_low <= last['high'] <= bear_gap_high:
                    bear_score += 2
                    reasons_down.append('Тест зоны медвежьего имбаланса (FVG)')
                    break

        # 8. Уровни поддержки / сопротивления (за 25 свечей)
        support = df['low'].tail(25).min()
        resistance = df['high'].tail(25).max()
        price = last['close']
        channel = max(resistance - support, 1e-6)

        if abs(price - support) <= channel * 0.12:
            bull_score += 2
            reasons_up.append('Отбой от уровня поддержки')
        elif abs(resistance - price) <= channel * 0.12:
            bear_score += 2
            reasons_down.append('Отбой от уровня сопротивления')

        # 9. Свечные паттерны (Price Action)
        body = abs(last['close'] - last['open'])
        full_range = max(last['high'] - last['low'], 1e-6)
        lower_wick = min(last['open'], last['close']) - last['low']
        upper_wick = last['high'] - max(last['open'], last['close'])

        # Пин-бар / Молот вверх
        if lower_wick > body * 2 and upper_wick < body * 0.6:
            bull_score += 2
            reasons_up.append('Свечной паттерн: Пин-бар / Молот вверх')
        # Пин-бар / Падающая звезда вниз
        elif upper_wick > body * 2 and lower_wick < body * 0.6:
            bear_score += 2
            reasons_down.append('Свечной паттерн: Пин-бар вниз')

                # Бычье / Медвежье поглощение
        bull_engulf = prev['close'] < prev['open'] and last['close'] > last['open']
        if bull_engulf and last['close'] > prev['open']:
            bull_score += 2
            reasons_up.append('Паттерн: Бычье поглощение')

        bear_engulf = prev['close'] > prev['open'] and last['close'] < last['open']
        if bear_engulf and last['close'] < prev['open']:
            bear_score += 2
            reasons_down.append('Паттерн: Медвежье поглощение')

        # 10. ADX (Сила тренда)
        adx_val = last['ADX']
        total_score = bull_score + bear_score
        if total_score == 0:
            win_prob = 50
        else:
            win_prob = int((max(bull_score, bear_score) / total_score) * 100)
            win_prob = min(92, max(58, win_prob))

        tf_label = {
            '1min': '1 мин',
            '3min_custom': '3 мин',
            '5min': '5 мин',
            '10min_custom': '10 мин',
            '15min': '15 мин',
        }.get(tf_code, tf_code)

        diff = abs(bull_score - bear_score)

        if diff < 2 or adx_val < 15:
            direction = '⏸ ПАУЗА (Флэт / Нет четкого входа)'
            entry_point = 'Ожидайте выхода цены из диапазона'
            win_prob = 50
            active_reasons = ['Рынок в боковике, высокий риск ложного пробоя']
        elif bull_score > bear_score:
            direction = '⬆️ ВВЕРХ (CALL)'
            optimal_entry = min(price, round((price + last['EMA_9']) / 2, 5))
            entry_point = f'Вход от {optimal_entry} (или по рынку {price})'
            active_reasons = reasons_up if reasons_up else ['Перевес бычьих индикаторов']
        else:
            direction = '⬇️ ВНИЗ (PUT)'
            optimal_entry = max(price, round((price + last['EMA_9']) / 2, 5))
            entry_point = f'Вход от {optimal_entry} (или по рынку {price})'
            active_reasons = reasons_down if reasons_down else ['Перевес медвежьих индикаторов']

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
        f'✅ Выбрана пара **{message.text}**.\nВыберите время экспирации:',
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
    bot.send_message(message.chat.id, f'⏳ Сканирую {pair} ({message.text})...')
    result = analyze_market(pair, TIMEFRAMES[message.text])
    bot.send_message(message.chat.id, result, parse_mode='Markdown')


if __name__ == '__main__':
    threading.Thread(target=run_web, daemon=True).start()
    bot.polling(none_stop=True)

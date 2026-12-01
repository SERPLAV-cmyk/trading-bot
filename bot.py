import os
import threading
from flask import Flask, render_template, request, jsonify
import pandas as pd
import requests
import telebot
from telebot import types

# Ключі (краще задавати через Environment Variables на Render)
TG_TOKEN = os.environ.get('TG_TOKEN', 'ВАШ_TELEGRAM_ТОКЕН')
TD_API_KEY = os.environ.get('TD_API_KEY', '05e301ead17648c4923030178b2269b6')
WEBAPP_URL = os.environ.get('WEBAPP_URL', 'https://onrender.com')

bot = telebot.TeleBot(TG_TOKEN)
app = Flask(__name__, template_folder='.')


PAIRS = [
    'EUR/USD', 'GBP/USD', 'USD/JPY', 'USD/CHF', 'AUD/USD', 'USD/CAD', 'NZD/USD',
    'EUR/GBP', 'EUR/JPY', 'EUR/CHF', 'EUR/AUD', 'EUR/CAD', 'EUR/NZD', 'GBP/JPY',
    'GBP/CHF', 'GBP/AUD', 'GBP/CAD', 'GBP/NZD', 'AUD/JPY', 'AUD/CHF', 'AUD/CAD',
    'AUD/NZD', 'CAD/JPY', 'CAD/CHF', 'CHF/JPY', 'NZD/JPY', 'NZD/CHF', 'NZD/CAD',
]

TIMEFRAMES = {
    '3': '3min_custom',
    '5': '5min',
    '10': '10min_custom',
    '15': '15min',
}


def calc_indicators(df):
    close = df['close']
    high = df['high']
    low = df['low']

    # 1. EMA 9, 21, 50, 100
    df['EMA_9'] = close.ewm(span=9, adjust=False).mean()
    df['EMA_21'] = close.ewm(span=21, adjust=False).mean()
    df['EMA_50'] = close.ewm(span=50, adjust=False).mean()
    df['EMA_100'] = close.ewm(span=100, adjust=False).mean()

    # 2. RSI 14
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, 1e-10)
    df['RSI'] = 100 - (100 / (1 + rs))

    # 3. Stochastic (14, 3)
    low14 = low.rolling(14).min()
    high14 = high.rolling(14).max()
    df['STOCH_K'] = 100 * (close - low14) / (high14 - low14).replace(0, 1e-10)
    df['STOCH_D'] = df['STOCH_K'].rolling(3).mean()

    # 4. MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_SIGNAL'] = df['MACD'].ewm(span=9, adjust=False).mean()
    df['MACD_HIST'] = df['MACD'] - df['MACD_SIGNAL']

    # 5. Bollinger Bands (20, 2)
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df['BB_HIGH'] = sma20 + 2 * std20
    df['BB_LOW'] = sma20 - 2 * std20

    # 6. ATR (14) та Keltner Channel (20, 1.5)
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    df['ATR'] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()
    df['KC_HIGH'] = ema20 + 1.5 * df['ATR']
    df['KC_LOW'] = ema20 - 1.5 * df['ATR']

    # 7. CCI (14)
    tp = (high + low + close) / 3
    sma_tp = tp.rolling(14).mean()
    mad = tp.rolling(14).apply(lambda x: abs(x - x.mean()).mean(), raw=True)
    df['CCI'] = (tp - sma_tp) / (0.015 * mad.replace(0, 1e-10))

    # 8. Williams %R (14)
    df['WILLR'] = -100 * (high14 - close) / (high14 - low14).replace(0, 1e-10)

    # 9. ADX (14)
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    plus_di = 100 * (plus_dm.ewm(alpha=1 / 14, adjust=False).mean() / df['ATR'].replace(0, 1e-10))
    minus_di = 100 * (minus_dm.ewm(alpha=1 / 14, adjust=False).mean() / df['ATR'].replace(0, 1e-10))
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, 1e-10)
    df['ADX'] = dx.ewm(alpha=1 / 14, adjust=False).mean()

    # 10. Ichimoku Tenkan-sen (9) & Kijun-sen (26)
    df['TENKAN'] = (high.rolling(9).max() + low.rolling(9).min()) / 2
    df['KIJUN'] = (high.rolling(26).max() + low.rolling(26).min()) / 2

    # 11. Спрощений Parabolic SAR тренд
    df['PSAR_BULL'] = (close > df['EMA_9']) & (low > low.shift(1))
    df['PSAR_BEAR'] = (close < df['EMA_9']) & (high < high.shift(1))

    return df


def calc_pitchfork_and_fibo(df):
    """Розрахунок Вил Ендрюса (Andrews' Pitchfork) та рівнів Фібоначчі."""
    recent = df.tail(30).reset_index(drop=True)
    highs = recent['high'].values
    lows = recent['low'].values
    closes = recent['close'].values

    max_idx = int(recent['high'].idxmax())
    min_idx = int(recent['low'].idxmin())
    swing_high = highs[max_idx]
    swing_low = lows[min_idx]
    diff = max(swing_high - swing_low, 1e-6)

    # Рівні Фібоначчі (Золота виделка 0.5 - 0.618)
    if min_idx < max_idx:
        # Був імпульс вгору -> шукаємо корекцію вниз до 0.5 / 0.618
        fib_50 = swing_high - 0.5 * diff
        fib_618 = swing_high - 0.618 * diff
        fibo_trend = 'UP'
    else:
        # Був імпульс вниз -> шукаємо корекцію вгору до 0.5 / 0.618
        fib_50 = swing_low + 0.5 * diff
        fib_618 = swing_low + 0.618 * diff
        fibo_trend = 'DOWN'

    # Вила Ендрюса (P0 -> P1/P2)
    p0_idx = 0
    p0_val = (highs[0] + lows[0]) / 2
    mid_point = (swing_high + swing_low) / 2
    mid_idx = max(max_idx, min_idx, 1)

    slope = (mid_point - p0_val) / max(mid_idx - p0_idx, 1)
    curr_idx = len(recent) - 1
    median_line = p0_val + slope * (curr_idx - p0_idx)
    half_width = diff / 2
    upper_tine = median_line + half_width
    lower_tine = median_line - half_width

    return {
        'fibo_trend': fibo_trend,
        'fib_50': fib_50,
        'fib_618': fib_618,
        'median_line': median_line,
        'upper_tine': upper_tine,
        'lower_tine': lower_tine,
        'price': closes[-1],
    }


def analyze_market_data(symbol, minutes_str):
    tf_code = TIMEFRAMES.get(str(minutes_str), '5min')

    if tf_code == '3min_custom':
        api_interval = '1min'
        output_size = 180
    elif tf_code == '10min_custom':
        api_interval = '5min'
        output_size = 120
    else:
        api_interval = tf_code
        output_size = 90

    api_url = 'https://twelvedata.com'
    params = {
        'symbol': symbol,
        'interval': api_interval,
        'outputsize': output_size,
        'apikey': TD_API_KEY,
    }

    try:
        response = requests.get(api_url, params=params, timeout=12).json()

        if 'values' not in response:
            err_msg = response.get('message', 'Помилка API')
            if 'API credits' in err_msg:
                return {'error': '⏳ Ліміт запитів API (8/хв). Зачекайте 25 сек.'}
            return {'error': f'⚠️ Помилка даних: {err_msg}'}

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

        if len(df) < 35:
            return {'error': '⚠️ Недостатньо свічок для аналізу. Оберіть інший час.'}

        df = calc_indicators(df)
        forks = calc_pitchfork_and_fibo(df)

        last = df.iloc[-1]
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        prev5 = df.iloc[-6]

        bull_score = 0
        bear_score = 0
        reasons_up = []
        reasons_down = []

        # 1. RSI (14) + Дивергенція RSI
        if last['RSI'] < 35:
            bull_score += 2
            reasons_up.append(f"RSI перепроданий ({round(last['RSI'], 1)})")
        elif last['RSI'] > 65:
            bear_score += 2
            reasons_down.append(f"RSI перекуплений ({round(last['RSI'], 1)})")

        if last['low'] < prev5['low'] and last['RSI'] > prev5['RSI'] and last['RSI'] < 45:
            bull_score += 3
            reasons_up.append('Бичача дивергенція RSI ⚡')
        elif last['high'] > prev5['high'] and last['RSI'] < prev5['RSI'] and last['RSI'] > 55:
            bear_score += 3
            reasons_down.append('Ведмежа дивергенція RSI ⚡')

        # 2. Stochastic
        if last['STOCH_K'] < 25 and last['STOCH_K'] > last['STOCH_D']:
            bull_score += 2
            reasons_up.append('Stochastic розворот вгору')
        elif last['STOCH_K'] > 75 and last['STOCH_K'] < last['STOCH_D']:
            bear_score += 2
            reasons_down.append('Stochastic розворот вниз')

        # 3. MACD
        if last['MACD_HIST'] > 0 and last['MACD_HIST'] > prev['MACD_HIST']:
            bull_score += 2
            reasons_up.append('MACD посилення вгору')
        elif last['MACD_HIST'] < 0 and last['MACD_HIST'] < prev['MACD_HIST']:
            bear_score += 2
            reasons_down.append('MACD посилення вниз')

        # 4. Bollinger Bands + Keltner Squeeze
        if last['low'] <= last['BB_LOW']:
            bull_score += 2
            reasons_up.append('Відбій від нижньої лінії Bollinger')
        elif last['high'] >= last['BB_HIGH']:
            bear_score += 2
            reasons_down.append('Відбій від верхньої лінії Bollinger')

        if last['BB_HIGH'] < last['KC_HIGH'] and last['BB_LOW'] > last['KC_LOW']:
            if last['close'] > prev['close']:
                bull_score += 2
                reasons_up.append('Вихід зі стиснення Bollinger+Keltner')
            else:
                bear_score += 2
                reasons_down.append('Вихід зі стиснення Bollinger+Keltner')

                # 5. EMA (9 / 21 / 50 / 100)
        if last['EMA_9'] > last['EMA_21'] and last['close'] > last['EMA_50']:
            bull_score += 2
            reasons_up.append('Стійкий тренд вгору (EMA 9/21/50)')
        elif last['EMA_9'] < last['EMA_21'] and last['close'] < last['EMA_50']:
            bear_score += 2
            reasons_down.append('Стійкий тренд вниз (EMA 9/21/50)')

        # 6. Ichimoku (Tenkan / Kijun) та Parabolic SAR
        if last['TENKAN'] > last['KIJUN'] and last['close'] > last['KIJUN']:
            bull_score += 2
            reasons_up.append('Ішимоку: золотий хрест Tenkan/Kijun')
        elif last['TENKAN'] < last['KIJUN'] and last['close'] < last['KIJUN']:
            bear_score += 2
            reasons_down.append('Ішимоку: мертвий хрест Tenkan/Kijun')

        if last['PSAR_BULL']:
            bull_score += 1
        elif last['PSAR_BEAR']:
            bear_score += 1

        # 7. CCI та Williams %R
        if last['CCI'] < -100:
            bull_score += 1
            reasons_up.append('CCI в зоні покупок')
        elif last['CCI'] > 100:
            bear_score += 1
            reasons_down.append('CCI в зоні продажів')

        if last['WILLR'] < -80:
            bull_score += 1
        elif last['WILLR'] > -20:
            bear_score += 1

        # 8. ВИЛКИ: Вила Ендрюса (Andrews' Pitchfork)
        price = last['close']
        fork_band = max(forks['upper_tine'] - forks['lower_tine'], 1e-6)
        if abs(price - forks['lower_tine']) <= fork_band * 0.15:
            bull_score += 3
            reasons_up.append('Вила Ендрюса: відбій від нижнього зубця 🔱')
        elif abs(forks['upper_tine'] - price) <= fork_band * 0.15:
            bear_score += 3
            reasons_down.append('Вила Ендрюса: відбій від верхнього зубця 🔱')

        # 9. ВИЛКИ: Золота зона Фібоначчі (0.5 - 0.618)
        fib_low = min(forks['fib_50'], forks['fib_618'])
        fib_high = max(forks['fib_50'], forks['fib_618'])
        if fib_low <= price <= fib_high:
            if forks['fibo_trend'] == 'UP':
                bull_score += 3
                reasons_up.append('Золота виделка Фібоначчі (0.5–0.618) 📐')
            else:
                bear_score += 3
                reasons_down.append('Золота виделка Фібоначчі (0.5–0.618) 📐')

        # 10. Імбаланс (FVG) та свічкові патерни
        if last['low'] > prev2['high']:
            bull_score += 2
            reasons_up.append('Бичачий імбаланс (FVG)')
        elif last['high'] < prev2['low']:
            bear_score += 2
            reasons_down.append('Ведмежий імбаланс (FVG)')

        body = abs(last['close'] - last['open'])
        lower_wick = min(last['open'], last['close']) - last['low']
        upper_wick = last['high'] - max(last['open'], last['close'])

        if lower_wick > body * 2 and upper_wick < body * 0.6:
            bull_score += 2
            reasons_up.append('Паттерн: Пін-бар / Молот вгору')
        elif upper_wick > body * 2 and lower_wick < body * 0.6:
            bear_score += 2
            reasons_down.append('Паттерн: Пін-бар вниз')

        # Підрахунок результату
        adx_val = last['ADX']
        total_score = bull_score + bear_score
        if total_score == 0:
            win_prob = 50
        else:
            win_prob = int((max(bull_score, bear_score) / total_score) * 100)
            win_prob = min(94, max(60, win_prob))

        diff = abs(bull_score - bear_score)

        if diff < 2 or adx_val < 14:
            return {
                'direction': 'PAUSE',
                'win_prob': 50,
                'entry': str(price),
                'bull_score': bull_score,
                'bear_score': bear_score,
                'reasons': ['Ринок у вузькому флеті (низький ADX), краще зачекати імпульс'],
            }
        elif bull_score > bear_score:
            optimal_entry = min(price, round((price + last['EMA_9']) / 2, 5))
            return {
                'direction': 'BUY',
                'win_prob': win_prob,
                'entry': f'{optimal_entry} (ринок: {price})',
                'bull_score': bull_score,
                'bear_score': bear_score,
                'reasons': reasons_up[:5] if reasons_up else ['Перевага бичачих індикаторів'],
            }
        else:
            optimal_entry = max(price, round((price + last['EMA_9']) / 2, 5))
            return {
                'direction': 'SELL',
                'win_prob': win_prob,
                'entry': f'{optimal_entry} (ринок: {price})',
                'bull_score': bull_score,
                'bear_score': bear_score,
                'reasons': reasons_down[:5] if reasons_down else ['Перевага ведмежих індикаторів'],
            }

    except Exception as e:
        return {'error': f'❌ Помилка сервера: {str(e)}'}


# --- ВЕБ-МАРШРУТИ ДЛЯ TELEGRAM MINI APP ---
@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/signal', methods=['POST'])
def api_signal():
    data = request.get_json() or {}
    symbol = data.get('pair', 'EUR/USD')
    minutes = data.get('minutes', 5)
    result = analyze_market_data(symbol, minutes)
    return jsonify(result)


def run_web():
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)


# --- КОМАНДИ TELEGRAM БОТА ---
@bot.message_handler(commands=['start'])
def start(message):
    markup = types.InlineKeyboardMarkup()
    web_app = types.WebAppInfo(url=WEBAPP_URL)
    markup.add(types.InlineKeyboardButton(text='🚀 Відкрити PRO-Сигнали', web_app=web_app))
    bot.send_message(
        message.chat.id,
        '👋 Натисніть кнопку нижче, щоб відкрити торговий термінал із індикаторами та вилками:',
        reply_markup=markup,
    )


if __name__ == '__main__':
    threading.Thread(target=run_web, daemon=True).start()
    bot.polling(none_stop=True)

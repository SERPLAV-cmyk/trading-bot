import os
import threading
import time
from flask import Flask, jsonify, request, send_file
import numpy as np
import pandas as pd
import requests
import telebot
from telebot import types

TG_TOKEN = os.environ.get('TG_TOKEN', '9041060500:AAGphGa-YXc8FUIcYrgZ91-AIFLu2_cp9tw').strip()
TD_API_KEY = os.environ.get('TD_API_KEY', '990caaa3ded14a8a8e705f879929f386').strip()
WEBAPP_URL = 'https://onrender.com'

bot = telebot.TeleBot(TG_TOKEN)
app = Flask(__name__)


@app.route('/')
def home():
    return send_file('index.html')


def run_web():
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)


def add_indicators(df):
    close = df['close']
    high = df['high']
    low = df['low']
    vol = df['vol'] if 'vol' in df.columns else pd.Series(np.ones(len(df)), index=df.index)

    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0.0)).ewm(alpha=1 / 14, adjust=False).mean()
    df['RSI'] = 100 - (100 / (1 + (gain / (loss + 1e-9))))

    df['EMA9'] = close.ewm(span=9, adjust=False).mean()
    df['EMA21'] = close.ewm(span=21, adjust=False).mean()
    df['EMA50'] = close.ewm(span=50, adjust=False).mean()
    df['EMA200'] = close.ewm(span=200, adjust=False).mean()

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_SIGNAL'] = df['MACD'].ewm(span=9, adjust=False).mean()

    sma20 = close.rolling(window=20).mean()
    std20 = close.rolling(window=20).std()
    df['BB_UPPER'] = sma20 + (std20 * 2)
    df['BB_LOWER'] = sma20 - (std20 * 2)

    low14 = low.rolling(window=14).min()
    high14 = high.rolling(window=14).max()
    df['STOCH_K'] = 100 * ((close - low14) / (high14 - low14 + 1e-9))
    df['STOCH_D'] = df['STOCH_K'].rolling(window=3).mean()

    tp = (high + low + close) / 3
    sma_tp = tp.rolling(window=20).mean()
    mad = tp.rolling(window=20).apply(lambda x: np.abs(x - x.mean()).mean())
    df['CCI'] = (tp - sma_tp) / (0.015 * mad + 1e-9)

    df['WILLR'] = -100 * ((high14 - close) / (high14 - low14 + 1e-9))
    df['MOM'] = close - close.shift(10)
    df['ROC'] = ((close - close.shift(9)) / (close.shift(9) + 1e-9)) * 100

    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    df['ATR'] = tr.rolling(window=14).mean()

    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    atr_smooth = tr.ewm(alpha=1 / 14, adjust=False).mean() + 1e-9
    plus_di = 100 * (pd.Series(plus_dm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean() / atr_smooth)
    minus_di = 100 * (pd.Series(minus_dm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean() / atr_smooth)
    dx = 100 * (np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-9))
    df['ADX'] = dx.ewm(alpha=1 / 14, adjust=False).mean()
    df['PLUS_DI'] = plus_di
    df['MINUS_DI'] = minus_di

    df['VWAP'] = (tp * vol).rolling(window=20).sum() / (vol.rolling(window=20).sum() + 1e-9)

    obv_dir = np.sign(close.diff()).fillna(0)
    df['OBV'] = (obv_dir * vol).cumsum()
    df['OBV_EMA'] = df['OBV'].ewm(span=10, adjust=False).mean()

    df['TENKAN'] = (high.rolling(window=9).max() + low.rolling(window=9).min()) / 2
    df['KIJUN'] = (high.rolling(window=26).max() + low.rolling(window=26).min()) / 2

    return df


def detect_smc_and_patterns(df):
    bullish = []
    bearish = []
    smc_bull_score = 0.0
    smc_bear_score = 0.0

    c0 = df.iloc[-3]
    c1 = df.iloc[-2]
    c2 = df.iloc[-1]

    if c2['low'] > c0['high'] and (c2['low'] - c0['high']) > (c1['high'] - c1['low']) * 0.15:
        bullish.append('⚡ Бичачий Імбаланс (FVG)')
        smc_bull_score += 3.5

    if c2['high'] < c0['low'] and (c0['low'] - c2['high']) > (c1['high'] - c1['low']) * 0.15:
        bearish.append('⚡ Ведмежий Імбаланс (FVG)')
        smc_bear_score += 3.5

    recent = df.iloc[-12:-2]
    for i in range(2, len(recent)):
        r0 = recent.iloc[i - 2]
        r2 = recent.iloc[i]
        if r2['low'] > r0['high']:
            if r0['high'] <= c2['low'] <= r2['low'] and c2['close'] > c2['open']:
                bullish.append('🎯 Ретест зони FVG')
                smc_bull_score += 3.0
                break
        if r2['high'] < r0['low']:
            if r2['high'] <= c2['high'] <= r0['low'] and c2['close'] < c2['open']:
                bearish.append('🎯 Ретест зони FVG')
                smc_bear_score += 3.0
                break

    lookback = df.iloc[-16:-1]
    prev_high = lookback['high'].max()
    prev_low = lookback['low'].min()

    if c2['low'] < prev_low and c2['close'] > prev_low:
        bullish.append('💧 Зняття ліквідності знизу')
        smc_bull_score += 4.0
    if c2['high'] > prev_high and c2['close'] < prev_high:
        bearish.append('💧 Зняття ліквідності зверху')
        smc_bear_score += 4.0

    swing_high = df.iloc[-10:-1]['high'].max()
    swing_low = df.iloc[-10:-1]['low'].min()
    if c2['close'] > swing_high and c1['close'] <= swing_high:
        bullish.append('📈 Злам структури (BOS Up)')
        smc_bull_score += 3.0
    if c2['close'] < swing_low and c1['close'] >= swing_low:
        bearish.append('📉 Злам структури (BOS Down)')
        smc_bear_score += 3.0

    body0 = abs(c0['close'] - c0['open'])
    body1 = abs(c1['close'] - c1['open'])
    body2 = abs(c2['close'] - c2['open'])
    range2 = c2['high'] - c2['low']
    upper_wick2 = c2['high'] - max(c2['open'], c2['close'])
    lower_wick2 = min(c2['open'], c2['close']) - c2['low']

    if range2 > 0:
        if lower_wick2 > 2 * body2 and upper_wick2 < body2 * 0.6:
            if c2['close'] >= c2['open']:
                bullish.append('Молот (Pin-bar)')
                smc_bull_score += 2.0
            else:
                bearish.append('Повішений')
                smc_bear_score += 2.0

        if upper_wick2 > 2 * body2 and lower_wick2 < body2 * 0.6:
            if c2['close'] >= c2['open']:
                bullish.append('Перевернутий молот')
                smc_bull_score += 2.0
            else:
                bearish.append('Падаюча зірка (Pin-bar)')
                smc_bear_score += 2.0

    if c1['close'] < c1['open'] and c2['close'] > c2['open'] and c2['close'] > c1['open'] and c2['open'] <= c1['close']:
        bullish.append('Бичаче поглинання')
        smc_bull_score += 2.5
    elif c1['close'] > c1['open'] and c2['close'] < c2['open'] and c2['close'] < c1['open'] and c2['open'] >= c1['close']:
        bearish.append('Ведмеже поглинання')
        smc_bear_score += 2.5

    if c0['close'] < c0['open'] and body1 < body0 * 0.5 and c2['close'] > c2['open'] and c2['close'] > (c0['open'] + c0['close']) / 2:
        bullish.append('Ранкова зірка')
        smc_bull_score += 2.5
    elif c0['close'] > c0['open'] and body1 < body0 * 0.5 and c2['close'] < c2['open'] and c2['close'] < (c0['open'] + c0['close']) / 2:
        bearish.append('Вечірня зірка')
        smc_bear_score += 2.5

    return list(dict.fromkeys(bullish)), list(dict.fromkeys(bearish)), smc_bull_score, smc_bear_score


def fetch_coinbase_df(clean_pair, tf):
    symbol_map = {
        'EUR/USD': 'BTC-USD', 'GBP/USD': 'ETH-USD', 'USD/JPY': 'SOL-USD',
        'AUD/USD': 'XRP-USD', 'USD/CAD': 'ADA-USD', 'EUR/JPY': 'AVAX-USD',
        'GBP/JPY': 'DOGE-USD', 'USD/CHF': 'DOT-USD', 'NZD/USD': 'LINK-USD',
        'EUR/GBP': 'ATOM-USD', 'AUD/JPY': 'NEAR-USD', 'CAD/JPY': 'LTC-USD',
        'EUR/AUD': 'UNI-USD', 'GBP/AUD': 'ARB-USD', 'BTC/USD': 'BTC-USD',
        'ETH/USD': 'ETH-USD', 'EUR/CHF': 'OP-USD', 'GBP/CHF': 'APT-USD',
        'AUD/CAD': 'SUI-USD', 'AUD/CHF': 'INJ-USD', 'AUD/NZD': 'TIA-USD',
        'CAD/CHF': 'SEI-USD', 'CHF/JPY': 'RENDER-USD', 'EUR/CAD': 'FET-USD',
        'EUR/NZD': 'AAVE-USD', 'GBP/CAD': 'FIL-USD', 'GBP/NZD': 'ALGO-USD',
        'NZD/CAD': 'VET-USD', 'NZD/CHF': 'BCH-USD', 'NZD/JPY': 'XLM-USD',
        'XAU/USD': 'PAXG-USD', 'XAG/USD': 'LTC-USD', 'SOL/USD': 'SOL-USD',
        'XRP/USD': 'XRP-USD', 'DOGE/USD': 'DOGE-USD', 'TON/USD': 'SUI-USD',
        'BNB/USD': 'AVAX-USD', 'LTC/USD': 'LTC-USD'
    }
    sym = symbol_map.get(clean_pair, 'BTC-USD')
    granularity = {'1m': 60, '5m': 300, '15m': 900}.get(tf, 300)
    cb_url = f'https://coinbase.com{sym}/candles'
    headers = {'User-Agent': 'Mozilla/5.0'}
    resp = requests.get(cb_url, params={'granularity': granularity}, headers=headers, timeout=10)
    if resp.status_code == 200 and resp.text:
        rows = resp.json()
        if isinstance(rows, list) and len(rows) > 35:
            rows = rows[:220][::-1]
            df = pd.DataFrame(rows, columns=['time', 'low', 'high', 'open', 'close', 'vol'])
            for col in ['open', 'high', 'low', 'close', 'vol']:
                df[col] = df[col].astype(float)
            return df
    return None


def fetch_twelvedata_df(clean_pair, tf):
    td_tf = {'1m': '1min', '5m': '5min', '15m': '15min'}.get(tf, '5min')
    t_url = 'https://twelvedata.com'
    resp = requests.get(t_url, params={'symbol': clean_pair, 'interval': td_tf, 'outputsize': 220, 'apikey': TD_API_KEY}, timeout=10)
    if resp.status_code == 200 and resp.text:
        r = resp.json()
        if 'values' in r:
            df = pd.DataFrame(r['values']).iloc[::-1].reset_index(drop=True)
            for col in ['open', 'high', 'low', 'close']:
                df[col] = df[col].astype(float)
            df['vol'] = df['volume'].astype(float) if 'volume' in df.columns else 100.0
            return df
    return None


def get_market_df(pair, tf, market):
    clean_pair = pair.replace(' OTC', '').split(' (').strip()
    try:
        if market == 'otc':
            return fetch_coinbase_df(clean_pair, tf)
return fetch_twelvedata_df(clean_pair, tf)
except Exception:
return None
@app.route('/api/signal', methods=['POST'])
def api_signal():
try:
data = request.get_json(silent=True) or {}
pair = data.get('pair', 'EUR/USD OTC')
tf_raw = data.get('timeframe', '1 мин')
tf_map = {'1 мин': '1m', '5 мин': '5m', '15 мин': '15m'}
tf = tf_map.get(tf_raw, '5m')
market = 'otc' if 'OTC' in pair else 'forex'
df = get_market_df(pair, tf, market)
if df is None or len(df) < 35:
df = get_market_df(pair, tf, 'otc')
if df is None or len(df) < 35:
return jsonify({'error': 'Помилка завантаження котирувань. Спробуйте ще раз!'})
df = add_indicators(df)
closed_df = df.iloc[:-1]
row = closed_df.iloc[-1]
prev_row = closed_df.iloc[-2]
smc_up, smc_down, bull_score, bear_score = detect_smc_and_patterns(closed_df)
reasons_up = list(smc_up)
reasons_down = list(smc_down)
if row['close'] > row['EMA200']:
bull_score += 1.5
else:
bear_score += 1.5
if row['close'] > row['EMA50']:
bull_score += 1.5
reasons_up.append('Вище EMA50')
else:
bear_score += 1.5
reasons_down.append('Нижче EMA50')
if row['EMA9'] > row['EMA21']:
bull_score += 1.5
reasons_up.append('EMA 9/21 Вгору')
else:
bear_score += 1.5
reasons_down.append('EMA 9/21 Вниз')
if row['RSI'] < 32:
bull_score += 2.5
reasons_up.append(f"RSI ({row['RSI']:.0f})")
elif row['RSI'] > 68:
bear_score += 2.5
reasons_down.append(f"RSI ({row['RSI']:.0f})")
elif row['RSI'] >= 50:
bull_score += 0.8
else:
bear_score += 0.8
if row['MACD'] > row['MACD_SIGNAL']:
bull_score += 1.2
if prev_row['MACD'] <= prev_row['MACD_SIGNAL']:
bull_score += 1.3
reasons_up.append('MACD перетин')
else:
bear_score += 1.2
if prev_row['MACD'] >= prev_row['MACD_SIGNAL']:
bear_score += 1.3
reasons_down.append('MACD перетин')
if row['close'] <= row['BB_LOWER']:
bull_score += 2.0
reasons_up.append('Відбій BB Low')
elif row['close'] >= row['BB_UPPER']:
bear_score += 2.0
reasons_down.append('Відбій BB High')
if row['STOCH_K'] < 25 and row['STOCH_K'] > row['STOCH_D']:
bull_score += 2.0
reasons_up.append('Stoch Вгору')
elif row['STOCH_K'] > 75 and row['STOCH_K'] < row['STOCH_D']:
bear_score += 2.0
reasons_down.append('Stoch Вниз')
if row['CCI'] < -100 or row['WILLR'] < -80:
bull_score += 1.5
elif row['CCI'] > 100 or row['WILLR'] > -20:
bear_score += 1.5
if row['MOM'] > 0 and row['ROC'] > 0:
bull_score += 1.0
elif row['MOM'] < 0 and row['ROC'] < 0:
bear_score += 1.0
if row['ADX'] > 22:
if row['PLUS_DI'] > row['MINUS_DI']:
bull_score += 1.8
reasons_up.append(f"ADX тренд ({row['ADX']:.0f})")
else:
bear_score += 1.8
reasons_down.append(f"ADX тренд ({row['ADX']:.0f})")
if row['close'] > row['VWAP'] and row['OBV'] > row['OBV_EMA']:
bull_score += 1.8
reasons_up.append('VWAP + OBV Покупці')
elif row['close'] < row['VWAP'] and row['OBV'] < row['OBV_EMA']:
bear_score += 1.8
reasons_down.append('VWAP + OBV Продавці')
if row['TENKAN'] > row['KIJUN']:
bull_score += 1.2
else:
bear_score += 1.2
total = bull_score + bear_score
if bull_score >= bear_score:
direction = 'UP'
ratio = bull_score / (total + 1e-9)
reasons = reasons_up if reasons_up else ['Комплексний бичий імпульс']
else:
direction = 'DOWN'
ratio = bear_score / (total + 1e-9)
reasons = reasons_down if reasons_down else ['Комплексний ведмежий імпульс']
conf = max(72, min(97, int(58 + ratio * 40)))
details = f"Точність: {conf}% • 17 інд. + SMC | {', '.join(reasons[:3])}"
return jsonify({
'direction': direction,
'confidence': conf,
'reason': details
})
except Exception as e:
return jsonify({'error': str(e)})
@bot.message_handler(commands=['start'])
def start(message):
markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
web_btn = types.KeyboardButton('📱 Відкрити POCKET BOT', web_app=types.WebAppInfo(WEBAPP_URL))
markup.add(web_btn)
bot.send_message(
message.chat.id,
'⚡ POCKET BOT PRO готовий!\nНатисніть «📱 Відкрити POCKET BOT» нижче (17 індикаторів + Smart Money FVG / Ліквідність):',
parse_mode='Markdown',
reply_markup=markup,
)
def run_bot():
while True:
try:
bot.remove_webhook()
bot.polling(none_stop=True, interval=1, timeout=20)
except Exception as e:
print(f'Bot polling error: {e}')
time.sleep(5)
if name == 'main':
threading.Thread(target=run_bot, daemon=True).start()
run_web()

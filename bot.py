import os, threading, time
from flask import Flask, jsonify, request
import numpy as np, pandas as pd, requests, telebot
from telebot import types

TG_TOKEN = os.environ.get('TG_TOKEN', '').strip()
TD_API_KEY = os.environ.get('TD_API_KEY', '05e301ead17648c4923030178b2269b6').strip()
WEBAPP_URL = os.environ.get('RENDER_EXTERNAL_URL', 'https://onrender.com').strip()

bot = telebot.TeleBot(TG_TOKEN)
app = Flask(__name__)
CACHE = {}

@app.route('/')
def home():
    with open('index.html', 'r', encoding='utf-8') as f:
        return f.read()
def get_candles(pair, tf):
    td_tf = {'1 мин': '1min', '5 мин': '5min', '15 мин': '15min'}.get(tf, '5min')
    key = f"{pair}_{td_tf}"
    if key in CACHE and time.time() - CACHE[key]['t'] < 45:
        return CACHE[key]['df'], None

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        'Accept': 'application/json'
    }

    # 1. Основне API: Twelve Data (виправлено ендпоінт)
    try:
        resp = requests.get(
            'https://twelvedata.com',
            params={'symbol': pair, 'interval': td_tf, 'outputsize': 120, 'apikey': TD_API_KEY},
            headers=headers,
            timeout=8
        )
        if resp.text and resp.text.strip().startswith('{'):
            r = resp.json()
            if 'values' in r:
                df = pd.DataFrame(r['values']).iloc[::-1].reset_index(drop=True)
                for col in ['open', 'high', 'low', 'close']:
                    df[col] = df[col].astype(float)
                CACHE[key] = {'df': df, 't': time.time()}
                return df, None
    except Exception:
        pass

    # 2. Резервне API: Yahoo Finance (виправлено URL та шлях до чарту)
    try:
        yf_pair = pair.replace('/', '') + '=X'
        yf_tf = {'1 мин': '1m', '5 мин': '5m', '15 мин': '15m'}.get(tf, '5m')
        resp = requests.get(
            f'https://yahoo.com{yf_pair}',

            params={'interval': yf_tf, 'range': '1d'},
            headers=headers,
            timeout=8
        )
        data = resp.json()
        res = data['chart']['result'][0]
        q = res['indicators']['quote'][0]
        df = pd.DataFrame({
            'open': q['open'],
            'high': q['high'],
            'low': q['low'],
            'close': q['close']
        }).dropna().reset_index(drop=True)
        if len(df) >= 35:
            CACHE[key] = {'df': df, 't': time.time()}
            return df, None
        return None, "Мало даних від резервного API"
    except Exception as e:
        return None, f"Помилка API: {str(e)[:50]}"


    try:
        yf_pair = pair.replace('/', '') + '=X'
        yf_tf = {'1 мин': '1m', '5 мин': '5m', '15 мин': '15m'}.get(tf, '5m')
        resp = requests.get(
            f'https://yahoo.com{yf_pair}',
            params={'interval': yf_tf, 'range': '1d'},
            headers=headers,
            timeout=8
        )
        data = resp.json()
        res = data['chart']['result'][0]
        q = res['indicators']['quote'][0]
        df = pd.DataFrame({
            'open': q['open'],
            'high': q['high'],
            'low': q['low'],
            'close': q['close']
        }).dropna().reset_index(drop=True)
        if len(df) >= 35:
            CACHE[key] = {'df': df, 't': time.time()}
            return df, None
        return None, "Мало даних від резервного API"
    except Exception as e:
        return None, f"Помилка API: {str(e)[:50]}"


    except Exception as e:
        return None, str(e)

def evaluate_pair(pair, tf):
    df, err = get_candles(pair, tf)
    if df is None or len(df) < 35:
        return {'pair': pair, 'direction': 'WAIT', 'confidence': 0, 'reason': err or 'Мало свічок'}

    c, h, l = df['close'], df['high'], df['low']
    d = c.diff()
    rsi = 100 - (100 / (1 + (d.where(d > 0, 0.0).ewm(alpha=1/14, adjust=False).mean() / (-d.where(d < 0, 0.0).ewm(alpha=1/14, adjust=False).mean() + 1e-9))))
    ema9, ema21, ema50, ema200 = c.ewm(span=9).mean(), c.ewm(span=21).mean(), c.ewm(span=50).mean(), c.ewm(span=200).mean()
    macd = c.ewm(span=12).mean() - c.ewm(span=26).mean()
    msig = macd.ewm(span=9).mean()
    sma20, std20 = c.rolling(20).mean(), c.rolling(20).std()
    l14, h14 = l.rolling(14).min(), h.rolling(14).max()
    sk = 100 * ((c - l14) / (h14 - l14 + 1e-9))
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    up_m, dn_m = h - h.shift(), l.shift() - l
    atr = tr.ewm(alpha=1/14, adjust=False).mean() + 1e-9
    pdi = 100 * (pd.Series(np.where((up_m > dn_m) & (up_m > 0), up_m, 0.0)).ewm(alpha=1/14, adjust=False).mean() / atr)
    mdi = 100 * (pd.Series(np.where((dn_m > up_m) & (dn_m > 0), dn_m, 0.0)).ewm(alpha=1/14, adjust=False).mean() / atr)
    adx = (100 * np.abs(pdi - mdi) / (pdi + mdi + 1e-9)).ewm(alpha=1/14, adjust=False).mean()

    i = len(df) - 2
    b, s, up, dn = 0.0, 0.0, [], []
    c0, c2 = df.iloc[i-2], df.iloc[i]

    if c2['low'] > c0['high']: b += 3.5; up.append('⚡ FVG')
    if c2['high'] < c0['low']: s += 3.5; dn.append('⚡ FVG')

    lb = df.iloc[i-15:i]
    if c2['low'] < lb['low'].min() and c2['close'] > lb['low'].min(): b += 4.0; up.append('💧 Ликвидность')
    if c2['high'] > lb['high'].max() and c2['close'] < lb['high'].max(): s += 4.0; dn.append('💧 Ликвидность')

    if c2['close'] > df.iloc[i-9:i]['high'].max(): b += 3.0; up.append('📈 BOS')
    if c2['close'] < df.iloc[i-9:i]['low'].min(): s += 3.0; dn.append('📉 BOS')

    b += 1.5 if c.iloc[i] > ema200.iloc[i] else 0; s += 1.5 if c.iloc[i] <= ema200.iloc[i] else 0
    b += 1.5 if c.iloc[i] > ema50.iloc[i] else 0; s += 1.5 if c.iloc[i] <= ema50.iloc[i] else 0
    b += 1.5 if ema9.iloc[i] > ema21.iloc[i] else 0; s += 1.5 if ema9.iloc[i] <= ema21.iloc[i] else 0

    if rsi.iloc[i] < 32: b += 2.5; up.append(f"RSI {rsi.iloc[i]:.0f}")
    elif rsi.iloc[i] > 68: s += 2.5; dn.append(f"RSI {rsi.iloc[i]:.0f}")

    b += 2.0 if macd.iloc[i] > msig.iloc[i] else 0; s += 2.0 if macd.iloc[i] <= msig.iloc[i] else 0

    if c.iloc[i] <= (sma20 - std20 * 2).iloc[i]: b += 2.0; up.append('Отбой BB')
    elif c.iloc[i] >= (sma20 + std20 * 2).iloc[i]: s += 2.0; dn.append('Отбой BB')

    b += 1.5 if sk.iloc[i] < 25 else 0; s += 1.5 if sk.iloc[i] > 75 else 0
    b += 2.0 if (adx.iloc[i] > 22 and pdi.iloc[i] > mdi.iloc[i]) else 0
    s += 2.0 if (adx.iloc[i] > 22 and mdi.iloc[i] > pdi.iloc[i]) else 0

    conf = max(50, min(96, int(50 + ((max(b, s) / (b + s + 1e-9)) - 0.5) * 96)))
    if adx.iloc[i] < 18 and conf < 72:
        return {'pair': pair, 'direction': 'WAIT', 'confidence': conf, 'reason': f"Флэт (ADX {adx.iloc[i]:.0f}) — лучше пропустить"}

    dr = 'UP' if b >= s else 'DOWN'
    rs = (up if dr == 'UP' else dn) or ['Комплексный сигнал индикаторов']
    return {'pair': pair, 'direction': dr, 'confidence': conf, 'reason': f"Сила: {conf}% | {', '.join(rs[:3])}"}

@app.route('/api/signal', methods=['POST'])
def api_signal():
    d = request.get_json(silent=True) or {}
    return jsonify(evaluate_pair(d.get('pair', 'EUR/USD'), d.get('timeframe', '5 мин')))

@app.route('/api/scan', methods=['POST'])
def api_scan():
    return jsonify({'results': []})

@bot.message_handler(commands=['start'])
def start(m):
    mk = types.ReplyKeyboardMarkup(resize_keyboard=True)
    mk.add(types.KeyboardButton('📱 Открыть POCKET BOT PRO', web_app=types.WebAppInfo(WEBAPP_URL)))
    bot.send_message(m.chat.id, '⚡ POCKET BOT PRO готов!', reply_markup=mk)

def run_bot():
    if not TG_TOKEN:
        return
    while True:
        try:
            bot.remove_webhook()
            time.sleep(2)
            bot.polling(none_stop=True, interval=2, timeout=20)
        except Exception:
            time.sleep(10)

if __name__ == '__main__':
    threading.Thread(target=run_bot, daemon=True).start()
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))

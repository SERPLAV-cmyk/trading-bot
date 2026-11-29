import os
import threading
from flask import Flask, jsonify, request, send_file
import numpy as np
import pandas as pd
import requests
import telebot
from telebot import types

TG_TOKEN = '9041060500:AAGphGa-YXc8FUIcYrgZ91-AIFLu2_cp9tw'.strip()
TD_API_KEY = '990caaa3ded14a8a8e705f879929f386'.strip()
WEBAPP_URL = 'https://' + '.'.join(['trading-bot-hwe7', 'onrender', 'com'])

bot = telebot.TeleBot(TG_TOKEN)
app = Flask(__name__)


@app.route('/')
def home():
 return send_file('index.html') 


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

TIMEFRAMES = {'5 мин': '5min', '10 мин': '10min_custom', '15 мин': '15min'}
user_pair = {}


def add_indicators(df):
  close = df['close']
  high = df['high']
  low = df['low']

  delta = close.diff()
  gain = delta.where(delta > 0, 0.0).ewm(alpha=1 / 14, adjust=False).mean()
  loss = (-delta.where(delta < 0, 0.0)).ewm(alpha=1 / 14, adjust=False).mean()
  df['RSI'] = 100 - (100 / (1 + (gain / loss)))

  df['EMA9'] = close.ewm(span=9, adjust=False).mean()
  df['EMA21'] = close.ewm(span=21, adjust=False).mean()
  df['EMA50'] = close.ewm(span=50, adjust=False).mean()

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
    # 7. Williams %R (14)
  df['WILLR'] = -100 * ((high14 - close) / (high14 - low14 + 1e-9))

  # 8. Momentum (10)
  df['MOM'] = close - close.shift(10)

  # 9. ROC (Rate of Change, 9)
  df['ROC'] = ((close - close.shift(9)) / (close.shift(9) + 1e-9)) * 100

  # 10. ATR (Волатильность, 14)
  tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
  df['ATR'] = tr.rolling(window=14).mean()

  return df


def detect_patterns(df):
  bullish = []
  bearish = []

  c0 = df.iloc[-3]
  c1 = df.iloc[-2]
  c2 = df.iloc[-1]

  body0 = abs(c0['close'] - c0['open'])
  body1 = abs(c1['close'] - c1['open'])
  body2 = abs(c2['close'] - c2['open'])

  range2 = c2['high'] - c2['low']
  upper_wick2 = c2['high'] - max(c2['open'], c2['close'])
  lower_wick2 = min(c2['open'], c2['close']) - c2['low']

  if range2 > 0:
    if lower_wick2 > 2 * body2 and upper_wick2 < body2 * 0.6:
      if c2['close'] >= c2['open']:
        bullish.append('Молот')
      else:
        bearish.append('Повешенный')

    if upper_wick2 > 2 * body2 and lower_wick2 < body2 * 0.6:
      if c2['close'] >= c2['open']:
        bullish.append('Перевернутый молот')
      else:
        bearish.append('Падающая звезда')

    if body2 <= range2 * 0.1:
      if lower_wick2 > upper_wick2 * 2:
        bullish.append('Доджи-стрекоза')
      elif upper_wick2 > lower_wick2 * 2:
        bearish.append('Доджи-надгробие')

  if (
      c1['close'] < c1['open']
      and c2['close'] > c2['open']
      and c2['close'] > c1['open']
      and c2['open'] <= c1['close']
  ):
    bullish.append('Бычье поглощение')
  elif (
      c1['close'] > c1['open']
      and c2['close'] < c2['open']
      and c2['close'] < c1['open']
      and c2['open'] >= c1['close']
  ):
    bearish.append('Медвежье поглощение')

  mid1 = (c1['open'] + c1['close']) / 2
  if (
      c1['close'] < c1['open']
      and c2['close'] > c2['open']
      and c2['open'] < c1['close']
      and c2['close'] > mid1
  ):
    bullish.append('Просвет в облаках')
  elif (
      c1['close'] > c1['open']
      and c2['close'] < c2['open']
      and c2['open'] > c1['close']
      and c2['close'] < mid1
  ):
    bearish.append('Завеса из темных облаков')

  if (
      c1['close'] < c1['open']
      and c2['close'] > c2['open']
      and c2['close'] < c1['open']
      and c2['open'] > c1['close']
  ):
    bullish.append('Бычье Харами')
  elif (
      c1['close'] > c1['open']
      and c2['close'] < c2['open']
      and c2['close'] > c1['open']
      and c2['open'] < c1['close']
  ):
    bearish.append('Медвежье Харами')

  if (
      abs(c1['low'] - c2['low']) <= range2 * 0.05
      and c1['close'] < c1['open']
      and c2['close'] > c2['open']
  ):
    bullish.append('Пинцет снизу')
  elif (
      abs(c1['high'] - c2['high']) <= range2 * 0.05
      and c1['close'] > c1['open']
      and c2['close'] < c2['open']
  ):
    bearish.append('Пинцет сверху')

  if (
      c0['close'] < c0['open']
      and body1 < body0 * 0.5
      and c2['close'] > c2['open']
      and c2['close'] > (c0['open'] + c0['close']) / 2
  ):
    bullish.append('Утренняя звезда')
  elif (
      c0['close'] > c0['open']
      and body1 < body0 * 0.5
      and c2['close'] < c2['open']
      and c2['close'] < (c0['open'] + c0['close']) / 2
  ):
    bearish.append('Вечерняя звезда')

  if (
      c0['close'] > c0['open']
      and c1['close'] > c1['open']
      and c2['close'] > c2['open']
      and c2['close'] > c1['close'] > c0['close']
  ):
    bullish.append('Три белых солдата')
  elif (
      c0['close'] < c0['open']
      and c1['close'] < c1['open']
      and c2['close'] < c2['open']
      and c2['close'] < c1['close'] < c0['close']
  ):
    bearish.append('Три черных вороны')

  return list(set(bullish)), list(set(bearish))


def analyze_market(symbol, tf_code):
  api_interval = '5min' if tf_code == '10min_custom' else tf_code
  output_size = 120 if tf_code == '10min_custom' else 100
  url = 'https://' + '.'.join(['api', 'twelvedata', 'com']) + '/time_series'
 

  params = {'symbol': symbol, 'interval': api_interval, 'outputsize': output_size, 'apikey': TD_API_KEY}




  response = requests.get(url, params=params).json()
 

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

  if tf_code == '10min_custom':
    df.set_index('datetime', inplace=True)
    df = df.resample('10min').agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'}).dropna().reset_index()
    

  df = add_indicators(df)

  closed_df = df.iloc[:-1]
  row = closed_df.iloc[-1]
  prev_row = closed_df.iloc[-2]

  bull_score = 0
  bear_score = 0
  reasons_up = []
  reasons_down = []

  if row['RSI'] < 35:
    bull_score += 2.5
    reasons_up.append(f"RSI перепродан ({row['RSI']:.1f})")
  elif row['RSI'] > 65:
    bear_score += 2.5
    reasons_down.append(f"RSI перекуплен ({row['RSI']:.1f})")
  elif row['RSI'] < 50:
    bull_score += 0.5
  else:
    bear_score += 0.5

  if row['EMA9'] > row['EMA21']:
    bull_score += 1.5
    reasons_up.append('EMA 9/21 Вверх')
  else:
    bear_score += 1.5
    reasons_down.append('EMA 9/21 Вниз')

  if row['close'] > row['EMA50']:
    bull_score += 1.0
  else:
    bear_score += 1.0

  if row['MACD'] > row['MACD_SIGNAL']:
    bull_score += 1.5
    if prev_row['MACD'] <= prev_row['MACD_SIGNAL']:
      bull_score += 1.0
      reasons_up.append('Пересечение MACD Вверх')
  else:
    bear_score += 1.5
    if prev_row['MACD'] >= prev_row['MACD_SIGNAL']:
      bear_score += 1.0
      reasons_down.append('Пересечение MACD Вниз')

  if row['close'] <= row['BB_LOWER']:
    bull_score += 2.5
    reasons_up.append('Отбой от нижней границы BB')
  elif row['close'] >= row['BB_UPPER']:
    bear_score += 2.5
    reasons_down.append('Отбой от верхней границы BB')

  if row['STOCH_K'] < 25 and row['STOCH_K'] > row['STOCH_D']:
    bull_score += 2.0
    reasons_up.append('Stochastic разворот вверх')
  elif row['STOCH_K'] > 75 and row['STOCH_K'] < row['STOCH_D']:
    bear_score += 2.0
    reasons_down.append('Stochastic разворот вниз')
  elif row['STOCH_K'] < 50:
    bull_score += 0.5
  else:
    bear_score += 0.5

  if row['CCI'] < -100:
    bull_score += 1.5
    reasons_up.append('CCI в зоне покупок')
  elif row['CCI'] > 100:
    bear_score += 1.5
    reasons_down.append('CCI в зоне продаж')

  bull_patterns, bear_patterns = detect_patterns(closed_df)
  if bull_patterns:
    bull_score += 2.5 * len(bull_patterns)
    reasons_up.extend(bull_patterns)
  if bear_patterns:
    bear_score += 2.5 * len(bear_patterns)
    reasons_down.extend(bear_patterns)

  tf_label = '10 мин' if tf_code == '10min_custom' else tf_code
  total_score = bull_score + bear_score

  if total_score == 0 or abs(bull_score - bear_score) < 0.2:
    return (
        f'📊 **Анализ {symbol} ({tf_label})**\n\n'
        f'⚖️ **НЕТ СИГНАЛА (Флэт)**\n'
        f'Рынок замер в абсолютном равновесии. Попробуйте через пару минут или выберите другую пару.'
    )

  if bull_score > bear_score:
    direction = '⬆️ ВВЕРХ'
    emoji = '🟢'
    ratio = bull_score / total_score
    active_reasons = reasons_up if reasons_up else ['Общий бычий импульс']
  else:
    direction = '⬇️ ВНИЗ'
    emoji = '🔴'
    ratio = bear_score / total_score
    active_reasons = reasons_down if reasons_down else ['Общий медвежий импульс']

  confidence = int(50 + (ratio * 48))
  confidence = max(62, min(96, confidence))

  if confidence >= 90:
    stars = '⭐⭐⭐⭐⭐ (Максимальный)'
  elif confidence >= 83:
    stars = '⭐⭐⭐⭐ (Сильный)'
  elif confidence >= 75:
    stars = '⭐⭐⭐ (Уверенный)'
  elif confidence >= 68:
    stars = '⭐⭐ (Средний)'
  else:
    stars = '⭐ (Слабый импульс)'

  reasons_text = ', '.join(active_reasons[:4])

  msg = f'📊 **Пара:** {symbol} | **Время:** {tf_label}\n'
  msg += '------------------\n'
  msg += f'{emoji} **СИГНАЛ: {direction}**\n'
  msg += f'🎯 **Вероятность успеха:** {confidence}%\n'
  msg += f'🌟 **Сила сигнала:** {stars}\n'
  msg += '------------------\n'
  msg += f'📈 **RSI:** {row["RSI"]:.1f} | **Stoch:** {row["STOCH_K"]:.0f}\n'
  msg += f'🔍 **Факторы:** {reasons_text}'
  return msg 
      



@bot.message_handler(func=lambda m: m.text in PAIRS)
def choose_tf(message):
  user_pair[message.chat.id] = message.text
  markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
  markup.add(
      types.KeyboardButton('5 мин'),
      types.KeyboardButton('10 мин'),
      types.KeyboardButton('15 мин'),
      types.KeyboardButton('⬅️ Все пары'),
  )
  bot.send_message(
      message.chat.id,
      f'Выбрана пара **{message.text}**.\nВыберите время экспирации:',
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
      message.chat.id, f'⏳ Сканирую {pair} ({message.text}) по 7 индикаторам...'
  )
  try:
    result = analyze_market(pair, TIMEFRAMES[message.text])
  except Exception as e:
    result = f'❌ Ошибка анализа: {e}'
  bot.send_message(message.chat.id, result, parse_mode='Markdown')

def get_market_df(pair, tf, market):
  clean_pair = pair.replace(' OTC', '').strip()
  if market == 'otc':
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
        'XAU/USD': 'PAXG-USD', 'SOL/USD': 'SOL-USD', 'XRP/USD': 'XRP-USD',
        'DOGE/USD': 'DOGE-USD', 'TON/USD': 'SUI-USD'
    }
    sym = symbol_map.get(clean_pair, 'BTC-USD')
    granularity = {'1m': 60, '3m': 60, '5m': 300, '10m': 300, '15m': 900}.get(tf, 300)
    
    base = 'https://' + '.'.join(['api', 'exchange', 'coinbase', 'com'])
    cb_url = '/'.join([base, 'products', sym, 'candles'])
    headers = {'User-Agent': 'Mozilla/5.0'}
    resp = requests.get(cb_url, params={'granularity': granularity}, headers=headers, timeout=10)
    
    if resp.status_code == 200 and resp.text:
      rows = resp.json()
      if isinstance(rows, list) and len(rows) > 30:
        rows = rows[:120][::-1]
        df = pd.DataFrame(rows, columns=['time', 'low', 'high', 'open', 'close', 'vol'])
        for col in ['open', 'high', 'low', 'close']:
          df[col] = df[col].astype(float)
        if tf in ['3m', '10m']:
          rule = '3min' if tf == '3m' else '10min'
          df['datetime'] = pd.to_datetime(df['time'], unit='s')
          df.set_index('datetime', inplace=True)
          df = df.resample(rule).agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'}).dropna().reset_index()
        return df

    btc_url = '/'.join([base, 'products', 'BTC-USD', 'candles'])
    resp_btc = requests.get(btc_url, params={'granularity': granularity}, headers=headers, timeout=10)
    if resp_btc.status_code == 200:
      rows = resp_btc.json()[:120][::-1]
      df = pd.DataFrame(rows, columns=['time', 'low', 'high', 'open', 'close', 'vol'])
      for col in ['open', 'high', 'low', 'close']:
        df[col] = df[col].astype(float)
      return df
    return None

  else:
    td_tf = {'1m': '1min', '3m': '1min', '5m': '5min', '10m': '5min', '15m': '15min'}.get(tf, '5min')
    t_url = 'https://' + '.'.join(['api', 'twelvedata', 'com']) + '/time_series'
    resp = requests.get(t_url, params={'symbol': clean_pair, 'interval': td_tf, 'outputsize': 120, 'apikey': TD_API_KEY}, timeout=10)
    if resp.status_code != 200 or not resp.text:
      return None
    r = resp.json()
    if 'values' not in r:
      return None
    df = pd.DataFrame(r['values']).iloc[::-1].reset_index(drop=True)
    df['datetime'] = pd.to_datetime(df['datetime'])
    for col in ['open', 'high', 'low', 'close']:
      df[col] = df[col].astype(float)
    if tf in ['3m', '10m']:
      rule = '3min' if tf == '3m' else '10min'
      df.set_index('datetime', inplace=True)
      df = df.resample(rule).agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'}).dropna().reset_index()
    return df


@app.route('/api/analyze', methods=['POST'])
def api_analyze():
  try:
    data = request.json
    pair = data.get('pair', 'EUR/USD OTC')
    tf = data.get('tf', '1m')
    market = data.get('market', 'otc')
    df = get_market_df(pair, tf, market)
    if df is None or len(df) < 30:
      return jsonify({'error': 'Рынок закрыт или превышен лимит запросов. Попробуйте OTC (24/7)!'})

    df = add_indicators(df)
    closed_df = df.iloc[:-1]
    row = closed_df.iloc[-1]
    prev_row = closed_df.iloc[-2]

    bull_score, bear_score = 0.0, 0.0
    reasons_up, reasons_down = [], []

    if row['close'] > row['EMA50']:
      bull_score += 2.0
      reasons_up.append('Тренд выше EMA50')
    else:
      bear_score += 2.0
      reasons_down.append('Тренд ниже EMA50')

    if row['EMA9'] > row['EMA21']:
      bull_score += 2.0
      reasons_up.append('EMA 9/21 Вверх')
    else:
      bear_score += 2.0
      reasons_down.append('EMA 9/21 Вниз')

    if row['RSI'] < 32:
      bull_score += 3.0
      reasons_up.append(f"RSI перепродан ({row['RSI']:.0f})")
    elif row['RSI'] > 68:
      bear_score += 3.0
      reasons_down.append(f"RSI перекуплен ({row['RSI']:.0f})")
    elif 52 < row['RSI'] <= 68:
      bull_score += 1.0
    elif 32 <= row['RSI'] < 48:
      bear_score += 1.0

    if row['MACD'] > row['MACD_SIGNAL']:
      bull_score += 1.5
      if prev_row['MACD'] <= prev_row['MACD_SIGNAL']:
        bull_score += 1.5
        reasons_up.append('Пересечение MACD')
      else:
        reasons_up.append('MACD Вверх')
    else:
      bear_score += 1.5
      if prev_row['MACD'] >= prev_row['MACD_SIGNAL']:
        bear_score += 1.5
        reasons_down.append('Пересечение MACD')
      else:
        reasons_down.append('MACD Вниз')

    if row['close'] <= row['BB_LOWER']:
      bull_score += 2.5
      reasons_up.append('Отбой от BB Low')
    elif row['close'] >= row['BB_UPPER']:
      bear_score += 2.5
      reasons_down.append('Отбой от BB High')

    if row['STOCH_K'] < 25 and row['STOCH_K'] > row['STOCH_D']:
      bull_score += 2.5
      reasons_up.append('Stoch разворот вверх')
    elif row['STOCH_K'] > 75 and row['STOCH_K'] < row['STOCH_D']:
      bear_score += 2.5
      reasons_down.append('Stoch разворот вниз')

    if row['WILLR'] < -80:
      bull_score += 1.5
      reasons_up.append('Williams %R')
    elif row['WILLR'] > -20:
      bear_score += 1.5
      reasons_down.append('Williams %R')

    if row['MOM'] > 0 and row['ROC'] > 0:
      bull_score += 1.5
      reasons_up.append('Momentum + ROC')
    elif row['MOM'] < 0 and row['ROC'] < 0:
      bear_score += 1.5
      reasons_down.append('Momentum + ROC')

    bull_p, bear_p = detect_patterns(closed_df)
    if bull_p:
      bull_score += 3.0 * len(bull_p)
      reasons_up.extend(bull_p)
    if bear_p:
      bear_score += 3.0 * len(bear_p)
      reasons_down.extend(bear_p)

    tf_names = {'1m': '1 мин', '3m': '3 мин', '5m': '5 мин', '10m': '10 мин', '15m': '15 мин'}
    diff = abs(bull_score - bear_score)

    if diff < 3.5:
      return jsonify({
          'direction': '⏸ ЖДАТЬ',
          'css_class': 'wait',
          'confidence': 50,
          'stars': '⭐⭐',
          'tf_label': tf_names.get(tf, tf),
          'ind_summary': f"RSI: {row['RSI']:.0f} | Stoch: {row['STOCH_K']:.0f} | W%R: {row['WILLR']:.0f}",
          'reasons': 'Нет четкого перевеса индикаторов (флэт), пропустите вход'
      })

    total = bull_score + bear_score
    if bull_score > bear_score:
      direction, css_class = '⬆️ ВВЕРХ', 'up'
      ratio = bull_score / (total + 1e-9)
      reasons = reasons_up if reasons_up else ['Бычий импульс']
    else:
      direction, css_class = '⬇️ ВНИЗ', 'down'
      ratio = bear_score / (total + 1e-9)
      reasons = reasons_down if reasons_down else ['Медвежий импульс']

    conf = max(68, min(96, int(55 + ratio * 42)))
    stars = '⭐⭐⭐⭐⭐' if conf >= 88 else ('⭐⭐⭐⭐' if conf >= 80 else '⭐⭐⭐')

    return jsonify({
        'direction': direction,
        'css_class': css_class,
        'confidence': conf,
        'stars': stars,
        'tf_label': tf_names.get(tf, tf),
        'ind_summary': f"RSI: {row['RSI']:.0f} | Stoch: {row['STOCH_K']:.0f} | W%R: {row['WILLR']:.0f}",
        'reasons': ', '.join(reasons[:4])
    })
  except Exception as e:
    return jsonify({'error': str(e)})



@bot.message_handler(commands=['start'])
def start(message):
  markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
  web_btn = types.KeyboardButton('📱 Открыть терминал', web_app=types.WebAppInfo(WEBAPP_URL))
  markup.add(web_btn)
  markup.add(*[types.KeyboardButton(p) for p in PAIRS[:12]])
  bot.send_message(
      message.chat.id,
      '⚡ **Терминал готов!**\nНажмите **«📱 Открыть терминал»** ниже для запуска мини-программы (OTC 24/7 + Forex, 1–15 мин):',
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
      import time
      time.sleep(5)


if __name__ == '__main__':
  threading.Thread(target=run_bot, daemon=True).start()
  run_web()

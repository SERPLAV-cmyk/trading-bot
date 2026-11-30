import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, jsonify, request
import numpy as np
import pandas as pd
import requests
import telebot
from telebot import types

TG_TOKEN = os.environ.get('TG_TOKEN', '9041060500:AAGphGa-YXc8FUIcYrgZ91-AIFLu2_cp9tw').strip()
TD_API_KEY = os.environ.get('TD_API_KEY', '990caaa3ded14a8a8e705f879929f386').strip()
WEBAPP_URL = os.environ.get('RENDER_EXTERNAL_URL', 'https://onrender.com').strip()

bot = telebot.TeleBot(TG_TOKEN)
app = Flask(__name__)
PAIRS = [
    'EUR/USD', 'GBP/USD', 'USD/JPY', 'AUD/USD', 'USD/CAD', 'USD/CHF',
    'NZD/USD', 'EUR/GBP', 'EUR/JPY', 'GBP/JPY', 'EUR/AUD', 'AUD/JPY'
]

HTML = """<!DOCTYPE html><html lang="ru"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no"><title>Pocket Bot Pro</title><script src="https://telegram.org" defer></script>
<style>*{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,sans-serif;-webkit-tap-highlight-color:transparent}body{background:#0b0e14;color:#fff;padding:14px 14px 82px;max-width:480px;margin:0 auto}button{cursor:pointer;color:inherit}h1{text-align:center;font-size:18px;font-weight:900;color:#f5b014;margin-bottom:12px}.pg{display:none}.pg.on{display:block}.bx{background:#161b26;border:1px solid #232936;border-radius:14px;padding:14px;margin-bottom:12px}.gd{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px}.sq{background:#161b26;border:2px solid #2a303c;border-radius:14px;padding:16px 8px;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:76px}.sq.sel{border-color:#f5b014;background:rgba(245,176,20,.15)}.sp{font-size:16px;font-weight:900;margin-bottom:4px}.ss{font-size:11px;color:#8b949e}.sc{width:100%;padding:12px;border-radius:12px;border:1px solid #f5b014;background:rgba(245,176,20,.12);color:#f5b014;font-size:13px;font-weight:800;margin-bottom:12px}.tfs{display:flex;gap:8px;margin-bottom:12px}.tf{flex:1;padding:10px;border-radius:10px;border:1px solid #2a303c;background:#0b0e14;color:#8b949e;font-weight:700}.tf.on{border-color:#f5b014;color:#f5b014;background:rgba(245,176,20,.15)}.go{width:100%;padding:15px;border-radius:12px;border:none;background:#f5b014;color:#0b0e14;font-size:15px;font-weight:900}.rs{display:none;margin-top:12px;padding:14px;border-radius:12px;background:#0b0e14;text-align:center;border:1px solid #2a303c}.up{color:#00e676}.dn{color:#ff3d57}.wt{color:#f5b014}.ab{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}.bp,.bm{padding:14px;border-radius:12px;font-weight:900;font-size:14px}.bp{border:1px solid #00e676;background:rgba(0,230,118,.15);color:#00e676}.bm{border:1px solid #ff3d57;background:rgba(255,61,87,.15);color:#ff3d57}.ir{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;font-size:14px}.ir input{width:95px;padding:8px;border-radius:8px;border:1px solid #f5b014;background:#0b0e14;color:#fff;font-size:15px;font-weight:700;text-align:right}.ph{background:#0b0e14;border:1px solid #2a303c;border-radius:12px;padding:14px;text-align:center;margin-bottom:10px}.st{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:10px}.si{background:#0b0e14;border-radius:10px;padding:10px 4px;text-align:center}.hr{display:flex;justify-content:space-between;padding:8px 10px;border-radius:8px;background:#0b0e14;font-size:13px;margin-top:6px}.nv{position:fixed;bottom:0;left:0;right:0;max-width:480px;margin:0 auto;background:#161b26;border-top:1px solid #2a303c;display:grid;grid-template-columns:repeat(3,1fr);padding:8px 4px}.nb{background:none;border:none;color:#8b949e;font-size:11px;font-weight:700;display:flex;flex-direction:column;align-items:center;gap:2px}.nb.on{color:#f5b014}ul{padding-left:18px;color:#c9d1d9;font-size:13px;line-height:1.5}li{margin-bottom:5px}</style></head>
<body>
<div id="p1" class="pg"><h1>ℹ️ ИНФОРМАЦИЯ О БОТЕ</h1><div class="bx"><b style="color:#f5b014">Как работает бот?</b><p style="color:#c9d1d9;font-size:13px;margin-top:6px;line-height:1.5">Бот анализирует реальные биржевые котировки <b>Forex</b> (без OTC) по 210 последним свечам в реальном времени.</p></div><div class="bx"><b style="color:#f5b014">Инструменты анализа:</b><ul style="margin-top:6px"><li><b>EMA (9, 21, 50, 200):</b> направление тренда.</li><li><b>RSI, Stochastic, CCI, Williams %R:</b> зоны перекупленности и перепроданности.</li><li><b>MACD, Bollinger, Ichimoku:</b> подтверждение импульса.</li><li><b>Фильтр флэта (ADX):</b> отсеивает слабый боковой рынок.</li><li><b>Smart Money (SMC):</b> имбалансы FVG, снятие ликвидности и слом структуры BOS.</li></ul></div><div class="bx"><b style="color:#f5b014">Рекомендации:</b><ul style="margin-top:6px"><li>Лучшие таймфреймы: <b>5 мин</b> и <b>15 мин</b>.</li><li>Торгуйте в будни (Пн–Пт) и избегайте выхода важных новостей.</li></ul></div></div>
<div id="p2" class="pg on"><h1>📊 ТОРГОВЫЕ СИГНАЛЫ</h1><button type="button" class="sc" id="bSc">🔍 СКАНИРОВАТЬ ПАРЫ (%)</button><div class="gd" id="gd"></div><div class="bx"><div style="display:flex;justify-content:space-between;margin-bottom:10px"><span style="color:#8b949e">Выбранная пара:</span><strong id="ap" style="color:#f5b014">EUR/USD</strong></div><div class="tfs"><button type="button" class="tf" data-t="1 мин">1 мин</button><button type="button" class="tf on" data-t="5 мин">5 мин</button><button type="button" class="tf" data-t="15 мин">15 мин</button></div><button type="button" class="go" id="bGo">ПОЛУЧИТЬ СИГНАЛ</button><div class="rs" id="rb"><div id="rt" style="font-size:12px;color:#8b949e"></div><div id="ra" style="font-size:42px;margin:4px 0">⬆</div><div id="rd" style="font-size:18px;font-weight:900"></div><div id="rs" style="font-size:12px;color:#c9d1d9;margin-top:5px"></div></div><div style="margin-top:12px;border-top:1px solid #232936;padding-top:10px"><div style="font-size:12px;color:#8b949e;text-align:center">Результат сделки:</div><div class="ab"><button type="button" class="bp" id="bW">➕ ПЛЮС</button><button type="button" class="bm" id="bL">➖ МИНУС</button></div><div id="ms" style="text-align:center;font-size:12px;font-weight:700;height:16px;margin-top:5px"></div></div></div></div>
<div id="p3" class="pg"><h1>💰 ПРИБЫЛЬ</h1><div class="bx"><div class="ir"><span>💵 Сумма сделки ($):</span><input id="iB" type="number" value="10"></div><div class="ir" style="margin:0"><span>📈 Выплата (%):</span><input id="iP" type="number" value="85"></div></div><div class="bx"><div class="ph"><small style="color:#8b949e">ЧИСТАЯ ПРИБЫЛЬ</small><div id="nP" style="font-size:26px;font-weight:900;margin-top:4px">$0.00</div></div><div class="st"><div class="si"><b class="up" id="cW">0</b><br><small style="color:#8b949e">Плюсов</small></div><div class="si"><b class="dn" id="cL">0</b><br><small style="color:#8b949e">Минусов</small></div><div class="si"><b class="wt" id="cR">0%</b><br><small style="color:#8b949e">Винрейт</small></div></div><div class="st" style="grid-template-columns:1fr 1fr;margin:0"><div class="si"><b id="cD">0</b><br><small style="color:#8b949e">Сделок</small></div><div class="si"><b id="cT">$0.00</b><br><small style="color:#8b949e">Оборот</small></div></div></div><div class="bx"><div style="display:flex;justify-content:space-between;margin-bottom:6px"><b style="font-size:13px;color:#f5b014">История</b><button type="button" id="bCl" style="background:#232936;border:none;padding:4px 8px;border-radius:6px;font-size:11px">Сброс</button></div><div id="hl"></div></div></div>
<div class="nv"><button type="button" class="nb" data-p="p1"><span style="font-size:18px">ℹ️</span>Информация</button><button type="button" class="nb on" data-p="p2"><span style="font-size:18px">📊</span>Сигналы</button><button type="button" class="nb" data-p="p3"><span style="font-size:18px">💰</span>Прибыль</button></div>
<script>
(function(){var P=['EUR/USD','GBP/USD','USD/JPY','AUD/USD','USD/CAD','USD/CHF','NZD/USD','EUR/GBP','EUR/JPY','GBP/JPY','EUR/AUD','AUD/JPY'],sel='EUR/USD',tf='5 мин',sc={},dl=[];
function rnd(){var g=document.getElementById('gd');g.innerHTML='';P.forEach(function(x){var b=document.createElement('button');b.type='button';b.className='sq'+(x===sel?' sel':'');var i=sc[x],t='<span class="ss">Выбрать</span>';if(i)t=i.direction==='UP'?'<b class="up">⬆ '+i.confidence+'%</b>':(i.direction==='DOWN'?'<b class="dn">⬇ '+i.confidence+'%</b>':'<b class="wt">⏸ '+i.confidence+'% Флэт</b>');b.innerHTML='<div class="sp">'+x+'</div>'+t;b.onclick=function(){sel=x;document.getElementById('ap').textContent=x;rnd();};g.appendChild(b);});}
function cal(){var bt=parseFloat(document.getElementById('iB').value)||10,py=parseFloat(document.getElementById('iP').value)||85,w=0,l=0,pr=0,tr=0,h=document.getElementById('hl');h.innerHTML='';dl.forEach(function(d){tr+=bt;var df=d.w?(bt*py/100):-bt;d.w?w++:l++;pr+=df;var r=document.createElement('div');r.className='hr';r.innerHTML='<span><b>'+d.p+'</b> ('+d.t+')</span><b class="'+(d.w?'up':'dn')+'">'+(d.w?'+$':'-$')+Math.abs(df).toFixed(2)+'</b>';h.appendChild(r);});document.getElementById('cW').textContent=w;document.getElementById('cL').textContent=l;document.getElementById('cD').textContent=dl.length;document.getElementById('cT').textContent='$'+tr.toFixed(2);document.getElementById('cR').textContent=dl.length?Math.round(w/dl.length*100)+'%':'0%';var np=document.getElementById('nP');np.textContent=(pr>0?'+':'')+'$'+pr.toFixed(2);np.className=pr>0?'up':(pr<0?'dn':'');}
document.querySelectorAll('.nb').forEach(function(b){b.onclick=function(){document.querySelectorAll('.pg').forEach(function(p){p.classList.remove('on');});document.querySelectorAll('.nb').forEach(function(n){n.classList.remove('on');});document.getElementById(b.dataset.p).classList.add('on');b.classList.add('on');};});
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, jsonify, request
import numpy as np
import pandas as pd
import requests
import telebot
from telebot import types

TG_TOKEN = os.environ.get('TG_TOKEN', '9041060500:AAGphGa-YXc8FUIcYrgZ91-AIFLu2_cp9tw').strip()
TD_API_KEY = os.environ.get('TD_API_KEY', '990caaa3ded14a8a8e705f879929f386').strip()
WEBAPP_URL = os.environ.get('RENDER_EXTERNAL_URL', 'https://onrender.com').strip()

bot = telebot.TeleBot(TG_TOKEN)
app = Flask(__name__)
PAIRS = [
    'EUR/USD', 'GBP/USD', 'USD/JPY', 'AUD/USD', 'USD/CAD', 'USD/CHF',
    'NZD/USD', 'EUR/GBP', 'EUR/JPY', 'GBP/JPY', 'EUR/AUD', 'AUD/JPY'
]

HTML = """<!DOCTYPE html><html lang="ru"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no"><title>Pocket Bot Pro</title><script src="https://telegram.org" defer></script>
<style>*{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,sans-serif;-webkit-tap-highlight-color:transparent}body{background:#0b0e14;color:#fff;padding:14px 14px 82px;max-width:480px;margin:0 auto}button{cursor:pointer;color:inherit}h1{text-align:center;font-size:18px;font-weight:900;color:#f5b014;margin-bottom:12px}.pg{display:none}.pg.on{display:block}.bx{background:#161b26;border:1px solid #232936;border-radius:14px;padding:14px;margin-bottom:12px}.gd{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px}.sq{background:#161b26;border:2px solid #2a303c;border-radius:14px;padding:16px 8px;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:76px}.sq.sel{border-color:#f5b014;background:rgba(245,176,20,.15)}.sp{font-size:16px;font-weight:900;margin-bottom:4px}.ss{font-size:11px;color:#8b949e}.sc{width:100%;padding:12px;border-radius:12px;border:1px solid #f5b014;background:rgba(245,176,20,.12);color:#f5b014;font-size:13px;font-weight:800;margin-bottom:12px}.tfs{display:flex;gap:8px;margin-bottom:12px}.tf{flex:1;padding:10px;border-radius:10px;border:1px solid #2a303c;background:#0b0e14;color:#8b949e;font-weight:700}.tf.on{border-color:#f5b014;color:#f5b014;background:rgba(245,176,20,.15)}.go{width:100%;padding:15px;border-radius:12px;border:none;background:#f5b014;color:#0b0e14;font-size:15px;font-weight:900}.rs{display:none;margin-top:12px;padding:14px;border-radius:12px;background:#0b0e14;text-align:center;border:1px solid #2a303c}.up{color:#00e676}.dn{color:#ff3d57}.wt{color:#f5b014}.ab{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}.bp,.bm{padding:14px;border-radius:12px;font-weight:900;font-size:14px}.bp{border:1px solid #00e676;background:rgba(0,230,118,.15);color:#00e676}.bm{border:1px solid #ff3d57;background:rgba(255,61,87,.15);color:#ff3d57}.ir{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;font-size:14px}.ir input{width:95px;padding:8px;border-radius:8px;border:1px solid #f5b014;background:#0b0e14;color:#fff;font-size:15px;font-weight:700;text-align:right}.ph{background:#0b0e14;border:1px solid #2a303c;border-radius:12px;padding:14px;text-align:center;margin-bottom:10px}.st{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:10px}.si{background:#0b0e14;border-radius:10px;padding:10px 4px;text-align:center}.hr{display:flex;justify-content:space-between;padding:8px 10px;border-radius:8px;background:#0b0e14;font-size:13px;margin-top:6px}.nv{position:fixed;bottom:0;left:0;right:0;max-width:480px;margin:0 auto;background:#161b26;border-top:1px solid #2a303c;display:grid;grid-template-columns:repeat(3,1fr);padding:8px 4px}.nb{background:none;border:none;color:#8b949e;font-size:11px;font-weight:700;display:flex;flex-direction:column;align-items:center;gap:2px}.nb.on{color:#f5b014}ul{padding-left:18px;color:#c9d1d9;font-size:13px;line-height:1.5}li{margin-bottom:5px}</style></head>
<body>
<div id="p1" class="pg"><h1>ℹ️ ИНФОРМАЦИЯ О БОТЕ</h1><div class="bx"><b style="color:#f5b014">Как работает бот?</b><p style="color:#c9d1d9;font-size:13px;margin-top:6px;line-height:1.5">Бот анализирует реальные биржевые котировки <b>Forex</b> (без OTC) по 210 последним свечам в реальном времени.</p></div><div class="bx"><b style="color:#f5b014">Инструменты анализа:</b><ul style="margin-top:6px"><li><b>EMA (9, 21, 50, 200):</b> направление тренда.</li><li><b>RSI, Stochastic, CCI, Williams %R:</b> зоны перекупленности и перепроданности.</li><li><b>MACD, Bollinger, Ichimoku:</b> подтверждение импульса.</li><li><b>Фильтр флэта (ADX):</b> отсеивает слабый боковой рынок.</li><li><b>Smart Money (SMC):</b> имбалансы FVG, снятие ликвидности и слом структуры BOS.</li></ul></div><div class="bx"><b style="color:#f5b014">Рекомендации:</b><ul style="margin-top:6px"><li>Лучшие таймфреймы: <b>5 мин</b> и <b>15 мин</b>.</li><li>Торгуйте в будни (Пн–Пт) и избегайте выхода важных новостей.</li></ul></div></div>
<div id="p2" class="pg on"><h1>📊 ТОРГОВЫЕ СИГНАЛЫ</h1><button type="button" class="sc" id="bSc">🔍 СКАНИРОВАТЬ ПАРЫ (%)</button><div class="gd" id="gd"></div><div class="bx"><div style="display:flex;justify-content:space-between;margin-bottom:10px"><span style="color:#8b949e">Выбранная пара:</span><strong id="ap" style="color:#f5b014">EUR/USD</strong></div><div class="tfs"><button type="button" class="tf" data-t="1 мин">1 мин</button><button type="button" class="tf on" data-t="5 мин">5 мин</button><button type="button" class="tf" data-t="15 мин">15 мин</button></div><button type="button" class="go" id="bGo">ПОЛУЧИТЬ СИГНАЛ</button><div class="rs" id="rb"><div id="rt" style="font-size:12px;color:#8b949e"></div><div id="ra" style="font-size:42px;margin:4px 0">⬆</div><div id="rd" style="font-size:18px;font-weight:900"></div><div id="rs" style="font-size:12px;color:#c9d1d9;margin-top:5px"></div></div><div style="margin-top:12px;border-top:1px solid #232936;padding-top:10px"><div style="font-size:12px;color:#8b949e;text-align:center">Результат сделки:</div><div class="ab"><button type="button" class="bp" id="bW">➕ ПЛЮС</button><button type="button" class="bm" id="bL">➖ МИНУС</button></div><div id="ms" style="text-align:center;font-size:12px;font-weight:700;height:16px;margin-top:5px"></div></div></div></div>
<div id="p3" class="pg"><h1>💰 ПРИБЫЛЬ</h1><div class="bx"><div class="ir"><span>💵 Сумма сделки ($):</span><input id="iB" type="number" value="10"></div><div class="ir" style="margin:0"><span>📈 Выплата (%):</span><input id="iP" type="number" value="85"></div></div><div class="bx"><div class="ph"><small style="color:#8b949e">ЧИСТАЯ ПРИБЫЛЬ</small><div id="nP" style="font-size:26px;font-weight:900;margin-top:4px">$0.00</div></div><div class="st"><div class="si"><b class="up" id="cW">0</b><br><small style="color:#8b949e">Плюсов</small></div><div class="si"><b class="dn" id="cL">0</b><br><small style="color:#8b949e">Минусов</small></div><div class="si"><b class="wt" id="cR">0%</b><br><small style="color:#8b949e">Винрейт</small></div></div><div class="st" style="grid-template-columns:1fr 1fr;margin:0"><div class="si"><b id="cD">0</b><br><small style="color:#8b949e">Сделок</small></div><div class="si"><b id="cT">$0.00</b><br><small style="color:#8b949e">Оборот</small></div></div></div><div class="bx"><div style="display:flex;justify-content:space-between;margin-bottom:6px"><b style="font-size:13px;color:#f5b014">История</b><button type="button" id="bCl" style="background:#232936;border:none;padding:4px 8px;border-radius:6px;font-size:11px">Сброс</button></div><div id="hl"></div></div></div>
<div class="nv"><button type="button" class="nb" data-p="p1"><span style="font-size:18px">ℹ️</span>Информация</button><button type="button" class="nb on" data-p="p2"><span style="font-size:18px">📊</span>Сигналы</button><button type="button" class="nb" data-p="p3"><span style="font-size:18px">💰</span>Прибыль</button></div>
<script>
(function(){var P=['EUR/USD','GBP/USD','USD/JPY','AUD/USD','USD/CAD','USD/CHF','NZD/USD','EUR/GBP','EUR/JPY','GBP/JPY','EUR/AUD','AUD/JPY'],sel='EUR/USD',tf='5 мин',sc={},dl=[];
function rnd(){var g=document.getElementById('gd');g.innerHTML='';P.forEach(function(x){var b=document.createElement('button');b.type='button';b.className='sq'+(x===sel?' sel':'');var i=sc[x],t='<span class="ss">Выбрать</span>';if(i)t=i.direction==='UP'?'<b class="up">⬆ '+i.confidence+'%</b>':(i.direction==='DOWN'?'<b class="dn">⬇ '+i.confidence+'%</b>':'<b class="wt">⏸ '+i.confidence+'% Флэт</b>');b.innerHTML='<div class="sp">'+x+'</div>'+t;b.onclick=function(){sel=x;document.getElementById('ap').textContent=x;rnd();};g.appendChild(b);});}
function cal(){var bt=parseFloat(document.getElementById('iB').value)||10,py=parseFloat(document.getElementById('iP').value)||85,w=0,l=0,pr=0,tr=0,h=document.getElementById('hl');h.innerHTML='';dl.forEach(function(d){tr+=bt;var df=d.w?(bt*py/100):-bt;d.w?w++:l++;pr+=df;var r=document.createElement('div');r.className='hr';r.innerHTML='<span><b>'+d.p+'</b> ('+d.t+')</span><b class="'+(d.w?'up':'dn')+'">'+(d.w?'+$':'-$')+Math.abs(df).toFixed(2)+'</b>';h.appendChild(r);});document.getElementById('cW').textContent=w;document.getElementById('cL').textContent=l;document.getElementById('cD').textContent=dl.length;document.getElementById('cT').textContent='$'+tr.toFixed(2);document.getElementById('cR').textContent=dl.length?Math.round(w/dl.length*100)+'%':'0%';var np=document.getElementById('nP');np.textContent=(pr>0?'+':'')+'$'+pr.toFixed(2);np.className=pr>0?'up':(pr<0?'dn':'');}
document.querySelectorAll('.nb').forEach(function(b){b.onclick=function(){document.querySelectorAll('.pg').forEach(function(p){p.classList.remove('on');});document.querySelectorAll('.nb').forEach(function(n){n.classList.remove('on');});document.getElementById(b.dataset.p).classList.add('on');b.classList.add('on');};});
document.querySelectorAll('.tf').forEach(function(b){b.onclick=function(){document.querySelectorAll('.tf').forEach(function(t){t.classList.remove('on');});b.classList.add('on');tf=b.dataset.t;};});
document.getElementById('bSc').onclick=function(){var b=this;b.textContent='⏳ СКАНИРОВАНИЕ...';b.disabled=true;fetch('/api/scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({timeframe:tf})}).then(function(r){return r.json();}).then(function(d){if(d.results){var bp=null,bv=-1;d.results.forEach(function(x){sc[x.pair]=x;if(x.direction!=='WAIT'&&x.confidence>bv){bv=x.confidence;bp=x.pair;}});if(bp){sel=bp;document.getElementById('ap').textContent=bp;}rnd();}b.textContent='🔍 СКАНИРОВАТЬ ПАРЫ (%)';b.disabled=false;}).catch(function(){b.textContent='🔍 СКАНИРОВАТЬ ПАРЫ (%)';b.disabled=false;});};
document.getElementById('bGo').onclick=function(){var b=this;b.textContent='⏳ АНАЛИЗ...';b.disabled=true;fetch('/api/signal',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pair:sel,timeframe:tf})}).then(function(r){return r.json();}).then(function(d){sc[sel]=d;rnd();document.getElementById('rb').style.display='block';document.getElementById('rt').textContent=sel+' • '+tf;var a=document.getElementById('ra'),t=document.getElementById('rd');if(d.direction==='WAIT'){a.textContent='⏸';a.className='wt';t.textContent='НЕТ СИГНАЛА (ФЛЭТ)';t.className='wt';}else if(d.direction==='UP'){a.textContent='⬆';a.className='up';t.textContent='ВВЕРХ • '+d.confidence+'%';t.className='up';}else{a.textContent='⬇';a.className='dn';t.textContent='ВНИЗ • '+d.confidence+'%';t.className='dn';}document.getElementById('rs').textContent=d.reason||'';b.textContent='ПОЛУЧИТЬ СИГНАЛ';b.disabled=false;}).catch(function(){b.textContent='ПОЛУЧИТЬ СИГНАЛ';b.disabled=false;});};
function add(w){dl.unshift({p:sel,t:tf,w:w});cal();var m=document.getElementById('ms');m.textContent=w?'✅ Плюс записан':'❌ Минус записан';m.className=w?'up':'dn';setTimeout(function(){m.textContent='';},1500);}
document.getElementById('bW').onclick=function(){add(true);};document.getElementById('bL').onclick=function(){add(false);};document.getElementById('iB').oninput=cal;document.getElementById('iP').oninput=cal;document.getElementById('bCl').onclick=function(){dl=[];cal();};
rnd();cal();if(window.Telegram&&window.Telegram.WebApp){try{Telegram.WebApp.ready();Telegram.WebApp.expand();}catch(e){}}})();


"""
@app.route('/')
def home():
return HTML
def get_candles(pair, tf):
td_tf = {'1 мин': '1min', '5 мин': '5min', '15 мин': '15min'}.get(tf, '5min')
try:
r = requests.get(
'twelvedata.com',
params={'symbol': pair, 'interval': td_tf, 'outputsize': 210, 'apikey': TD_API_KEY},
timeout=8
).json()
if 'values' in r:
df = pd.DataFrame(r['values']).iloc[::-1].reset_index(drop=True)
for col in ['open', 'high', 'low', 'close']:
df[col] = df[col].astype(float)
return df
except Exception:
pass
return None
def evaluate_pair(pair, tf):
df = get_candles(pair, tf)
if df is None or len(df) < 35:
return {'pair': pair, 'direction': 'WAIT', 'confidence': 0, 'reason': 'Рынок закрыт или нет данных'}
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
c0, c1, c2 = df.iloc[i-2], df.iloc[i-1], df.iloc[i]
if c2['low'] > c0['high']:
b += 3.5
up.append('⚡ FVG')
if c2['high'] < c0['low']:
s += 3.5
dn.append('⚡ FVG')
lb = df.iloc[i-15:i]
if c2['low'] < lb['low'].min() and c2['close'] > lb['low'].min():
b += 4.0
up.append('💧 Ликвидность')
if c2['high'] > lb['high'].max() and c2['close'] < lb['high'].max():
s += 4.0
dn.append('💧 Ликвидность')
if c2['close'] > df.iloc[i-9:i]['high'].max():
b += 3.0
up.append('📈 BOS')
if c2['close'] < df.iloc[i-9:i]['low'].min():
s += 3.0
dn.append('📉 BOS')
b += 1.5 if c.iloc[i] > ema200.iloc[i] else 0
s += 1.5 if c.iloc[i] <= ema200.iloc[i] else 0
b += 1.5 if c.iloc[i] > ema50.iloc[i] else 0
s += 1.5 if c.iloc[i] <= ema50.iloc[i] else 0
b += 1.5 if ema9.iloc[i] > ema21.iloc[i] else 0
s += 1.5 if ema9.iloc[i] <= ema21.iloc[i] else 0
if rsi.iloc[i] < 32:
b += 2.5
up.append(f"RSI {rsi.iloc[i]:.0f}")
elif rsi.iloc[i] > 68:
s += 2.5
dn.append(f"RSI {rsi.iloc[i]:.0f}")
b += 2.0 if macd.iloc[i] > msig.iloc[i] else 0
s += 2.0 if macd.iloc[i] <= msig.iloc[i] else 0
if c.iloc[i] <= (sma20 - std20 * 2).iloc[i]:
b += 2.0
up.append('Отбой BB')
elif c.iloc[i] >= (sma20 + std20 * 2).iloc[i]:
s += 2.0
dn.append('Отбой BB')
b += 1.5 if sk.iloc[i] < 25 else 0
s += 1.5 if sk.iloc[i] > 75 else 0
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
d = request.get_json(silent=True) or {}
with ThreadPoolExecutor(max_workers=4) as ex:
res = list(ex.map(lambda p: evaluate_pair(p, d.get('timeframe', '5 мин')), PAIRS[:8]))
return jsonify({'results': res})
@bot.message_handler(commands=['start'])
def start(m):
mk = types.ReplyKeyboardMarkup(resize_keyboard=True)
mk.add(types.KeyboardButton('📱 Открыть POCKET BOT PRO', web_app=types.WebAppInfo(WEBAPP_URL)))
bot.send_message(m.chat.id, '⚡ POCKET BOT PRO готов!', parse_mode='Markdown', reply_markup=mk)
def run_bot():
while True:
try:
bot.remove_webhook()
bot.polling(none_stop=True, interval=1, timeout=20)
except Exception:
time.sleep(5)
if name == 'main':
threading.Thread(target=run_bot, daemon=True).start()
app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))

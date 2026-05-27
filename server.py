#!/usr/bin/env python3
"""憶起守護 (Memory Guardian) - 失智症家庭照顧協助 APP 後端"""
import os, json, hashlib, threading, secrets, datetime
from flask import Flask, request, jsonify, send_from_directory, session

PORT = int(os.environ.get('PORT', 8765))
DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(DIR, 'data')
USERS_FILE = os.path.join(DATA_DIR, 'users.json')
FAMILY_FILE = os.path.join(DATA_DIR, 'families.json')
JOURNAL_FILE = os.path.join(DATA_DIR, 'journals.json')
lock = threading.Lock()

os.makedirs(DATA_DIR, exist_ok=True)
for f in [USERS_FILE, FAMILY_FILE, JOURNAL_FILE]:
    if not os.path.exists(f):
        json.dump({}, open(f, 'w'))

app = Flask(__name__, static_folder=DIR, static_url_path='')
app.config['JSON_AS_ASCII'] = False
app.config['SECRET_KEY'] = secrets.token_hex(32)

# ── 緊急狀況 AI 指南 ──
EMERGENCY_GUIDES = {
    "重複提問": [
        "1️⃣ 保持冷靜，不要糾正長者",
        "2️⃣ 用溫柔語氣轉移話題：「我們來看看窗外的小鳥」",
        "3️⃣ 準備一張備忘卡放在他/她口袋",
        "4️⃣ 如果每天發生超過 10 次，建議記錄並回報醫師"
    ],
    "幻覺": [
        "1️⃣ 先確認環境安全，不要激烈反駁",
        "2️⃣ 溫和地說：「我看到的是不一樣的，但我相信您看到的」",
        "3️⃣ 檢查是否藥物副作用或感染（如尿道炎）",
        "4️⃣ 昏暗光線易引發幻覺，請開燈保持明亮",
        "5️⃣ 若持續超過 24 小時，請立即送醫"
    ],
    "遊走/走失": [
        "1️⃣ 先確認長者最後出現的位置與時間",
        "2️⃣ 立即查看智慧手錶定位（如有佩戴）",
        "3️⃣ 同時通知所有家庭守護圈成員",
        "4️⃣ 若 30 分鐘未尋獲，請報警並提供近照",
        "5️⃣ 事後建議：加裝電子圍籬與防走失貼片"
    ],
    "情緒暴躁": [
        "1️⃣ 不要與長者爭辯，退後一步保持安全距離",
        "2️⃣ 檢查是否有生理需求（渴、餓、想上廁所）",
        "3️⃣ 輕聲播放他/她喜歡的老歌",
        "4️⃣ 若持續暴躁，記錄發生時間與可能觸發原因",
        "5️⃣ 可諮詢醫師是否需要調整藥物"
    ],
    "拒食": [
        "1️⃣ 不要強迫餵食，先暫停 15 分鐘再試",
        "2️⃣ 檢查食物溫度、口感是否適合口腔狀況",
        "3️⃣ 嘗試長者喜愛的食物，不要執著營養均衡",
        "4️⃣ 同桌共食，模仿是最好的鼓勵",
        "5️⃣ 若連續 2 餐未進食，請諮詢醫師或營養師"
    ],
    "跌倒": [
        "1️⃣ 保持冷靜，先確認長者意識是否清楚",
        "2️⃣ 不要急著扶起，檢查有無明顯外傷或骨折",
        "3️⃣ 如有流血或意識不清，立即撥打 119",
        "4️⃣ 記錄跌倒時間、地點、當時活動",
        "5️⃣ 事後評估：增加扶手、移除地毯、調整藥物"
    ],
    "其他": [
        "1️⃣ 深呼吸，先確保自己與長者的安全",
        "2️⃣ 記錄異常行為的開始時間與具體描述",
        "3️⃣ 聯絡家庭守護圈其他成員",
        "4️⃣ 必要時撥打失智症關懷專線：0800-474-580",
        "5️⃣ 如情況危急，請立即撥打 119"
    ]
}

MEDICINES_DB = {
    " Donepezil": { "name": "愛憶欣 (Donepezil)", "usage": "每日一次，睡前服用", "note": "改善認知功能" },
    " Memantine": { "name": "憶必佳 (Memantine)", "usage": "每日一次，隨餐或空腹皆可", "note": "中重度失智症" },
    " Rivastigmine": { "name": "憶思能 (Rivastigmine)", "usage": "每日兩次，隨餐服用", "note": "貼片型每週更換一次" },
    " Sertraline": { "name": "樂復得 (Sertraline)", "usage": "每日一次，早上服用", "note": "改善憂鬱與焦慮" },
    " Quetiapine": { "name": "思樂康 (Quetiapine)", "usage": "睡前服用，劑量依醫囑", "note": "改善精神行為症狀" },
}

# ── API Routes ──

@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    name = (data.get('name') or '').strip()
    phone = (data.get('phone') or '').strip()
    relation = (data.get('relation') or '').strip()
    elder_name = (data.get('elder_name') or '').strip()
    if not name or not phone:
        return jsonify({'success': False, 'error': '請填寫姓名與手機號碼'}), 400
    uid = hashlib.md5(phone.encode()).hexdigest()[:8]
    with lock:
        users = json.load(open(USERS_FILE, 'r'))
        if uid in users:
            # Login existing user
            session['user'] = uid
            session['name'] = name
            return jsonify({'success': True, 'uid': uid, 'name': name, 'is_new': False})
        users[uid] = {
            'name': name, 'phone': phone, 'relation': relation,
            'elder_name': elder_name, 'created': str(datetime.date.today())
        }
        json.dump(users, open(USERS_FILE, 'w'), ensure_ascii=False, indent=2)
        # Create family group
        families = json.load(open(FAMILY_FILE, 'r'))
        fid = f"fam_{uid}"
        families[fid] = {
            'elder_name': elder_name or f"{name}的長輩",
            'members': [{'uid': uid, 'name': name, 'role': 'primary', 'relation': relation}],
            'created': str(datetime.date.today())
        }
        json.dump(families, open(FAMILY_FILE, 'w'), ensure_ascii=False, indent=2)
        # Init journal
        journals = json.load(open(JOURNAL_FILE, 'r'))
        journals[fid] = {'entries': []}
        json.dump(journals, open(JOURNAL_FILE, 'w'), ensure_ascii=False, indent=2)
    session['user'] = uid
    session['name'] = name
    return jsonify({'success': True, 'uid': uid, 'name': name, 'is_new': True})

@app.route('/api/me', methods=['GET'])
def api_me():
    uid = session.get('user')
    if not uid: return jsonify({'loggedIn': False})
    users = json.load(open(USERS_FILE, 'r'))
    user = users.get(uid, {})
    families = json.load(open(FAMILY_FILE, 'r'))
    fid = f"fam_{uid}"
    family = families.get(fid, {})
    return jsonify({
        'loggedIn': True,
        'uid': uid,
        'name': session.get('name', user.get('name', '')),
        'user': user,
        'family': family,
        'invite_code': fid
    })

@app.route('/api/join-family', methods=['POST'])
def join_family():
    data = request.get_json()
    fid = data.get('code', '').strip()
    name = data.get('name', '').strip()
    relation = data.get('relation', '').strip()
    uid = session.get('user')
    if not uid: return jsonify({'success': False, 'error': '請先登入'}), 401
    with lock:
        families = json.load(open(FAMILY_FILE, 'r'))
        if fid not in families:
            return jsonify({'success': False, 'error': '邀請碼無效'}), 400
        for m in families[fid]['members']:
            if m['uid'] == uid:
                return jsonify({'success': True, 'message': '已在守護圈中'})
        families[fid]['members'].append({
            'uid': uid, 'name': name or session.get('name', '家人'),
            'role': 'member', 'relation': relation or '家人'
        })
        json.dump(families, open(FAMILY_FILE, 'w'), ensure_ascii=False, indent=2)
    return jsonify({'success': True, 'message': '已加入守護圈'})

@app.route('/api/emergency', methods=['POST'])
def emergency():
    data = request.get_json()
    symptom = (data.get('symptom') or '').strip()
    if not symptom:
        return jsonify({'success': False, 'error': '請描述狀況'}), 400
    # Match keywords
    matched = None
    for key in EMERGENCY_GUIDES:
        if any(kw in symptom for kw in [key, key[:2]]):
            matched = key
            break
    if not matched:
        matched = "其他"
    guide = EMERGENCY_GUIDES[matched]
    return jsonify({'success': True, 'category': matched, 'steps': guide})

@app.route('/api/health-log', methods=['POST'])
def health_log():
    data = request.get_json()
    uid = session.get('user')
    if not uid: return jsonify({'success': False, 'error': '請先登入'}), 401
    entry = {
        'uid': uid,
        'timestamp': str(datetime.datetime.now()),
        'date': str(datetime.date.today()),
        'meal': data.get('meal'),
        'poop': data.get('poop'),
        'mood': data.get('mood'),
        'note': data.get('note', '')
    }
    fid = f"fam_{uid}"
    with lock:
        journals = json.load(open(JOURNAL_FILE, 'r'))
        if fid not in journals:
            journals[fid] = {'entries': []}
        journals[fid]['entries'].append(entry)
        json.dump(journals, open(JOURNAL_FILE, 'w'), ensure_ascii=False, indent=2)
    return jsonify({'success': True, 'entry': entry})

@app.route('/api/journal', methods=['GET'])
def get_journal():
    uid = session.get('user')
    if not uid: return jsonify({'success': False, 'error': '請先登入'}), 401
    fid = f"fam_{uid}"
    date = request.args.get('date', str(datetime.date.today()))
    with lock:
        journals = json.load(open(JOURNAL_FILE, 'r'))
        entries = journals.get(fid, {}).get('entries', [])
        today = [e for e in entries if e.get('date') == date]
    return jsonify({'success': True, 'entries': today, 'all_entries': entries[-50:]})

@app.route('/api/medicine', methods=['POST'])
def medicine_ocr():
    data = request.get_json()
    text = data.get('text', '')
    reminders = []
    for kw, info in MEDICINES_DB.items():
        if kw.lower() in text.lower():
            reminders.append(info)
    return jsonify({
        'success': True,
        'recognized': reminders,
        'raw_text': text
    })

@app.route('/api/location-update', methods=['POST'])
def location_update():
    data = request.get_json()
    uid = session.get('user')
    if not uid: return jsonify({'success': False, 'error': '請先登入'}), 401
    fid = f"fam_{uid}"
    loc_entry = {
        'uid': uid,
        'timestamp': str(datetime.datetime.now()),
        'lat': data.get('lat'),
        'lng': data.get('lng'),
        'type': data.get('type', 'normal'),
        'battery': data.get('battery', 100)
    }
    with lock:
        journals = json.load(open(JOURNAL_FILE, 'r'))
        if fid not in journals:
            journals[fid] = {'entries': [], 'locations': []}
        if 'locations' not in journals[fid]:
            journals[fid]['locations'] = []
        journals[fid]['locations'].append(loc_entry)
        if data.get('type') == 'fall':
            journals[fid]['entries'].append({
                'uid': uid, 'timestamp': str(datetime.datetime.now()),
                'date': str(datetime.date.today()),
                'alert': '🚨 跌倒偵測！', 'type': 'alert'
            })
        json.dump(journals, open(JOURNAL_FILE, 'w'), ensure_ascii=False, indent=2)
    return jsonify({'success': True})

@app.route('/api/med-reminder', methods=['POST'])
def med_reminder():
    data = request.get_json()
    uid = session.get('user')
    if not uid: return jsonify({'success': False, 'error': '請先登入'}), 401
    fid = f"fam_{uid}"
    reminder = {
        'uid': uid,
        'timestamp': str(datetime.datetime.now()),
        'drug': data.get('drug', ''),
        'time': data.get('time', ''),
        'taken': False
    }
    return jsonify({'success': True, 'reminder': reminder, 'message': '提醒已設定！記得準時服藥喔～'})

@app.route('/')
def index():
    return send_from_directory(DIR, 'index.html')

if __name__ == '__main__':
    print(f'🧠 憶起守護 Memory Guardian 啟動！')
    print(f'📱 http://localhost:{PORT}')
    app.run(host='0.0.0.0', port=PORT, debug=False)


from flask import Flask, request, jsonify, g, send_from_directory
import sqlite3, json, re, os
DB_PATH = os.path.join(os.path.dirname(__file__), 'recipes.db')
JSON_PATH = os.path.join(os.path.dirname(__file__), 'recipes.json')
app = Flask(__name__, static_folder='frontend', static_url_path='/')
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db
def init_db():
    db = get_db()
    cur = db.cursor()
    cur.execute('''
    CREATE TABLE IF NOT EXISTS recipes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cuisine TEXT,
        title TEXT,
        rating REAL,
        prep_time INTEGER,
        cook_time INTEGER,
        total_time INTEGER,
        description TEXT,
        nutrients TEXT,
        calories INTEGER,
        serves TEXT
    );
    ''')
    db.commit()
def parse_int_safe(v):
    try:
        if v is None: return None
        if isinstance(v, (int, float)): return int(v)
        s = str(v).strip()
        if s.lower() == 'nan': return None
        import re
        m = re.findall(r'-?\d+\.?\d*', s)
        return int(float(m[0])) if m else None
    except:
        return None
def parse_float_safe(v):
    try:
        if v is None: return None
        if isinstance(v, (int, float)): return float(v)
        s = str(v).strip()
        if s.lower() == 'nan': return None
        import re
        m = re.findall(r'-?\d+\.?\d*', s)
        return float(m[0]) if m else None
    except:
        return None
def load_json_into_db(force=False):
    db = get_db()
    init_db()
    cur = db.cursor()
    if force:
        cur.execute('DELETE FROM recipes')
        db.commit()
    with open(JSON_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    for rec in data:
        rating = parse_float_safe(rec.get('rating'))
        prep_time = parse_int_safe(rec.get('prep_time'))
        cook_time = parse_int_safe(rec.get('cook_time'))
        total_time = parse_int_safe(rec.get('total_time'))
        nutrients = rec.get('nutrients') or {}
        calories = None
        cal_raw = nutrients.get('calories') if isinstance(nutrients, dict) else None
        if cal_raw:
            try:
                import re
                calories = int(float(re.findall(r'-?\d+\.?\d*', str(cal_raw))[0]))
            except:
                calories = None
        cur.execute('''
        INSERT INTO recipes (cuisine, title, rating, prep_time, cook_time, total_time, description, nutrients, calories, serves)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            rec.get('cuisine'),
            rec.get('title'),
            rating,
            prep_time,
            cook_time,
            total_time,
            rec.get('description'),
            json.dumps(nutrients),
            calories,
            rec.get('serves')
        ))
    db.commit()
@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()
@app.route('/api/recipes')
def api_recipes():
    page = int(request.args.get('page', '1') or 1)
    limit = int(request.args.get('limit', '10') or 10)
    offset = (page-1)*limit
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT COUNT(*) as cnt FROM recipes')
    total = cur.fetchone()['cnt']
    cur.execute('SELECT id, title, cuisine, rating, prep_time, cook_time, total_time, description, nutrients, calories, serves FROM recipes ORDER BY rating DESC, id LIMIT ? OFFSET ?', (limit, offset))
    rows = [dict(r) for r in cur.fetchall()]
    for r in rows:
        try:
            r['nutrients'] = json.loads(r['nutrients']) if r.get('nutrients') else {}
        except:
            r['nutrients'] = {}
    return jsonify({"page": page, "limit": limit, "total": total, "data": rows})
def parse_filter_expr(expr):
    if expr is None: return None
    import re
    m = re.match(r'^(<=|>=|=|<|>)(\s*)(\d+\.?\d*)$', expr.strip())
    if m:
        op, _, val = m.groups()
        return op, float(val)
    try:
        val = float(expr)
        return '=', val
    except:
        return None
@app.route('/api/recipes/search')
def api_search():
    calories_q = request.args.get('calories')
    title_q = request.args.get('title')
    cuisine_q = request.args.get('cuisine')
    total_time_q = request.args.get('total_time')
    rating_q = request.args.get('rating')
    clauses = []
    params = []
    if calories_q:
        parsed = parse_filter_expr(calories_q)
        if parsed:
            op, val = parsed
            clauses.append(f"calories {op} ?")
            params.append(val)
    if title_q:
        clauses.append("LOWER(title) LIKE ?")
        params.append(f"%{title_q.lower()}%")
    if cuisine_q:
        clauses.append("LOWER(cuisine)=?")
        params.append(cuisine_q.lower())
    if total_time_q:
        parsed = parse_filter_expr(total_time_q)
        if parsed:
            op, val = parsed
            clauses.append(f"total_time {op} ?")
            params.append(int(val))
    if rating_q:
        parsed = parse_filter_expr(rating_q)
        if parsed:
            op, val = parsed
            clauses.append(f"rating {op} ?")
            params.append(val)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    db = get_db()
    cur = db.cursor()
    query = f"SELECT id, title, cuisine, rating, prep_time, cook_time, total_time, description, nutrients, calories, serves FROM recipes {where} ORDER BY rating DESC"
    cur.execute(query, tuple(params))
    rows = [dict(r) for r in cur.fetchall()]
    for r in rows:
        try:
            r['nutrients'] = json.loads(r['nutrients']) if r.get('nutrients') else {}
        except:
            r['nutrients'] = {}
    return jsonify({"data": rows})
@app.route('/')
def serve_index():
    return send_from_directory('frontend', 'index.html')
if __name__ == '__main__':
    if not os.path.exists(DB_PATH):
        pass
    with app.app_context():
        init_db()
        load_json_into_db(force=True)
    app.run(host='0.0.0.0', port=5000, debug=True)

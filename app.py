from flask import Flask, request, jsonify, session, redirect, url_for, render_template, send_from_directory
from flask_cors import CORS
import sqlite3
import hashlib
import json
import os
from datetime import datetime

app = Flask(__name__, static_folder='static', template_folder='static')
app.secret_key = 'your-secret-key-change-in-production'
CORS(app)

DATABASE = 'scoreboard.db'

def init_db():
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS teachers
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  password_hash TEXT NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS students
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  teacher_id INTEGER NOT NULL,
                  group_id INTEGER DEFAULT 0,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (teacher_id) REFERENCES teachers (id))''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS groups
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 name TEXT NOT NULL,
                  teacher_id INTEGER NOT NULL,
                  size INTEGER DEFAULT 0,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (teacher_id) REFERENCES teachers (id))''')
    
    # 如果已有旧的 groups 表但没有 size 列，尝试添加该列以便向后兼容
    try:
        c.execute("PRAGMA table_info(groups)")
        cols = [row[1] for row in c.fetchall()]
        if 'size' not in cols:
            c.execute('ALTER TABLE groups ADD COLUMN size INTEGER DEFAULT 0')
    except Exception:
        pass
    
    c.execute('''CREATE TABLE IF NOT EXISTS scores
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  group_id INTEGER NOT NULL,
                  teacher_id INTEGER NOT NULL,
                  points INTEGER NOT NULL,
                  reason TEXT NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (group_id) REFERENCES groups (id),
                  FOREIGN KEY (teacher_id) REFERENCES teachers (id))''')
    
    c.execute("SELECT * FROM teachers WHERE username = 'admin'")
    if not c.fetchone():
        admin_password = hashlib.sha256('ysYhl9T@'.encode()).hexdigest()
        c.execute("INSERT INTO teachers (username, password_hash) VALUES (?, ?)", 
                 ('admin', admin_password))
    
    conn.commit()
    conn.close()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

@app.route('/api')
def api_index():
    return jsonify({'message': 'Scoreboard Service API'})

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': '用户名和密码不能为空'}), 400
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    password_hash = hash_password(password)
    c.execute("SELECT id, username FROM teachers WHERE username = ? AND password_hash = ?", 
             (username, password_hash))
    teacher = c.fetchone()
    
    if teacher:
        session['teacher_id'] = teacher[0]
        session['username'] = teacher[1]
        session['is_admin'] = (teacher[1] == 'admin')
        
        if teacher[1] == 'admin':
            return jsonify({'message': '管理员登录成功', 'redirect': '/admin'})
        else:
            return jsonify({'message': '教师登录成功', 'redirect': '/teacher'})
    else:
        return jsonify({'error': '用户名或密码错误'}), 401

@app.route('/api/teacher/students', methods=['GET'])
def get_students():
    if 'teacher_id' not in session:
        return jsonify({'error': '请先登录'}), 401
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute("""SELECT s.id, s.name, s.group_id, g.name as group_name 
                 FROM students s 
                 LEFT JOIN groups g ON s.group_id = g.id 
                 WHERE s.teacher_id = ?""", (session['teacher_id'],))
    students = c.fetchall()
    
    result = []
    for student in students:
        result.append({
            'id': student[0],
            'name': student[1],
            'group_id': student[2],
            'group_name': student[3] or '未分组'
        })
    
    conn.close()
    return jsonify(result)

@app.route('/api/teacher/students', methods=['POST'])
def add_student():
    if 'teacher_id' not in session:
        return jsonify({'error': '请先登录'}), 401
    
    data = request.get_json()
    name = data.get('name')
    
    if not name:
        return jsonify({'error': '学生姓名不能为空'}), 400
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute("INSERT INTO students (name, teacher_id) VALUES (?, ?)", 
             (name, session['teacher_id']))
    
    conn.commit()
    conn.close()
    
    return jsonify({'message': '学生添加成功'})

@app.route('/api/teacher/students/<int:student_id>', methods=['DELETE'])
def delete_student():
    if 'teacher_id' not in session:
        return jsonify({'error': '请先登录'}), 401
    
    data = request.get_json()
    password = data.get('password')
    
    if not password:
        return jsonify({'error': '需要密码确认'}), 400
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    password_hash = hash_password(password)
    c.execute("SELECT id FROM teachers WHERE id = ? AND password_hash = ?", 
             (session['teacher_id'], password_hash))
    
    if not c.fetchone():
        conn.close()
        return jsonify({'error': '密码错误'}), 401
    
    c.execute("DELETE FROM students WHERE id = ? AND teacher_id = ?", 
             (student_id, session['teacher_id']))
    
    conn.commit()
    conn.close()
    
    return jsonify({'message': '学生删除成功'})

@app.route('/api/teacher/groups', methods=['GET'])
def get_groups():
    if 'teacher_id' not in session:
        return jsonify({'error': '请先登录'}), 401
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute("SELECT id, name, size FROM groups WHERE teacher_id = ?", (session['teacher_id'],))
    groups = c.fetchall()
    
    result = []
    for group in groups:
        result.append({'id': group[0], 'name': group[1], 'size': group[2] or 0})
    
    conn.close()
    return jsonify(result)

@app.route('/api/teacher/groups', methods=['POST'])
def add_group():
    if 'teacher_id' not in session:
        return jsonify({'error': '请先登录'}), 401
    
    data = request.get_json()
    name = data.get('name')
    size = data.get('size')
    
    if not name:
        return jsonify({'error': '组名不能为空'}), 400
    try:
        size = int(size)
        if size < 1:
            return jsonify({'error': '组内人数必须大于等于1'}), 400
    except Exception:
        return jsonify({'error': '组内人数必须为整数'}), 400
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute("INSERT INTO groups (name, teacher_id, size) VALUES (?, ?, ?)", 
             (name, session['teacher_id'], size))
    
    conn.commit()
    conn.close()
    
    return jsonify({'message': '分组添加成功'})

@app.route('/api/teacher/assign-group', methods=['POST'])
def assign_group():
    if 'teacher_id' not in session:
        return jsonify({'error': '请先登录'}), 401
    
    data = request.get_json()
    student_id = data.get('student_id')
    group_id = data.get('group_id')
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute("UPDATE students SET group_id = ? WHERE id = ? AND teacher_id = ?", 
             (group_id, student_id, session['teacher_id']))
    
    conn.commit()
    conn.close()
    
    return jsonify({'message': '分组分配成功'})

@app.route('/api/teacher/scores', methods=['POST'])
def add_score():
    if 'teacher_id' not in session:
        return jsonify({'error': '请先登录'}), 401
    
    data = request.get_json()
    group_id = data.get('group_id')
    points = data.get('points')
    reason = data.get('reason') or ''
    
    if not group_id or not points:
        return jsonify({'error': '组ID和分数不能为空'}), 400
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute("INSERT INTO scores (group_id, teacher_id, points, reason) VALUES (?, ?, ?, ?)", 
             (group_id, session['teacher_id'], points, reason))
    
    conn.commit()
    conn.close()
    
    return jsonify({'message': '分数添加成功'})

@app.route('/api/teacher/scores', methods=['GET'])
def get_scores():
    if 'teacher_id' not in session:
        return jsonify({'error': '请先登录'}), 401
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute("""SELECT s.id, g.name, s.points, s.reason, s.created_at 
                 FROM scores s 
                 JOIN groups g ON s.group_id = g.id 
                 WHERE s.teacher_id = ? 
                 ORDER BY s.created_at DESC""", (session['teacher_id'],))
    scores = c.fetchall()
    
    result = []
    for score in scores:
        result.append({
            'id': score[0],
            'group_name': score[1],
            'points': score[2],
            'reason': score[3],
            'created_at': score[4]
        })
    
    conn.close()
    return jsonify(result)

@app.route('/api/admin/teachers', methods=['GET'])
def get_teachers():
    if 'teacher_id' not in session or not session.get('is_admin'):
        return jsonify({'error': '需要管理员权限'}), 403
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    c.execute("SELECT id, username, created_at FROM teachers WHERE username != 'admin'")
    teachers = c.fetchall()
    
    result = []
    for teacher in teachers:
        result.append({
            'id': teacher[0],
            'username': teacher[1],
            'created_at': teacher[2]
        })
    
    conn.close()
    return jsonify(result)

@app.route('/api/admin/teachers', methods=['POST'])
def register_teacher():
    if 'teacher_id' not in session or not session.get('is_admin'):
        return jsonify({'error': '需要管理员权限'}), 403
    
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': '用户名和密码不能为空'}), 400
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    try:
        password_hash = hash_password(password)
        c.execute("INSERT INTO teachers (username, password_hash) VALUES (?, ?)", 
                 (username, password_hash))
        conn.commit()
        conn.close()
        return jsonify({'message': '教师账号注册成功'})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': '用户名已存在'}), 400

@app.route('/api/admin/change-password', methods=['POST'])
def change_admin_password():
    if 'teacher_id' not in session or not session.get('is_admin'):
        return jsonify({'error': '需要管理员权限'}), 403
    
    data = request.get_json()
    current_password = data.get('current_password')
    new_password = data.get('new_password')
    confirm_password = data.get('confirm_password')
    
    if not current_password or not new_password or not confirm_password:
        return jsonify({'error': '所有密码字段不能为空'}), 400
    
    if new_password != confirm_password:
        return jsonify({'error': '新密码和确认密码不匹配'}), 400
    
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    
    current_password_hash = hash_password(current_password)
    c.execute("SELECT id FROM teachers WHERE id = ? AND password_hash = ?", 
             (session['teacher_id'], current_password_hash))
    
    if not c.fetchone():
        conn.close()
        return jsonify({'error': '当前密码错误'}), 401
    
    new_password_hash = hash_password(new_password)
    c.execute("UPDATE teachers SET password_hash = ? WHERE id = ?", 
             (new_password_hash, session['teacher_id']))
    
    conn.commit()
    conn.close()
    
    return jsonify({'message': '密码修改成功'})

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': '退出登录成功'})

@app.route('/api/student/scores', methods=['POST'])
def get_student_scores():
    data = request.get_json()
    teacher_name = data.get('teacher_name')
    group_name = data.get('group_name')

    if not teacher_name:
        return jsonify({'error': '请输入教师名'}), 400
    if not group_name:
        return jsonify({'error': '请输入组名'}), 400

    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()

    # 查找教师信息
    c.execute("SELECT id FROM teachers WHERE username = ?", (teacher_name,))
    teacher = c.fetchone()
    if not teacher:
        conn.close()
        return jsonify({'error': '未找到该教师'}), 404

    teacher_id = teacher[0]

    # 查找指定教师下的组信息
    c.execute("SELECT id, name, size FROM groups WHERE name = ? AND teacher_id = ?", (group_name, teacher_id))
    group = c.fetchone()

    if not group:
        conn.close()
        return jsonify({'error': '未找到该教师下的该组信息'}), 404

    group_id = group[0]
    group_size = group[2] or 0

    # 计算该教师所有组的总分和排名
    c.execute("""SELECT g.id, COALESCE(SUM(sc.points), 0) AS total_points, COUNT(sc.id) AS score_count
                 FROM groups g
                 LEFT JOIN scores sc ON g.id = sc.group_id AND sc.teacher_id = ?
                 WHERE g.teacher_id = ?
                 GROUP BY g.id
                 ORDER BY total_points DESC""", (teacher_id, teacher_id))
    groups_scores = c.fetchall()

    group_total = 0
    group_count = 0
    group_rank = None
    for index, group_score in enumerate(groups_scores):
        if group_score[0] == group_id:
            group_total = group_score[1]
            group_count = group_score[2]
            group_rank = index + 1
            break

    # 获取该组的分数记录
    c.execute("""SELECT sc.points, sc.reason, sc.created_at 
                 FROM scores sc 
                 WHERE sc.group_id = ? 
                 ORDER BY sc.created_at DESC""", (group_id,))
    scores = c.fetchall()

    result_scores = []
    for score in scores:
        result_scores.append({
            'points': score[0],
            'reason': score[1],
            'created_at': score[2]
        })

    conn.close()

    return jsonify({
        'teacher_name': teacher_name,
        'group_name': group[1],
        'group_total': group_total,
        'group_average': round(group_total / group_size, 2) if group_size else 0,
        'group_rank': group_rank,
        'scores': result_scores
    })

@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/teacher')
def teacher():
    return send_from_directory(app.static_folder, 'teacher.html')

@app.route('/admin')
def admin():
    return send_from_directory(app.static_folder, 'admin.html')

@app.route('/student')
def student():
    return send_from_directory(app.static_folder, 'student.html')

@app.errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404

@app.errorhandler(403)
def forbidden(error):
    return render_template('403.html'), 403

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', debug=False, port=5000)
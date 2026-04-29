import os
import uuid
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from supabase import create_client, Client
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "super_secret_fallback")

# Initialize Supabase
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# --- VIEWS ---

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('admin_dashboard'))
    return render_template('login.html')

@app.route('/admin')
def admin_dashboard():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('index'))
    return render_template('admin.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# --- AUTH APIs ---

@app.route('/api/auth/check-email', methods=['POST'])
def check_email():
    email = request.json.get('email')
    response = supabase.table('users').select('email, avatar_url').eq('email', email).execute()
    if len(response.data) > 0:
        return jsonify({"exists": True, "avatar": response.data[0]['avatar_url']}), 200
    return jsonify({"exists": False, "message": "Email not found. Access denied."}), 404

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json
    email = data.get('email')
    password = data.get('password')
    
    response = supabase.table('users').select('*').eq('email', email).execute()
    if len(response.data) > 0:
        user = response.data[0]
        if user['password'] == password: 
            session['user_id'] = user['id']
            session['role'] = user['role']
            session['name'] = user['name']
            
            # ---> NEW: Route dynamically based on role <---
            redirect_url = '/admin' if user['role'] == 'admin' else '/student'
            
            return jsonify({"success": True, "redirect": redirect_url}), 200
    return jsonify({"success": False, "message": "Invalid credentials"}), 401

# --- DASHBOARD METRICS ---

@app.route('/api/stats', methods=['GET'])
def get_stats():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
        
    try:
        # 1. Total Students
        students_res = supabase.table('students').select('id', count='exact').execute()
        total_students = students_res.count if students_res.count else 0
        
        # 2. Active Courses
        courses_res = supabase.table('courses').select('id', count='exact').execute()
        active_courses = courses_res.count if courses_res.count else 0
        
        # 3. Attendance Rate (Calculate percentage of 'present' vs total records)
        att_total = supabase.table('attendance').select('id', count='exact').execute()
        att_present = supabase.table('attendance').select('id', count='exact').eq('status', 'present').execute()
        
        att_rate = 0
        if att_total.count and att_total.count > 0:
            att_rate = round((att_present.count / att_total.count) * 100, 1)
            
        # 4. Average GPA
        reports_res = supabase.table('reports').select('gpa').execute()
        avg_gpa = 0.0
        if reports_res.data:
            gpas = [r['gpa'] for r in reports_res.data if r.get('gpa') is not None]
            if gpas:
                avg_gpa = round(sum(gpas) / len(gpas), 2)

        return jsonify({
            "totalStudents": total_students,
            "activeCourses": active_courses,
            "attendanceRate": f"{att_rate}%" if att_rate > 0 else "N/A",
            "avgGpa": str(avg_gpa) if avg_gpa > 0 else "N/A"
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# --- STUDENT APIs ---

@app.route('/api/students', methods=['GET', 'POST', 'PUT', 'DELETE'])
def manage_students():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401

    if request.method == 'GET':
        # Join users and courses tables based on the foreign keys in your SQL schema
        response = supabase.table('students').select('*, users!inner(name, email, avatar_url), courses(course_name)').execute()
        return jsonify(response.data), 200

    if request.method == 'POST':
        data = request.json
        name = data.get('name')
        email = data.get('email')
        password = data.get('password', 'student123')
        
        # Generate UI Avatar automatically based on name
        avatar_url = f"https://ui-avatars.com/api/?name={name.replace(' ', '+')}&background=0D8ABC&color=fff&rounded=true&bold=true"
        
        try:
            # 1. Insert User
            user_res = supabase.table('users').insert({
                "name": name, "email": email, "password": password, 
                "role": "student", "avatar_url": avatar_url
            }).execute()
            user_id = user_res.data[0]['id']
            
            # 2. Insert Student specifics
            student_res = supabase.table('students').insert({
                "user_id": user_id,
                "roll_number": data.get('roll_number', f"STU{str(uuid.uuid4())[:6].upper()}"),
                "dob": data.get('dob'),
                "gender": data.get('gender'),
                "phone": data.get('phone'),
                "address": data.get('address'),
                "course_id": data.get('course_id') or None,
                "year": data.get('year')
            }).execute()
            
            return jsonify({"success": True, "student": student_res.data[0]}), 201
        except Exception as e:
            return jsonify({"error": str(e)}), 400

    if request.method == 'PUT':
        data = request.json
        student_id = data.get('id')
        user_id = data.get('user_id')
        
        # Update User data
        supabase.table('users').update({
            "name": data.get('name'), "email": data.get('email')
        }).eq('id', user_id).execute()
        
        # Update Student data
        supabase.table('students').update({
            "dob": data.get('dob'), "gender": data.get('gender'),
            "phone": data.get('phone'), "address": data.get('address'),
            "course_id": data.get('course_id') or None, "year": data.get('year')
        }).eq('id', student_id).execute()
        
        return jsonify({"success": True}), 200

    if request.method == 'DELETE':
        user_id = request.args.get('user_id')
        # Cascading delete defined in SQL will handle the students table automatically
        supabase.table('users').delete().eq('id', user_id).execute()
        return jsonify({"success": True}), 200

# --- COURSE APIs ---

@app.route('/api/courses', methods=['GET', 'POST', 'DELETE'])
def manage_courses():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401

    if request.method == 'GET':
        response = supabase.table('courses').select('*').execute()
        return jsonify(response.data), 200

    if request.method == 'POST':
        data = request.json
        res = supabase.table('courses').insert({
            "course_name": data.get('course_name'),
            "course_code": data.get('course_code'),
            "department": data.get('department'),
            "credits": data.get('credits')
        }).execute()
        return jsonify(res.data[0]), 201
        
    if request.method == 'DELETE':
        course_id = request.args.get('id')
        supabase.table('courses').delete().eq('id', course_id).execute()
        return jsonify({"success": True}), 200
    
# --- ATTENDANCE APIs ---

@app.route('/api/attendance/roster', methods=['GET'])
def get_attendance_roster():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
    course_id = request.args.get('course_id')
    date = request.args.get('date')

    # 1. Get all students enrolled in this specific course
    students_res = supabase.table('students').select('id, roll_number, users!inner(name, avatar_url)').eq('course_id', course_id).execute()
    
    # 2. Get existing attendance for this date (if already marked)
    att_res = supabase.table('attendance').select('student_id, status').eq('course_id', course_id).eq('date', date).execute()
    att_map = {record['student_id']: record['status'] for record in att_res.data}
    
    # 3. Build the roster
    roster = []
    for st in students_res.data:
        roster.append({
            "student_id": st['id'],
            "name": st['users']['name'],
            "avatar": st['users']['avatar_url'],
            "roll_number": st['roll_number'],
            "status": att_map.get(st['id'], 'present') # Default to present
        })
    
    return jsonify(roster), 200

@app.route('/api/attendance/mark', methods=['POST'])
def mark_attendance():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
    data = request.json
    course_id = data.get('course_id')
    date = data.get('date')
    records = data.get('records')
    
    try:
        # Delete existing records for this course/date to overwrite safely
        supabase.table('attendance').delete().eq('course_id', course_id).eq('date', date).execute()
        
        # Insert new records
        insert_data = [{"student_id": r['student_id'], "course_id": course_id, "date": date, "status": r['status']} for r in records]
        if insert_data:
            supabase.table('attendance').insert(insert_data).execute()
            
        return jsonify({"success": True}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 400

# --- REPORTS & ANALYTICS APIs ---

@app.route('/api/reports', methods=['GET', 'POST'])
def manage_reports():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401

    if request.method == 'GET':
        # Fetch reports and join with student and user data for the table
        res = supabase.table('reports').select('*, students(roll_number, users(name, avatar_url))').execute()
        return jsonify(res.data), 200

    if request.method == 'POST':
        data = request.json
        student_id = data.get('student_id')
        semester = data.get('semester')
        
        # In a full system, you would query the 'marks' table here, 
        # convert grades to points (A=4, B=3), and average them.
        # For this implementation, we accept the calculated GPA directly from the form.
        gpa = float(data.get('gpa', 0.0))
        
        try:
            res = supabase.table('reports').insert({
                "student_id": student_id,
                "semester": semester,
                "gpa": gpa,
                "remarks": data.get('remarks', 'Good standing')
            }).execute()
            return jsonify({"success": True, "report": res.data[0]}), 201
        except Exception as e:
            return jsonify({"error": str(e)}), 400
        
# --- NOTIFICATIONS API ---
@app.route('/api/notifications', methods=['GET'])
def get_notifications():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
    
    role = session.get('role')
    try:
        response = supabase.table('notifications').select('*').in_('target_role', [role, 'all']).order('created_at', desc=True).limit(5).execute()
        return jsonify(response.data), 200
    except Exception as e:
        print("Notification Error:", e)
        return jsonify([]), 200

# --- MESSAGING APIs ---
@app.route('/api/users/list', methods=['GET'])
def get_user_list():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
    try:
        res = supabase.table('users').select('id, name, role, email').neq('id', session['user_id']).execute()
        return jsonify(res.data), 200
    except:
        return jsonify([]), 200

@app.route('/api/messages', methods=['GET', 'POST'])
def manage_messages():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
    user_id = session['user_id']
    
    if request.method == 'GET':
        try:
            res = supabase.table('messages').select(
                '*, sender:users!messages_sender_id_fkey(name, role, avatar_url), receiver:users!messages_receiver_id_fkey(name, role)'
            ).or_(f"sender_id.eq.{user_id},receiver_id.eq.{user_id}").order('created_at', desc=True).execute()
            return jsonify(res.data), 200
        except Exception as e:
            print("Messages Error:", e)
            return jsonify([]), 200

    if request.method == 'POST':
        data = request.json
        try:
            # 1. Save the message
            res = supabase.table('messages').insert({
                "sender_id": user_id,
                "receiver_id": data.get('receiver_id'),
                "subject": data.get('subject'),
                "body": data.get('body')
            }).execute()
            
            # 2. Auto-Generate a Notification for the Admin
            sender_name = session.get('name', 'A user')
            if session.get('role') == 'student':
                supabase.table('notifications').insert({
                    "title": f"New Message: {data.get('subject')}",
                    "message": f"From {sender_name}. Go to Message Center to reply.",
                    "target_role": "admin"
                }).execute()

            return jsonify({"success": True}), 201
        except Exception as e:
            return jsonify({"error": str(e)}), 400

# --- MARKS & GRADING APIs ---

@app.route('/api/marks/roster', methods=['GET'])
def get_marks_roster():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
    course_id = request.args.get('course_id')
    exam_type = request.args.get('exam_type')

    # 1. Get all students enrolled in the course
    students_res = supabase.table('students').select('id, roll_number, users!inner(name, avatar_url)').eq('course_id', course_id).execute()
    
    # 2. Get existing marks for this specific exam
    marks_res = supabase.table('marks').select('*').eq('course_id', course_id).eq('exam_type', exam_type).execute()
    marks_map = {m['student_id']: m for m in marks_res.data}

    # 3. Build roster combining students and their existing marks
    roster = []
    for st in students_res.data:
        existing = marks_map.get(st['id'], {})
        roster.append({
            "student_id": st['id'],
            "name": st['users']['name'],
            "avatar": st['users']['avatar_url'],
            "roll_number": st['roll_number'],
            "marks_obtained": existing.get('marks_obtained', ''),
            "total_marks": existing.get('total_marks', 100), # Default total to 100
            "grade": existing.get('grade', 'N/A')
        })
    
    return jsonify(roster), 200

@app.route('/api/marks/save', methods=['POST'])
def save_marks():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
    data = request.json
    course_id = data.get('course_id')
    exam_type = data.get('exam_type')
    records = data.get('records')
    
    try:
        # Clear existing records for this specific exam to prevent duplicates
        supabase.table('marks').delete().eq('course_id', course_id).eq('exam_type', exam_type).execute()
        
        insert_data = []
        for r in records:
            # Only save rows where the teacher actually entered a mark
            if r.get('marks_obtained') != '': 
                insert_data.append({
                    "student_id": r['student_id'],
                    "course_id": course_id,
                    "exam_type": exam_type,
                    "marks_obtained": int(r['marks_obtained']),
                    "total_marks": int(r['total_marks']),
                    "grade": r['grade']
                })
                
        if insert_data:
            supabase.table('marks').insert(insert_data).execute()
            
        return jsonify({"success": True}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    
# --- STUDENT VIEW ---
@app.route('/student')
def student_dashboard():
    if 'user_id' not in session or session.get('role') != 'student':
        return redirect(url_for('index'))
    return render_template('student.html')

# --- STUDENT DASHBOARD DATA API ---
@app.route('/api/student/me', methods=['GET'])
def get_student_data():
    if 'user_id' not in session: return jsonify({"error": "Unauthorized"}), 401
    user_id = session['user_id']
    
    try:
        # 1. Get Core Student Info & Course
        stu_res = supabase.table('students').select('*, courses(*), users(name, email, avatar_url)').eq('user_id', user_id).execute()
        if not stu_res.data: return jsonify({"error": "Student profile not found"}), 404
        student = stu_res.data[0]
        student_id = student['id']

        # 2. Get Marks
        marks_res = supabase.table('marks').select('*').eq('student_id', student_id).execute()
        
        # 3. Get Attendance
        att_res = supabase.table('attendance').select('*').eq('student_id', student_id).execute()
        
        # 4. Get Reports
        rep_res = supabase.table('reports').select('*').eq('student_id', student_id).execute()

        return jsonify({
            "profile": student,
            "marks": marks_res.data,
            "attendance": att_res.data,
            "reports": rep_res.data
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
if __name__ == '__main__':
    app.run(debug=True, port=5000)
import ast

routes_code = """
from datetime import datetime

@app.route('/biometric_consent', methods=['GET', 'POST'])
def biometric_consent():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    if request.method == 'POST':
        user_id = session['user_id']
        student = MasterStudent.query.filter_by(user_id=user_id).first()
        if not student:
            return "Student record not found"
            
        if request.form.get('consent'):
            # Record consent
            student.consent_given_at = datetime.utcnow()
            
            # Check for existing pending session to avoid duplicates
            existing_session = EnrollmentSession.query.filter_by(usn=student.usn, status='pending').first()
            if not existing_session:
                new_session = EnrollmentSession(usn=student.usn, status='pending')
                db.session.add(new_session)
                
            try:
                db.session.commit()
                return redirect('/face_capture')
            except Exception as e:
                db.session.rollback()
                return f"Error creating enrollment session: {str(e)}"
                
        return redirect('/dashboard')
        
    return render_template('biometric_consent.html')

@app.route('/face_capture')
def face_capture():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template('face_capture.html')

@app.route('/api/enrollment/process', methods=['POST'])
def enrollment_process():
    if "user_id" not in session:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    user_id = session['user_id']
    student = MasterStudent.query.filter_by(user_id=user_id).first()
    if not student:
        return jsonify({"status": "error", "message": "Student not found"}), 404
        
    enroll_session = EnrollmentSession.query.filter_by(usn=student.usn).order_by(EnrollmentSession.id.desc()).first()
    
    if not enroll_session or enroll_session.status not in ['pending', 'capturing']:
        return jsonify({"status": "error", "message": "Invalid session state"}), 400
        
    try:
        from core_logic.enrollment_pipeline import process_capture
        # The pipeline will handle the temporary capture data and safely discard it
        result = process_capture(request, enroll_session)
        return jsonify(result)
    except Exception as e:
        db.session.rollback()
        # Ensure fallback state
        enroll_session.status = 'failed'
        db.session.commit()
        return jsonify({"status": "error", "message": str(e)}), 500
"""

with open('app.py', 'a', encoding='utf-8') as f:
    f.write(routes_code)
print("Appended new routes to app.py")

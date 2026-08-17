import ast

def replace_function(file_path, func_name, new_code):
    with open(file_path, 'r', encoding='utf-8') as f:
        source = f.read()

    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            # find decorators to include them in start line
            start_line = node.lineno
            if node.decorator_list:
                start_line = node.decorator_list[0].lineno
            end_line = node.end_lineno

            lines = source.split('\n')
            pre = '\n'.join(lines[:start_line - 1])
            post = '\n'.join(lines[end_line:])
            
            new_source = pre + '\n' + new_code + '\n' + post
            with open(file_path, 'w', encoding='utf-8') as fw:
                fw.write(new_source)
            print(f"Replaced {func_name}")
            return

new_login = """@app.route('/')
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        identifier = request.form['identifier']
        password = request.form['password']
        user = User.query.filter_by(email=identifier).first()
        if not user:
            # Try by USN
            student = MasterStudent.query.filter_by(usn=identifier).first()
            if student:
                user = student.user
        
        if user:
            if check_password_hash(user.password_hash, password):
                session['user_email'] = user.email
                session['user_id'] = user.id
                return redirect('/dashboard')
            else:
                return "Wrong password"
        return "User not found"
    return render_template('login.html')
"""

new_signup = """@app.route('/signup', methods=['GET','POST'])
def signup():
    if request.method == 'POST':
        name = request.form['full_name']
        email = request.form['work_email']
        password = request.form['password']
        
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            return "User already exists"
            
        hashed_password = generate_password_hash(password)
        new_user = User(email=email, password_hash=hashed_password, role='student')
        db.session.add(new_user)
        db.session.flush() # get new_user.id
        
        # generate simple USN for now
        usn = f"S{new_user.id}"
        new_student = MasterStudent(usn=usn, user_id=new_user.id, name=name, enrollment_status='pending_biometric')
        db.session.add(new_student)
        
        try:
            db.session.commit()
            session['user_email'] = email
            session['user_id'] = new_user.id
            return redirect('/complete_profile')
        except Exception as e:
            db.session.rollback()
            return f"Error creating account: {str(e)}"
            
    return render_template('signup.html')
"""

new_complete_profile = """@app.route('/complete_profile', methods=['GET','POST'])
def complete_profile():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    if request.method == 'POST':
        user_id = session['user_id']
        student = MasterStudent.query.filter_by(user_id=user_id).first()
        if not student:
            return "Student record not found"
            
        student.gender = request.form.get('gender')
        
        # Create student profile survey
        survey = StudentProfileSurvey.query.filter_by(usn=student.usn).first()
        if not survey:
            survey = StudentProfileSurvey(usn=student.usn)
            db.session.add(survey)
            
        survey.family_income_bracket = request.form.get('family_income')
        survey.parental_education_level = request.form.get('parental_education')
        survey.scholarship_status = 'Yes' if request.form.get('scholarship') == 'Yes' else 'No'
        
        try:
            survey.extra_curricular_participation = float(1 if request.form.get('extra_curricular') == 'Yes' else 0)
            survey.sports_participation = float(1 if request.form.get('sports_participation') == 'Yes' else 0)
            survey.study_hours_per_week_self_reported = float(request.form.get('study_hours_per_week', 0))
        except ValueError:
            pass
            
        try:
            db.session.commit()
            return redirect('/biometric_consent')
        except Exception as e:
            db.session.rollback()
            return f"Error updating profile: {str(e)}"
            
    return render_template('complete_profile.html')
"""

replace_function('app.py', 'login', new_login)
replace_function('app.py', 'signup', new_signup)
replace_function('app.py', 'complete_profile', new_complete_profile)

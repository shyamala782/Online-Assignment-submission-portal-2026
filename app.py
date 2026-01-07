from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = "secret-key"
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


class Student(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(100))
    department = db.Column(db.String(50))
    submissions = db.relationship('Submission', backref='student', lazy=True)

    def get_id(self):
        return f"student_{self.id}"

class Faculty(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(100))
    assignments = db.relationship('Assignment', backref='faculty', lazy=True)

    def get_id(self):
        return f"faculty_{self.id}"

class Assignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200))
    description = db.Column(db.Text)
    due_date = db.Column(db.Date)
    faculty_id = db.Column(db.Integer, db.ForeignKey('faculty.id'))
    submissions = db.relationship('Submission', backref='assignment', lazy=True)

class Submission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'))
    assignment_id = db.Column(db.Integer, db.ForeignKey('assignment.id'))
    file_path = db.Column(db.String(200))
    submitted_on = db.Column(db.DateTime, default=datetime.utcnow)
    marks = db.Column(db.Integer, nullable=True)
    feedback = db.Column(db.Text, nullable=True)

class Announcement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200))
    content = db.Column(db.Text)
    created_on = db.Column(db.DateTime, default=datetime.utcnow)
    faculty_id = db.Column(db.Integer, db.ForeignKey('faculty.id'))

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(50))  
    message = db.Column(db.String(500))
    is_read = db.Column(db.Boolean, default=False)
    created_on = db.Column(db.DateTime, default=datetime.utcnow)

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey('assignment.id'))
    user_id = db.Column(db.String(50))  
    content = db.Column(db.Text)
    created_on = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    if user_id.startswith('student_'):
        return Student.query.get(int(user_id.split('_')[1]))
    elif user_id.startswith('faculty_'):
        return Faculty.query.get(int(user_id.split('_')[1]))
    return None


@app.route('/')
def index():
    return render_template("index.html")

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        department = request.form['department']
        user_type = request.form['user_type']

        if user_type == 'student':
            if Student.query.filter_by(email=email).first():
                flash('Email already exists')
                return redirect(url_for('signup'))
            student = Student(name=name, email=email, password=password, department=department)
            db.session.add(student)
            db.session.commit()
            flash('Student account created successfully')
        elif user_type == 'faculty':
            if Faculty.query.filter_by(email=email).first():
                flash('Email already exists')
                return redirect(url_for('signup'))
            faculty = Faculty(name=name, email=email, password=password)
            db.session.add(faculty)
            db.session.commit()
            flash('Faculty account created successfully')
        return redirect(url_for('login'))
    return render_template("signup.html")

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user_type = request.form['user_type']

        if user_type == 'student':
            user = Student.query.filter_by(email=email).first()
        elif user_type == 'faculty':
            user = Faculty.query.filter_by(email=email).first()
        else:
            flash('Invalid user type')
            return redirect(url_for('login'))

        if user and check_password_hash(user.password, password):
            login_user(user)
            if user_type == 'student':
                return redirect(url_for('student_dashboard'))
            else:
                return redirect(url_for('faculty_dashboard'))
        else:
            flash('Invalid credentials')
    return render_template("login.html")

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/student/dashboard')
@login_required
def student_dashboard():
    if not isinstance(current_user, Student):
        return redirect(url_for('login'))
    assignments = Assignment.query.all()
    submissions = Submission.query.filter_by(student_id=current_user.id).all()
    announcements = Announcement.query.order_by(Announcement.created_on.desc()).limit(5).all()
    return render_template("student_dashboard.html", assignments=assignments, submissions=submissions, announcements=announcements)

@app.route('/faculty/dashboard')
@login_required
def faculty_dashboard():
    if not isinstance(current_user, Faculty):
        return redirect(url_for('login'))
    assignments = Assignment.query.filter_by(faculty_id=current_user.id).all()
    return render_template("faculty_dashboard.html", assignments=assignments)

@app.route('/upload/<int:assignment_id>', methods=['GET', 'POST'])
@login_required
def upload_assignment(assignment_id):
    if not isinstance(current_user, Student):
        return redirect(url_for('login'))
    assignment = Assignment.query.get_or_404(assignment_id)
    existing_submission = Submission.query.filter_by(student_id=current_user.id, assignment_id=assignment_id).first()
    if request.method == 'POST':
        if existing_submission:
            flash('You have already submitted this assignment')
            return redirect(url_for('student_dashboard'))
        file = request.files['file']
        if file and file.filename:
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            submission = Submission(
                student_id=current_user.id,
                assignment_id=assignment_id,
                file_path=filename
            )
            db.session.add(submission)
            db.session.commit()
            flash('Assignment submitted successfully!')
            return redirect(url_for('student_dashboard'))
    return render_template("upload_assignment.html", assignment=assignment, existing_submission=existing_submission)

@app.route('/faculty/add_assignment', methods=['GET', 'POST'])
@login_required
def add_assignment():
    if not isinstance(current_user, Faculty):
        return redirect(url_for('login'))
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        due_date = datetime.strptime(request.form['due_date'], '%Y-%m-%d').date()
        assignment = Assignment(title=title, description=description, due_date=due_date, faculty_id=current_user.id)
        db.session.add(assignment)
        db.session.commit()
        flash('Assignment added successfully!')
        return redirect(url_for('faculty_dashboard'))
    return render_template("add_assignment.html")

@app.route('/faculty/view_submissions/<int:assignment_id>')
@login_required
def view_submissions(assignment_id):
    if not isinstance(current_user, Faculty):
        return redirect(url_for('login'))
    assignment = Assignment.query.get_or_404(assignment_id)
    if assignment.faculty_id != current_user.id:
        return redirect(url_for('faculty_dashboard'))
    submissions = Submission.query.filter_by(assignment_id=assignment_id).all()
    return render_template("view_submissions.html", assignment=assignment, submissions=submissions)

@app.route('/faculty/grade/<int:submission_id>', methods=['GET', 'POST'])
@login_required
def grade_submission(submission_id):
    if not isinstance(current_user, Faculty):
        return redirect(url_for('login'))
    submission = Submission.query.get_or_404(submission_id)
    if submission.assignment.faculty_id != current_user.id:
        return redirect(url_for('faculty_dashboard'))
    if request.method == 'POST':
        marks = request.form['marks']
        feedback = request.form['feedback']
        submission.marks = marks
        submission.feedback = feedback
        db.session.commit()
        flash('Submission graded successfully!')
        return redirect(url_for('view_submissions', assignment_id=submission.assignment_id))
    return render_template("grade_submission.html", submission=submission)

@app.route('/download/<filename>')
@login_required
def download_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/faculty/add_announcement', methods=['GET', 'POST'])
@login_required
def add_announcement():
    if not isinstance(current_user, Faculty):
        return redirect(url_for('login'))
    if request.method == 'POST':
        title = request.form['title']
        content = request.form['content']
        announcement = Announcement(title=title, content=content, faculty_id=current_user.id)
        db.session.add(announcement)
        db.session.commit()
        flash('Announcement added successfully!')
        return redirect(url_for('faculty_dashboard'))
    return render_template("add_announcement.html")

@app.route('/announcements')
@login_required
def view_announcements():
    announcements = Announcement.query.order_by(Announcement.created_on.desc()).all()
    return render_template("view_announcements.html", announcements=announcements)

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        if 'update_profile' in request.form:
            name = request.form['name']
            email = request.form['email']
            if isinstance(current_user, Student):
                department = request.form['department']
                current_user.name = name
                current_user.email = email
                current_user.department = department
            else:
                current_user.name = name
                current_user.email = email
            db.session.commit()
            flash('Profile updated successfully!')
        elif 'change_password' in request.form:
            current_password = request.form['current_password']
            new_password = request.form['new_password']
            confirm_password = request.form['confirm_password']

            if not check_password_hash(current_user.password, current_password):
                flash('Current password is incorrect!')
                return redirect(url_for('profile'))

            if new_password != confirm_password:
                flash('New passwords do not match!')
                return redirect(url_for('profile'))

            current_user.password = generate_password_hash(new_password)
            db.session.commit()
            flash('Password changed successfully!')
        return redirect(url_for('profile'))
    return render_template("profile.html")

@app.route('/notifications')
@login_required
def notifications():
    user_notifications = Notification.query.filter_by(user_id=current_user.get_id()).order_by(Notification.created_on.desc()).all()
    return render_template("notifications.html", notifications=user_notifications)

@app.route('/mark_notification_read/<int:notification_id>')
@login_required
def mark_notification_read(notification_id):
    notification = Notification.query.get_or_404(notification_id)
    if notification.user_id == current_user.get_id():
        notification.is_read = True
        db.session.commit()
    return redirect(url_for('notifications'))

@app.route('/assignment/<int:assignment_id>/comments', methods=['GET', 'POST'])
@login_required
def assignment_comments(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)
    if request.method == 'POST':
        content = request.form['content']
        comment = Comment(assignment_id=assignment_id, user_id=current_user.get_id(), content=content)
        db.session.add(comment)
        db.session.commit()
        flash('Comment added successfully!')
        return redirect(url_for('assignment_comments', assignment_id=assignment_id))
    comments = Comment.query.filter_by(assignment_id=assignment_id).order_by(Comment.created_on.asc()).all()
    return render_template("assignment_comments.html", assignment=assignment, comments=comments)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)

from flask import Flask, request, render_template, redirect, url_for
import sqlite3
import logging
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'your_secret_key'

logging.basicConfig(filename='employee_management.log', level=logging.INFO,
                    format='%(asctime)s:%(levelname)s:%(message)s')

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

def get_db_connection():
    conn = sqlite3.connect('employee_management.db')
    conn.row_factory = sqlite3.Row
    return conn

def initialize_db():
    try:
        conn = get_db_connection()
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS empd (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                post TEXT NOT NULL,
                salary INTEGER NOT NULL
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emp_id INTEGER NOT NULL,
                review TEXT NOT NULL,
                FOREIGN KEY (emp_id) REFERENCES empd (id)
            )
        ''')
        conn.commit()
        conn.close()
    except sqlite3.Error as err:
        logging.error(f"Error initializing database: {err}")

class User(UserMixin):
    def __init__(self, id, username, role):
        self.id = id
        self.username = username
        self.role = role

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM users WHERE id = ?', (int(user_id),))
    user = c.fetchone()
    conn.close()
    if user:
        return User(user['id'], user['username'], user['role'])
    return None

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db_connection()
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user['password'], password):
            user_obj = User(user['id'], user['username'], user['role'])
            login_user(user_obj)
            logging.info(f"User logged in: {username}")
            return redirect(url_for('home'))
        else:
            return "Invalid credentials", 401
    return render_template('login.html')
    

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']

        # Generate hashed password using pbkdf2:sha256 method
        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')

        conn = get_db_connection()
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE username = ?', (username,))
        existing_user = c.fetchone()

        if existing_user:
            conn.close()
            return "Username already exists. Please choose a different username.", 400

        try:
            c.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)', (username, hashed_password, role))
            conn.commit()
            conn.close()
            logging.info(f"User registered: {username}")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            conn.close()
            return "Error registering user. Please try again later.", 500

    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    username = current_user.username if current_user.is_authenticated else 'Anonymous'
    logout_user()
    logging.info(f"User logged out: {username}")
    return redirect(url_for('login'))

from functools import wraps

def role_required(role):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if current_user.role != role:
                return "Access denied", 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@app.route('/add', methods=['GET'])
@login_required
@role_required('admin')
def add_employee_form():
    return render_template('add_employee.html')

@app.route('/add', methods=['POST'])
@login_required
@role_required('admin')
def add_employee():
    try:
        Id = request.form['id'].strip()
        Name = request.form['name'].strip()
        Post = request.form['post'].strip()
        Salary = request.form['salary'].strip()

        if not Id.isdigit() or not Salary.isdigit():
            return "Invalid ID or Salary. Please enter numeric values.", 400

        conn = get_db_connection()
        c = conn.cursor()
        if check_employee(Id, c):
            conn.close()
            return "Employee already exists. Try Again.", 400
        else:
            data = (int(Id), Name, Post, int(Salary))
            c.execute('INSERT INTO empd VALUES (?, ?, ?, ?)', data)
            conn.commit()
            conn.close()
            logging.info(f"Added Employee: {Id}, {Name}, {Post}, {Salary}")
            return redirect(url_for('home'))
    except sqlite3.Error as err:
        logging.error(f"Error adding employee: {err}")
        return str(err), 500

@app.route('/promote', methods=['GET'])
@login_required
@role_required('admin')
def promote_employee_form():
    return render_template('promote_employee.html')

@app.route('/promote', methods=['POST'])
@login_required
@role_required('admin')
def promote_employee():
    try:
        Id = request.form['id'].strip()
        Amount = request.form['amount'].strip()
        Designation = request.form['designation'].strip()

        if not Id.isdigit() or not Amount.isdigit():
            return "Invalid ID or Amount. Please enter numeric values.", 400

        conn = get_db_connection()
        c = conn.cursor()
        if not check_employee(Id, c):
            conn.close()
            return "Employee does not exist. Try Again.", 400
        else:
            c.execute('SELECT salary FROM empd WHERE id = ?', (int(Id),))
            r = c.fetchone()
            t = r['salary'] + int(Amount)
            c.execute('UPDATE empd SET salary = ?, post = ? WHERE id = ?', (t, Designation, int(Id)))
            conn.commit()
            conn.close()
            logging.info(f"Promoted Employee: {Id}, Increase in Salary: {Amount}, New Designation: {Designation}")
            return redirect(url_for('home'))
    except sqlite3.Error as err:
        logging.error(f"Error promoting employee: {err}")
        return str(err), 500

@app.route('/remove', methods=['GET'])
@login_required
@role_required('admin')
def remove_employee_form():
    return render_template('remove_employee.html')

@app.route('/remove', methods=['POST'])
@login_required
@role_required('admin')
def remove_employee():
    try:
        Id = request.form['id'].strip()

        if not Id.isdigit():
            return "Invalid ID. Please enter a numeric value.", 400

        conn = get_db_connection()
        c = conn.cursor()
        if not check_employee(Id, c):
            conn.close()
            return "Employee does not exist. Try Again.", 400
        else:
            c.execute('DELETE FROM empd WHERE id = ?', (int(Id),))
            conn.commit()
            conn.close()
            logging.info(f"Removed Employee: {Id}")
            return redirect(url_for('home'))
    except sqlite3.Error as err:
        logging.error(f"Error removing employee: {err}")
        return str(err), 500

@app.route('/')
@login_required
def home():
    try:
        conn = get_db_connection()
        c = conn.cursor()
        c.execute('SELECT * FROM empd')
        employees = c.fetchall()
        conn.close()
        return render_template('index.html', employees=employees)
    except sqlite3.Error as err:
        logging.error(f"Error fetching employees: {err}")
        return str(err), 500

@app.route('/search', methods=['GET'])
@login_required
def search_employee():
    try:
        name = request.args.get('name', '').strip()
        conn = get_db_connection()
        c = conn.cursor()
        c.execute('SELECT * FROM empd WHERE name LIKE ?', ('%' + name + '%',))
        employees = c.fetchall()
        conn.close()
        return render_template('display.html', employees=employees)
    except sqlite3.Error as err:
        logging.error(f"Error searching employee: {err}")
        return str(err), 500

@app.route('/update', methods=['GET'])
@login_required
@role_required('admin')
def update_employee_form():
    return render_template('update_employee.html')

@app.route('/update', methods=['POST'])
@login_required
@role_required('admin')
def update_employee():
    try:
        Id = request.form['id'].strip()

        if not Id.isdigit():
            return "Invalid ID. Please enter a numeric value.", 400

        field = request.form['field'].strip().lower()
        newValue = request.form['newValue'].strip()

        conn = get_db_connection()
        c = conn.cursor()
        if not check_employee(Id, c):
            conn.close()
            return "Employee does not exist. Try Again.", 400

        if field == 'name':
            c.execute('UPDATE empd SET name = ? WHERE id = ?', (newValue, int(Id)))
        elif field == 'post':
            c.execute('UPDATE empd SET post = ? WHERE id = ?', (newValue, int(Id)))
        elif field == 'salary' and newValue.isdigit():
            c.execute('UPDATE empd SET salary = ? WHERE id = ?', (int(newValue), int(Id)))
        else:
            conn.close()
            return "Invalid field or value. Please try again.", 400

        conn.commit()
        conn.close()
        logging.info(f"Updated Employee {Id}: {field} to {newValue}")
        return redirect(url_for('home'))
    except sqlite3.Error as err:
        logging.error(f"Error updating employee: {err}")
        return str(err), 500

@app.route('/add_review', methods=['GET'])
@login_required
@role_required('manager')
def add_review_form():
    return render_template('add_review.html')

@app.route('/add_review', methods=['POST'])
@login_required
@role_required('manager')
def add_review():
    try:
        emp_id = request.form['emp_id'].strip()
        review = request.form['review'].strip()

        if not emp_id.isdigit():
            return "Invalid Employee ID. Please enter a numeric value.", 400

        conn = get_db_connection()
        c = conn.cursor()
        if not check_employee(emp_id, c):
            conn.close()
            return "Employee does not exist. Try Again.", 400

        c.execute('INSERT INTO performance (emp_id, review) VALUES (?, ?)', (int(emp_id), review))
        conn.commit()
        conn.close()
        logging.info(f"Added Performance Review for Employee ID: {emp_id}")
        return redirect(url_for('home'))
    except sqlite3.Error as err:
        logging.error(f"Error adding performance review: {err}")
        return str(err), 500


@app.route('/display_reviews', methods=['GET'])
@login_required
def display_reviews():
    try:
        conn = get_db_connection()
        c = conn.cursor()
        c.execute('SELECT * FROM performance')
        reviews = c.fetchall()
        conn.close()
        return render_template('reviews.html', reviews=reviews)
    except sqlite3.Error as err:
        logging.error(f"Error displaying reviews: {err}")
        return str(err), 500

@app.route('/display', methods=['GET'])
@login_required
def display_employees():
    try:
        conn = get_db_connection()
        c = conn.cursor()
        c.execute('SELECT * FROM empd')
        employees = c.fetchall()
        conn.close()
        return render_template('display.html', employees=employees)
    except sqlite3.Error as err:
        logging.error(f"Error displaying employees: {err}")
        return str(err), 500

if __name__ == "__main__":
    initialize_db()
    app.run(debug=True)


import os
import uuid
import re
from functools import wraps

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash
)

from werkzeug.utils import secure_filename
from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)

from database import get_connection, create_tables

from matching import (
    calculate_similarity,
    calculate_image_similarity
)


app = Flask(__name__)

# -----------------------------
# CONFIGURATION
# -----------------------------

app.secret_key = (
    os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)
)

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

UPLOAD_FOLDER = os.path.join(app.static_folder, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

create_tables()


# -----------------------------
# HELPER FUNCTIONS
# -----------------------------

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def normalize_category(category):
    category = category.strip().lower()

    if category.endswith("ies") and len(category) > 4:
        category = category[:-3] + "y"

    elif category.endswith("s") and not category.endswith("ss"):
        category = category[:-1]

    return category


# -----------------------------
# STAFF LOGIN PROTECTION
# -----------------------------

def staff_required(view_function):

    @wraps(view_function)
    def wrapped_view(*args, **kwargs):

        if "staff_id" not in session:
            flash("Please log in as airport staff first.", "error")
            return redirect(url_for("staff_login"))

        return view_function(*args, **kwargs)

    return wrapped_view


# -----------------------------
# PASSENGER LOGIN PROTECTION
# -----------------------------

def user_required(view_function):

    @wraps(view_function)
    def wrapped_view(*args, **kwargs):

        if "user_id" not in session:
            flash("Please log in first.", "error")
            return redirect(url_for("user_login"))

        return view_function(*args, **kwargs)

    return wrapped_view


# -----------------------------
# SAVE LOST / FOUND REPORT
# -----------------------------

def save_report(report_type):

    is_lost = report_type == "Lost"

    template = (
        "report_lost.html" if is_lost
        else "report_found.html"
    )

    item_name = request.form.get("item_name", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    airport = request.form.get("airport", "").strip()
    location = request.form.get("location", "").strip()

    contact_name = request.form.get("contact_name", "").strip()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()

    date_field = "lost_date" if is_lost else "found_date"
    time_field = "lost_time" if is_lost else "found_time"

    report_date = request.form.get(date_field, "").strip()
    report_time = request.form.get(time_field, "").strip()

    required_fields = [
        item_name,
        category,
        description,
        airport,
        location,
        report_date,
        contact_name,
        email,
        phone
    ]

    if not all(required_fields):
        return render_template(
            template,
            error="Please fill in all required fields."
        ), 400

    image_filename = None

    image = request.files.get("item_image")

    if image and image.filename:

        if not allowed_file(image.filename):
            return render_template(
                template,
                error="Upload a JPG, JPEG, PNG, or WEBP image."
            ), 400

        safe_name = secure_filename(image.filename)

        if not safe_name or "." not in safe_name:
            return render_template(
                template,
                error="The image filename is invalid."
            ), 400

        extension = safe_name.rsplit(".", 1)[1].lower()

        image_filename = f"{uuid.uuid4().hex}.{extension}"

        image_path = os.path.join(
            UPLOAD_FOLDER,
            image_filename
        )

        image.save(image_path)

    # Connect lost report to logged-in passenger.
    # Found reports are submitted by staff.
    user_id = session.get("user_id") if is_lost else None

    connection = get_connection()

    try:

        cursor = connection.execute(
            """
            INSERT INTO items (
                report_type,
                item_name,
                category,
                description,
                airport,
                location,
                report_date,
                report_time,
                contact_name,
                email,
                phone,
                image_filename,
                user_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_type,
                item_name,
                category,
                description,
                airport,
                location,
                report_date,
                report_time,
                contact_name,
                email,
                phone,
                image_filename,
                user_id
            )
        )

        report_id = cursor.lastrowid

        connection.commit()

    except Exception:

        connection.rollback()

        if image_filename:
            image_path = os.path.join(
                UPLOAD_FOLDER,
                image_filename
            )

            if os.path.exists(image_path):
                os.remove(image_path)

        app.logger.exception("Could not save item report.")

        raise

    finally:
        connection.close()

    return render_template(
        template,
        success=(
            f"Your {report_type.lower()} item report was submitted "
            f"successfully! Report ID: {report_id}"
        )
    )


# -----------------------------
# HOME PAGE
# -----------------------------

@app.route("/")
def home():

    return render_template("index.html")


# =================================================
# PASSENGER REGISTRATION
# =================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if "user_id" in session:
        return redirect(url_for("user_dashboard"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if not all([name, email, phone, password]):

            flash("Please fill in all fields.", "error")

            return render_template("register.html")

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):

            flash("Please enter a valid email address.", "error")

            return render_template("register.html")

        if len(password) < 8:

            flash(
                "Password must contain at least 8 characters.",
                "error"
            )

            return render_template("register.html")

        password_hash = generate_password_hash(password)

        connection = get_connection()

        try:

            connection.execute(
                """
                INSERT INTO users (
                    name,
                    email,
                    phone,
                    password_hash
                )
                VALUES (?, ?, ?, ?)
                """,
                (name, email, phone, password_hash)
            )

            connection.commit()

            flash(
                "Registration successful! Please log in.",
                "success"
            )

            return redirect(url_for("user_login"))

        except Exception as error:

            connection.rollback()

            if "UNIQUE constraint failed" in str(error):

                flash(
                    "This email is already registered.",
                    "error"
                )

            else:

                app.logger.exception("Registration failed.")

                flash(
                    "Registration failed. Please try again.",
                    "error"
                )

        finally:
            connection.close()

    return render_template("register.html")


# =================================================
# PASSENGER LOGIN
# =================================================

@app.route("/login", methods=["GET", "POST"])
def user_login():

    if "user_id" in session:
        return redirect(url_for("user_dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_connection()

        try:

            user = connection.execute(
                """
                SELECT *
                FROM users
                WHERE email = ?
                """,
                (email,)
            ).fetchone()

        finally:
            connection.close()

        if user and check_password_hash(
            user["password_hash"],
            password
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["user_name"] = user["name"]

            flash("Welcome! Login successful.", "success")

            return redirect(url_for("user_dashboard"))

        flash("Invalid email or password.", "error")

    return render_template("user_login.html")


# =================================================
# PASSENGER LOGOUT
# =================================================

@app.route("/logout", methods=["POST"])
@user_required
def user_logout():

    session.clear()

    flash(
        "You have logged out successfully.",
        "success"
    )

    return redirect(url_for("home"))


# =================================================
# PASSENGER DASHBOARD
# =================================================

@app.route("/dashboard")
@user_required
def user_dashboard():

    connection = get_connection()

    try:

        total_reports = connection.execute(
            """
            SELECT COUNT(*)
            FROM items
            WHERE user_id = ?
            """,
            (session["user_id"],)
        ).fetchone()[0]

    finally:
        connection.close()

    return render_template(
        "user_dashboard.html",
        user_name=session.get("user_name"),
        total_reports=total_reports
    )


# =================================================
# PASSENGER MY REPORTS
# =================================================

@app.route("/my-reports")
@user_required
def my_reports():

    connection = get_connection()

    try:

        reports = connection.execute(
            """
            SELECT *
            FROM items
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (session["user_id"],)
        ).fetchall()

    finally:
        connection.close()

    return render_template(
        "my_reports.html",
        reports=reports
    )


# =================================================
# STAFF LOGIN
# =================================================

@app.route("/staff/login", methods=["GET", "POST"])
def staff_login():

    if "staff_id" in session:
        return redirect(url_for("show_matches"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        connection = get_connection()

        try:

            staff = connection.execute(
                """
                SELECT *
                FROM staff
                WHERE username = ?
                """,
                (username,)
            ).fetchone()

        finally:
            connection.close()

        if staff and check_password_hash(
            staff["password_hash"],
            password
        ):

            session.clear()

            session["staff_id"] = staff["id"]
            session["staff_name"] = staff["name"]

            flash("Login successful.", "success")

            return redirect(url_for("show_matches"))

        flash("Invalid username or password.", "error")

    return render_template("staff_login.html")


# =================================================
# STAFF LOGOUT
# =================================================

@app.route("/staff/logout", methods=["POST"])
@staff_required
def staff_logout():

    session.clear()

    flash(
        "You have logged out successfully.",
        "success"
    )

    return redirect(url_for("home"))


# =================================================
# REPORT LOST ITEM - PASSENGER ONLY
# =================================================

@app.route("/report/lost", methods=["GET", "POST"])
@user_required
def report_lost():

    if request.method == "POST":
        return save_report("Lost")

    return render_template("report_lost.html")


# =================================================
# REPORT FOUND ITEM - STAFF ONLY
# =================================================

@app.route("/report/found", methods=["GET", "POST"])
@staff_required
def report_found():

    if request.method == "POST":
        return save_report("Found")

    return render_template("report_found.html")


# =================================================
# BROWSE ITEMS - HIDE CONTACT DETAILS
# =================================================

@app.route("/items")
def browse_items():

    connection = get_connection()

    try:

        rows = connection.execute(
            """
            SELECT *
            FROM items
            ORDER BY id DESC
            """
        ).fetchall()

        items = []

        for row in rows:

            item = dict(row)

            # Hide private contact details.
            

            # Do not expose account IDs.
            item.pop("user_id", None)

            items.append(item)

    finally:
        connection.close()

    return render_template(
        "items.html",
        items=items
    )


# =================================================
# AI MATCHING: SBERT + CLIP
# STAFF ONLY
# =================================================

@app.route("/matches")
@staff_required
def show_matches():

    connection = get_connection()

    try:

        lost_rows = connection.execute(
            """
            SELECT *
            FROM items
            WHERE LOWER(TRIM(report_type)) = 'lost'
            ORDER BY id DESC
            """
        ).fetchall()

        found_rows = connection.execute(
            """
            SELECT *
            FROM items
            WHERE LOWER(TRIM(report_type)) = 'found'
            ORDER BY id DESC
            """
        ).fetchall()

    finally:
        connection.close()

    matches = []

    # Compare every Lost report against every Found report.
    for lost_row in lost_rows:

        for found_row in found_rows:

            lost_item = dict(lost_row)
            found_item = dict(found_row)

            lost_category = normalize_category(
                lost_item.get("category", "")
            )

            found_category = normalize_category(
                found_item.get("category", "")
            )

            # Compare only matching categories.
            if lost_category != found_category:
                continue

            # SBERT text similarity.
            text_score = calculate_similarity(
                lost_item,
                found_item
            )

            text_score = round(
                max(0.0, min(100.0, float(text_score))),
                2
            )

            # CLIP image similarity.
            image_score = None

            lost_filename = lost_item.get("image_filename")
            found_filename = found_item.get("image_filename")

            if lost_filename and found_filename:

                lost_path = os.path.join(
                    UPLOAD_FOLDER,
                    os.path.basename(lost_filename)
                )

                found_path = os.path.join(
                    UPLOAD_FOLDER,
                    os.path.basename(found_filename)
                )

                try:

                    image_score = calculate_image_similarity(
                        lost_path,
                        found_path
                    )

                    image_score = round(
                        max(0.0, min(100.0, float(image_score))),
                        2
                    )

                except (OSError, ValueError) as error:

                    app.logger.warning(
                        "Image comparison failed: %s",
                        error
                    )

            matches.append({
                "lost": lost_item,
                "found": found_item,
                "score": text_score,
                "image_score": image_score
            })

    # Sort by text similarity.
    matches.sort(
        key=lambda match: match["score"],
        reverse=True
    )

    return render_template(
        "matches.html",
        matches=matches
    )


# =================================================
# HANDLE LARGE IMAGE UPLOADS
# =================================================

@app.errorhandler(413)
def file_too_large(error):

    return (
        "Image is too large. Please upload an image smaller than 5 MB.",
        413
    )


# =================================================
# RUN APPLICATION
# =================================================

if __name__ == "__main__":
    app.run(debug=True)

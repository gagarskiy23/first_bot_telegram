import os
import functools
from flask import Flask, render_template, request, redirect, url_for, session, flash
from dotenv import load_dotenv
from db import Database
from models import Survey

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret")
WEB_PASSWORD = os.getenv("WEB_PASSWORD", "admin")


def login_required(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_stats():
    if not session.get("logged_in"):
        return {}
    db = Database()
    surveys = db.get_surveys()
    total_surveys = len(surveys)
    total_participants = 0
    for s in surveys:
        r = db.get_results(s.id)
        total_participants += r["total_responses"]
    return dict(total_surveys=total_surveys, total_participants=total_participants)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("password") == WEB_PASSWORD:
            session["logged_in"] = True
            return redirect(url_for("dashboard"))
        flash("Неверный пароль", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("logged_in", None)
    return redirect(url_for("login"))


@app.route("/")
def landing():
    return render_template("landing.html")

@app.route("/admin")
@login_required
def dashboard():
    db = Database()
    surveys = db.get_surveys()
    results = []
    for s in surveys:
        r = db.get_results(s.id)
        results.append((s, r["total_responses"], r["questions"]))
    return render_template("dashboard.html", results=results)


@app.route("/survey/new", methods=["GET", "POST"])
@login_required
def survey_new():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        desc = request.form.get("description", "").strip()
        msg = request.form.get("completion_message", "").strip()
        if not title:
            flash("Название обязательно", "danger")
            return render_template("survey_form.html", survey=None)
        if not msg:
            msg = "Спасибо! Ваши ответы сохранены."
        db = Database()
        db.create_survey(title, desc, msg)
        flash("Опрос создан!", "success")
        return redirect(url_for("dashboard"))
    return render_template("survey_form.html", survey=None)


@app.route("/survey/<int:survey_id>")
@login_required
def survey_detail(survey_id):
    db = Database()
    survey = db.get_survey(survey_id)
    if not survey:
        flash("Опрос не найден", "danger")
        return redirect(url_for("dashboard"))
    questions = db.get_questions(survey_id)
    return render_template("survey_detail.html", survey=survey, questions=questions)


@app.route("/survey/<int:survey_id>/edit", methods=["GET", "POST"])
@login_required
def survey_edit(survey_id):
    db = Database()
    survey = db.get_survey(survey_id)
    if not survey:
        flash("Опрос не найден", "danger")
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        desc = request.form.get("description", "").strip()
        msg = request.form.get("completion_message", "").strip()
        if not title:
            flash("Название обязательно", "danger")
            return render_template("survey_form.html", survey=survey)
        if not msg:
            msg = "Спасибо! Ваши ответы сохранены."
        db.update_survey(survey_id, title, desc, msg)
        flash("Опрос обновлён!", "success")
        return redirect(url_for("survey_detail", survey_id=survey_id))
    return render_template("survey_form.html", survey=survey)


@app.route("/survey/<int:survey_id>/toggle", methods=["POST"])
@login_required
def survey_toggle(survey_id):
    db = Database()
    is_active = db.toggle_survey(survey_id)
    flash(f"Опрос {'активирован' if is_active else 'деактивирован'}", "success")
    return redirect(url_for("survey_detail", survey_id=survey_id))


@app.route("/survey/<int:survey_id>/question/add", methods=["GET", "POST"])
@login_required
def question_add(survey_id):
    db = Database()
    survey = db.get_survey(survey_id)
    if not survey:
        flash("Опрос не найден", "danger")
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        text = request.form.get("text", "").strip()
        qtype = request.form.get("type", "")
        if not text:
            flash("Текст вопроса обязателен", "danger")
            return render_template("survey_form.html", survey=survey, adding_question=True)
        options = None
        if qtype == "multiple":
            raw = request.form.get("options", "")
            options = [o.strip() for o in raw.split("\n") if o.strip()]
            if len(options) < 2:
                flash("Для выбора нужно минимум 2 варианта", "danger")
                return render_template("survey_detail.html", survey=survey,
                                       questions=db.get_questions(survey_id),
                                       adding_question=True, form_text=text, form_type=qtype, form_options=raw)
        db.add_question(survey_id, text, qtype, options)
        flash("Вопрос добавлен!", "success")
        return redirect(url_for("survey_detail", survey_id=survey_id))
    return render_template("survey_detail.html", survey=survey,
                           questions=db.get_questions(survey_id), adding_question=True)


@app.route("/survey/<int:survey_id>/question/<int:question_id>/delete", methods=["POST"])
@login_required
def question_delete(survey_id, question_id):
    db = Database()
    db.delete_question(question_id)
    flash("Вопрос удалён", "success")
    return redirect(url_for("survey_detail", survey_id=survey_id))


@app.route("/survey/<int:survey_id>/results")
@login_required
def survey_results(survey_id):
    db = Database()
    survey = db.get_survey(survey_id)
    if not survey:
        flash("Опрос не найден", "danger")
        return redirect(url_for("dashboard"))
    data = db.get_results(survey_id)
    individuals = db.get_individual_results(survey_id)
    return render_template("results.html", survey=survey, data=data, individuals=individuals)


@app.route("/admins", methods=["GET", "POST"])
@login_required
def admins():
    db = Database()
    if request.method == "POST":
        try:
            uid = int(request.form.get("user_id", "").strip())
            db.add_admin(uid)
            flash(f"Администратор {uid} добавлен", "success")
        except (ValueError, TypeError):
            flash("Некорректный ID", "danger")
    admin_ids = db.get_admins()
    return render_template("admins.html", admin_ids=admin_ids)


@app.route("/admins/<int:user_id>/remove", methods=["POST"])
@login_required
def admin_remove(user_id):
    db = Database()
    db.remove_admin(user_id)
    flash(f"Администратор {user_id} удалён", "success")
    return redirect(url_for("admins"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

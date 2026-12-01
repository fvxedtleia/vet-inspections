"""Веб-приложение «ВетЖурнал» — учёт и планирование ветеринарных осмотров.

Запуск:
    python app.py
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

import config
from core import db
from core import rules

app = Flask(__name__)
app.config["SECRET_KEY"] = config.SECRET_KEY

db.init_db()


def ensure_default_users() -> None:
    """При первом запуске создаёт администратора и ветврача."""
    if db.count_users() > 0:
        return
    db.create_user("admin", generate_password_hash("admin123"), "Администратор хозяйства", "admin")
    db.create_user("vet", generate_password_hash("vet123"), "Смирнова Ольга (ветврач)", "vet")


ensure_default_users()

# На хостинге с непостоянным диском (Render и т. п.) база после перезапуска пустая.
# Переменная окружения AUTO_SEED=1 наполняет её демо-данными, чтобы сайт не был пустым.
if config.AUTO_SEED and not db.list_animals():
    from core.seed import seed_demo

    seed_demo()


# --------------------------------------------------------------------- #
# Авторизация
# --------------------------------------------------------------------- #
@app.before_request
def load_user():
    user_id = session.get("user_id")
    g.user = db.get_user(user_id) if user_id else None


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            flash("Сначала войдите в систему", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login", next=request.path))
        if g.user["role"] != "admin":
            flash("Действие доступно только администратору хозяйства", "error")
            return redirect(url_for("index"))
        return view(*args, **kwargs)

    return wrapper


@app.context_processor
def inject_globals():
    return {
        "current_user": g.get("user"),
        "STATUS_LABELS": rules.STATUS_LABELS,
        "ROLE_LABELS": rules.ROLE_LABELS,
        "ANIMAL_STATUS_LABELS": rules.ANIMAL_STATUS_LABELS,
        "SEX_LABELS": rules.SEX_LABELS,
        "ACTION_LABELS": rules.ACTION_LABELS,
        "KINDS": rules.INSPECTION_KINDS,
        "SPECIES": rules.SPECIES,
        "animal_age": rules.animal_age,
        "now": db.now_dt(),
    }


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        user = db.get_user_by_username(username)

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            db.log_action(user["id"], "login", "user", user["id"], "Вход в систему")
            flash(f"Здравствуйте, {user['full_name']}!", "success")
            return redirect(request.args.get("next") or url_for("index"))

        flash("Неверный логин или пароль", "error")

    return render_template("login.html", page="login")


@app.get("/logout")
def logout():
    session.clear()
    flash("Вы вышли из системы", "success")
    return redirect(url_for("login"))


# --------------------------------------------------------------------- #
# Главная
# --------------------------------------------------------------------- #
@app.get("/")
@login_required
def index():
    data = db.dashboard()
    now = db.now_dt()
    overdue_items = [{"row": r, "overdue": True} for r in data["overdue"]]
    return render_template(
        "index.html",
        page="index",
        data=data,
        overdue_items=overdue_items,
        animals_count=db.count_animals(active_only=True),
    )


# --------------------------------------------------------------------- #
# Животные
# --------------------------------------------------------------------- #
@app.get("/animals")
@login_required
def animals_page():
    q = (request.args.get("q") or "").strip()
    status = request.args.get("status") or ""
    rows = db.list_animals(status=status or None, q=q or None)
    return render_template(
        "animals.html",
        page="animals",
        rows=rows,
        q=q,
        status=status,
    )


@app.post("/animals/new")
@admin_required
def animal_new():
    tag = (request.form.get("tag_number") or "").strip()
    species = (request.form.get("species") or "").strip()
    if not tag or not species:
        flash("Укажите бирку и вид животного", "error")
        return redirect(url_for("animals_page"))

    birth_date = (request.form.get("birth_date") or "").strip()
    if birth_date and birth_date > datetime.now().strftime("%Y-%m-%d"):
        flash("Дата рождения не может быть в будущем", "error")
        return redirect(url_for("animals_page"))

    try:
        animal_id = db.create_animal(
            tag_number=tag,
            species=species,
            breed=request.form.get("breed", ""),
            nickname=request.form.get("nickname", ""),
            sex=request.form.get("sex", "female"),
            birth_date=birth_date,
            location=request.form.get("location", ""),
            notes=request.form.get("notes", ""),
        )
    except Exception:  # noqa: BLE001 — например, повтор бирки
        flash("Животное с такой биркой уже есть в базе", "error")
        return redirect(url_for("animals_page"))

    db.log_action(g.user["id"], "create", "animal", animal_id, f"Добавлено животное, бирка {tag}")
    flash("Животное добавлено в базу", "success")
    return redirect(url_for("animal_page", animal_id=animal_id))


@app.get("/animals/<int:animal_id>")
@login_required
def animal_page(animal_id: int):
    animal = db.get_animal(animal_id)
    if not animal:
        abort(404)

    now = db.now_dt()
    history = []
    for row in db.animal_inspections(animal_id):
        history.append(
            {
                "row": row,
                "overdue": rules.is_overdue(row, now),
                "can_complete": rules.can_complete(row, g.user),
                "can_cancel": rules.can_cancel(row, g.user),
            }
        )

    # Значения формы планирования по умолчанию: завтра в 10:00.
    default_day = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    return render_template(
        "animal.html",
        page="animals",
        animal=animal,
        history=history,
        default_date=default_day,
        default_time="10:00",
        today=now.strftime("%Y-%m-%d"),
    )


@app.post("/animals/<int:animal_id>/plan")
@login_required
def plan_inspection(animal_id: int):
    animal = db.get_animal(animal_id)
    if not animal:
        abort(404)

    kind = (request.form.get("kind") or "").strip()
    date_value = request.form.get("date", "")
    time_value = request.form.get("time", "")
    comment = request.form.get("comment", "")

    if kind not in rules.INSPECTION_KINDS:
        flash("Выберите вид осмотра из списка", "error")
        return redirect(url_for("animal_page", animal_id=animal_id))

    try:
        planned_at = rules.parse_form_datetime(date_value, time_value)
    except ValueError:
        flash("Заполните дату и время осмотра", "error")
        return redirect(url_for("animal_page", animal_id=animal_id))

    now = db.now_dt()
    errors = rules.validate_planning(animal["status"], planned_at, now, max_days=config.MAX_PLAN_DAYS)

    existing = db.planned_datetimes_for_animal(animal_id)
    if rules.has_same_day_conflict(existing, planned_at):
        errors.append("У этого животного уже есть запланированный осмотр на этот день.")

    if errors:
        for error in errors:
            flash(error, "error")
        return redirect(url_for("animal_page", animal_id=animal_id))

    planned_text = rules.fmt_dt(planned_at)
    try:
        inspection_id = db.create_inspection(animal_id, g.user["id"], kind, planned_text, comment)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("animal_page", animal_id=animal_id))

    db.log_action(
        g.user["id"], "create", "inspection", inspection_id,
        f"Бирка {animal['tag_number']}: {kind} на {planned_text}",
    )
    flash("Осмотр запланирован", "success")
    return redirect(url_for("animal_page", animal_id=animal_id))


@app.post("/animals/<int:animal_id>/status")
@admin_required
def animal_status(animal_id: int):
    animal = db.get_animal(animal_id)
    if not animal:
        abort(404)

    new_status = request.form.get("status", "")
    if new_status not in ("active", "archived"):
        flash("Неизвестный статус", "error")
        return redirect(url_for("animal_page", animal_id=animal_id))

    if new_status == "archived":
        # Нельзя вывести животное, если у него есть незакрытые планы.
        planned = [dt for dt in db.planned_datetimes_for_animal(animal_id)]
        if planned:
            flash("Нельзя отметить выбытие: у животного есть запланированные осмотры. Сначала отмените их.", "error")
            return redirect(url_for("animal_page", animal_id=animal_id))

    db.set_animal_status(animal_id, new_status)
    action = "archive" if new_status == "archived" else "restore"
    db.log_action(g.user["id"], action, "animal", animal_id, f"Бирка {animal['tag_number']}")
    flash("Статус животного обновлён", "success")
    return redirect(url_for("animal_page", animal_id=animal_id))


# --------------------------------------------------------------------- #
# Осмотры
# --------------------------------------------------------------------- #
@app.get("/inspections")
@login_required
def inspections_page():
    status = request.args.get("status") or ""
    kind = request.args.get("kind") or ""
    animal_id = request.args.get("animal_id")
    animal_id = int(animal_id) if animal_id and animal_id.isdigit() else None
    date_from = request.args.get("date_from") or ""
    date_to = request.args.get("date_to") or ""

    now = db.now_dt()
    query_status = "planned" if status == "overdue" else (status or None)
    rows = db.list_inspections(
        status=query_status,
        kind=kind or None,
        animal_id=animal_id,
        date_from=date_from or None,
        date_to=date_to or None,
    )

    items = []
    for row in rows:
        overdue = rules.is_overdue(row, now)
        if status == "overdue" and not overdue:
            continue
        items.append(
            {
                "row": row,
                "overdue": overdue,
                "can_complete": rules.can_complete(row, g.user),
                "can_cancel": rules.can_cancel(row, g.user),
            }
        )

    return render_template(
        "inspections.html",
        page="inspections",
        items=items,
        animals=db.list_animals(),
        status=status,
        kind=kind,
        animal_id=animal_id,
        date_from=date_from,
        date_to=date_to,
    )


@app.get("/inspections/<int:inspection_id>")
@login_required
def inspection_page(inspection_id: int):
    inspection = db.get_inspection(inspection_id)
    if not inspection:
        abort(404)

    now = db.now_dt()
    return render_template(
        "inspection.html",
        page="inspections",
        inspection=inspection,
        overdue=rules.is_overdue(inspection, now),
        can_complete=rules.can_complete(inspection, g.user),
        can_cancel=rules.can_cancel(inspection, g.user),
    )


@app.post("/inspections/<int:inspection_id>/complete")
@login_required
def inspection_complete(inspection_id: int):
    inspection = db.get_inspection(inspection_id)
    if not inspection:
        abort(404)

    if not rules.can_complete(inspection, g.user):
        flash("Провести осмотр может только назначенный врач или администратор", "error")
        return redirect(url_for("inspection_page", inspection_id=inspection_id))

    result = (request.form.get("result") or "").strip()
    prescription = (request.form.get("prescription") or "").strip()

    if not result:
        flash("Напишите заключение по итогам осмотра", "error")
        return redirect(url_for("inspection_page", inspection_id=inspection_id))

    db.complete_inspection(inspection_id, result, prescription)
    db.log_action(
        g.user["id"], "complete", "inspection", inspection_id,
        f"Бирка {inspection['tag_number']}: {inspection['kind']}",
    )
    flash("Осмотр отмечен как проведённый", "success")
    return redirect(url_for("inspection_page", inspection_id=inspection_id))


@app.post("/inspections/<int:inspection_id>/cancel")
@login_required
def inspection_cancel(inspection_id: int):
    inspection = db.get_inspection(inspection_id)
    if not inspection:
        abort(404)

    if not rules.can_cancel(inspection, g.user):
        flash("Эту запись нельзя отменить", "error")
        return redirect(url_for("inspection_page", inspection_id=inspection_id))

    db.cancel_inspection(inspection_id)
    db.log_action(
        g.user["id"], "cancel", "inspection", inspection_id,
        f"Бирка {inspection['tag_number']}: {inspection['kind']}",
    )
    flash("Осмотр отменён", "success")
    return redirect(url_for("inspections_page"))


# --------------------------------------------------------------------- #
# Отчёт и журнал
# --------------------------------------------------------------------- #
@app.get("/report")
@login_required
def report_page():
    today = datetime.now().date()
    date_to = request.args.get("date_to") or today.strftime("%Y-%m-%d")
    date_from = request.args.get("date_from") or (today - timedelta(days=29)).strftime("%Y-%m-%d")

    data = db.report(date_from, date_to)
    max_day = max((row["total"] for row in data["days"]), default=0)
    return render_template(
        "report.html",
        page="report",
        data=data,
        date_from=date_from,
        date_to=date_to,
        max_day=max_day,
    )


@app.get("/report.csv")
@login_required
def report_csv():
    today = datetime.now().date()
    date_to = request.args.get("date_to") or today.strftime("%Y-%m-%d")
    date_from = request.args.get("date_from") or (today - timedelta(days=29)).strftime("%Y-%m-%d")
    data = db.report(date_from, date_to)

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Период", f"{date_from} — {date_to}"])
    writer.writerow(["Всего осмотров", data["total"], "Проведено", data["done"],
                     "Запланировано", data["planned"], "Просрочено", data["overdue"],
                     "Отменено", data["cancelled"]])
    writer.writerow([])
    writer.writerow(["Вид осмотра", "Всего", "Проведено"])
    for row in data["kinds"]:
        writer.writerow([row["kind"], row["total"], row["done"]])
    writer.writerow([])
    writer.writerow(["Ветеринарный врач", "Всего", "Проведено"])
    for row in data["vets"]:
        writer.writerow([row["vet"], row["total"], row["done"]])

    content = "\ufeff" + buffer.getvalue()
    return Response(
        content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="vet_report_{date_from}_{date_to}.csv"'},
    )


@app.get("/audit")
@admin_required
def audit_page():
    return render_template("audit.html", page="audit", rows=db.list_audit(limit=200))


@app.get("/healthz")
def healthz():
    return jsonify({"ok": True})


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html", page=""), 404


if __name__ == "__main__":
    app.run(host=config.HOST, port=config.PORT, debug=False)

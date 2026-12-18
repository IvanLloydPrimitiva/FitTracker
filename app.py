"""FitTrack web app: workout schedules, logging, step tracking and macro tracking."""
import calendar
import csv, io, json, math, os, re, secrets, sqlite3, time
from datetime import date, datetime, timedelta
from functools import wraps
from itertools import groupby
from zoneinfo import ZoneInfo

from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template, request,
                   send_from_directory, session)
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

from splits import DAYS, EXERCISE_LIBRARY, TEMPLATES

DATA_DIR = os.environ.get("DATA_DIR", os.path.dirname(os.path.abspath(__file__)))
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "fittrack.db")


def _secret():
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(DATA_DIR, "secret.key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    return open(path).read().strip()


app = Flask(__name__)
app.secret_key = _secret()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(days=365), MAX_CONTENT_LENGTH=64 * 1024)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, pw TEXT);
CREATE TABLE IF NOT EXISTS sets_log(id INTEGER PRIMARY KEY, user_id INTEGER, day TEXT, exercise TEXT,
    sets INTEGER, reps INTEGER, weight REAL);
CREATE TABLE IF NOT EXISTS workout_sets(
    id INTEGER PRIMARY KEY, log_id INTEGER NOT NULL, set_number INTEGER NOT NULL,
    reps INTEGER NOT NULL, weight REAL NOT NULL, UNIQUE(log_id, set_number));
CREATE TABLE IF NOT EXISTS meals(id INTEGER PRIMARY KEY, user_id INTEGER, day TEXT, name TEXT,
    calories REAL, protein REAL, carbs REAL, fat REAL);
CREATE TABLE IF NOT EXISTS steps_log(
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, day TEXT NOT NULL, steps INTEGER NOT NULL,
    UNIQUE(user_id, day));
CREATE TABLE IF NOT EXISTS body_log(
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, day TEXT NOT NULL, weight REAL NOT NULL,
    UNIQUE(user_id, day));
CREATE TABLE IF NOT EXISTS kv(user_id INTEGER, key TEXT, value TEXT, PRIMARY KEY(user_id, key));
CREATE INDEX IF NOT EXISTS i_sets ON sets_log(user_id, day);
CREATE INDEX IF NOT EXISTS i_workout_sets ON workout_sets(log_id, set_number);
CREATE INDEX IF NOT EXISTS i_meals ON meals(user_id, day);
CREATE INDEX IF NOT EXISTS i_steps ON steps_log(user_id, day);
CREATE INDEX IF NOT EXISTS i_body ON body_log(user_id, day);
"""


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
    return g.db


@app.teardown_appcontext
def _close(_):
    d = g.pop("db", None)
    if d:
        d.close()


with sqlite3.connect(DB_PATH) as _c:
    _c.executescript(SCHEMA)
    # Older entries only stored a summary row; expand them so charts/PRs can rely on workout_sets.
    _c.execute(
        "WITH RECURSIVE n(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM n WHERE n<50) "
        "INSERT INTO workout_sets(log_id,set_number,reps,weight) "
        "SELECT l.id, n.n, l.reps, l.weight FROM sets_log l JOIN n ON n.n<=l.sets "
        "WHERE NOT EXISTS (SELECT 1 FROM workout_sets w WHERE w.log_id=l.id)")


# ---------------------------------------------------------------- helpers
def q(sql, *args):
    return db().execute(sql, args).fetchall()


def q1(sql, *args):
    return db().execute(sql, args).fetchone()


def run(sql, *args):
    cur = db().execute(sql, args)
    db().commit()
    return cur


def uid():
    return session["uid"]


def get_kv(key, default=None):
    r = q1("SELECT value FROM kv WHERE user_id=? AND key=?", uid(), key)
    return json.loads(r["value"]) if r else default


def set_kv(key, val):
    run("INSERT OR REPLACE INTO kv VALUES(?,?,?)", uid(), key, json.dumps(val))


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if "uid" not in session:
            return redirect("/login")
        return fn(*a, **kw)
    return wrapper


def now_local():
    try:
        tz = ZoneInfo(request.cookies.get("tz", ""))
    except Exception:
        tz = ZoneInfo("UTC")
    return datetime.now(tz)


def num(key, default=0.0, lo=0.0, hi=100000.0):
    try:
        v = float(request.form.get(key, "").strip() or default)
    except ValueError:
        v = default
    return max(lo, min(hi, v))


def parse_workout_sets():
    reps_values = request.form.getlist("set_reps")
    weights = request.form.getlist("set_weight")

    if not reps_values and not weights:
        count = int(num("sets", 1, 1, 50))
        reps = int(num("reps", 1, 1, 500))
        weight = num("weight", 0, 0, 2000)
        return [
            {"set_number": index, "reps": reps, "weight": weight}
            for index in range(1, count + 1)
        ], None

    if len(reps_values) != len(weights):
        return None, "Enter reps and weight for each set."
    if len(reps_values) > 50:
        return None, "A workout can have at most 50 sets per exercise."

    entries = []
    blank_seen = False
    for index, (reps_text, weight_text) in enumerate(zip(reps_values, weights), 1):
        reps_text, weight_text = reps_text.strip(), weight_text.strip()
        if not reps_text and not weight_text:
            blank_seen = True
            continue
        if blank_seen:
            return None, "Fill sets in order; leave only unused sets blank."
        if not reps_text or not weight_text:
            return None, f"Enter both reps and weight for set {index}."
        try:
            reps, weight = int(reps_text), float(weight_text)
        except ValueError:
            return None, f"Enter valid reps and weight for set {index}."
        if not 1 <= reps <= 500 or not math.isfinite(weight) or not 0 <= weight <= 2000:
            return None, f"Set {index} must have 1-500 reps and 0-2000 weight."
        entries.append({"set_number": index, "reps": reps, "weight": weight})

    if not entries:
        return None, "Enter at least one set."
    return entries, None


def workout_set_rows(workout):
    rows = [dict(row) for row in q(
        "SELECT set_number, reps, weight FROM workout_sets WHERE log_id=? ORDER BY set_number",
        workout["id"])]
    if not rows:
        rows = [
            {"set_number": index, "reps": workout["reps"], "weight": workout["weight"]}
            for index in range(1, workout["sets"] + 1)
        ]
    rows.extend(
        {"set_number": index, "reps": "", "weight": ""}
        for index in range(len(rows) + 1, max(3, len(rows)) + 1)
    )
    return rows


def attach_workout_sets(workouts):
    workouts = list(workouts)
    if not workouts:
        return []
    ids = [workout["id"] for workout in workouts]
    placeholders = ",".join("?" for _ in ids)
    details = q(
        f"SELECT log_id, set_number, reps, weight FROM workout_sets "
        f"WHERE log_id IN ({placeholders}) ORDER BY log_id, set_number",
        *ids)
    by_log = {}
    for detail in details:
        by_log.setdefault(detail["log_id"], []).append(dict(detail))

    result = []
    for workout in workouts:
        row = dict(workout)
        row["set_details"] = by_log.get(workout["id"]) or [
            {"set_number": index, "reps": workout["reps"], "weight": workout["weight"]}
            for index in range(1, workout["sets"] + 1)
        ]
        result.append(row)
    return result


def valid_username(name):
    return re.fullmatch(r"[A-Za-z0-9 ]{3,30}", name) is not None


def valid_password(pw):
    return len(pw) >= 8 and re.search(r"[^A-Za-z0-9\s]", pw) is not None


def back():
    b = request.form.get("back", "/")
    return redirect(b if b.startswith("/") and not b.startswith("//") else "/")


def est_1rm(w, reps):
    return w * (1 + reps / 30) if reps > 1 else w


def day_totals(day):
    r = q1("SELECT COALESCE(SUM(calories),0) calories, COALESCE(SUM(protein),0) protein, "
           "COALESCE(SUM(carbs),0) carbs, COALESCE(SUM(fat),0) fat FROM meals WHERE user_id=? AND day=?", uid(), day)
    return dict(r)



# --------------------------------------------------------------- security
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals["csrf_input"] = lambda: Markup(
    f'<input type="hidden" name="csrf_token" value="{csrf_token()}">')


@app.before_request
def _csrf_check():
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
            return "Your session expired. Go back, refresh the page and try again.", 400


@app.after_request
def _headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; frame-ancestors 'none'")
    return resp


_FAILS = {}


def login_throttled(key, record=False):
    """Allow 8 failed logins per 15 minutes for each IP + username pair."""
    now = time.time()
    recent = [t for t in _FAILS.get(key, []) if now - t < 900]
    if record:
        recent.append(now)
    _FAILS[key] = recent
    if len(_FAILS) > 5000:
        _FAILS.clear()
    return len(recent) >= 8


# ----------------------------------------------------------------- charts
def svg_line(values, w=300, h=90, pad=8):
    vals = [float(v) for v in values]
    if len(vals) < 2:
        return Markup("")
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    pts = " ".join(
        f"{pad + i * (w - 2 * pad) / (len(vals) - 1):.1f},{h - pad - (v - lo) / span * (h - 2 * pad):.1f}"
        for i, v in enumerate(vals))
    dots = "".join(
        f'<circle cx="{pad + i * (w - 2 * pad) / (len(vals) - 1):.1f}" '
        f'cy="{h - pad - (v - lo) / span * (h - 2 * pad):.1f}" r="2.5" fill="currentColor"/>'
        for i, v in enumerate(vals)) if len(vals) <= 40 else ""
    return Markup(
        f'<svg viewBox="0 0 {w} {h}" class="chart" role="img" aria-label="Trend chart">'
        f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="2.5" '
        f'stroke-linejoin="round" stroke-linecap="round"/>{dots}</svg>')


def svg_bars(values, goal=None, w=300, h=90, pad=6):
    vals = [float(v) for v in values]
    if not vals:
        return Markup("")
    top = max(max(vals), goal or 0) or 1
    gap = 4
    bw = (w - 2 * pad - gap * (len(vals) - 1)) / len(vals)
    bars = "".join(
        f'<rect x="{pad + i * (bw + gap):.1f}" y="{h - pad - v / top * (h - 2 * pad):.1f}" '
        f'width="{bw:.1f}" height="{v / top * (h - 2 * pad):.1f}" rx="3" fill="currentColor" '
        f'opacity="{1 if not goal or v >= goal else .45}"/>' for i, v in enumerate(vals))
    line = (f'<line x1="{pad}" x2="{w - pad}" y1="{h - pad - goal / top * (h - 2 * pad):.1f}" '
            f'y2="{h - pad - goal / top * (h - 2 * pad):.1f}" stroke="currentColor" '
            f'stroke-dasharray="4 4" opacity=".6"/>') if goal else ""
    return Markup(f'<svg viewBox="0 0 {w} {h}" class="chart" role="img" aria-label="Bar chart">{bars}{line}</svg>')


app.jinja_env.globals.update(svg_line=svg_line, svg_bars=svg_bars)


def parse_day(field="day"):
    """Parse a past-or-today date from the form; returns (date, error)."""
    try:
        day = datetime.strptime(request.form.get(field, ""), "%Y-%m-%d").date()
    except ValueError:
        return None, "Enter a valid date."
    if day > now_local().date() or day.year < 1900:
        return None, "Pick a date that isn't in the future."
    return day, None


def weekly_streak(goal):
    """Consecutive weeks (ending now) with at least `goal` workout days."""
    weeks = {}
    for r in q("SELECT DISTINCT day FROM sets_log WHERE user_id=?", uid()):
        d = date.fromisoformat(r["day"])
        wk = d - timedelta(days=d.weekday())
        weeks[wk] = weeks.get(wk, 0) + 1
    today = now_local().date()
    wk = today - timedelta(days=today.weekday())
    streak = 1 if weeks.get(wk, 0) >= goal else 0  # an unfinished week never breaks the streak
    wk -= timedelta(weeks=1)
    while weeks.get(wk, 0) >= goal:
        streak += 1
        wk -= timedelta(weeks=1)
    return streak


def volume_between(start, end):
    r = q1("SELECT COALESCE(SUM(s.reps*s.weight),0) v FROM sets_log l JOIN workout_sets s ON s.log_id=l.id "
           "WHERE l.user_id=? AND l.day>=? AND l.day<?", uid(), start, end)
    return r["v"]


# ------------------------------------------------------------------- auth
def _auth(register):
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        pw = request.form.get("password", "")
        if register:
            if os.environ.get("ALLOW_SIGNUP", "1") != "1":
                flash("Sign-ups are disabled.")
            elif not valid_username(name):
                flash("Username: 3-30 letters, numbers or spaces.")
            elif not valid_password(pw):
                flash("Password must be at least 8 characters and include a special character.")
            elif q1("SELECT 1 FROM users WHERE name=?", name):
                flash("That username is taken.")
            else:
                new_id = run("INSERT INTO users(name,pw) VALUES(?,?)", name, generate_password_hash(pw)).lastrowid
                session.clear(); session.permanent = True; session["uid"] = new_id
                return redirect("/schedule")
        else:
            key = f"{request.remote_addr}|{name.lower()}"
            if login_throttled(key):
                flash("Too many failed attempts. Try again in 15 minutes.")
                return render_template("auth.html", register=register), 429
            u = q1("SELECT * FROM users WHERE name=?", name)
            if u and check_password_hash(u["pw"], pw):
                _FAILS.pop(key, None)
                session.clear(); session.permanent = True; session["uid"] = u["id"]
                return redirect("/")
            login_throttled(key, record=True)
            flash("Wrong username or password.")
    return render_template("auth.html", register=register)


@app.route("/login", methods=["GET", "POST"])
def login():
    return _auth(False)


@app.route("/register", methods=["GET", "POST"])
def register():
    return _auth(True)


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = q1("SELECT name FROM users WHERE id=?", uid())
    if not user:
        session.clear()
        return redirect("/login")

    name = request.form.get("name", user["name"]).strip()
    if request.method == "POST":
        if not valid_username(name):
            flash("Name must be 3-30 letters, numbers or spaces.")
        elif q1("SELECT 1 FROM users WHERE name=? AND id<>?", name, uid()):
            flash("That name is already in use.")
        else:
            run("UPDATE users SET name=? WHERE id=?", name, uid())
            flash("Profile updated.")
            return redirect("/profile")

    body = q("SELECT id, day, weight FROM body_log WHERE user_id=? ORDER BY day DESC LIMIT 60", uid())
    return render_template("profile.html", name=name, body=body, body_series=[b["weight"] for b in reversed(body)],
                           today=now_local().date().isoformat())


@app.post("/profile/password")
@login_required
def change_password():
    user = q1("SELECT pw FROM users WHERE id=?", uid())
    new = request.form.get("new_password", "")
    if not user or not check_password_hash(user["pw"], request.form.get("current_password", "")):
        flash("Current password is incorrect.")
    elif not valid_password(new):
        flash("New password must be at least 8 characters and include a special character.")
    else:
        run("UPDATE users SET pw=? WHERE id=?", generate_password_hash(new), uid())
        flash("Password changed.")
    return redirect("/profile")


@app.post("/body")
@login_required
def body_save():
    day, err = parse_day()
    weight = num("weight", 0, 0, 1000)
    if err or weight <= 0:
        flash(err or "Enter your body weight.")
    else:
        run("INSERT INTO body_log(user_id,day,weight) VALUES(?,?,?) "
            "ON CONFLICT(user_id,day) DO UPDATE SET weight=excluded.weight", uid(), day.isoformat(), weight)
        flash(f"Saved {weight:g} for {day.isoformat()}.")
    return redirect("/profile")


@app.post("/body/<int:bid>/delete")
@login_required
def body_delete(bid):
    run("DELETE FROM body_log WHERE id=? AND user_id=?", bid, uid())
    return redirect("/profile")


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


# ------------------------------------------------------------------ today
def exercise_info(name, day):
    last = q1("SELECT * FROM sets_log WHERE user_id=? AND exercise=? COLLATE NOCASE AND day<? "
              "ORDER BY day DESC, id DESC LIMIT 1", uid(), name, day)
    done = q1("SELECT * FROM sets_log WHERE user_id=? AND exercise=? COLLATE NOCASE AND day=? "
              "ORDER BY id DESC LIMIT 1", uid(), name, day)
    return {
        "name": name,
        "last_txt": f"Last: {last['sets']}x{last['reps']} @ {last['weight']:g}" if last else "No history yet",
        "sets": last["sets"] if last else 3, "reps": last["reps"] if last else 10,
        "weight": f"{last['weight']:g}" if last else "",
        "done": f"{done['sets']}x{done['reps']} @ {done['weight']:g}" if done else "",
    }


@app.route("/")
@login_required
def home():
    now = now_local()
    today = now.date()
    today_key = today.isoformat()
    week_start = (today - timedelta(days=today.weekday())).isoformat()
    workouts = attach_workout_sets(q(
        "SELECT * FROM sets_log WHERE user_id=? AND day>=? AND day<=? ORDER BY day DESC, id DESC",
        uid(), week_start, today.isoformat()))
    grouped = [(day, list(rows)) for day, rows in groupby(workouts, key=lambda row: row["day"])]
    workout_sets = sum(row["sets"] for row in workouts)
    week_end = (today + timedelta(days=1)).isoformat()
    last_week_start = (today - timedelta(days=today.weekday() + 7)).isoformat()
    vol_this, vol_last = volume_between(week_start, week_end), volume_between(last_week_start, week_start)

    saved_schedule = get_kv("schedule")
    schedule_days = saved_schedule.get("days", {}) if isinstance(saved_schedule, dict) else {}
    planned_sessions = []
    if isinstance(schedule_days, dict):
        for day_index, day_name in enumerate(DAYS):
            entry = schedule_days.get(str(day_index))
            if not isinstance(entry, dict):
                continue
            exercises = entry.get("exercises", [])
            if not isinstance(exercises, list):
                exercises = []
            planned_sessions.append({
                "key": str(day_index),
                "day": day_name,
                "name": entry.get("name") or "Workout",
                "exercises": [name.strip() for name in exercises if isinstance(name, str) and name.strip()],
            })

    today_plan_day = str(today.weekday())
    available_plan_days = {item["key"] for item in planned_sessions}
    selected_plan_day = request.args.get("plan_day")
    if selected_plan_day not in available_plan_days:
        selected_plan_day = (
            today_plan_day if today_plan_day in available_plan_days
            else planned_sessions[0]["key"] if planned_sessions else None
        )
    selected_session = next(
        (item for item in planned_sessions if item["key"] == selected_plan_day), None)

    current_month = today.replace(day=1)
    month_param = request.args.get("month", current_month.strftime("%Y-%m"))
    try:
        if not re.fullmatch(r"\d{4}-\d{2}", month_param):
            raise ValueError
        selected_month = datetime.strptime(month_param, "%Y-%m").date().replace(day=1)
    except ValueError:
        flash("Choose a valid calendar month.")
        return redirect("/")
    if selected_month.year < 1900 or selected_month > current_month:
        flash("That calendar month is outside the available range.")
        return redirect("/")

    month_end = (selected_month.replace(day=28) + timedelta(days=4)).replace(day=1)
    workout_dates = {
        row["day_number"] for row in q(
            "SELECT DISTINCT CAST(substr(day, 9, 2) AS INTEGER) AS day_number "
            "FROM sets_log WHERE user_id=? AND day>=? AND day<?",
            uid(), selected_month.isoformat(), month_end.isoformat())
    }
    previous_month = (
        (selected_month - timedelta(days=1)).replace(day=1)
        if selected_month > datetime(1900, 1, 1).date() else None
    )
    next_month = month_end if selected_month < current_month else None
    stats = {"streak": weekly_streak(max(1, min(len(planned_sessions), 7)) if planned_sessions else 3),
             "goal_days": max(1, min(len(planned_sessions), 7)) if planned_sessions else 3,
             "vol": vol_this, "vol_last": vol_last}
    return render_template(
        "home.html", stats=stats, grouped=grouped, workout_days=len(grouped), workout_sets=workout_sets,
        totals=day_totals(today_key), targets=get_kv("targets", {}),
        exercise_library=EXERCISE_LIBRARY,
        planned_sessions=planned_sessions, selected_session=selected_session,
        selected_plan_day=selected_plan_day, today_plan_day=today_plan_day,
        set_rows=[{"reps": "", "weight": ""} for _ in range(3)],
        month_label=selected_month.strftime("%B %Y"), month_weeks=calendar.monthcalendar(
            selected_month.year, selected_month.month),
        workout_dates=workout_dates,
        previous_month=previous_month.strftime("%Y-%m") if previous_month else None,
        next_month=next_month.strftime("%Y-%m") if next_month else None,
        weekdays=("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))


@app.post("/log")
@login_required
def log():
    ex = request.form.get("exercise", "").strip()
    custom_ex = request.form.get("custom_exercise", "").strip()
    if custom_ex:
        ex = custom_ex
    elif ex == "__custom__":
        ex = ""
    ex = ex[:60]
    if not ex:
        flash("Enter an exercise name.")
        return back()
    set_entries, error = parse_workout_sets()
    if error:
        flash(error)
        return back()
    weight = max(entry["weight"] for entry in set_entries)
    reps = max(entry["reps"] for entry in set_entries if entry["weight"] == weight)
    prev = q1("SELECT MAX(weight) w FROM sets_log WHERE user_id=? AND exercise=? COLLATE NOCASE", uid(), ex)["w"]
    with db():
        cur = db().execute(
            "INSERT INTO sets_log(user_id,day,exercise,sets,reps,weight) VALUES(?,?,?,?,?,?)",
            (uid(), now_local().date().isoformat(), ex, len(set_entries), reps, weight))
        db().executemany(
            "INSERT INTO workout_sets(log_id,set_number,reps,weight) VALUES(?,?,?,?)",
            [(cur.lastrowid, entry["set_number"], entry["reps"], entry["weight"]) for entry in set_entries])
    flash(f"Logged {ex}: {len(set_entries)} sets, best weight {weight:g}" +
          ("  New PR!" if weight and (prev is None or weight > prev) else ""))
    return back()


@app.get("/api/last")
@login_required
def api_last():
    name = request.args.get("exercise", "").strip()[:60]
    row = q1("SELECT id, day FROM sets_log WHERE user_id=? AND exercise=? COLLATE NOCASE "
             "ORDER BY day DESC, id DESC LIMIT 1", uid(), name) if name else None
    if not row:
        return jsonify(day=None, sets=[])
    sets = q("SELECT reps, weight FROM workout_sets WHERE log_id=? ORDER BY set_number", row["id"])
    return jsonify(day=row["day"], sets=[{"reps": x["reps"], "weight": x["weight"]} for x in sets])


@app.post("/log/<int:log_id>/delete")
@login_required
def delete_workout(log_id):
    if q1("SELECT 1 FROM sets_log WHERE id=? AND user_id=?", log_id, uid()):
        with db():
            db().execute("DELETE FROM workout_sets WHERE log_id=?", (log_id,))
            db().execute("DELETE FROM sets_log WHERE id=? AND user_id=?", (log_id, uid()))
        flash("Workout deleted.")
    return redirect("/history")


@app.route("/log/<int:log_id>/edit", methods=["GET", "POST"])
@login_required
def edit_workout(log_id):
    workout = q1("SELECT * FROM sets_log WHERE id=? AND user_id=?", log_id, uid())
    if not workout:
        abort(404)

    if request.method == "POST":
        exercise = request.form.get("exercise", "").strip()[:60]
        if not exercise:
            flash("Enter an exercise name.")
            return redirect(f"/log/{log_id}/edit")
        try:
            day = datetime.strptime(request.form.get("day", ""), "%Y-%m-%d").date()
        except ValueError:
            flash("Enter a valid workout date.")
            return redirect(f"/log/{log_id}/edit")
        if day > now_local().date():
            flash("You can't move a workout to a future date.")
            return redirect(f"/log/{log_id}/edit")

        set_entries, error = parse_workout_sets()
        if error:
            flash(error)
            return redirect(f"/log/{log_id}/edit")
        weight = max(entry["weight"] for entry in set_entries)
        reps = max(entry["reps"] for entry in set_entries if entry["weight"] == weight)
        with db():
            db().execute(
                "UPDATE sets_log SET day=?, exercise=?, sets=?, reps=?, weight=? "
                "WHERE id=? AND user_id=?",
                (day.isoformat(), exercise, len(set_entries), reps, weight, log_id, uid()))
            db().execute("DELETE FROM workout_sets WHERE log_id=?", (log_id,))
            db().executemany(
                "INSERT INTO workout_sets(log_id,set_number,reps,weight) VALUES(?,?,?,?)",
                [(log_id, entry["set_number"], entry["reps"], entry["weight"]) for entry in set_entries])
        flash("Workout updated.")
        return redirect("/history")

    return render_template(
        "edit_workout.html", workout=workout, today=now_local().date().isoformat(),
        set_rows=workout_set_rows(workout))


# --------------------------------------------------------------- schedule
@app.route("/schedule")
@login_required
def schedule():
    return render_template(
        "schedule.html", sched=get_kv("schedule"), templates=TEMPLATES, days=DAYS,
        exercise_library=EXERCISE_LIBRARY)


@app.post("/schedule/create")
@login_required
def schedule_create():
    name = request.form.get("split")
    if name == "__custom__":
        custom_name = request.form.get("custom_name", "").strip()
        if not custom_name or len(custom_name) > 40:
            flash("Enter a split name up to 40 characters.")
            return redirect("/schedule")

        picked = sorted({
            int(day) for day in request.form.getlist("custom_days")
            if day.isdigit() and 0 <= int(day) <= 6
        })
        if not picked:
            flash("Select at least one training day.")
            return redirect("/schedule")

        custom_days = {}
        for day_index in picked:
            exercise_lines = request.form.get(f"custom_exercises_{day_index}", "").splitlines()
            exercises = [line.strip() for line in exercise_lines if line.strip()]
            if not exercises:
                flash(f"Add at least one exercise for {DAYS[day_index]}.")
                return redirect("/schedule")
            if len(exercises) > 15 or any(len(exercise) > 60 for exercise in exercises):
                flash("Each session can have up to 15 exercises, with names up to 60 characters.")
                return redirect("/schedule")

            session_name = request.form.get(f"session_name_{day_index}", "").strip()
            if len(session_name) > 40:
                flash(f"The {DAYS[day_index]} session name must be 40 characters or less.")
                return redirect("/schedule")
            custom_days[str(day_index)] = {
                "name": session_name or DAYS[day_index],
                "exercises": exercises,
            }

        set_kv("schedule", {"split": custom_name, "days": custom_days})
        flash(f"{custom_name} custom split saved.")
        return redirect("/schedule")

    if name not in TEMPLATES:
        flash("Pick a split.")
        return redirect("/schedule")
    tpl = TEMPLATES[name]
    picked = sorted({int(d) for d in request.form.getlist("days") if d.isdigit() and 0 <= int(d) <= 6})
    picked = picked or tpl["days"]
    names = list(tpl["sessions"])
    days = {str(d): {"name": names[i % len(names)], "exercises": list(tpl["sessions"][names[i % len(names)]])}
            for i, d in enumerate(picked)}
    set_kv("schedule", {"split": name, "days": days})
    flash(f"{name} schedule saved.")
    return redirect("/schedule")


@app.post("/schedule/exercise")
@login_required
def schedule_exercise():
    sched = get_kv("schedule")
    key = request.form.get("key", "")
    if sched and key in sched["days"]:
        ex = sched["days"][key]["exercises"]
        if request.form.get("remove", "").isdigit() and int(request.form["remove"]) < len(ex):
            ex.pop(int(request.form["remove"]))
        elif request.form.get("add", "").strip():
            ex.append(request.form["add"].strip()[:60])
        set_kv("schedule", sched)
    return redirect("/schedule")


# ------------------------------------------------------------------- cardio
@app.route("/cardio", methods=["GET", "POST"])
@login_required
def cardio():
    today = now_local().date()
    if request.method == "POST":
        try:
            day = datetime.strptime(request.form.get("day", ""), "%Y-%m-%d").date()
        except ValueError:
            flash("Enter a valid date.")
            return redirect("/cardio")
        if day > today:
            flash("You can't log steps for a future date.")
            return redirect("/cardio")

        steps_text = request.form.get("steps", "").strip()
        if not steps_text.isdecimal() or len(steps_text) > 6:
            flash("Enter a whole number of steps.")
            return redirect("/cardio")
        steps = int(steps_text)
        if steps > 200000:
            flash("Step totals must be 200,000 or less.")
            return redirect("/cardio")

        run(
            "INSERT INTO steps_log(user_id, day, steps) VALUES(?,?,?) "
            "ON CONFLICT(user_id, day) DO UPDATE SET steps=excluded.steps",
            uid(), day.isoformat(), steps)
        flash(f"Saved {steps:,} steps for {day.isoformat()}.")
        return redirect("/cardio")

    today_entry = q1("SELECT steps FROM steps_log WHERE user_id=? AND day=?", uid(), today.isoformat())
    records = q("SELECT day, steps FROM steps_log WHERE user_id=? ORDER BY day DESC LIMIT 30", uid())
    by_day = {r["day"]: r["steps"] for r in records}
    last14 = [by_day.get((today - timedelta(days=i)).isoformat(), 0) for i in range(13, -1, -1)]
    last7 = last14[-7:]
    return render_template(
        "cardio.html", today=today.isoformat(), goal=get_kv("step_goal", 8000), chart=last14,
        avg7=round(sum(last7) / 7), goal_days=sum(1 for v in last7 if v >= get_kv("step_goal", 8000)),
        today_steps=today_entry["steps"] if today_entry else None, records=records)


@app.post("/cardio/goal")
@login_required
def cardio_goal():
    set_kv("step_goal", int(num("goal", 8000, 1000, 100000)))
    flash("Step goal saved.")
    return redirect("/cardio")


# -------------------------------------------------------------- nutrition
@app.route("/nutrition")
@login_required
def nutrition():
    day = now_local().date().isoformat()
    recent = q("SELECT name, calories, protein, carbs, fat, MAX(id) FROM meals WHERE user_id=? "
               "GROUP BY name COLLATE NOCASE ORDER BY MAX(id) DESC LIMIT 8", uid())
    return render_template("nutrition.html", meals=q("SELECT * FROM meals WHERE user_id=? AND day=? ORDER BY id", uid(), day),
                           totals=day_totals(day), targets=get_kv("targets", {}), recent=recent)


@app.post("/meal")
@login_required
def meal():
    name = request.form.get("name", "").strip()[:60]
    if not name:
        flash("Enter a food name.")
        return redirect("/nutrition")
    p, c, f = num("protein", 0, 0, 2000), num("carbs", 0, 0, 2000), num("fat", 0, 0, 2000)
    cal = num("calories", -1, -1, 20000)
    cal = cal if cal >= 0 else p * 4 + c * 4 + f * 9
    run("INSERT INTO meals(user_id,day,name,calories,protein,carbs,fat) VALUES(?,?,?,?,?,?,?)",
        uid(), now_local().date().isoformat(), name, cal, p, c, f)
    flash(f"Added {name} ({cal:.0f} kcal)")
    return redirect("/nutrition")


@app.post("/meal/<int:mid>/delete")
@login_required
def meal_delete(mid):
    run("DELETE FROM meals WHERE id=? AND user_id=?", mid, uid())
    return redirect("/nutrition")


@app.post("/targets")
@login_required
def targets():
    if request.form.get("mode") == "calc":
        kg, cm, age = num("kg", 70, 20, 400), num("cm", 170, 100, 250), num("age", 25, 10, 100)
        tdee = (10 * kg + 6.25 * cm - 5 * age + (5 if request.form.get("sex") == "m" else -161)) \
            * {"1": 1.2, "2": 1.375, "3": 1.55, "4": 1.725}.get(request.form.get("activity"), 1.375)
        goal = request.form.get("goal", "maintain")
        cal = tdee + {"cut": -500, "bulk": 300}.get(goal, 0)
        protein = kg * {"cut": 2.2, "bulk": 2.0}.get(goal, 1.8)
        fat = cal * 0.25 / 9
        t = {"calories": round(cal), "protein": round(protein), "fat": round(fat),
             "carbs": round((cal - protein * 4 - fat * 9) / 4)}
    else:
        t = {k: round(num(k, 0, 0, 20000)) for k in ("calories", "protein", "carbs", "fat")}
    set_kv("targets", t)
    flash("Macro targets saved.")
    return redirect("/nutrition")


# ---------------------------------------------------------------- history
@app.route("/history")
@login_required
def history():
    rows = attach_workout_sets(
        q("SELECT * FROM sets_log WHERE user_id=? ORDER BY day DESC, id DESC LIMIT 120", uid()))
    grouped = [(d, list(r)) for d, r in groupby(rows, key=lambda r: r["day"])]
    prs = [{"exercise": r["exercise"], "weight": r["w"], "e1rm": r["e"]} for r in q(
        "SELECT l.exercise, MAX(s.weight) w, "
        "MAX(CASE WHEN s.reps>1 THEN s.weight*(1+s.reps/30.0) ELSE s.weight END) e "
        "FROM sets_log l JOIN workout_sets s ON s.log_id=l.id WHERE l.user_id=? AND s.weight>0 "
        "GROUP BY l.exercise COLLATE NOCASE ORDER BY l.exercise COLLATE NOCASE", uid())]
    return render_template("history.html", grouped=grouped, prs=prs)


@app.route("/progress")
@login_required
def progress():
    names = [r["exercise"] for r in q(
        "SELECT exercise FROM sets_log WHERE user_id=? GROUP BY exercise COLLATE NOCASE "
        "ORDER BY MAX(day) DESC", uid())]
    chosen = request.args.get("exercise", "").strip()
    if chosen.lower() not in {n.lower() for n in names}:
        chosen = names[0] if names else ""
    sessions = q(
        "SELECT l.day, MAX(s.weight) top, SUM(s.reps*s.weight) vol, "
        "MAX(CASE WHEN s.reps>1 THEN s.weight*(1+s.reps/30.0) ELSE s.weight END) e1rm "
        "FROM sets_log l JOIN workout_sets s ON s.log_id=l.id "
        "WHERE l.user_id=? AND l.exercise=? COLLATE NOCASE GROUP BY l.day ORDER BY l.day",
        uid(), chosen) if chosen else []
    return render_template("progress.html", names=names, chosen=chosen, sessions=sessions,
                           e1rm=[x["e1rm"] for x in sessions], vol=[x["vol"] for x in sessions])


def _csv_safe(v):
    v = str(v)
    return "'" + v if v and v[0] in "=+-@\t\r" else v


@app.get("/export.csv")
@login_required
def export_csv():
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "exercise", "set", "reps", "weight"])
    for r in q("SELECT l.day, l.exercise, s.set_number, s.reps, s.weight FROM sets_log l "
               "JOIN workout_sets s ON s.log_id=l.id WHERE l.user_id=? ORDER BY l.day, l.id, s.set_number", uid()):
        w.writerow([r["day"], _csv_safe(r["exercise"]), r["set_number"], r["reps"], r["weight"]])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=fittrack-workouts.csv"})


# ----------------------------------------------------------- pwa / health
@app.route("/manifest.json")
def manifest():
    return send_from_directory(app.static_folder, "manifest.json")


@app.route("/sw.js")
def sw():
    resp = send_from_directory(app.static_folder, "sw.js")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/healthz")
def healthz():
    return "ok"


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)

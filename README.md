# FitTrack

Mobile-first workout schedule, workout log and macro tracker (Flask + SQLite). Installable on your phone (PWA).

Update your account name from the Profile page; passwords are still required to sign up and log in.
Usernames can contain letters, numbers and spaces (3-30 characters). Registration passwords must contain at least 8 characters and one special character.

## Log and plan workouts
After signing in, use the Dashboard's **Log a workout** form to record reps and weight for each set. Leave unused set rows blank or add more sets as needed. Select an exercise from the list or choose the custom option and enter your own. The **Plan** tab has an exercise index with equipment and beginner tips; when a schedule is set up, you can add an indexed exercise to a training day from there.

The Plan tab offers preset splits and a custom split builder for choosing training days and exercises. The Dashboard suggests the session scheduled for today; use its selector to load another session and log exercises in any order. Edit a saved entry from the Dashboard or History using its **Edit** link.

Use the **Cardio** tab to save a daily step total. You can enter totals for past dates, and saving again for the same date updates that day's total.

## Progress, body weight and more
- **Last time prefill**: choosing an exercise shows your previous sets, with a one-tap "Use these".
- **Rest timer** on the Dashboard (vibrates when done on supporting phones).
- **Progress tab**: estimated 1RM trend and session volume per exercise; PRs in History link to it.
- **Dashboard stats**: weekly volume vs last week and a weekly streak based on your planned training days.
- **Cardio**: step goal, 7-day average and a 14-day chart.
- **Profile**: body-weight log with trend chart, password change, CSV export (also in History).
- Workouts can be deleted from their Edit page.

## Security
CSRF tokens on every form, login rate limiting (8 failures / 15 min per IP + username), security headers, and `secret.key` / `*.db` are no longer tracked by git. If you ever deployed with the committed `secret.key`, set a fresh `SECRET_KEY` and have users change their passwords.

## Tests
    pip install pytest && python -m pytest tests

## Run locally
    pip install -r requirements.txt
    python app.py            # http://localhost:5000

## Deploy (pick one). Your data lives in SQLite, so you need a persistent disk/volume.

**Fly.io** (volume + auto-sleep, cheap)
    fly launch --no-deploy --copy-config       # edit app name in fly.toml first
    fly volumes create fittrack_data --size 1 --region sin
    fly secrets set SECRET_KEY=$(python -c "import secrets;print(secrets.token_hex(32))")
    fly deploy

**Render**: push this folder to GitHub, then New > Blueprint and select the repo (uses render.yaml; the disk needs a paid instance).

**Railway**: deploy from GitHub, add a Volume mounted at /data, set DATA_DIR=/data, COOKIE_SECURE=1, SECRET_KEY=<random>.

**PythonAnywhere** (free tier works, files persist): upload the folder, create a Flask web app pointing at app.py, set the env vars in the WSGI file.

**Any VPS**: `docker build -t fittrack . && docker run -d -p 80:8080 -v fittrack_data:/data -e COOKIE_SECURE=0 fittrack` (put it behind HTTPS, e.g. Caddy, then use COOKIE_SECURE=1).

## Environment variables
- `SECRET_KEY`: session signing key (auto-generated into DATA_DIR if unset)
- `DATA_DIR`: where fittrack.db lives (mount a volume here)
- `COOKIE_SECURE=1`: set when served over HTTPS
- `ALLOW_SIGNUP=0`: close registration after you create your account

## Install on your phone
Open the deployed HTTPS URL. iPhone: Share > Add to Home Screen. Android: menu > Install app.

Back up by copying `fittrack.db` from the data directory.

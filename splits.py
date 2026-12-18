DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

EXERCISE_LIBRARY = [
    {"category": "Chest", "exercises": [
        {"name": "Machine Chest Press", "equipment": "Machine", "tip": "Keep your back against the pad and press smoothly."},
        {"name": "Incline Push-Up", "equipment": "Bench or wall", "tip": "Use a higher surface to make the movement easier."},
        {"name": "Bench Press", "equipment": "Barbell or machine", "tip": "Use a spotter or safety stops; lower the weight with control."},
        {"name": "Incline DB Press", "equipment": "Dumbbells and bench", "tip": "Keep the bench at a gentle incline and wrists steady."},
        {"name": "Incline Bench Press", "equipment": "Barbell or machine", "tip": "Use a light load and lower the bar under control."},
        {"name": "Cable Fly", "equipment": "Cable machine", "tip": "Keep a slight bend in your elbows and use a comfortable range."},
        {"name": "Dips", "equipment": "Dip station or assisted machine", "tip": "Use assistance if needed and stop before shoulder discomfort."},
    ]},
    {"category": "Back", "exercises": [
        {"name": "Lat Pulldown", "equipment": "Cable machine", "tip": "Pull the bar toward your upper chest without leaning far back."},
        {"name": "Seated Cable Row", "equipment": "Cable machine", "tip": "Sit tall and pull toward your waist without swinging."},
        {"name": "Chest-Supported Row", "equipment": "Bench and dumbbells or machine", "tip": "Keep your chest supported and move slowly."},
        {"name": "Barbell Row", "equipment": "Barbell", "tip": "Keep your back steady; start with a light weight."},
        {"name": "Face Pull", "equipment": "Cable machine or band", "tip": "Pull toward face height with a light resistance."},
        {"name": "Pull-Up", "equipment": "Bar or assisted machine", "tip": "Use an assisted machine or band if a full rep is too difficult."},
        {"name": "Deadlift", "equipment": "Barbell or dumbbells", "tip": "Learn the hip-hinge with a light load before adding weight."},
    ]},
    {"category": "Legs and glutes", "exercises": [
        {"name": "Sit-to-Stand Squat", "equipment": "Chair or bench", "tip": "Stand from a chair, then sit back down with control."},
        {"name": "Goblet Squat", "equipment": "One dumbbell", "tip": "Hold the weight close and squat only as low as comfortable."},
        {"name": "Squat", "equipment": "Bodyweight or barbell", "tip": "Practice bodyweight first and keep each rep controlled."},
        {"name": "Front Squat", "equipment": "Barbell or dumbbells", "tip": "Start light and keep your torso upright."},
        {"name": "Leg Press", "equipment": "Machine", "tip": "Use a comfortable depth and do not lock your knees."},
        {"name": "Glute Bridge", "equipment": "Bodyweight or mat", "tip": "Lift your hips gently without arching your lower back."},
        {"name": "Hip Thrust", "equipment": "Bench and bodyweight or weight", "tip": "Keep your chin tucked and use a controlled range."},
        {"name": "Romanian Deadlift", "equipment": "Dumbbells or barbell", "tip": "Push hips back with a soft knee bend; start very light."},
        {"name": "Leg Curl", "equipment": "Machine", "tip": "Move smoothly and avoid lifting your hips off the pad."},
        {"name": "Leg Extension", "equipment": "Machine", "tip": "Use a comfortable range and avoid snapping your knees straight."},
        {"name": "Walking Lunge", "equipment": "Bodyweight or dumbbells", "tip": "Take a short, steady step and hold a rail if needed."},
        {"name": "Calf Raise", "equipment": "Bodyweight or machine", "tip": "Rise and lower slowly; use a wall for balance if needed."},
        {"name": "Seated Calf Raise", "equipment": "Machine", "tip": "Use a comfortable range and pause briefly at the top."},
    ]},
    {"category": "Shoulders", "exercises": [
        {"name": "Overhead Press", "equipment": "Dumbbells or machine", "tip": "Use a light load and stop at a comfortable overhead range."},
        {"name": "Lateral Raise", "equipment": "Light dumbbells or bands", "tip": "Raise only to a comfortable height with soft elbows."},
        {"name": "Rear Delt Fly", "equipment": "Light dumbbells or machine", "tip": "Use light resistance and avoid swinging."},
        {"name": "Shrugs", "equipment": "Dumbbells or machine", "tip": "Lift shoulders gently; avoid rolling them."},
    ]},
    {"category": "Arms", "exercises": [
        {"name": "Barbell Curl", "equipment": "Barbell or cable", "tip": "Keep elbows near your sides and avoid swinging."},
        {"name": "Hammer Curl", "equipment": "Dumbbells", "tip": "Keep palms facing each other and use a controlled tempo."},
        {"name": "Triceps Pushdown", "equipment": "Cable machine or band", "tip": "Keep elbows close to your sides."},
        {"name": "Overhead Triceps Extension", "equipment": "Dumbbell or cable", "tip": "Use a light weight and keep the movement comfortable."},
        {"name": "Skullcrusher", "equipment": "Dumbbells or EZ-bar", "tip": "Start light and lower carefully; stop if elbows hurt."},
    ]},
    {"category": "Core", "exercises": [
        {"name": "Dead Bug", "equipment": "Bodyweight or mat", "tip": "Move slowly and keep your lower back comfortable against the floor."},
        {"name": "Plank", "equipment": "Bodyweight or mat", "tip": "Start with a short hold and keep your body in a steady line."},
    ]},
]

TEMPLATES = {
    "Push/Pull/Legs (6 day)": {
        "days": [0, 1, 2, 3, 4, 5],
        "sessions": {
            "Push A": ["Bench Press", "Overhead Press", "Incline DB Press", "Lateral Raise", "Triceps Pushdown"],
            "Pull A": ["Deadlift", "Pull-Up", "Barbell Row", "Face Pull", "Barbell Curl"],
            "Legs A": ["Squat", "Romanian Deadlift", "Leg Press", "Leg Curl", "Calf Raise"],
            "Push B": ["Overhead Press", "Incline Bench Press", "Cable Fly", "Lateral Raise", "Overhead Triceps Extension"],
            "Pull B": ["Lat Pulldown", "Seated Cable Row", "Chest-Supported Row", "Rear Delt Fly", "Hammer Curl"],
            "Legs B": ["Front Squat", "Hip Thrust", "Walking Lunge", "Leg Extension", "Seated Calf Raise"],
        },
    },
    "Push/Pull/Legs (3 day)": {
        "days": [0, 2, 4],
        "sessions": {
            "Push": ["Bench Press", "Overhead Press", "Incline DB Press", "Lateral Raise", "Triceps Pushdown"],
            "Pull": ["Barbell Row", "Pull-Up", "Lat Pulldown", "Face Pull", "Barbell Curl"],
            "Legs": ["Squat", "Romanian Deadlift", "Leg Press", "Leg Curl", "Calf Raise"],
        },
    },
    "Upper/Lower (4 day)": {
        "days": [0, 1, 3, 4],
        "sessions": {
            "Upper A": ["Bench Press", "Barbell Row", "Overhead Press", "Pull-Up", "Triceps Pushdown", "Barbell Curl"],
            "Lower A": ["Squat", "Romanian Deadlift", "Leg Press", "Leg Curl", "Calf Raise"],
            "Upper B": ["Incline DB Press", "Lat Pulldown", "Lateral Raise", "Seated Cable Row", "Skullcrusher", "Hammer Curl"],
            "Lower B": ["Deadlift", "Front Squat", "Walking Lunge", "Leg Extension", "Seated Calf Raise"],
        },
    },
    "Full Body (3 day)": {
        "days": [0, 2, 4],
        "sessions": {
            "Full Body A": ["Squat", "Bench Press", "Barbell Row", "Lateral Raise", "Plank"],
            "Full Body B": ["Deadlift", "Overhead Press", "Pull-Up", "Leg Curl", "Barbell Curl"],
            "Full Body C": ["Front Squat", "Incline DB Press", "Seated Cable Row", "Hip Thrust", "Triceps Pushdown"],
        },
    },
    "Bro Split (5 day)": {
        "days": [0, 1, 2, 3, 4],
        "sessions": {
            "Chest": ["Bench Press", "Incline DB Press", "Cable Fly", "Dips"],
            "Back": ["Deadlift", "Pull-Up", "Barbell Row", "Lat Pulldown"],
            "Shoulders": ["Overhead Press", "Lateral Raise", "Rear Delt Fly", "Shrugs"],
            "Legs": ["Squat", "Leg Press", "Romanian Deadlift", "Leg Curl", "Calf Raise"],
            "Arms": ["Barbell Curl", "Skullcrusher", "Hammer Curl", "Triceps Pushdown"],
        },
    },
    "Push/Pull/Legs + Upper/Lower (5 day)": {
        "days": [0, 1, 2, 4, 5],
        "sessions": {
            "Push": ["Bench Press", "Overhead Press", "Lateral Raise", "Triceps Pushdown"],
            "Pull": ["Barbell Row", "Pull-Up", "Face Pull", "Barbell Curl"],
            "Legs": ["Squat", "Romanian Deadlift", "Leg Press", "Calf Raise"],
            "Upper": ["Incline DB Press", "Lat Pulldown", "Lateral Raise", "Hammer Curl", "Skullcrusher"],
            "Lower": ["Deadlift", "Front Squat", "Leg Curl", "Walking Lunge"],
        },
    },
}

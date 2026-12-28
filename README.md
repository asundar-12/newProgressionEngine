# Weightlifting Progression Engine Tracker

<!-- One sentence: what the app does and who it is for. -->
The app tells the lifters what weight they should use in the next session and explain why in plain english. It also tracks the progress of weightlifters in accordance of what weightlifting goal they are aiming for: strength, hypertrophy, or muscle endurance. 
## Overview
A common problem among lifters is that they are not clear on when to add weight, how much more to add. There is not much explainability involved in today's current solutions through mobile apps and other websites. 
<!-- The problem it solves and why explainable recommendations matter. -->

## Features

The system's main philosophy is to increase, decrease, or stablize weight based on certain rules including linear progression, double progression, RPE, and step loading. Everything is customaizable from the rep ranges, weight ranges, number of sets, etc. Each user sets up their own profile with their primary weightlifting goal, age, sessions per week, experience, sex, body weight, and metric system. 

<!-- Main things a user can do. -->

- Create Profile and Log workouts
- Receive Recommendations from app on what to do next for each exercise that is logged based on analysis from recent sessions
- Upload photos of a workout log with AI filling in the exercises, sets, and reps
- View Workout history filtered by exercise

## Screenshots

<!-- Images of the log, recommendation, and progress pages. -->

Reccomendation System:
![Recommendation page showing the suggested weight and explanation](docs/images/recommendation.png)

**Workout Logging:**

![Log Workout page with weight, reps, and RPE fields for each exercise](docs/images/logWorkout.png)

**Workout History:**

![History page showing training block totals, session stats, and an RPE heatmap](docs/images/history.png)
## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React, Typescript, Vite, Tailwind CSS, Recharts, Axios|
| Backend | Python, FastAPI, Pydantic, SQLAlchemy(async)|
| Database | PostgreSQL|
| Statistics Libraries| Numpy, SciPy|
|Authentication| JWT, bycrypt|
| AI | Claude API (Sonnet for explanations, Haiku for reading workout photos)|

<!-- How a request flows from the UI to a recommendation. Link to docs/design.MD. -->
## Architecture
```mermaid
flowchart LR
    UI["React frontend"] --> API["FastAPI backend"]
    API <--> DB[("PostgreSQL")]
    API --> Profile["Profile adjustments"]
    Profile --> Engine["Progression engine"]
    Engine --> Explain["Explanation layer"]
    Explain <--> Claude["Claude API"]
    Explain --> UI
```

Recommendation: 
1. **Request** The React App calls the FastAPI Backend and check's the user's login token.
2. **Load Data** The backend will get the workout data history, load the selected progression rule, and user profile data from the PostgreSQL database.
3. **Adjust** The user's profile fine-tunes the rule's settings (i.e the range of the reps in a set)
4. **Decide** The progression rule will calculate the next weight for the lifter. With 3+ sessions for the same exercise, the system also calcualtes the strength progress trend.
5. **Explain** Claude will turn the result into 2-3 plain sentences. If claude is unreachable, the app defaults to hard-coded explanations for the time being.
6. **Display** The app will show the recommendation, explanation, confidence score, and the sets behind it
See the [design document](docs/design.MD) for more detail.
## Progression Rules

| Rule | How it works | Best for |
|---|---|---|
| Linear Progression | Add weight each time you will complete all the sets and reps. Otherwise, the weight will stay the same as the previous session.|For Beginner Lifters |
| Double Progression | Build up reps within a range like 8-12 reps. When each set reaches the top of the range, the lifter should increase the weight and start again at the lowest rep count and work their way back to the top. If the lifter cannot reach the minimum reps two sessions in a row, the rule requires decrementing the weight.| Intermediate lifters who are focused on muscle growth | 
| RPE-Based | Compares how hard your heaviest sets feel with target effort level. Add weight if they felt the set was too easy and lower it if they felt it was too hard over multiple sessions.| Advanced Lifters who judge their effort more accurately|
| Step Loading |Keep weight the same until you complete multiple sessions in a row then add weight | Advanced lifters who need more recovery time between increasing weights sessions|
## Getting Started

### Prerequisites

- Python 3.12
- Node.js 20.19+ or 22.12+
- PostgreSQL 13+
- An Anthropic API key (optional, for AI explanations and photo uploads)

### Installation

```bash
git clone https://github.com/asundar-12/newProgressionEngine.git
cd newProgressionEngine

# Backend
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt greenlet
cp .env.example .env

# Frontend
cd ../frontend
npm install
```

### Environment Variables

Set these in `backend/.env`:

| Variable | Description | Required |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection string, starting with `postgresql+asyncpg://` | Yes |
| `SECRET_KEY` | Long, random string used to sign login tokens. Generate one with `openssl rand -hex 32` | Yes |
| `ANTHROPIC_API_KEY` | Claude API key. Without it, the app uses built-in explanations and photo upload is unavailable | No |
| `DEBUG` | Set to `true` to log database queries | No |

### Database Setup

From the `backend` folder, with the virtual environment active:

```bash
createdb progression_engine
alembic upgrade head
```

Then add some exercises, since the database starts empty:

```bash
psql -d progression_engine <<'SQL'
INSERT INTO muscle_groups (id, name) VALUES
  (gen_random_uuid(), 'Chest'),
  (gen_random_uuid(), 'Back'),
  (gen_random_uuid(), 'Legs'),
  (gen_random_uuid(), 'Shoulders');

INSERT INTO exercises (id, canonical_name, muscle_group_id)
SELECT gen_random_uuid(), e.name, m.id
FROM (VALUES
  ('Barbell Bench Press', 'Chest'),
  ('Barbell Row', 'Back'),
  ('Barbell Squat', 'Legs'),
  ('Deadlift', 'Back'),
  ('Overhead Press', 'Shoulders')
) AS e(name, muscle_group)
JOIN muscle_groups m ON m.name = e.muscle_group;
SQL
```

### Running the App

Start the backend:

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload
```

In a second terminal, start the frontend:

```bash
cd frontend
npm run dev
```

Open http://localhost:5173. Interactive API docs are at http://localhost:8000/docs.

## Usage

1. Create an account, then add your goal and training details on the **Profile** tab.
2. On the **Log Workout** tab, add exercises and enter the weight, reps, and RPE for each set, or upload a photo of your workout log.
3. Open the **Recommendation** tab and choose an exercise to see what to do next and why. Select **Show evidence** to see the sets behind it.
4. To use a different progression rule, select **Change rule**, adjust the settings, and save.
5. See your charts on the **Progress** tab and past workouts on the **History** tab.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/v1/auth/register` | Create an account |
| POST | `/v1/auth/login` | Log in and get an access token |
| GET, PUT | `/v1/users/profile` | View or update your profile |
| GET | `/v1/users/export` | Export your workouts as JSON or CSV |
| GET | `/v1/workouts/exercises` | List or search exercises |
| GET | `/v1/workouts/exercises/{exercise_id}/history` | Get chart data for an exercise |
| GET, POST | `/v1/workouts/sessions` | List workouts or log a new one |
| GET | `/v1/workouts/sessions/{session_id}` | View one workout |
| POST | `/v1/workouts/sessions/photo` | Turn a workout photo into a draft |
| GET | `/v1/progression/{exercise_id}` | Get a recommendation |
| GET, PUT | `/v1/progression/{exercise_id}/rule` | View or change an exercise's rule |
| GET | `/health` | Check the status of the app |

## Testing

From the `backend` folder, with the virtual environment active:

```bash
# Unit tests
pytest tests/unit

# All tests, including integration tests
createdb progression_engine_test
TEST_DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/progression_engine_test pytest
```

Replace `user:password` with your PostgreSQL login. Test runs require at least 90% coverage of the progression engine.

## Project Structure

```text
backend/
  alembic/            Database migrations
  app/
    api/v1/           API endpoints
    core/             Settings, security, and logging
    db/               Database connection
    models/           Database tables
    schemas/          Request and response validation
    services/
      progression/    Progression rules and trend analysis
      explanation/    Claude and built-in explanations
  tests/              Unit and integration tests
frontend/
  src/
    api/              API client
    components/       Pages and UI components
    types/            TypeScript types
docs/                 Requirements, design, and screenshots
```

## Roadmap

- [ ] Save accepted and overridden recommendations
- [ ] Support kilograms throughout the app
- [ ] Add a built-in exercise library
- [ ] Log workouts offline
- [ ] Add machine learning-based recommendations

## Contributing

To report a bug or suggest a feature, open an [issue](https://github.com/asundar-12/newProgressionEngine/issues). To contribute code, fork the repo, create a branch, run the tests, and open a pull request.

## License

This project is licensed under the [MIT License](LICENSE).

## Contact

Created by [Arjun Sundaram](https://github.com/asundar-12).
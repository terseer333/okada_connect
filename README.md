# 🏍️ Okada Connect

**Find a rider. Skip the roaming.**

Okada Connect is a web app that connects people who need a motorcycle taxi (okada) with verified riders nearby. Riders stop burning fuel roaming for passengers, and passengers stop waiting in the sun without knowing whether a rider is close.

- **Live app:** https://okada-connect.vercel.app
- **API:** _add after deployment_
- **Stack:** React + TypeScript (Vite, Tailwind CSS) · Python FastAPI · PostgreSQL

---

## 1. The problem

In cities like Makurdi:

- **Riders** spend fuel and time driving around looking for passengers.
- **Passengers** stand at the roadside with no idea how many riders are nearby.
- **Safety** is a concern, because anyone can ride an okada with no record of who they are.

The rider is looking for a passenger while the passenger is looking for a rider. Okada Connect puts both on the same map, and only **verified riders** can take requests.

## 2. How it works

```
PASSENGER                                   RIDER (verified)
   │ shares GPS / picks pickup on map           │ goes online, shares GPS every 4 s
   │ requests a ride ─────────────► request ───►│ sees pending requests within 5 km
   │                                            │ accepts (first rider wins, request locks)
   │◄──────── rider details + live position ────│
   │ watches rider approach (ETA)               │ marks "arriving" → starts trip
   │                                            │ completes trip → back online
   │ rates the rider ★★★★★                      │ rating updates their profile
```

- A pending request expires after **3 minutes** if no rider accepts it, and the passenger is told to try again.
- A passenger can have only **one active ride** at a time.

**Ride statuses:** `pending → accepted → arriving → in_progress → completed`, or `cancelled`.

## 3. Features

| Passenger | Rider |
|---|---|
| Register / sign in (role-specific dashboard) | Register with motorcycle number and model |
| GPS pickup, or tap the map to choose a pickup point | **Verification gate:** must be approved before going online |
| See anonymous nearby riders | Go online/offline, live GPS sharing |
| Request a ride with destination and estimated fare | See nearby pending requests, accept first-come-first-served |
| Live rider tracking with distance and ETA | Navigate to pickup, mark arriving, start and complete the trip |
| Cancel before pickup, complete the trip | Ride history |
| **Rate the rider (1–5 ★) after each trip** | Rating shown on profile |
| Ride history, profile and photo, settings | Profile and photo, settings |

The **Wallet** tab shows clearly labelled **sample data**. Payments aren't built yet (see Roadmap).

## 4. Architecture

```
┌──────────────────────────┐   HTTPS /api/*    ┌──────────────────────────────┐
│  client/  (Vercel)       │ ────────────────► │  server/  (Render)           │
│  React 18 + TypeScript   │  JWT bearer auth  │  FastAPI + Uvicorn           │
│  Vite, Tailwind CSS v4   │ ◄──────────────── │  controllers → models (SQL)  │
│  Google Maps / Leaflet   │   JSON, polling   │  psycopg 3 connection pool   │
└──────────────────────────┘   every 2–6 s     └──────────────┬───────────────┘
                                                              │
                                               ┌──────────────▼───────────────┐
                                               │  PostgreSQL (Neon)           │
                                               │  users · riders · rides ·    │
                                               │  customer_locations          │
                                               └──────────────────────────────┘
```

- **Live updates** use short-interval polling (2–6 s). WebSockets are planned (Phase 8).
- **Maps:** Google Maps when `VITE_GOOGLE_MAPS_KEY` is set, otherwise OpenStreetMap through Leaflet. ETAs use the Google Routes API when `ROUTES_API_KEY` is set, otherwise a straight-line estimate at 25 km/h.
- **Matching:** haversine distance computed in SQL, with no PostGIS needed. Passengers see verified, online riders within 15 km whose GPS updated in the last 15 minutes. Riders see requests within 5 km.
- **Race-safe accept:** a single atomic `UPDATE … WHERE status = 'pending' AND rider_id IS NULL` ensures only one rider can win a request.

## 5. Project structure

```
okada_connect/
├── README.md              # this file
├── AGENTS.md              # conventions for AI coding agents
├── .env.example           # all environment variables, documented
├── render.yaml            # Render Blueprint for the API
├── client/                # React frontend
│   ├── vercel.json        # SPA rewrite
│   ├── .env.example       # VITE_API_URL, VITE_GOOGLE_MAPS_KEY
│   └── src/
│       ├── App.tsx                 # landing page + routes (/, /login, /register, /customer, /rider)
│       ├── pages/                  # Login, Register, CustomerDashboard, RiderDashboard
│       ├── components/             # MapView, HistoryTab, WalletTab, SettingsTab, Primitives, …
│       ├── context/AuthContext.tsx # session + JWT
│       ├── hooks/useGeolocation.ts # browser GPS watcher
│       └── services/api.ts         # typed API client, assetUrl() for uploaded photos
└── server/                # FastAPI backend
    ├── main.py            # app, CORS, error handler, routers, /api/health
    ├── run_dev.py         # local run with embedded Postgres (pgserver), no install needed
    ├── requirements.txt / requirements-dev.txt / pyproject.toml
    ├── config/            # db.py (pool + schema bootstrap), settings.py (env + production checks)
    ├── db/schema.sql      # idempotent schema, applied on every boot
    ├── controllers/       # auth, customers, riders, rides, users, wallet, admin
    ├── models/            # SQL access: users.py, rides.py
    ├── middleware/auth.py # JWT dependency + role guards
    ├── utils/             # security (bcrypt, JWT), geo (haversine), ratelimit, ids
    └── tests/             # pytest suite (30 tests)
```

## 6. API reference

All routes are under `/api`. Authenticated routes need `Authorization: Bearer <token>`.

| Method & path | Who | Purpose |
|---|---|---|
| `GET /health` | public | Service + database status |
| `POST /auth/register` · `POST /auth/login` | public (rate-limited) | Returns `{token, user}` |
| `GET /auth/me` | any | Current user + rider profile |
| `GET/PATCH /users/me` · `POST /users/me/photo` | any | Profile; photo upload (JPEG/PNG/WebP/GIF, ≤ 5 MB) |
| `GET /riders/profile` | rider | Profile incl. `verification_status`, rating |
| `PATCH /riders/status` | rider | `online` / `offline` (verified riders only, not mid-ride) |
| `POST /riders/location` | rider | Live GPS `{lat, lng}` |
| `GET /riders/nearby?lat&lng&radius` | passenger | Anonymous nearby riders |
| `PUT/POST /customers/location` | passenger | Pickup / live GPS |
| `POST /rides` | passenger | Create a request |
| `GET /rides/active` | any | Current ride |
| `GET /rides/nearby-requests` | rider | Pending requests within 5 km |
| `POST /rides/{id}/accept · /arriving · /start` | rider | Lifecycle steps |
| `POST /rides/{id}/complete` | either | Finish an in-progress trip |
| `POST /rides/{id}/cancel` | passenger | Cancel before the trip starts |
| `POST /rides/{id}/rate` | passenger | `{rating: 1–5, comment?}` once per completed ride |
| `GET /rides/{id}/tracking` | ride members | Rider position, distance, ETA |
| `GET /rides/history?page&limit` | any | Paginated history (limit ≤ 50) |
| `GET /wallet` · `GET /wallet/transactions` | any | Sample data (labelled) |
| `GET /admin/riders?status=` · `POST /admin/riders/{id}/verify\|reject` | admin (`X-Admin-Key`) | Rider verification |

Interactive docs are at `/docs` in development (disabled in production).

## 7. Security & production hardening

- Passwords hashed with **bcrypt** (12 rounds); **JWT** sessions (7 days, HS256).
- The server **refuses to start in production** if `JWT_SECRET` is missing or shorter than 32 characters, or `DATABASE_URL` is missing.
- **CORS** is limited to `ALLOWED_ORIGINS`. **Rate limit** on login/register: 10 per minute per IP.
- **Uploads:** the file type is checked from its contents (not the browser's label), the size is capped, and the old photo is deleted on replace. User photos are git-ignored.
- **Role guards** on every route. Only the ride's passenger and rider can track it, and malformed IDs return 404, not 500.
- A **global error handler** logs details server-side and returns a generic message to the client.
- The `/api/health` route checks the database, and Render uses it as a health check.

## 8. Run it locally

**Requirements:** Python 3.12+, Node 20+, and PostgreSQL 14+ (or use the embedded option below).

```bash
# 1. Configure
cp .env.example .env            # edit DATABASE_URL and JWT_SECRET

# 2. Backend (http://localhost:4000)
cd server
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python main.py                  # or: python run_dev.py  (embedded Postgres, no install needed)

# 3. Frontend (http://localhost:5173), in a new terminal
cd client
npm install
npm run dev                     # proxies /api and /uploads to localhost:4000
```

To create a local database:

```sql
CREATE USER okada WITH PASSWORD 'okada_dev';
CREATE DATABASE okada_connect OWNER okada;
```

The schema is created automatically when the server starts.

**Checks**

```bash
cd server && pytest && ruff check .
cd client && npm run typecheck && npm run build
```

## 9. Deploy

There are three free services: **Neon** (database), **Render** (API) and **Vercel** (frontend).

### Step 1: Database (Neon)
1. Sign up at **neon.tech** → create a project named `okada-connect`.
2. Copy the **connection string** (`postgresql://…?sslmode=require`).

### Step 2: API (Render)
1. Render → **New → Blueprint** → select this repo. It reads `render.yaml`.
2. Fill in the secrets:
   - `DATABASE_URL`: the Neon string.
   - `ALLOWED_ORIGINS`: your Vercel URL, which you can update after Step 3.
   - `ROUTES_API_KEY`: optional.

   `JWT_SECRET` and `ADMIN_API_KEY` are generated automatically.
3. Deploy, then open `https://<service>.onrender.com/api/health`. It should return `{"status":"ok","database":"ok"}`.

### Step 3: Frontend (Vercel)
1. Vercel → **Add New → Project** → import this repo.
2. **Root Directory:** `client` · Framework: **Vite** · Build: `npm run build` · Output: `dist`.
3. Environment variables:
   - `VITE_API_URL=https://<service>.onrender.com` (no `/api`, no trailing slash)
   - `VITE_GOOGLE_MAPS_KEY=…` (optional)
4. Deploy, then put the Vercel URL into Render's `ALLOWED_ORIGINS` and save.

### Step 4: Verify riders
`AUTO_VERIFY_RIDERS=true` in `render.yaml` approves new riders automatically, which suits a public demo. For real use, set it to `false` and approve riders yourself:

```bash
# list riders waiting for approval
curl -H "X-Admin-Key: $ADMIN_API_KEY" https://<service>.onrender.com/api/admin/riders?status=pending
# approve one
curl -X POST -H "X-Admin-Key: $ADMIN_API_KEY" https://<service>.onrender.com/api/admin/riders/<userId>/verify
```

**Free-tier notes**
- Render's free API sleeps after 15 minutes idle, so the first request takes up to about a minute.
- Uploaded profile photos are stored on Render's temporary disk and **reset on each redeploy**. Moving them to Cloudinary or S3 is on the roadmap.
- Browsers only allow GPS on **HTTPS** pages. Vercel and Render both provide HTTPS.

## 10. Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Project setup, repo, env, database | ✅ Done |
| 2 | Authentication (register, login, roles, protected routes) | ✅ Done |
| 3 | Passenger and rider dashboards | ✅ Done |
| 4 | Location (browser GPS → API → database) | ✅ Done |
| 5 | Maps (Google Maps + Leaflet fallback, pickup selection) | ✅ Done |
| 6 | Ride requests and nearby matching | ✅ Done |
| 7 | Ride lifecycle and live tracking (polling) | ✅ Done |
| 8 | Real-time WebSockets, push notifications | 🔜 Planned (polling works today) |
| 9 | Safety: **rider verification ✅**, **ratings ✅**, emergency/SOS button and in-app reporting 🔜 | 🟡 Partly done |
| 10 | Production: security review, rate limiting, error handling, logging, health checks, deployment ✅. Privacy policy, terms, transport regulatory review 🔜 | 🟡 Deploy-ready |

**Next up:** WebSockets, SOS button and trip sharing, payments (Paystack/Flutterwave) to replace the sample wallet, persistent photo storage, USSD/SMS access for riders without smartphones.

## 11. Privacy

- The app stores only each user's **latest** location (no location history) and uses it only for matching and active trips.
- Nearby riders are shown **anonymously** to passengers until a ride is accepted.
- Phone numbers are shared only between the passenger and rider on the same active ride.

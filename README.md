# SwapCircle

A campus clothing exchange that runs on credits instead of cash. Students list clothes they no longer wear, earn credits for each listing, and spend those credits to claim items from other students on their campus.

![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19.1-61DAFB?logo=react&logoColor=black)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Motor-47A248?logo=mongodb&logoColor=white)
![Firebase](https://img.shields.io/badge/Firebase-Storage-FFCA28?logo=firebase&logoColor=black)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Jest](https://img.shields.io/badge/Jest-tests-C21325?logo=jest&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-tests-0A9EDC?logo=pytest&logoColor=white)

## Overview

Students replace clothes constantly, but resale apps ask for pricing, payment, shipping and trust between strangers. SwapCircle removes most of that friction. Every exchange happens between students at the same university, so handover is a short walk, and nothing is priced in money. Listing an item earns credits; claiming someone else's item spends them.

Because there is no payment processor to reconcile against, the app's own credit ledger is the source of truth. Credit movements are recorded in an append-only transaction log and applied inside MongoDB transactions, so balances cannot be spent twice or silently drift.

## Features

**Listings and browsing**
- List items with photos, category, size, condition and credit value; edit or remove them later
- Browse and search with filters for category, size and condition
- Campus-first browsing, plus a radius view that includes nearby campuses on a map
- University hub pages for each campus
- Save favorites to come back to

**Swapping**
- Request an item with credits; the owner approves or rejects the request
- Items are locked for 24 hours while a swap is in progress, so two people cannot claim the same piece
- Cancel pending requests, and track incoming requests and past swaps from your profile

**Credits and membership**
- Earn credits by listing; credits are refunded if a swap does not go through
- Three membership tiers: Swapper (free), Curator and Circle, with monthly bonus credits
- Optional credit packs for students who want to claim more than they list
- Payments currently run through a mock provider, with Stripe planned

**Accounts and community**
- Email verification and password reset
- Cookie-based sessions with httpOnly access and refresh tokens; passwords hashed with Argon2
- Onboarding flow that sets your university and campus
- Public profiles with profile photos, user search and 1–5 star ratings
- In-app notifications for requests, approvals and updates
- Report listings or users, and a contact form for support

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router, Turbopack), React 19.1, Tailwind CSS 4 |
| Backend | FastAPI, Pydantic, Uvicorn |
| Database | MongoDB with the async Motor driver |
| Storage | Firebase Storage for images, with a local fallback in development |
| Auth | httpOnly cookie sessions, Argon2 password hashing, email verification |
| Maps | Google Maps JavaScript API for campus and radius browsing |
| Testing | pytest and pytest-asyncio (backend); Jest, React Testing Library and MSW (frontend) |
| CI and tooling | GitHub Actions on Python 3.10–3.12, Docker Compose, ESLint |

## Diagrams

Live on GitHub Pages: **[rayyanmaan.github.io/SwapCircle](https://rayyanmaan.github.io/SwapCircle/)**

- [Database schema](https://rayyanmaan.github.io/SwapCircle/database-schema.html): how the 12 MongoDB collections link together, plus every field, key and index in each one
- [Flow diagrams](https://rayyanmaan.github.io/SwapCircle/flow-diagrams.html): system overview, swap lifecycle, one swap from request to payout, where credits come from and go, sign-up and sign-in, and the 15-minute scheduled job

## Getting started

### Prerequisites

- Node.js 20 or later
- Python 3.10 or later
- MongoDB, either local or a MongoDB Atlas cluster

### Environment variables

Create `Backend/.env` (see `Backend/.env.example`):

```bash
MONGODB_URI=mongodb://localhost:27017/swapcircle
DATABASE_NAME=swapcircle
SECRET_KEY=<generate with: openssl rand -hex 32>
CORS_ORIGINS=http://localhost:3000

# Optional: image storage. Without these, images are saved locally.
FIREBASE_STORAGE_BUCKET=
FIREBASE_CREDENTIALS_PATH=
```

Create `Frontend/.env.local`:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_GOOGLE_MAPS_API_KEY=   # optional; the map is skipped without it
```

### Run locally

```bash
# Backend (from Backend/)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload

# Frontend (from Frontend/)
npm install
npm run dev
```

The app runs at http://localhost:3000 and the API at http://localhost:8000, with interactive API docs at http://localhost:8000/docs.

In development, registration returns a verification link in the API response, so you can verify an account without a real inbox.

### Run with Docker

```bash
docker compose up --build
```

This starts MongoDB, the backend and the frontend together.

## Testing

```bash
# Backend
cd Backend && pytest

# Frontend
cd Frontend && npm test
```

Backend tests run in GitHub Actions on Python 3.10, 3.11 and 3.12 whenever `Backend/` changes.

## Project structure

```
SwapCircle/
├── Backend/
│   ├── main.py              App setup, CORS, startup and shutdown
│   ├── routes/              HTTP endpoints: auth, users, items, swaps, credits,
│   │                        membership, ratings, notifications, reports, universities
│   ├── services/            Business logic: credits, swaps, auth, payments, images, email
│   ├── models/              Pydantic schemas and status enums
│   ├── database/            MongoDB connection
│   └── tests/               pytest suite
├── Frontend/
│   └── src/
│       ├── app/             Pages: home, browse, product, profile, upload, membership,
│       │                    onboarding, university hubs, settings, legal
│       ├── components/      UI components
│       ├── contexts/        Auth and notification state
│       ├── services/api.js  All backend requests
│       └── config/          Membership tiers, credit packs and constants
├── codebase/                Reference docs for each layer
├── Documentation/           Architecture and specs
└── docker-compose.yml
```

## Background

SwapCircle began as a team project for CS162 in 2025 (archived at [SwapCircle-CS162](https://github.com/rayyanmaan/SwapCircle-CS162)). This repository continues its development.

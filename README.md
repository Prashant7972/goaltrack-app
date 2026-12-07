# GoalTrack

Multi-organization workspace platform built with **Django**, **Django REST Framework**, **Django Channels (WebSockets)**, and **React (Vite)** in a blue-and-white enterprise UI.

## Features
- **Authentication & SMTP OTP Verification:** Email signup with 6-digit OTP sent via SMTP, email verification, and JWT login + refresh tokens.
- **Enterprise Organization Portal:** View all organizations, create organizations, join via invite code, apply to join restricted organizations, and manage member roles (`admin`, `member`, `viewer`) & join requests.
- **Goals & Task Duration Analytics:** Create goals, assign tasks with owner/assignee and estimated `duration_hours`, track completion, and inspect per-goal task breakdowns.
- **Track & Live Analytics:** 7-day tracked hours volume bar chart, task status distribution, and estimated vs. logged hours.
- **Real-Time WebSocket Group Chat:** Create chat groups scoped explicitly within each organization and communicate in real time via Django Channels + Daphne.
- **Calendar & Time Logs:** Monthly calendar displaying events alongside goal target dates and task due dates, plus time logging.

## Setup & Run
1. Configure SMTP in `backend/.env` (see `backend/.env.example`).
2. Run both backend and frontend with one command:
   ```bash
   ./start.sh
   ```

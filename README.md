<p align="center">
  <img src="logo.jpg" alt="ScamRadar Logo" width="140" style="border-radius: 20px; box-shadow: 0 0 25px rgba(16, 185, 129, 0.4);" />
</p>

<h1 align="center">ScamRadar</h1>

<p align="center">
  <strong>AI-Powered Cybersecurity Platform for Real-Time Scam Detection & Threat Intelligence</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Frontend-React%2019%20%7C%20Vite-61DAFB?style=for-the-badge&logo=react" alt="React" />
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python-009688?style=for-the-badge&logo=fastapi" alt="FastAPI" />
  <img src="https://img.shields.io/badge/AI%20Engine-Gemini%202.5%20Flash-4285F4?style=for-the-badge&logo=google" alt="Gemini" />
  <img src="https://img.shields.io/badge/Styling-TailwindCSS-38B2AC?style=for-the-badge&logo=tailwind-css" alt="TailwindCSS" />
  <img src="https://img.shields.io/badge/Deployment-Vercel-black?style=for-the-badge&logo=vercel" alt="Vercel" />
</p>

---

## 📌 Executive Summary

**ScamRadar** is a multimodal cybersecurity prototype designed to help identify common social engineering patterns. Using **multimodal vision** and **speech transcription**, ScamRadar reviews uploaded screenshots and call recordings for signs of **WhatsApp Digital Arrest extortion**, **suspicious UPI payment QR codes**, **Telegram part-time task scams**, and **emergency impersonation calls**.

---

## Features

- **Screenshot Scanner:** Upload WhatsApp chats, SMS screenshots, or payment QR images to check for common scam signs.
- **Audio Call Analyzer:** Upload call recordings to get a transcript and check the spoken content for urgency, impersonation, or extortion cues.
- **Estimated Risk Score & Report:** Shows an AI-estimated risk score, red flags, and practical safety steps (or clearly says analysis is unavailable if the AI service cannot be reached).
- **Report History:** Users can view and delete their own past scan reports.
- **Admin Dashboard:** Admins can review and moderate reported cases across the app using server-verified login tokens and roles.
- **Scam Alerts & Guides:** Includes recent scam alerts, educational articles, and example scenarios (Digital Arrest, fake UPI QR, Telegram job scams, and emergency impersonation calls).
- **AI Chat Helper:** Floating chat widget for general scam-safety questions.

---

## 🏗️ System Architecture

```text
       [ WhatsApp Screenshot ]          [ Phone Call Recording ]
                 │                                 │
                 ▼                                 ▼
      ┌─────────────────────┐           ┌─────────────────────┐
      │ Gemini Vision (OCR) │           │ Speech Transcription│
      └──────────┬──────────┘           └──────────┬──────────┘
                 │                                 │
                 └───────────────┬─────────────────┘
                                 │
                                 ▼
                   ┌───────────────────────────┐
                   │ Neural Threat Classifier  │
                   └─────────────┬─────────────┘
                                 │
                 ┌───────────────┴───────────────┐
                 ▼                               ▼
       [ Confidence Score % ]          [ Preventive Guidance ]
       [ Threat Classification]        [ Emergency 1930 Portal]
```

---

## 🔑 Environment Configuration & Authentication

Authentication and role checks are enforced server-side. Configure these environment variables in `backend/.env` before starting the backend:

- `JWT_SECRET` — Strong random secret used to sign JWT access tokens (required).
- `OPENROUTER_API_KEY` — API key for image/audio/chat AI analysis. If unavailable, analysis endpoints return `503 Analysis unavailable`.
- `ADMIN_EMAIL` — Email address for the pre-provisioned administrator account (stored on the server only).
- `ADMIN_PASSWORD` — Strong password for the administrator account (stored hashed with PBKDF2-HMAC-SHA256).
- `CORS_ORIGINS` — Comma-separated list of allowed frontend origins (no wildcard `*`).
- `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` — Optional MySQL connection settings (falls back to local SQLite).

Self-registration always creates standard `user` accounts and cannot assign the `admin` role.

---

## 🚀 Quick Start Guide

### Prerequisites
* **Node.js** (v18.0 or higher)
* **Python** (v3.10 or higher)
* **Git**

### 1. Clone Repository
```bash
git clone https://github.com/TumukuntaSrivalli/ScamRadar-AI_Powered_Scam_Detection-and-Prevention_System.git
cd ScamRadar-AI_Powered_Scam_Detection-and-Prevention_System
```

### 2. Launch Backend (FastAPI)
```bash
cd backend
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
* **API Documentation (Swagger UI)**: `http://127.0.0.1:8000/docs`

### 3. Launch Frontend (React + Vite)
```bash
cd ../frontend
npm install
npm run dev
```

* **Local Machine Access**: `http://localhost:5173/`
* **Mobile Phone Access (Same Wi-Fi)**: `http://<your-ip-address>:5173/`

---

## 📱 Mobile Device Optimization

ScamRadar is fully responsive and optimized for all form factors:
* **Gesture-Controlled 3D Canvas**: Touch-and-swipe rotation enabled for iOS and Android browsers.
* **Collapsible Mobile Navigation**: Quick-access drawer menu with role status and navigation tabs.
* **Safe-Viewport Modals**: Scrollable authentication and file confirmation modals resilient to on-screen virtual keyboards.

---

---

## 🚨 Emergency Reporting Helplines

If you or someone you know has been victimized by financial cyber fraud:
* **National Cyber Crime Reporting Helpline (India)**: Dial **1930**
* **Official Cyber Crime Portal**: [https://cybercrime.gov.in](https://cybercrime.gov.in)

---


# Manuza Works — Personal Remote GIS, M&E & IT Job Radar

**Manuza Works** is your cross-platform **Android Mobile App + Web App** (React + Vite + Capacitor) backed by a **Python FastAPI** engine that automatically:

1. **Monitors reputable global remote job APIs/RSS feeds** every 30 minutes:
   - **ReliefWeb API** (UN, NGO & Humanitarian remote GIS, M&E, Information Management & Data roles)
   - **Remotive API** (Remote Python, Data, React & GIS-adjacent roles)
   - **RemoteOK API** (Worldwide remote software & data engineering)
   - **Jobicy API** (Remote tech, data science & analytics)
   - **Arbeitnow API** (Europe & global remote IT)
   - **We Work Remotely RSS** (Programming & Full-Stack)
2. **Monitors your Telegram Folder (`https://t.me/addlist/UN5EE-qR30cyMDFk`)** in real time via `telegram_monitor.py` (Telethon), automatically detecting **Russian job posts** and translating them to clean **English** (`RU → EN`) before scoring them.
3. **Captures WhatsApp Group posts safely** (`https://chat.whatsapp.com/KsJdYGyCu6t07o6M0CAPDZ?s=cl&p=a&iam=2`) with **zero WhatsApp ban risk** via 1-Tap Share/Paste (`POST /api/ingest/whatsapp`) and optional Android Notification Listener forwarding.
4. **Scores every job (0–99%)** specifically against **Manuel Ndebele's profile** (GIS, PostGIS, QGIS, ArcGIS, Earth Observation, Remote Sensing, M&E/MEAL, Conservation, Python, FastAPI, React, Leaflet, Offline Mobile) and sends **Firebase Push Notifications (FCM)** when high-match remote jobs arrive.

---

## Quick Start

### 1. Start the FastAPI Backend
```powershell
cd manuza-works\backend
copy .env.example .env
.\.venv\Scripts\uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Start the Mobile / Web Frontend
```powershell
cd manuza-works\app
npm run dev
```
Open `http://localhost:5173` on your browser (or your phone on the same Wi-Fi network!).

### 3. Connect Your Telegram Folder (`t.me/addlist/UN5EE-qR30cyMDFk`)
1. Get a free `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` from https://my.telegram.org (takes 2 minutes).
2. Paste them + your `TELEGRAM_PHONE` into `manuza-works/backend/.env`.
3. Run the real-time Telegram monitor:
```powershell
cd manuza-works\backend
.\.venv\Scripts\python telegram_monitor.py
```

### 4. Build the Android APK (Capacitor)
```powershell
cd manuza-works\app
npx cap add android
npm run cap:sync
npm run cap:open
```
In Android Studio:
- Place your Firebase `google-services.json` into `android/app/` for **FCM Push Notifications**.
- Build → Generate Signed APK/AAB to install **Manuza Works** directly on your Android phone!
- For automatic **WhatsApp Group** capture on Android, you can also point MacroDroid / Tasker (or a native `NotificationListenerService`) to `POST https://<your-backend>/api/ingest/whatsapp` whenever a WhatsApp notification arrives from your jobs group — 100% compliant, zero WhatsApp account ban risk.

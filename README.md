# DispatchPro — Truck Dispatch Management Web App

DispatchPro is a full-stack web application built for small truck dispatch
companies. It replaces the messy spreadsheet with one clean command centre
where a dispatcher books loads, assigns drivers plus watches revenue grow in
real time.

## The problem it solves

Independent dispatchers usually track loads in notebooks or scattered
spreadsheets. Rates get miscalculated. Driver pay becomes guesswork. Nobody
knows the real weekly revenue until the month ends. DispatchPro fixes this
with a live board that always shows the money clearly.

## Features

- **Secure login** with hashed passwords plus session-based access control
- **Live dashboard** with gross revenue, dispatch fees earned, active loads,
  average rate per mile plus driver availability
- **Revenue chart** grouped by pickup day
- **Load pipeline** with five stages: Booked, Dispatched, In Transit,
  Delivered plus Invoiced
- **Smart load booking** that calculates rate per mile, driver pay plus the
  dispatch fee automatically
- **Driver roster** with equipment type, home base, pay percent, load count,
  gross revenue plus total driver earnings
- **Search plus status filters** across lanes, brokers plus drivers
- **One-click CSV export** ready for accounting software
- **REST API** with clean JSON endpoints for every resource
- **Demo fleet included** so the dashboard is alive on first launch

## Tech stack

- **Backend:** Python with Flask
- **Database:** SQLite with a normalised schema for users, drivers plus loads
- **Frontend:** Responsive single-page interface with vanilla JavaScript,
  glassmorphism cards plus smooth animated charts
- **Security:** Werkzeug password hashing plus login-protected API routes
- **Tests:** pytest suite covering auth, validation, the load pipeline plus
  CSV export

## How to run

```bash
pip install -r requirements.txt
python app.py
```

Then open `http://127.0.0.1:5000` in your browser.

**Demo login:** username `admin` · password `dispatch123`

## Run the tests

```bash
pip install pytest
pytest -q
```

## API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/login` | Sign in |
| GET | `/api/dashboard` | KPIs, revenue chart plus pipeline counts |
| GET / POST | `/api/loads` | List or book loads |
| PATCH / DELETE | `/api/loads/<id>` | Move a load through the pipeline or remove it |
| GET / POST | `/api/drivers` | List or add drivers |
| DELETE | `/api/drivers/<id>` | Remove a driver |
| GET | `/api/export.csv` | Download all loads as CSV |

## Who this is for

- Independent dispatchers managing a handful of owner-operators
- Small dispatch agencies that want a branded internal tool
- Fleet owners who want clear weekly numbers without enterprise software

## About the developer

Built by Ashna Irfan, a BS Artificial Intelligence student at Green
International University, Lahore. This project combines her real truck
dispatching experience with full-stack web development skills. She builds
client-ready tools for logistics, small business automation plus applied AI.

<p align="center">
  <img src="static/logo.png" alt="FITTAU" height="90">
</p>

<h1 align="center">FITTAU – CrossFit Studio Management App</h1>

<p align="center">
  A Flask + MySQL web application for running the CrossFit studio of Tel Aviv University
  <br><br>
  <a href="https://fittau-group12-hcetheb6hzajbvdk.israelcentral-01.azurewebsites.net"><b>🌐 Live site</b></a>
  &nbsp;·&nbsp;
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=white" alt="Flask">
  <img src="https://img.shields.io/badge/MySQL-8.0-4479A1?logo=mysql&logoColor=white" alt="MySQL 8.0">
  <img src="https://img.shields.io/badge/Hosted%20on-Azure-0078D4?logo=microsoftazure&logoColor=white" alt="Azure">
</p>

---

## 👋 About us

We are second-year **Industrial Engineering and Management** students at **Tel Aviv University**.
This project was built for the course *Information Systems Engineering* .

In Part A we designed the FITTAU database (ERD, schema and SQL reports).
In Part B, this repository, we built a full web application on top of that database and deployed it to the cloud.

**Team:** _Libi Berkowitz, Tom Eitan, Yael Meshulach_

---

## 🏋️ What the app does

FITTAU is a CrossFit studio with a fixed weekly timetable, certified trainers and two kinds of sessions:

- **WOD (regular sessions):** open to all levels, up to 20 participants, included in the subscription.
- **Special sessions** (Weightlifting, Gymnastics, HYROX and more): small groups with a certified trainer. Each trainee gets 2 free special sessions a month, and after that they are paid.

The app has three kinds of users:

| User | What they can do |
| --- | --- |
| **Visitor** | Browse the studio's home page, session types, weekly timetable and prices, and sign up. |
| **Trainee** | Sign the health declaration, buy a subscription, register for sessions and cancel them. |
| **Manager** | Approve new trainees, manage trainers, session types and prices, schedule sessions and view reports. |

All business rules are checked on the server, not only in the browser.

---

## 🗺️ Pages

### Public
| Page | URL | Description |
| --- | --- | --- |
| Home | `/` | Studio landing page: session types, what CrossFit is, weekly timetable, about us, prices and location. |
| Log in | `/login` | One login screen for managers and trainees. |
| Sign up | `/register` | New trainees register here. The account waits for a manager's approval. |

### Trainee (`/trainee`)
| Page | URL | Description |
| --- | --- | --- |
| My subscription | `/trainee/` | Subscription status, health declaration and the next registered sessions. |
| Buy a subscription | `/trainee/purchase` | Monthly or yearly plan. A plan bought in advance starts when the current one ends. |
| Session schedule | `/trainee/schedule` | All sessions in the next 14 days, with free spots and a register button. Paid special sessions open a payment confirmation page. |
| My sessions | `/trainee/my-sessions` | Upcoming and past registrations, with the option to cancel an upcoming one. |

### Manager (`/manager`)
| Page | URL | Description |
| --- | --- | --- |
| Dashboard | `/manager/` | Pending approvals, active trainees and today's sessions. |
| User approvals | `/manager/approvals` | Approve trainees who signed up. |
| Trainees | `/manager/trainees` | Search trainees and open a trainee's details, subscriptions and registrations. |
| Trainers | `/manager/trainers` | Add trainers, add or remove certifications, and remove a trainer. |
| Special session types | `/manager/special-types` | Create session types and update their difficulty, price and maximum participants. |
| Prices | `/manager/plans` | Update subscription prices. |
| Session schedule | `/manager/schedule` | Weekly board of all sessions. |
| New / edit session | `/manager/sessions/...` | Schedule a single session or change its trainer and type. Only certified, active trainers can be assigned. |
| Plan a week | `/manager/schedule/week` | Schedule a whole week at once, pre-filled from the latest sessions. |
| Reports | `/reports/` | Summary dashboard and
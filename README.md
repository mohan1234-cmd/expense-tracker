# Pennywise Expense Tracker

A Django expense tracker with user accounts, a monthly dashboard, and private expense records.

## Features

- Sign up, log in, and log out
- Add, edit, delete, search, and filter expenses by category and date
- Sort expenses by date or amount
- Paginate long expense lists while keeping the selected filters
- Filter expenses by minimum and maximum amount
- Export your expenses or filtered results to a spreadsheet-safe CSV file
- Dashboard totals and spending grouped by category for the current month
- Month-over-month spending comparison on the dashboard
- Monthly category budgets with progress bars and overspending warnings
- Expense records are private to the account that created them
- Django admin for project administration

## Run locally on Windows

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

If PowerShell blocks activation, run commands directly with the venv interpreter:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Open `http://127.0.0.1:8000/` and create an account. Create an administrator with `python manage.py createsuperuser` to use `/admin/`.

## Configuration

For deployment, set `DJANGO_SECRET_KEY` to a private, randomly generated value, set `DJANGO_DEBUG=False`, and set `DJANGO_ALLOWED_HOSTS` to a comma-separated list of host names. Do not commit secrets or the local SQLite database.

## Checks

```powershell
python manage.py check
python manage.py test
```

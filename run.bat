@echo off
cd /d "%~dp0"
if exist db.sqlite3 if not exist portal\migrations\0001_*.py (
  echo You copied db.sqlite3 without its migration files.
  echo Copy portal\migrations\0001_*.py from your old project, then run this again.
  goto :end
)
python -m pip install -r requirements.txt || goto :end
python manage.py makemigrations portal || goto :end
python manage.py migrate || goto :end
echo.
echo Open http://127.0.0.1:8000/ in your browser. Press Ctrl+C to stop.
python manage.py runserver
:end
pause

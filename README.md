# your-QR

## PythonAnywhere deployment

1. Upload/clone the repository and create a Python 3.13 virtualenv matching the Web app version.
2. Install dependencies with `pip install -r requirements.txt`.
3. Set `DJANGO_DEBUG=0`, a long random `DJANGO_SECRET_KEY`, the PythonAnywhere hostname in `DJANGO_ALLOWED_HOSTS`, and the HTTPS hostname in `DJANGO_CSRF_TRUSTED_ORIGINS`.
4. Run `python manage.py migrate` and `python manage.py collectstatic --noinput`.
5. In the Web tab, edit the generated WSGI file and add the project path before importing the application:

   ```python
   import os, sys
   sys.path.insert(0, '/home/yourusername/your-Qr')
   os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```

   Replace the path with the real PythonAnywhere project path.
6. Add Static Files mapping `/static/` → the configured `STATIC_ROOT`, and Media mapping `/media/` → `MEDIA_ROOT`, then reload the web app.

The SQLite database is persistent for a small test deployment. Keep `db.sqlite3` and `media/` on persistent PythonAnywhere storage and make regular backups before production use.

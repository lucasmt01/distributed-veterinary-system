"""Cria somente o administrador fictício inicial, quando explicitamente habilitado."""
import os
from database import init_db, get_db
from models import User, UserRole
import bcrypt

init_db()
if os.getenv('SEED_DEMO', 'false').lower() == 'true':
    with get_db() as db:
        email = 'admin@example.test'
        if not db.query(User).filter_by(email=email).first():
            password = os.environ['DEMO_PASSWORD']
            db.add(User(name='Administração da Clínica', email=email, role=UserRole.ADMIN,
                        password_hash=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()))
            db.commit()

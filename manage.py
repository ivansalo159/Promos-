"""
Gestor de usuarios para Verificador de Promociones

Uso:
    python manage.py adduser <username>     → Agrega un usuario
    python manage.py deluser <username>     → Elimina un usuario
    python manage.py listusers              → Lista usuarios
    python manage.py changepass <username>  → Cambia contraseña
"""

import json
import hashlib
import secrets
import sys
import os

USERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "users.json")


def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r") as f:
            return json.load(f)
    return {}


def save_users(users):
    with open(USERS_FILE, "w") as f:
        json.dump(users, f, indent=2)
    print(f"Usuarios guardados en {USERS_FILE}")


def hash_password(password):
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return f"{salt}${h.hex()}"


def verify_password(password, stored):
    salt, hash_hex = stored.split("$", 1)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return h.hex() == hash_hex


def add_user(username, password):
    users = load_users()
    if username in users:
        print(f"El usuario '{username}' ya existe.")
        return False
    users[username] = {
        "hash": hash_password(password),
        "created": __import__("datetime").datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        "active": True
    }
    save_users(users)
    print(f"Usuario '{username}' creado correctamente.")
    return True


def del_user(username):
    users = load_users()
    if username not in users:
        print(f"El usuario '{username}' no existe.")
        return False
    del users[username]
    save_users(users)
    print(f"Usuario '{username}' eliminado.")
    return True


def list_users():
    users = load_users()
    if not users:
        print("No hay usuarios registrados.")
        return
    print(f"\n{'Usuario':<20} {'Creado':<22} {'Activo':<8}")
    print("-" * 50)
    for u, d in users.items():
        activo = "Si" if d.get("active", True) else "No"
        print(f"{u:<20} {d.get('created', 'N/A'):<22} {activo:<8}")
    print()


def change_pass(username, new_password):
    users = load_users()
    if username not in users:
        print(f"El usuario '{username}' no existe.")
        return False
    users[username]["hash"] = hash_password(new_password)
    save_users(users)
    print(f"Contraseña de '{username}' actualizada.")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "adduser":
        if len(sys.argv) < 3:
            print("Uso: python manage.py adduser <username>")
            sys.exit(1)
        username = sys.argv[2]
        import getpass
        password = getpass.getpass(f"Contraseña para {username}: ")
        password2 = getpass.getpass("Confirmar contraseña: ")
        if password != password2:
            print("Las contraseñas no coinciden.")
            sys.exit(1)
        if len(password) < 6:
            print("La contraseña debe tener al menos 6 caracteres.")
            sys.exit(1)
        add_user(username, password)

    elif cmd == "deluser":
        if len(sys.argv) < 3:
            print("Uso: python manage.py deluser <username>")
            sys.exit(1)
        del_user(sys.argv[2])

    elif cmd == "listusers":
        list_users()

    elif cmd == "changepass":
        if len(sys.argv) < 3:
            print("Uso: python manage.py changepass <username>")
            sys.exit(1)
        username = sys.argv[2]
        import getpass
        password = getpass.getpass(f"Nueva contraseña para {username}: ")
        password2 = getpass.getpass("Confirmar contraseña: ")
        if password != password2:
            print("Las contraseñas no coinciden.")
            sys.exit(1)
        change_pass(username, password)

    else:
        print(f"Comando desconocido: {cmd}")
        print(__doc__)
        sys.exit(1)

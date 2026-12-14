from getpass import getpass
from werkzeug.security import check_password_hash
import config

print("Empieza con:", config.ADMIN_PASSWORD_HASH[:10])
clave = getpass("Escribe la contraseña: ")
print("Correcta" if check_password_hash(config.ADMIN_PASSWORD_HASH, clave) else "Incorrecta")
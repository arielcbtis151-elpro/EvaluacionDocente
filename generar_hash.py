from getpass import getpass
from werkzeug.security import generate_password_hash

contrasena = getpass("Nueva contraseña de administrador: ")
print(generate_password_hash(contrasena))
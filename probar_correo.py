from identidad import enviar_codigo

destino = input("Correo de prueba: ").strip()
ok = enviar_codigo(destino, "123456")
print("Enviado. Revisa la bandeja y el spam." if ok
      else "Falló. Revisa el mensaje de error de arriba.")
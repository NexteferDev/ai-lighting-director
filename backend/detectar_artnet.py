import socket
import time

IP_LOCAL = "192.168.1.81"
PUERTO = 6454

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.bind((IP_LOCAL, PUERTO))
sock.settimeout(1)

artpoll = (
    b"Art-Net\x00"
    + b"\x00\x20"
    + b"\x00\x0e"
    + b"\x00\x00"
)

print("Buscando dispositivos Art-Net...")

for destino in ["192.168.1.255", "255.255.255.255"]:
    sock.sendto(artpoll, (destino, PUERTO))
    print("Consulta enviada a:", destino)

inicio = time.time()
encontrados = set()

while time.time() - inicio < 10:
    try:
        datos, direccion = sock.recvfrom(4096)

        if datos.startswith(b"Art-Net\x00\x00\x21"):
            encontrados.add(direccion[0])

            nombre = datos[26:44].split(b"\x00")[0]
            nombre = nombre.decode("utf-8", errors="replace")

            print("\nNODO ART-NET DETECTADO")
            print("IP:", direccion[0])
            print("Nombre:", nombre)

    except socket.timeout:
        pass

if not encontrados:
    print("\nNo se encontraron nodos Art-Net.")

sock.close()
print("Busqueda finalizada.")


import socket

IP = "127.0.0.1"
PORT = 6454

packet = (
    b"Art-Net\x00"
    + b"\x00\x20"
    + b"\x00\x0e"
    + b"\x00\x00"
    + b"\x00" * 8
)

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((IP, 0))
sock.settimeout(5)

print("Consultando Pro DMX por Art-Net...")

try:
    sock.sendto(packet, (IP, PORT))
    print("Consulta ArtPoll enviada.")
    data, addr = sock.recvfrom(2048)
    print("Respuesta recibida desde:", addr)

    if data.startswith(b"Art-Net\x00\x00\x21"):
        print("ArtPollReply confirmado.")
    else:
        print("Respuesta:", data.hex())

except socket.timeout:
    print("No se recibio respuesta ArtPoll.")

finally:
    sock.close()

print("Prueba finalizada.")

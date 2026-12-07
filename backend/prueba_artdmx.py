import socket
import struct
import time

IP = "192.168.1.81"
PORT = 6454
UNIVERSE = 0

dmx = bytearray(512)
dmx[0] = 100

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("26.236.67.157", 6454))

print("Enviando ArtDMX a Pro DMX...")
print("Origen: 26.236.67.157:6454")
print("Destino: 192.168.1.81:6454")
print("Universo Art-Net: 0")
print("Canal DMX 1: 100")

try:
    for i in range(2400):
        packet = (
            b"Art-Net\x00"
            + struct.pack("<H", 0x5000)
            + struct.pack(">H", 14)
            + bytes([(i % 255) + 1, 0])
            + struct.pack("<H", UNIVERSE)
            + struct.pack(">H", len(dmx))
            + dmx
        )

        sock.sendto(packet, (IP, PORT))
        time.sleep(0.025)

    print("2400 paquetes enviados correctamente.")

except OSError as e:
    print("Error de red:", e)

finally:
    sock.close()

print("Prueba finalizada.")

import socket
import struct
import time

LOCAL_IP = "192.168.0.10"
NODE_IP = "192.168.0.5"
BROADCAST = "192.168.0.255"
PORT = 6454

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
sock.bind((LOCAL_IP, PORT))
sock.settimeout(1)

packet = (
    b"Art-Net\x00"
    + struct.pack("<H", 0x2000)
    + struct.pack(">H", 14)
    + bytes([0, 0])
)

print("Buscando nodo Art-Net...")

try:
    for i in range(3):
        for target in (NODE_IP, BROADCAST):
            sock.sendto(packet, (target, PORT))
            print("ArtPoll enviado a:", target)

        end = time.monotonic() + 3

        while time.monotonic() < end:
            try:
                data, addr = sock.recvfrom(2048)
                if data.startswith(b"Art-Net\x00"):
                    opcode = struct.unpack_from("<H", data, 8)[0]
                    print("Respuesta desde:", addr)
                    print("Opcode:", hex(opcode))

                    if opcode == 0x2100:
                        print("NODO ART-NET DETECTADO")
            except socket.timeout:
                pass
finally:
    sock.close()

print("Busqueda finalizada.")

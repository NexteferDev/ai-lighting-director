import sacn
import time

sender = sacn.sACNsender(
    bind_address="192.168.0.10",
    source_name="AI Lighting Director"
)

sender.start()

try:
    sender.activate_output(1)
    sender[1].multicast = True

    dmx = [0] * 512
    dmx[0] = 100

    sender[1].dmx_data = tuple(dmx)

    print("Transmitiendo sACN...")
    print("Origen: 192.168.0.10")
    print("Destino: 239.255.0.1")
    print("Puerto: 5568")
    print("Universo: 1")
    print("Canal DMX 1: 100")

    time.sleep(60)

finally:
    sender.stop()

print("Prueba finalizada.")

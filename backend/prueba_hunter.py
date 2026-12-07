
import sacn
import time

sender = sacn.sACNsender(
    bind_address="192.168.0.10",
    source_name="AI Lighting Director",
    fps=40
)

dmx = [0] * 512

dmx[130] = 0    # Shutter cerrado
dmx[131] = 0    # Dimmer apagado
dmx[138] = 128  # Pan
dmx[139] = 0    # Pan fino
dmx[140] = 128  # Tilt
dmx[141] = 0    # Tilt fino
dmx[142] = 0    # Velocidad Pan/Tilt
dmx[143] = 0    # Sin reset
dmx[144] = 0    # Sin orden de lampara

sender.start()

try:
    sender.activate_output(1)
    sender[1].multicast = True
    sender[1].dmx_data = tuple(dmx)

    print("AI Lighting Director - 40 FPS")
    print("Iniciando prueba de latencia")

    time.sleep(3)

    for pan in [128, 140, 128, 116, 128]:
        dmx[138] = pan
        sender[1].dmx_data = tuple(dmx)

        print(
            f"{time.strftime('%H:%M:%S')} - PAN: {pan}",
            flush=True
        )

        time.sleep(3)

    print("Prueba terminada")

finally:
    dmx[130] = 0
    dmx[131] = 0
    sender[1].dmx_data = tuple(dmx)
    time.sleep(2)
    sender.stop()


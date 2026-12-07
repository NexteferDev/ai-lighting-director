# AI Lighting Director v0.2.0

Primera versión estable del panel local para control manual DMX sobre sACN (E1.31), integrado en FastAPI + Next.js. El preview de escenas continúa siendo una simulación independiente del hardware.

El movimiento Pan del Hunter 300 fue probado físicamente por el usuario con una interfaz SS-1024 PRO XPERT / Chromateq CLUB-E 1024, usando Ethernet y sACN multicast a 40 FPS. La aplicación no usa Pro DMX para esa comunicación.

## Alcance y seguridad actual

- Solo se habilita para control físico el Hunter 300 #1, perfil de 16 canales, universo 1, dirección inicial 130. El mapa fue probado físicamente por el usuario.
- Hunter #2, Centurion y BackLight siguen en el patch existente, pero no se pueden controlar hasta verificar perfil y patch físicos.
- La salida comienza deshabilitada. El servidor no mueve la luminaria al arrancar.
- Al habilitar la salida, el servicio configura shutter cerrado, dimmer 0, Pan/Tilt con la posición inicial configurada, Reset 0 y control de lámpara 0.
- Blackout cierra shutter (DMX 0) y dimmer (0), conservando el resto de los canales.
- Disable y el cierre normal del servidor publican primero shutter cerrado/dimmer 0 durante `SACN_SAFE_INTERVAL`.
- Reset y control de lámpara no se exponen como controles. No se asignan rangos de fabricante a color, gobos, prismas ni efectos: se envían como valores DMX crudos 0–255.
- `sender_started`, frames entregados a la librería y confirmación de hardware son estados distintos. `sacn 1.11.0` no expone un contador fiable de datagramas enviados ni confirmación de recepción; la interfaz nunca declara conectado el hardware por tener socket UDP.
- La pérdida abrupta de comunicación puede dejar la luminaria en su último estado. Blackout por software no sustituye una parada física de emergencia.
- No habilites la salida hasta confirmar patch/universo y que el área física está despejada. La salida sACN puede controlar el equipo conectado de inmediato.

## Hunter 300 — perfil verificado, 16 canales

Los canales indicados son relativos al inicio DMX 130. Índice de buffer = dirección absoluta − 1. Por ejemplo, DMX address 130 usa índice Python 129; Pan (address 139) usa índice 138.

| Canal | Dirección | Función |
|---:|---:|---|
| 1 | 130 | Rueda de colores |
| 2 | 131 | Shutter / strobo |
| 3 | 132 | Dimmer |
| 4 | 133 | Rueda de gobos |
| 5 | 134 | Prismas |
| 6 | 135 | Rotación prisma lineal |
| 7 | 136 | Rotación prisma circular |
| 8 | 137 | Frost |
| 9 | 138 | Focus |
| 10 | 139 | Pan (grueso) |
| 11 | 140 | Pan fino |
| 12 | 141 | Tilt (grueso) |
| 13 | 142 | Tilt fino |
| 14 | 143 | Velocidad Pan/Tilt |
| 15 | 144 | Reset (bloqueado) |
| 16 | 145 | Control de lámpara (bloqueado) |

Pan/Tilt usan un entero de 16 bits: `(coarse << 8) | fine`. Para shutter, la API de intensidad permite `open` (105) y `closed` (0); actualizaciones DMX crudas solo aceptan los valores explícitos 0, 105, 210 y 255. No se ofrecen modos strobo/pulso/flash desde los controles habituales.

## Configuración sACN

En PowerShell, copia `backend\.env.example` como `backend\.env` (sin sobrescribir una configuración existente) y configura el adaptador Ethernet local ya preparado. El backend carga `backend\.env` al importar la aplicación; no hace falta `--env-file`:

```dotenv
SACN_BIND_ADDRESS=192.168.0.10
SACN_UNIVERSE=1
SACN_FPS=40
SACN_MULTICAST=true
SACN_PAN_INITIAL=32768
SACN_TILT_INITIAL=32768
SACN_SAFE_INTERVAL=0.25
```

La transmisión utiliza sACN multicast, UDP 5568, grupo `239.255.0.1` para universo 1. `SACN_UNIVERSE` selecciona el universo inicial para los fixtures configurados; si necesitas varios universos, asigna el universo por fixture en `backend\data\fixtures.json` y elimina `SACN_UNIVERSE` del `.env`. Dirección local, FPS (1–44), multicast, universo, Pan/Tilt inicial y espera de estado seguro se validan en el arranque. El archivo `backend\.env` local está excluido de Git; solo se versiona `.env.example`, que no contiene secretos.

## Iniciar en Windows

Requiere Python 3.10+ y Node.js LTS. Abre una PowerShell para cada proceso.

**Backend** (desde la raíz del proyecto):

```powershell
Set-Location .\backend
py -m venv .venv
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Frontend** (otra PowerShell desde la raíz):

```powershell
Set-Location .\frontend
npm install
npm run dev
```

Abre el panel en **http://localhost:3000**. API: http://127.0.0.1:8000; Swagger: http://127.0.0.1:8000/docs. Para otro backend, define `NEXT_PUBLIC_API_BASE_URL` en `frontend\.env.local` y reinicia Next.js. Ejecuta una sola instancia/workers del backend para conservar una única autoridad sobre el transmisor y los buffers.

## API manual

- `GET /api/health`, `GET /api/fixtures`, `POST /api/preview` conservan compatibilidad.
- `GET /api/output/status`, `GET /api/output/errors`
- `POST /api/output/enable`, `/api/output/disable`, `/api/output/blackout`
- `GET /api/fixtures/{id}/values`
- `PATCH /api/fixtures/{id}/channels` — `{"channels":{"1":120,"3":80}}`; claves son canales relativos 1–16.
- `POST /api/fixtures/{id}/position` — `{"pan":32768,"tilt":32768}` (0–65535).
- `POST /api/fixtures/{id}/intensity` — `{"dimmer":128,"shutter":"open"}`.
- `GET /api/universes/{universe}/dmx` — buffer independiente de 512 slots, indexado desde cero.

Los modelos rechazan valores y patches inválidos/solapados. Las operaciones de sliders se agrupan con debounce y se serializan en el navegador; FastAPI evita bloquear el event loop en el cierre seguro.

## Pruebas automáticas

No transmiten a la red: usan un transmisor simulado y verifican mapa/índices, Pan/Tilt 16-bit, protección de canales Reset/lámpara, blackout, estado inicial seguro, patches y cierre.

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Arquitectura futura

El servicio sACN centraliza salida/buffers y el mapa fixture está separado de la UI; captura de audio, BPM/beats, análisis espectral, escenas, efectos y transiciones pueden añadirse como módulos posteriores. El modo automático aún no está implementado; manual y blackout permanecen prioritarios.

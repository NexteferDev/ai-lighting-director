"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import SceneEditor from "./SceneEditor";
import MusicStudio from "./MusicStudio";
import AIStudio from "./AIStudio";

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";
const channelLabels = [
  [1, "Color"],
  [4, "Figuras (gobos)"],
  [5, "Prismas"],
  [6, "Rotación lineal"],
  [7, "Rotación circular"],
  [8, "Frost"],
  [9, "Focus"],
  [14, "Velocidad de movimiento"],
];

async function request(path, options) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options?.headers || {}) },
  });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(body.detail || `Backend error (${response.status})`);
  }
  return body;
}

function Slider({ label, value, max = 255, onChange, suffix = "" }) {
  return (
    <label className="control">
      <span className="control-heading">
        <span>{label}</span>
        <span className="mono">{value ?? 0}{suffix}</span>
      </span>
      <input
        type="range"
        min="0"
        max={max}
        value={value ?? 0}
        onChange={(event) => onChange(Number(event.target.value))}
      />
      <span className="range-scale"><span>0</span><span>{max}</span></span>
    </label>
  );
}

function Joystick({ pan, tilt, onChange }) {
  const padRef = useRef(null);
  const move = (event) => {
    const bounds = padRef.current?.getBoundingClientRect();
    if (!bounds) return;
    const x = Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width));
    const y = Math.max(0, Math.min(1, (event.clientY - bounds.top) / bounds.height));
    onChange(Math.round(x * 65535), Math.round((1 - y) * 65535));
  };
  const handlePointerDown = (event) => {
    event.currentTarget.setPointerCapture(event.pointerId);
    move(event);
  };
  const x = `${(pan / 65535) * 100}%`;
  const y = `${100 - (tilt / 65535) * 100}%`;
  return (
    <div
      className="joystick"
      ref={padRef}
      role="application"
      aria-label="Pan and Tilt joystick"
      onPointerDown={handlePointerDown}
      onPointerMove={(event) => event.buttons === 1 && move(event)}
    >
      <span className="joystick-cross horizontal" />
      <span className="joystick-cross vertical" />
      <span className="joystick-dot" style={{ left: x, top: y }} />
      <span className="joystick-axis axis-x">PAN</span>
      <span className="joystick-axis axis-y">TILT</span>
    </div>
  );
}

export default function Home() {
  const [tab,setTab] = useState("live");
  const [fixtures, setFixtures] = useState([]);
  const [fixtureId, setFixtureId] = useState("hunter-01");
  const [group, setGroup] = useState(false);
  const [calibration, setCalibration] = useState({});
  const safetyRef = useRef(false);
  useEffect(() => { try { setCalibration(JSON.parse(localStorage.getItem("ald-calibration-v1") || "{}")); } catch {} }, []);
  const saveCalibration = (changes) => {
    const next = {...calibration, [fixtureId]: {...calibration[fixtureId], ...changes}};
    setCalibration(next);
    try { localStorage.setItem("ald-calibration-v1", JSON.stringify(next)); } catch { setError("No se pudo guardar calibración local"); }
  };
  const [universe, setUniverse] = useState(1);
  const [values, setValues] = useState(null);
  const [dmx, setDmx] = useState(Array(512).fill(0));
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [previewDescription, setPreviewDescription] = useState(
    "Espectáculo electrónico azul y violeta, movimientos rápidos y cambios de intensidad."
  );
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [motion, setMotion] = useState(null);
  const [effectState, setEffectState] = useState(null);
  const [effectKind, setEffectKind] = useState("circle");
  const [effectPan, setEffectPan] = useState(1800);
  const [effectTilt, setEffectTilt] = useState(1200);
  const [effectPeriod, setEffectPeriod] = useState(10);
  const [effectBusy, setEffectBusy] = useState(false);
  const [effectMirror, setEffectMirror] = useState(false);
  const [effectPhase, setEffectPhase] = useState(0);
  const [presets, setPresets] = useState([]);
  const [presetName, setPresetName] = useState("");
  const [presetId, setPresetId] = useState("");
  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem("ald-effects-v1") || "[]");
      if (Array.isArray(saved)) setPresets(saved);
    } catch { setError("No se pudo leer la biblioteca local"); }
  }, []);
  const persistPresets = (next) => {
    try {
      localStorage.setItem("ald-effects-v1", JSON.stringify(next));
      setPresets(next);
      return true;
    } catch { setError("No se pudo guardar la biblioteca local"); return false; }
  };
  const savePreset = () => {
    const name = presetName.trim();
    if (!name) { setError("Escribe un nombre para el efecto"); return; }
    const existing = presets.find(p => p.name === name);
    if (existing && !window.confirm("¿Reemplazar el efecto guardado?")) return;
    const id = existing?.id || String(Date.now());
    const preset = {id, name, kind:effectKind, pan:effectPan, tilt:effectTilt,
      period:effectPeriod, mirror:effectMirror, phase:effectPhase, group};
    if (persistPresets([...presets.filter(p=>p.id!==id), preset])) setPresetId(id);
  };
  const loadPreset = () => {
    const p = presets.find(p=>p.id===presetId);
    if (!p) return;
    setPresetName(p.name); setEffectKind(p.kind); setEffectPan(p.pan);
    setEffectTilt(p.tilt); setEffectPeriod(p.period); setEffectMirror(p.mirror);
    setEffectPhase(p.phase); setGroup(p.group);
  };
  const deletePreset = () => {
    if (!presetId || !window.confirm("¿Eliminar este efecto guardado?")) return;
    if (persistPresets(presets.filter(p=>p.id!==presetId))) setPresetId("");
  };
  const lastLocalPositionRef = useRef(0);
  const pendingRef = useRef(new Map());
  const sendingRef = useRef(false);
  const timerRef = useRef(null);
  const selected = fixtures.find((fixture) => fixture.id === fixtureId);

  const refresh = useCallback(async () => {
    try {
      const [fixtureData, outputData] = await Promise.all([
        request("/api/fixtures"),
        request("/api/output/status"),
      ]);
      const supported = fixtureData.fixtures.filter((fixture) => fixture.supported_for_control);
      setFixtures(supported);
      setStatus(outputData);
      if (!supported.some((fixture) => fixture.id === fixtureId) && supported.length) {
        setFixtureId(supported[0].id);
      }
    } catch (reason) {
      setStatus(null);
      setError(`Backend no disponible: ${reason.message}`);
    }
  }, [fixtureId]);

  const refreshFixture = useCallback(async () => {
    try {
      const [fixtureData, universeData] = await Promise.all([
        request(`/api/fixtures/${fixtureId}/values`),
        request(`/api/universes/${universe}/dmx`),
      ]);
      setValues((old) => {
        // Prevent periodic reads from pulling the joystick backwards mid-drag.
        if (performance.now() - lastLocalPositionRef.current < 1200 && old?.fixture_id === fixtureId) {
          return { ...fixtureData, pan: old.pan, tilt: old.tilt,
            channels: { ...fixtureData.channels,
              10: old.channels[10], 11: old.channels[11],
              12: old.channels[12], 13: old.channels[13] } };
        }
        const c = calibration[fixtureId] || {};
        const logical = (axis, v) => Math.max(0,Math.min(65535,32768+(c[axis+"Invert"]?-1:1)*(v-(c[axis+"Center"]??32768))));
        return {...fixtureData, pan:logical("pan",fixtureData.pan), tilt:logical("tilt",fixtureData.tilt)};
      });
      setDmx(universeData.channels);
    } catch (reason) {
      setError(`No se pudo leer el estado DMX: ${reason.message}`);
    }
  }, [fixtureId, universe, calibration]);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 1500);
    return () => window.clearInterval(timer);
  }, [refresh]);

  useEffect(() => {
    refreshFixture();
    const timer = window.setInterval(refreshFixture, 700);
    return () => window.clearInterval(timer);
  }, [refreshFixture]);

  useEffect(() => {
    let mounted = true;
    const update = async () => {
      try {
        const result = await request(`/api/fixtures/${fixtureId}/motion`);
        if (mounted) setMotion(result);
      } catch (reason) {
        if (mounted) setError(`Motion Engine: ${reason.message}`);
      }
    };
    update();
    const timer = window.setInterval(update, 800);
    return () => { mounted = false; window.clearInterval(timer); };
  }, [fixtureId]);

  useEffect(() => {
    let mounted = true;
    const update = async () => {
      try {
        const next = await request(`/api/fixtures/${fixtureId}/effect`);
        if (mounted) setEffectState(next);
      } catch (reason) {
        if (mounted) setError(`Movimientos automáticos: ${reason.message}`);
      }
    };
    update();
    const interval = window.setInterval(update, 900);
    return () => { mounted = false; window.clearInterval(interval); };
  }, [fixtureId]);

  const runEffect = async (action) => {
    setEffectBusy(true);
    try {
      // Discard any old local joystick position before starting an effect.
      if (action === "start") {
        if (!outputEnabled) throw new Error("Primero habilita OUTPUT.");
        if (!window.confirm("Iniciar movimiento automático de Pan/Tilt con el haz cerrado y área despejada?")) return;
        pendingRef.current.clear();
        if (timerRef.current) {
          window.clearTimeout(timerRef.current);
          timerRef.current = null;
        }
      }
      const targets = group ? fixtures : fixtures.filter(f=>f.id===fixtureId);
      const result = await request(action === "stop" && !group ? `/api/fixtures/${fixtureId}/effect/stop` : `/api/effects/group/${action}`, {
        method: "POST",
        ...(action === "start" ? { body: JSON.stringify({
          kind: effectKind, radius_pan: effectPan,
          radius_tilt: effectTilt, period_seconds: effectPeriod,
          fixtures: targets.map((f,i)=>({fixture_id:f.id, center_pan:calibration[f.id]?.panCenter ?? 32768, center_tilt:calibration[f.id]?.tiltCenter ?? 32768, invert_pan: Boolean(calibration[f.id]?.panInvert) !== Boolean(effectMirror && i%2), invert_tilt:!!calibration[f.id]?.tiltInvert, phase_degrees:i%2 ? effectPhase : 0})),
        }) } : {}),
      });
      setEffectState(result.fixtures?.find(f=>f.fixture_id===fixtureId) ?? result);
      setError("");
    } catch (reason) {
      setError(`Efecto automático: ${reason.message}`);
    } finally {
      setEffectBusy(false);
    }
  };
  const configureMotion = async (changes) => {
    try {
      setMotion(await request(`/api/fixtures/${fixtureId}/motion`, {
        method: "PATCH", body: JSON.stringify(changes),
      }));
      setError("");
    } catch (reason) {
      setError(`No se pudo configurar movimiento: ${reason.message}`);
    }
  };

  const flushUpdates = useCallback(async () => {
    if (sendingRef.current) return;
    sendingRef.current = true;
    timerRef.current = null;
    const updates = Array.from(pendingRef.current.entries());
    pendingRef.current.clear();
    try {
      for (const [id, channels] of updates) {
        if (safetyRef.current) break;
        await request(`/api/fixtures/${id}/channels`, {
          method: "PATCH",
          body: JSON.stringify({ channels }),
        });
      }
    } catch (reason) {
      setError(`No se pudo actualizar DMX: ${reason.message}`);
    } finally {
      sendingRef.current = false;
      if (pendingRef.current.size) {
        timerRef.current = window.setTimeout(() => {
          timerRef.current = null;
          flushUpdates();
        }, 25);
      }
    }
  }, []);

  const queueChannels = useCallback((channels) => {
    if (safetyRef.current || !status?.output_enabled || busy) return;
    for (const id of (group ? fixtures.map(f => f.id) : [fixtureId])) {
      const mapped = {...channels};
      const c = calibration[id] || {};
      for (const [axis, hi, lo] of [["pan",10,11],["tilt",12,13]]) {
        if (hi in mapped && lo in mapped) {
          const v = mapped[hi]*256+mapped[lo];
          const center = c[axis+"Center"] ?? 32768;
          const target = Math.max(0,Math.min(65535,center+(c[axis+"Invert"] ? -1 : 1)*(v-32768)));
          mapped[hi]=target>>8; mapped[lo]=target&255;
        }
      }
      const current = pendingRef.current.get(id) || {};
      pendingRef.current.set(id, {...current,...mapped});
    }
    setValues((previous) => {
      if (!previous) return previous;
      const next = { ...previous, channels: { ...previous.channels, ...channels } };
      next.pan = next.channels[10] * 256 + next.channels[11];
      next.tilt = next.channels[12] * 256 + next.channels[13];
      return next;
    });
    // Fixed cadence rather than an 80 ms debounce that resets while dragging.
    if (!timerRef.current && !sendingRef.current) {
      timerRef.current = window.setTimeout(() => {
        timerRef.current = null;
        flushUpdates();
      }, 25);
    }
  }, [fixtureId, flushUpdates, group, fixtures, calibration, status, busy]);

  useEffect(() => () => {
    if (timerRef.current) window.clearTimeout(timerRef.current);
  }, []);

  const enableOutput = async () => {
    if (!window.confirm("Habilitar la salida sACN hacia las luminarias parcheadas?")) return;
    setBusy(true);
    try {
      setStatus(await request("/api/output/enable", { method: "POST" }));
      setError("");
    } catch (reason) {
      setError(`No se pudo habilitar la salida: ${reason.message}`);
    } finally {
      setBusy(false);
    }
  };

  const postOutputAction = async (action) => {
    // Discard UI updates not yet submitted before a safety action.
    safetyRef.current = true;
    pendingRef.current.clear();
    if (timerRef.current) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setBusy(true);
    try {
      while (sendingRef.current) await new Promise(resolve => window.setTimeout(resolve, 10));
      setStatus(await request(`/api/output/${action}`, { method: "POST" }));
      setError("");
    } catch (reason) {
      setError(`La operación ${action} falló: ${reason.message}`);
    } finally {
      safetyRef.current = false;
      setBusy(false);
    }
  };

  const generatePreview = async () => {
    setBusy(true);
    try {
      setPreview(await request("/api/preview", {
        method: "POST",
        body: JSON.stringify({
          description: previewDescription,
          color: "blue-violet",
          movement: "fast",
          intensity: 30,
        }),
      }));
    } catch (reason) {
      setPreview({ message: reason.message });
    } finally {
      setBusy(false);
    }
  };

  const updatePosition = (pan, tilt) => {
    lastLocalPositionRef.current = performance.now();
    queueChannels({
    10: pan >> 8,
    11: pan & 255,
    12: tilt >> 8,
    13: tilt & 255,
    });
  };

  const channelValue = (number) => values?.channels?.[number] ?? 0;
  const outputEnabled = Boolean(status?.output_enabled);
  const hardwareConfirmed = Boolean(status?.physical_hardware_confirmed);

  return (
    <main className="console redesigned pro-studio">
      <aside className="pro-sidebar"><div className="pro-logo"><span>AL</span><div><strong>LIGHTING</strong><small>DIRECTOR / PRO</small></div></div><nav className="studio-nav" aria-label="Módulos">{[["live","Control en vivo"],["motion","Movimientos"],["scenes","Escenas"],["shows","Espectáculos"],["music","Música"],["ai","AI Studio"],["settings","Configuración"]].map(([id,label])=><button key={id} aria-current={tab===id?"page":undefined} onClick={()=>setTab(id)}><span className="nav-symbol" aria-hidden="true">{{live:"◉",motion:"↝",scenes:"▧",shows:"▷",music:"♫",ai:"✦",settings:"⚙"}[id]}</span>{label}</button>)}</nav><div className="pro-sidebar-foot">AI LIGHTING<br/><small>0.6 · Desarrollo</small></div></aside>
      <div className="pro-workspace">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">AL</div>
          <div><strong>AI LIGHTING DIRECTOR</strong><small>ESTUDIO DE ILUMINACIÓN</small></div>
        </div>
        <div className="status-group">
          <span className={`status-pill ${status ? "online" : "offline"}`}>
            <i /> {status ? "Conectado" : "Sin conexión"}
          </span>
          <span className={`status-pill ${status?.sender_started ? "online" : "offline"}`}>
            <i /> {status?.sender_started ? "Emisor listo" : "Emisor detenido"}
          </span>
          <span className={`status-pill ${outputEnabled ? "armed" : ""}`}>
            <i /> Salida {outputEnabled ? "activa" : "inactiva"}
          </span>
        </div>
      </header>

      <section className="page-heading">
        <div>
          <p className="eyebrow">ESTUDIO <span>/</span> ILUMINACIÓN</p>
          <h1>{{live:"Control en vivo",motion:"Movimientos",scenes:"Escenas",shows:"Espectáculos",music:"Música",ai:"AI Studio",settings:"Configuración"}[tab]}</h1>
          <p className="subtitle">Selecciona tus luces y utiliza las herramientas de cada apartado.</p>
        </div>
        <div className="output-actions">
          <button className="button button-blackout" onClick={() => postOutputAction("blackout")} disabled={!outputEnabled || busy}>
            APAGAR HAZ · BLACKOUT
          </button>
          {outputEnabled ? (
            <button className="button button-muted" onClick={() => postOutputAction("disable")} disabled={busy}>
              Desactivar salida
            </button>
          ) : (
            <button className="button button-primary" onClick={enableOutput} disabled={!status?.sender_started || busy}>
              Activar luces
            </button>
          )}
        </div>
      </section>

      
      {error && <div className="alert" role="status">{error}</div>}

      <section className="patch-bar panel" hidden={tab==="music"||tab==="ai"}>
        <label>
          <span className="field-label">Luminaria</span>
          <select value={fixtureId} onChange={(event) => setFixtureId(event.target.value)}>
            {fixtures.length === 0 && <option value="">No verified fixtures</option>}
            {fixtures.map((fixture) => (
              <option key={fixture.id} value={fixture.id}>{fixture.name}</option>
            ))}
          </select>
        </label>
        <div className="patch-detail"><span className="field-label">UNIVERSE</span><strong>{selected?.universe ?? universe}</strong></div>
        <div className="patch-detail"><span className="field-label">Dirección</span><strong>{selected?.start_address ?? "—"}</strong></div>
        <div className="patch-detail"><span className="field-label">MODE</span><strong>16 CH</strong></div>
        <div className="patch-detail patch-status"><span className="field-label">PATCH</span><strong><i /> VERIFIED</strong></div>
        <label className="universe-picker">
          <span className="field-label">DMX MONITOR</span>
          <select value={universe} onChange={(event) => setUniverse(Number(event.target.value))}>
            {[...new Set(fixtures.map((fixture) => fixture.universe))].map((number) => (
              <option key={number} value={number}>Universe {number}</option>
            ))}
          </select>
        </label>
      </section>
      <label className="group-switch" hidden={tab==="music"||tab==="ai"}><input type="checkbox" checked={group} onChange={e=>setGroup(e.target.checked)}/> Controlar todas las Hunter</label>
      <section className="control-grid" hidden={tab!=="live" && tab!=="settings"}>
        <article className="panel position-panel">
          <div className="panel-heading"><div><p className="eyebrow">MOVEMENT</p><h2>Dirección del haz</h2></div><span className="channel-tag">CH 10–13 · 16 BIT</span></div>
          <div hidden={tab!=="live"}><Joystick pan={values?.pan ?? 32768} tilt={values?.tilt ?? 32768} onChange={updatePosition} />
          <div className="position-sliders">
            <Slider label="Horizontal" value={values?.pan} max={65535} onChange={(pan) => updatePosition(pan, values?.tilt ?? 32768)} />
            <Slider label="Vertical" value={values?.tilt} max={65535} onChange={(tilt) => updatePosition(values?.pan ?? 32768, tilt)} />
          </div>
          </div><section className="motion-settings" hidden={tab!=="settings"}>
            <p className="eyebrow">Calibración</p>
            
            <p className="helper-text">Calibración de la luminaria seleccionada; guardada en este navegador.</p>
            <label><input type="checkbox" checked={!!calibration[fixtureId]?.panInvert} onChange={e=>saveCalibration({panInvert:e.target.checked})}/> Invertir PAN</label>
            <label><input type="checkbox" checked={!!calibration[fixtureId]?.tiltInvert} onChange={e=>saveCalibration({tiltInvert:e.target.checked})}/> Invertir TILT</label>
            <Slider label="Centro PAN" max={65535} value={calibration[fixtureId]?.panCenter ?? 32768} onChange={v=>saveCalibration({panCenter:v})}/>
            <Slider label="Centro TILT" max={65535} value={calibration[fixtureId]?.tiltCenter ?? 32768} onChange={v=>saveCalibration({tiltCenter:v})}/>
            <button className="button button-muted" onClick={()=>updatePosition(32768,32768)}>Ir al centro calibrado</button>
            <p className="eyebrow">MOTION ENGINE PRO · {status?.fps ?? 40} HZ</p>
            <label className="field-label" htmlFor="motion-mode">Modo de movimiento</label>
            <select id="motion-mode" value={motion?.mode || "smooth"} onChange={(event) => configureMotion({ mode: event.target.value })}>
              <option value="direct">Directo</option>
              <option value="smooth">Fluido</option>
              <option value="cinematic">Cinemático</option>
            </select>
            <Slider label="Velocidad máxima" value={motion?.speed ?? 75} max={100} onChange={(speed) => {
              setMotion((previous) => previous ? { ...previous, speed } : previous);
              configureMotion({ speed });
            }} />
            <Slider label="Aceleración" value={motion?.acceleration ?? 70} max={100} onChange={(acceleration) => {
              setMotion((previous) => previous ? { ...previous, acceleration } : previous);
              configureMotion({ acceleration });
            }} />
            <Slider label="Suavidad" value={motion?.smoothness ?? 45} max={100} onChange={(smoothness) => {
              setMotion((previous) => previous ? { ...previous, smoothness } : previous);
              configureMotion({ smoothness });
            }} />
            <dl className="metrics">
              <div><dt>Objetivo Pan/Tilt</dt><dd>{motion?.target_pan ?? "—"} / {motion?.target_tilt ?? "—"}</dd></div>
              <div><dt>Posición comandada</dt><dd>{motion?.commanded_pan ?? "—"} / {motion?.commanded_tilt ?? "—"}</dd></div>
              <div><dt>Hz estimados</dt><dd>{motion?.tick_hz_estimate ?? "—"}</dd></div>
              <div><dt>Latencia interna estimada</dt><dd>{motion?.internal_target_to_first_step_ms ?? "—"} ms</dd></div>
            </dl>
            <p className="helper-text">Posición comandada; no es telemetría de la luminaria.</p>
          </section>
        </article>

        <article className="panel intensity-panel" hidden={tab!=="live"}>
          <div className="panel-heading"><div><p className="eyebrow">INTENSITY</p><h2>Intensidad y haz</h2></div><span className="channel-tag">CH 2–3</span></div>
          <Slider label="Intensidad" value={channelValue(3)} onChange={(value) => queueChannels({ 3: value })} />
          <div className="shutter-row">
            <span className="control-title">Shutter</span>
            <div className="segmented">
              <button className={channelValue(2) === 0 ? "selected" : ""} onClick={() => queueChannels({ 2: 0 })}>Cerrar haz</button>
              <button className={channelValue(2) !== 0 ? "selected open" : ""} onClick={() => queueChannels({ 2: 105 })}>Abrir haz</button>
            </div>
            <small>Open = DMX 105 · Closed = DMX 0</small>
          </div>
          <div className="safety-note"><span>!</span> Output starts shutter-closed with dimmer at zero.</div>
        </article>

        <article className="panel attributes-panel" hidden={tab!=="live"}>
          <div className="panel-heading"><div><p className="eyebrow">Luminaria ATTRIBUTES</p><h2>Color y efectos ópticos</h2></div><span className="channel-tag">0—255</span></div>
          <div className="attribute-grid">
            {channelLabels.map(([channel, label]) => (
              <Slider key={channel} label={`${label} · CH ${channel}`} value={channelValue(channel)} onChange={(value) => queueChannels({ [channel]: value })} />
            ))}
          </div>
          <p className="helper-text">Colores, gobos y efectos muestran valores DMX sin rangos de fabricante no verificados.</p>
        </article>
      </section>

      <section className="panel effects-panel" hidden={tab!=="motion"}>
        <div className="panel-heading">
          <div><p className="eyebrow">AUTOMATION · v0.3.0 DEV</p><h2>Movimientos automáticos</h2></div>
          <span className="channel-tag">PAN / TILT ONLY</span>
        </div>
        <div className="effects-controls">
          <label className="control">
            <span className="control-heading">Trayectoria</span>
            <select value={effectKind} onChange={(event) => setEffectKind(event.target.value)}>
              <option value="circle">Círculo</option>
              <option value="ellipse">Elipse</option>
              <option value="figure8">Figura de ocho</option>
              <option value="sweep">Barrido horizontal</option>
              <option value="vertical">Barrido vertical</option>
              <option value="diagonal">Diagonal</option>
              <option value="wave">Onda</option>
              <option value="square">Cuadrado suave</option>
              <option value="spiral">Espiral continua</option>
            </select>
          </label>
          <Slider label="Amplitud horizontal" value={effectPan} max={32767} onChange={setEffectPan} />
          <Slider label="Amplitud vertical" value={effectTilt} max={32767} onChange={setEffectTilt} />
          <div className="control">
            <Slider label="Duración por ciclo (seg)" value={effectPeriod} max={30} onChange={(value) => setEffectPeriod(Math.max(2, value))} />
          </div>
          <label><input type="checkbox" checked={effectMirror} onChange={e=>setEffectMirror(e.target.checked)}/> Movimiento espejo</label>
          <Slider label="Desfase entre Hunter (grados)" max={360} value={effectPhase} onChange={setEffectPhase}/>
          <div className="effects-buttons">
            <button className="button button-primary" onClick={() => runEffect("start")} disabled={!outputEnabled || effectBusy || busy}>
              Iniciar movimiento
            </button>
            <button className="button button-muted" onClick={() => runEffect("stop")} disabled={effectBusy}>
              Detener movimiento
            </button>
          </div>
        </div>
        <p className="helper-text">Estado: {effectState?.active ? `RUNNING · ${effectState.effect?.kind}` : "STOPPED"}. Joystick manual, Blackout y Disable Output detienen la automatización. El efecto no abre el haz.</p>
      </section>
      <section className="panel effects-panel" hidden={tab!=="motion"}>
        <div className="panel-heading"><div><p className="eyebrow">PRESETS · LOCAL</p><h2>Biblioteca de efectos</h2></div></div>
        <div className="effects-controls">
          <label className="control">Nombre<input maxLength={80} value={presetName} onChange={e=>setPresetName(e.target.value)} /></label>
          <button className="button button-primary" onClick={savePreset}>Guardar configuración</button>
          <label className="control">Efectos guardados<select value={presetId} onChange={e=>setPresetId(e.target.value)}>
            <option value="">Seleccionar efecto</option>
            {presets.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
          </select></label>
          <button className="button button-muted" disabled={!presetId} onClick={loadPreset}>Cargar configuración</button>
          <button className="button button-muted" disabled={!presetId} onClick={deletePreset}>Eliminar</button>
        </div>
        <p className="helper-text">Guardado en este navegador. Cargar no inicia movimiento ni transmite DMX.</p>
      </section>
      <div hidden={tab!=="scenes"&&tab!=="shows"}><SceneEditor fixtures={fixtures} fixtureId={fixtureId} group={group} request={request} view={tab}/></div>
      {tab==="ai"&&<AIStudio fixtures={fixtures} calibration={calibration} onPrepare={p=>{setEffectKind(p.kind);setEffectPan(p.pan);setEffectTilt(p.tilt);setEffectPeriod(p.period);setEffectMirror(p.mirror);setEffectPhase(0);setGroup(true);setTab("motion");}}/>}
      {tab==="music"&&<MusicStudio request={request} fixtures={fixtures} calibration={calibration} outputEnabled={outputEnabled}/>}
      <section className="panel monitor-panel" hidden={tab!=="settings"}>
        <div className="panel-heading monitor-heading">
          <div><p className="eyebrow">LIVE DATA</p><h2>512-channel DMX monitor</h2></div>
          <div className="monitor-meta"><span>UNIVERSE {universe}</span><span>512 SLOTS</span><span>{status?.fps ?? 40} FPS</span></div>
        </div>
        <div className="dmx-grid" aria-label={`DMX universe ${universe} values`}>
          {dmx.map((value, index) => {
            const active = selected && index >= selected.start_address - 1 && index < selected.start_address - 1 + selected.mode_channels;
            return (
              <div className={`dmx-cell ${active ? "patched" : ""} ${value ? "nonzero" : ""}`} key={index} title={`Address ${index + 1}: ${value}`}>
                <span>{index + 1}</span><strong>{value}</strong>
              </div>
            );
          })}
        </div>
      </section>

      <section className="bottom-grid" hidden={tab!=="settings"}>
        <article className="panel transmission-panel">
          <div className="panel-heading"><div><p className="eyebrow">TRANSMISSION</p><h2>Engine status</h2></div></div>
          <dl className="metrics">
            <div><dt>Sender thread</dt><dd>{status?.sender_started ? "Running" : "Stopped"}</dd></div>
            <div><dt>Frames submitted</dt><dd>{status?.frames_submitted ?? 0}</dd></div>
            <div><dt>Packets sent</dt><dd>{status?.packets_sent ?? "Not exposed by sacn"}</dd></div>
            <div><dt>Physical receipt</dt><dd className="not-confirmed">{hardwareConfirmed ? "Confirmed" : "Not confirmed"}</dd></div>
            <div><dt>Last transmitter error</dt><dd>{status?.last_error || "None reported"}</dd></div>
          </dl>
          <p className="helper-text">UDP listo no significa que la interfaz o la luminaria hayan recibido la señal.</p>
        </article>

        <article className="panel preview-panel">
          <div className="panel-heading"><div><p className="eyebrow">AI WORKSPACE</p><h2>Scene preview</h2></div><span className="preview-tag">NON-TRANSMITTING</span></div>
          <textarea value={previewDescription} onChange={(event) => setPreviewDescription(event.target.value)} rows={3} />
          <button className="button button-muted" onClick={generatePreview} disabled={busy}>GENERATE PREVIEW</button>
          {preview && <pre className="preview-result">{JSON.stringify(preview, null, 2)}</pre>}
        </article>
      </section>

      <footer className="footer-note">
        <span>AI Lighting Director · Manual mode has priority</span>
        <span>Blackout by software is not a physical emergency stop. Abrupt signal loss may leave the fixture at its last state.</span>
      </footer>
      </div>
    </main>
  );
}

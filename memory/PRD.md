# KRAI Central — PRD

## Problema original (resumen)
App web responsive (PC y móvil) + agente nuevo para Windows. Un solo agente de IA por cuenta: le enseñas tareas, las guarda y las hace en cualquiera de tus PCs, cuando se lo pides o a una hora fija. KRAI Conect fuera; Base44 no se toca; el ZIP solo como referencia (no se reutiliza su .exe). Móviles = mando. Avisos solo dentro de la app. IA: Claude Sonnet 4.6.

## Decisiones (el usuario no respondió las preguntas → valores por defecto)
- Clave universal de Emergent para Claude Sonnet 4.6 y Whisper (voz).
- Login email + contraseña (Clerk gestionado por Emergent), sin roles.
- Frontend React + TypeScript (.tsx, compilado con Babel, sin bloqueo por tipos).
- Capturas en Emergent Object Storage.
- Programador interno (cada 20 s) + cron de plataforma cada 15 min como respaldo (/api/cron/tick).

## Arquitectura
- backend/: server.py, core.py (db, avisos, confirmaciones, storage), hub.py (conexiones de agentes, órdenes con idempotencia), routes_devices.py (vinculación, WS /api/agent/ws y /api/ws), routes_control.py (órdenes directas, transferencias, parada, registro), runner.py (motor de habilidades, permisos, pausa, límites), ai.py (chat con herramientas, visión de pantalla, enseñar), routes_skills.py, routes_schedules.py.
- windows-agent/: krai_agent.py (conexión saliente, reconexión, órdenes repetidas ignoradas), actions.py, recorder.py (grabación + pausa si el usuario toca ratón/teclado), plugins/lightroom.py, lightroom-bridge (Lua, experimental), build.bat (PyInstaller → KRAIAgentNext.exe).
- frontend/src: App.tsx, lib/api.ts, lib/live.tsx (WebSocket), components (Layout, StopButton, ConfirmationsDock, NoticesBell, StepsEditor, common), pages (Dashboard, Devices, DeviceControl, Chat, Skills, SkillEditor, Teach, Schedules, RunDetail, Activity).

## Implementado (2026-12-03)
- Vinculación con código de un solo uso (10 min) y clave por PC que se puede anular.
- Archivos (ver, copiar, mover, borrar con confirmación), envío PC→PC por partes con SHA-256, apps (abrir/cerrar/procesos/comprobar instalado), capturas.
- Chat con Claude: plan por pasos en vivo, herramientas sobre los PCs, memoria compartida.
- Modo enseñar: grabación en el PC + explicación por texto/voz → habilidad con pasos editables y variables.
- Editor de habilidades: pasos, variables, permisos (carpetas/programas), programas necesarios, valores por PC, correcciones, versiones con restaurar, límites de pasos/tiempo, historial.
- Tareas programadas semanal/diaria/una vez; PC apagado → “perdida” + aviso, nunca se ejecuta más tarde.
- Confirmación antes de borrar/instalar/ejecutar/enviar fuera; botón PARAR TODO; registro completo; avisos in-app.
- Versión móvil con barra inferior y tarjetas de confirmación de un toque.

## Implementado (2026-12-03, ronda 2)
- Transferencias: menú con Mi nube (archivos en la nube de la app, carpetas, subir/descargar, enviar a un PC y traer de un PC), envíos PC→PC, portapapeles compartido (texto, enlaces, imágenes; PC ↔ web) y captura con anotaciones (lápiz, recuadro, deshacer; guardar en Mi nube o enviar a un PC).
- Credenciales cifradas (Fernet); el agente solo las escribe tras aprobación y nunca se guardan en claro en el registro.
- Enlaces externos: accesos directos (GitHub, Gmail, Calendario, Drive, Slack, WhatsApp, correo).
- Motores IA: elegir motor (Claude/OpenAI/Gemini con clave universal o propia cifrada), probar antes de activar, detectar modelos locales (Ollama/LM Studio) en un PC y usarlos para conversar.

## Implementado (2026-12-03, ronda 3)
- Dispositivos cercanos: un PC vinculado escanea su red (ping, ARP, puertos, fabricante) y lista todo; los PCs con el agente sin vincular se vinculan con un toque aceptando en ese PC (UDP 47800).
- Alexa: skill privada del usuario → /api/alexa/hook/<token> (+ ID de skill y comprobación de hora); órdenes por voz al chat del agente; «para todo» = parada de emergencia.
- Control remoto en vivo: pantalla por WebSocket (2-6 fps, JPEG) y ratón/teclado desde cualquier dispositivo; se corta con PARAR TODO o tras 3 min sin actividad.

## Implementado (2026-12-03, ronda 4)
- Agente KRAI: proyectos e hilos (crear, mover, archivar, borrar), adjuntar cualquier archivo (texto se lee, imágenes con visión, el resto queda en Mi nube), conversación continua por voz (detección de silencio + Whisper + voz del navegador), frase de activación configurable («hola krai») mientras la app está abierta.

## Pendiente / backlog
- P0: probar con un PC Windows real (capturas, ratón, grabación, pausa por input). Validar Lightroom (paso 4): importar con pantalla; preset/exportar con KRAIBridge.lrplugin (experimental).
- P1: que el agente use Gmail/Calendario/Drive/Slack/GitHub (conectar cuentas); vista en vivo de pantalla (actualmente solo capturas); arrastrar pasos para ordenarlos; selector de fecha con el estilo de la app.
- P2: avisos por email/WhatsApp; más plugins (Photoshop, Excel); firma digital del .exe.

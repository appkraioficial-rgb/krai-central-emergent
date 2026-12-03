# KRAI Agent Next (Windows)

Agente nuevo de KRAI Central. Usa su propio nombre (`KRAIAgentNext`) y su propia configuración en
`%APPDATA%\KRAIAgentNext`, así que no choca con agentes instalados antes. Aun así, no tengas dos agentes
manejando el mismo PC a la vez.

## Generar el .exe
1. Instala Python 3.11 o superior para Windows (marca "Add to PATH").
2. Descomprime esta carpeta y haz doble clic en `build.bat`
   (o en una consola: `build.bat`).
3. El ejecutable queda en `dist\KRAIAgentNext.exe`.

Sin firma digital de pago, Windows SmartScreen mostrará un aviso: pulsa "Más información" → "Ejecutar de todas formas".

## Vincular el PC
1. En KRAI Central → Dispositivos → "Generar código".
2. Ejecuta `KRAIAgentNext.exe`, pega la dirección de KRAI Central y el código de 6 dígitos.
   También: `KRAIAgentNext.exe --server https://tu-app --code 123456 --name "PC Estudio"`
3. Para que arranque con Windows: `KRAIAgentNext.exe --autostart on`.

El agente se conecta él al servidor (no hay que abrir puertos). Corre en tu sesión de usuario
(no como servicio de Windows) porque necesita ver y manejar tu pantalla.

## Qué hace
- Archivos: listar, copiar, mover, borrar (con confirmación), recibir/enviar por partes con comprobación SHA-256.
- Aplicaciones: abrir, cerrar, ver procesos, comprobar si un programa está instalado.
- Pantalla: capturas, clics, escribir, atajos. Si tocas el ratón o el teclado mientras trabaja, se pausa.
- Modo enseñar: graba clics, teclas y ventana activa.
- Órdenes repetidas: guarda las últimas 300 órdenes y nunca ejecuta la misma dos veces.
- Plugins en `plugins\` (incluye Lightroom Classic: abrir catálogo; exportar con preset es experimental).

`--reset` olvida la vinculación. Si anulas la clave desde la web, el agente deja de funcionar al momento.

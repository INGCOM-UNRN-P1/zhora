# Changelog

Todos los cambios notables de este proyecto se documentan en este archivo.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/);
versiones según [SemVer](https://semver.org/lang/es/).

## [2027-A.0] - 2026-12-02

### Agregado

- **macros**: ZH005 para macros de varias sentencias sin do-while(0) y función static inline sugerida (QoL #1088, #1089) (`db1f3f3`)

### Cambiado

- **macros**: escanear macros con consultas de yutani.ts_queries (`08de429`)
- **cli**: tomar el contrato de línea de comandos y los textos en español de yutani (N-ECO-14) (`f485de4`)

### Corregido

- **mensajes**: marcar WARNING como severidad en la ayuda de check (`a528def`)
- **linter**: calibrar ZH002/ZH003/ZH004 sobre corpus real y acotar tree-sitter <0.26 (`22ed207`)
- **cli**: una ruta que no existe es un error de uso (N-ECO-18) (`6e19165`)

### Documentación

- **readme**: actualizar información de contacto (`72ea080`)
- **readme**: códigos de salida y salida JSON en la referencia generada (N-ECO-09) (`641711d`)
- **manual**: instalar desde git y no desde la ruta local del docente (N-ECO-21) (`37af558`)
- **readme**: referencia generada de requisitos por sistema y comandos (N-ECO-09) (`439d3d2`)

### Mantenimiento

- **workflows**: actualizar actions a versiones con Node.js 24 (`9a7f11a`)
- **deps**: actualizar pin de yutani a 6e42d7ab (`db85360`)
- **deps**: actualizar URL de yutani a INGCOM-UNRN (`bdf1232`)
- **mypy**: tipos del paquete sin errores y exigidos en el CI (`32595ad`)
- **ruff**: exigir las reglas B (bugbear, sin B008) (`029b371`)
- **deps**: sube yutani a cf49348 (problemas de YAML en español) y alinea fijaciones (`eeab164`)
- **deps**: subir yutani a 31f79c9 (taxonomía común de hallazgos) (`deb7c52`)
- **deps**: subir yutani a 4b99a42 (N-ECO-14) (`d1dcb2a`)

## [0.2.0] - 2026-09-28

Primera versión con registro de cambios; lo anterior está en el historial de git.

### Agregado

- **cli**: cumplir el contrato de línea de comandos de LINEAMIENTOS §3.2 (N-ECO-04) (`49793f7`)

### Documentación

- agregar el texto de la licencia GPL-3.0-or-later que declara pyproject (N-ECO-06) (`6d82568`)
- incorporar manual de uso integral y referencia tecnica (zhora) (`e5aad6c`)

### Mantenimiento

- **calidad**: verificar errores de Python y dependencias vulnerables (N-ECO-08, N-ECO-13) (`ad55592`)

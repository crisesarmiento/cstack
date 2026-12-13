# oc-check: propuesta de issue (v3, con manifiesto, variantes por tipo de tarea y métricas)

- **Fecha:** 2026-12-13 (America/Cordoba)
- **Autor:** Tuner (product owner), revisado por Cristian.
- **Issue:** [#38](https://github.com/crisesarmiento/cstack/issues/38)
- **Estado:** propuesta aprobada (diseño C). Esta PR agrega solo documentación. No se implementó nada, no se lanzó ningún agente, no se tocó ninguna config.
- **Contexto:** Cristian eligió el diseño C el 2026-12-13. Hoy un reinicio del servicio de la Mac cortó un trabajo largo con la CPU baja, y el 2026-11-22 el `sol-default` de la Mac difería del del Omarchy.

## 1. Qué

Una herramienta chica, `oc-check`, con estas piezas y una fuente única:

1. **Manifiesto** (`manifest.toml`): lo único que se edita a mano. Declara máquinas, presets, variantes por tipo de tarea, proyectos y proveedores permitidos.
2. **Generador** (`oc-check render`): produce desde el manifiesto la sección `presets`/`preset` de `~/.config/opencode/oh-my-opencode-slim.json` y los punteros `.opencode/oh-my-opencode-slim.json` por proyecto. Por defecto solo muestra el diff. Escribe únicamente con `--apply`, y siempre con backup.
3. **Chequeo de lanzamiento** (`oc-check <dir> [tipo-de-tarea]`): valida que los archivos generados coincidan con el manifiesto y que `opencode debug agents` en ese directorio coincida con lo permitido. Si no, sale distinto de 0 y el bot no lanza. Si coincide, deja una línea en el log.
4. **Guardia de reinicio** (`oc-check restart-guard`): antes de reiniciar el servicio de OpenCode lista las sesiones y se niega si hay alguna activa.
5. **Extra (opcional)**: `oc-check drift` compara preset y sha entre máquinas. Y el log jsonl alimenta el tablero y las métricas (§7, §8).

Regla de base: `oc-check` **no reinicia nada y no lanza nada**. Valida y escribe su propio log. Solo `render --apply` escribe config, y solo con OK de Cristian.

## 2. Por qué

- Un preset mal resuelto cuesta una ronda de trabajo entera, y nadie lo ve: la barra lateral del TUI muestra el preset nuevo mientras el servicio sigue corriendo con los modelos viejos.
- Hoy el preset vive en tres lugares (json global, punteros por proyecto, tablero) y se edita a mano en cada máquina. Por eso se desincronizan. Con el manifiesto hay una sola copia que se edita.
- Cristian aprueba cada cambio de config: el generador muestra el diff y no aplica sin la bandera.
- Reiniciar el servicio corta sesiones y la CPU no dice si hay trabajo corriendo. Hace falta una regla que se cumpla sola y no una advertencia en un perfil.
- Sin datos del uso real no se puede decidir por proyecto. El log da costo por issue cerrado, reintentos, CI en rojo y reverts (§8).

## 3. Dónde vive (recomendación)

**Herramienta en cstack, como spec nueva `docs/specs/0004-oc-check.md`. Manifiesto en un repo privado aparte. No como ticket dentro de la 0003.**

Por qué no bajo la 0003:
- La 0003 §1 dice que el launcher **nunca instala ni edita config de OpenCode**, carga **un solo archivo por proyecto**, sin `include` ni defaults globales, y no mezcla proyectos ni clientes. El generador y el manifiesto único rompen las tres cosas. Meterlo ahí obliga a cambiar el contrato del launcher.
- Lo que sí comparten: el lanzador debe llamar a `oc-check` antes de mandar el prompt. En la 0003 §5.1 (verificar agente y modelo con `sqlite` y la pantalla) se agrega, en el PR de docs, una línea que diga que `oc-check` corre antes, y que §5.1 sigue como segunda verificación sobre la sesión ya creada. Es una referencia, no una fusión.
- Mismas convenciones que la 0003 §6: primero issue y PR **solo de docs**, instalación por **tag exacto**, Python con solo la biblioteca estándar, ejemplos genéricos en el repo.

Por qué el manifiesto en un repo privado y no en cstack:
- cstack es **público**. El manifiesto nombra proyectos de clientes, rutas y usuarios por máquina. Además cstack ya tiene un check que rechaza rutas personales (issue #30).
- Debe ser un repo git (historial, `revision`, rollback con `git revert`). Propongo un repo **privado y local primero** (por ejemplo `~/Projects/opencode-config` en el Omarchy), sin push hasta que Cristian lo decida. Cierra además el pendiente de commitear los `opencode.json`.
- Nunca guarda secretos: `lint` rechaza nombres de clave y valores con forma de credencial.
- En cstack va un manifiesto **genérico de ejemplo** como fixture de pruebas.

Formato: **TOML** (como la 0003; `tomllib` es de la biblioteca estándar). YAML necesita una dependencia de terceros, y la regla de cstack es sin terceros. Si el Python de la Mac no trae `tomllib` (3.11+), se decide con Cristian (ver §10).

## 4. Manifiesto

Un archivo, versionado: `schema = 1` (formato; la herramienta se niega a leer uno mayor) y `revision` (entero que sube en cada cambio). Forma orientativa; los nombres exactos los fija la implementación.

```toml
schema = 1
revision = 1

[machines.omarchy]            # nombres y usuarios son de ejemplo: los reales van solo en el repo privado
os = "linux"
user = "<usuario>"
slim_config = "~/.config/opencode/oh-my-opencode-slim.json"
service_match = ["opencode serve --service"]
[machines.mac]
os = "macos"
user = "<usuario>"
slim_config = "~/.config/opencode/oh-my-opencode-slim.json"
service_match = ["opencode-cli serve", "opencode serve --service"]

[presets.default-2026-12-13]
primary_agent = "orchestrator"
[presets.default-2026-12-13.roles.orchestrator]
models = [{ id = "openai/gpt-6.2-sol", variant = "medium" }, { id = "claude-code/claude-sonnet-5-5", variant = "medium" }]
skills = ["*"]
# ... oracle, fixer, explorer, designer; también orchestratorPrompt por rol si existe

# Variantes por tipo de tarea: PARCHES sobre el preset base del proyecto, no presets completos.
[variants.diseno]
description = "sube solo el designer"
[variants.diseno.roles.designer]
models = [{ id = "openai/gpt-6.3-astra", variant = "high" }]

[variants.mecanico]
description = "todo más barato"
# parche explícito por rol, sin magia

[variants.investigacion]
description = "la síntesis exige Opus"
[variants.investigacion.require]
"<rol de la síntesis>" = "claude-code/claude-opus-5-5"   # el rol lo confirma Cristian (§10)

[projects.<proyecto>]
paths = ["~/Projects/<proyecto>", "~/orca/workspaces/<proyecto>"]   # incluye worktrees
preset = "default-2026-12-13"
allowed_providers = ["openai", "claude-code"]
free_routes = []                    # lista explícita de rutas gratis de OpenRouter/NVIDIA permitidas
deny = ["grok/*", "xai/*"]          # Grok nunca; más patrones por proyecto
variants = ["diseno", "mecanico"]   # cuáles se permiten en este proyecto
machines = ["omarchy", "mac"]
```

Reglas del manifiesto:
- Solo **2 o 3 variantes**. `lint` falla si hay más de 3. No hay matriz proyecto × tarea: la variante es un parche sobre el preset base de *ese* proyecto.
- Una variante solo toca `models`, `variant` y `skills` de roles que ya existen. No agrega proveedores fuera de `allowed_providers` del proyecto.
- El generador materializa cada combinación usada como un preset derivado llamado `<base>--<variante>` dentro del json global. Los punteros de proyecto apuntan al base. El de una variante vive en el **worktree** del ticket (un ticket = un worktree), ignorado con `.git/info/exclude`.
- Política dura que `lint` y `check` aplican siempre: Grok nunca; OpenRouter solo con sufijo `:free` y sin respaldo pago; NVIDIA solo rutas de `free_routes`; una clave API o un catálogo no autorizan gasto.
- Sin secretos: `lint` rechaza claves como `token`, `key`, `authorization` y valores con forma de credencial. La herramienta nunca lee `auth.json`, `service.json`, `.env`, llaves ni tokens, ni imprime encabezados Authorization.

## 5. Interfaz

```
oc-check lint          --manifest <toml>
oc-check render        --manifest <toml> --machine <m> [--project <p>] [--task <variante>] [--apply] [--prune]
oc-check <dir> [tipo-de-tarea] [--launcher <bot>] [--issue <id>] [--manifest <toml>]   # atajo de: oc-check check
oc-check restart-guard [--override --reason "<texto>"] [--manifest <toml>]
oc-check drift         --manifest <toml> [--against <archivo-de-otra-máquina>]
oc-check rollback      --file <ruta> [--apply]
oc-check report        [--since <fecha>] [--project <p>]      # solo lectura; sale como JSON para el tablero
```

Salidas (la implementación puede ajustar números pero debe documentarlos): 0 ok · 2 hay diff pendiente (render sin `--apply`) · 10 manifiesto o config · 11 el directorio no pertenece a ningún proyecto · 12 proveedor o política · 13 el agente primario no es `orchestrator` · 14 modelo distinto del esperado · 15 archivo generado o puntero no coincide con el manifiesto · 16 no se pudo determinar (`debug agents` falló, venció el tiempo o el formato no se reconoce) · 20 restart-guard: hay sesiones activas · 21 override inválido · 30 render: ediciones a mano sin aceptar · 31 render: quitaría un preset todavía referenciado · 40 drift.

## 6. Criterios de aceptación

Cada uno es verificable por un test o por un comando con salida observable.

**Manifiesto**
- **M1.** `lint` sale con 10 si falta un campo obligatorio, hay una clave desconocida, un `schema` mayor que el soportado, más de 3 variantes, o una variante que referencia un rol inexistente.
- **M2.** `lint` rechaza secretos (nombres de clave y valores con forma de credencial) y cualquier modelo de Grok/xAI, OpenRouter sin `:free`, o NVIDIA fuera de `free_routes`.
- **M3.** `lint` rechaza un preset o variante que usa un proveedor fuera de `allowed_providers` de algún proyecto que lo usa.
- **M4.** `revision` es obligatoria y no puede bajar respecto del estado guardado; si baja, avisa.
- **M5.** Un proyecto declara las máquinas donde aplica; renderizar para otra máquina no escribe nada de ese proyecto.

**Chequeo de lanzamiento** (`oc-check <dir> [tipo-de-tarea]`)
- **C1.** Resuelve el proyecto por la ruta real del directorio (worktrees incluidos, con `realpath`). Un directorio que no pertenece a ningún proyecto sale con 11. No hay preset por defecto.
- **C2.** El tipo de tarea es opcional; si falta, vale el preset base. Una variante que el proyecto no permite sale con 11 o 12 con un mensaje claro. Se valida la **combinación** proyecto + tipo de tarea.
- **C3.** Ejecuta `opencode debug agents` en ese directorio, con timeout propio (en la Mac no existe `timeout`). Si falla, vence o el formato no se reconoce, sale con 16. No hay fallback a leer solo los archivos.
- **C4.** Sale con 13 si el agente primario no es el esperado (`orchestrator`, nunca `build`).
- **C5.** Sale con 12 si algún modelo de algún rol viene de un proveedor no permitido, está en `deny`, o infringe la política dura. Lista rol, modelo y regla.
- **C6.** Sale con 14 si el modelo principal de algún rol difiere del esperado para ese proyecto y variante. El mensaje muestra esperado vs. resuelto.
- **C7.** Sale con 15 si el puntero más cercano al directorio o el json global generado no coinciden con lo que renderizaría el manifiesto (compara contenido normalizado, no formato).
- **C8.** Si el puntero cambió después de que el servicio cacheó ese directorio, `debug agents` muestra los modelos viejos y el chequeo sale con 14. El mensaje sugiere reiniciar el servicio **con restart-guard**. No reinicia nada.
- **C9.** Una variante de tipo investigación valida la regla `require` del manifiesto (el rol de síntesis resuelve a Opus). Si no, sale con 14.
- **C10.** Ejecuta `debug agents` y no cambia ningún archivo de config. Solo escribe el log.
- **C11.** Con éxito imprime una línea corta (proyecto, variante, preset, modelos por rol) y sale con 0.

**Guardia de reinicio** (`oc-check restart-guard`)
- **R1.** Descubre los procesos `serve` según `service_match` de la máquina (Linux y los dos de la Mac) y lista los TUI y las sesiones adjuntas a cada uno, con directorio, id de sesión y último movimiento.
- **R2.** No usa la CPU como señal. Una sesión es **activa** si tiene un turno abierto o una herramienta corriendo, o escribió algo en los últimos 30 minutos (configurable). Si no se puede determinar el estado de una sesión, cuenta como activa.
- **R3.** Con alguna sesión activa sale con 20 y lista cuáles. No reinicia nada en ningún caso: solo autoriza (0) o niega.
- **R4.** Solo se puede pasar con `--override --reason "<texto>"`. Sin razón sale con 21. El override queda en el log con la razón.
- **R5.** Con sesiones solo adjuntas e inactivas, sale con 0 pero las lista (ver §10, pregunta 3).
- **R6.** Solo lectura: no lee `service.json` ni `auth.json`. Para saber el estado usa `ps`, la CLI de OpenCode y `sqlite3 -readonly` sobre `opencode.db`.
- **R7.** Funciona en Linux y macOS sin `timeout` ni dependencias externas.

**Generador** (`oc-check render`)
- **G1.** Sin `--apply` muestra el diff unificado por archivo y no escribe nada. Sale con 2 si hay diferencias y con 0 si no.
- **G2.** Solo reemplaza las claves `presets` y `preset` del json global. **Todas las demás claves se conservan** con su valor y su orden, incluidas las que Slim agregue en el futuro.
- **G3.** Idempotente: correrlo dos veces seguidas con `--apply` produce **cero diff** la segunda vez y no crea otro backup.
- **G4.** Con `--apply` escribe primero un backup junto al archivo (`.bak-oc-check-<fecha>`) y escribe de forma atómica (archivo temporal y `rename`). Si el backup falla, no escribe.
- **G5.** Edición a mano: guarda en su estado (`~/.local/state/oc-check/`) el sha y una copia de lo último que renderizó. Si el archivo actual difiere de eso, **muestra primero esas ediciones** (diff entre lo renderizado y lo que hay) y sale con 30. Solo continúa con `--accept-hand-edits` después de haberlas mostrado. Sin estado previo, trata el archivo como edición a mano y muestra el diff completo.
- **G6.** Presets que están en el archivo y no en el manifiesto: los lista como "extra" y **no los borra** salvo con `--prune`. Nunca quita un preset que algún puntero conocido todavía referencia (por ejemplo `sol-default-2026-11-22` en el worktree de un proyecto): sale con 31.
- **G7.** Punteros: crea o actualiza `.opencode/oh-my-opencode-slim.json` con `{"preset": "..."}` y agrega `.opencode/` a `.git/info/exclude` del worktree (sin duplicar la línea). No escribe nada fuera de las rutas del proyecto en el manifiesto.
- **G8.** Variantes: genera el preset derivado `<base>--<variante>` aplicando el parche sobre el base del proyecto. El resultado es un preset completo y válido. Una variante solo se aplica a proyectos que la permiten.
- **G9.** Diferencias por máquina: rutas, usuario y `service_match` salen de `[machines.*]`. Si `$USER` no coincide con el usuario del manifiesto para `--machine`, se niega.
- **G10.** Si el json global trae comentarios o un formato que el generador no puede reescribir sin perderlos, se niega y lo dice (no los pierde en silencio). El formato real se confirma con el archivo capturado.
- **G11.** `rollback --file <ruta>` muestra el diff contra el último backup y, con `--apply`, lo restaura (también atómico). Nunca borra backups.
- **G12.** Ningún comando reinicia el servicio. Al aplicar imprime el recordatorio: reiniciar solo después de `restart-guard`.

**Drift** (opcional, última porción)
- **D1.** `drift` compara preset activo, sha de `presets` y `revision` del manifiesto entre el estado de esta máquina y el de otra (archivo exportado o ruta accesible por Tailscale). Si difieren, sale con 40 y muestra qué claves.
- **D2.** Solo lectura. Ignora diferencias de rutas y usuario declaradas por máquina en el manifiesto.

**Log**
- **L1.** Cada ejecución de `check`, `restart-guard`, `render --apply` y `rollback --apply` agrega **una** línea JSON (éxito, falla u override). La línea se escribe de un solo `write` en modo append, así que dos procesos a la vez no la mezclan.
- **L2.** Esquema (`schema = 1`); todos los campos presentes, con `null` si no aplican:
  - `ts` (RFC 3339 con offset), `machine`, `event` (`check` | `restart-guard` | `render` | `rollback` | `drift`), `result` (`ok` | `fail` | `override`), `exit_code`, `reason` (código corto y texto), `launcher` (bot o `manual`), `dir`, `project`, `task_type`.
  - `issue`: `{"tracker": "github" | "jira", "id": "<n o clave>"}` o `null` si no se conoce. Jira usa claves tipo `PROJ-123`.
  - `preset` (resuelto), `preset_sha`, `manifest_revision`, `manifest_sha`, `opencode_version`, `slim_version`, `agent_primary`, `models` (por rol: principal y cadena si se ve), `duration_ms`, `override_reason`.
- **L3.** Ubicación: `$XDG_STATE_HOME/oc-check/` o `~/.local/state/oc-check/`, un archivo por mes (`log-AAAA-MM.jsonl`), directorio 0700 y archivos 0600. Solo se agrega al final; la herramienta nunca edita ni borra líneas.
- **L4.** El log no contiene prompts, ni contenido de archivos de config, ni secretos, ni encabezados. `reason` se sanea. Un test lo verifica con una cadena tipo token en el entorno.
- **L5.** Si el log no se puede escribir, `check` **falla** (no se lanza sin dejar rastro) con un mensaje claro. `restart-guard` en ese caso solo avisa.
- **L6.** Cada línea trae `machine` para que un recolector futuro junte los archivos de las máquinas sin pisarlos. Cómo se recolectan queda fuera de alcance.
- **L7.** `oc-check report` lee el log y devuelve JSON para el tablero sin depender de que alguien lo complete a mano.
- **L8.** Si el directorio no está relacionado con un issue, `issue` es `null` y la línea se acepta igual. Se intenta inferir de `--issue` y, si falta, del nombre del worktree según el patrón del proyecto (sin adivinar: si no hay patrón, `null`).

**Métricas** (dependen del log; se calculan en `report`, última porción)
- **K1.** **Costo por issue cerrado**, no por PR mergeado (partir un trabajo en más PRs no lo mejora). Numerador: costo de **todas** las sesiones atribuidas al issue (cualquier PR, reintento o descarte), tomado de `opencode.db` en solo lectura y cruzado con las líneas del log (`dir`, `issue`, tiempos). Denominador: issues cerrados en el período, según el tracker. Sesiones sin issue se informan aparte, no se reparten.
- **K2.** **Reintentos** por issue: lanzamientos con éxito para el mismo issue más allá del primero, más fallas de `check` contadas por separado.
- **K3.** **CI en rojo** por issue: ejecuciones fallidas de CI sobre los PR del issue (lectura con `gh`). **Reverts** por proyecto: commits o PR de revert cuyo objetivo pertenece a PR de ese issue.
- **K4.** Todas las métricas salen **por proyecto** y por tipo de tarea. Cuando falta el dato (por ejemplo sin issue), el campo dice "sin dato", no cero.
- **K5.** El **valor del issue (1 a 3) lo pone Cristian**, nunca un bot. `oc-check` no lo escribe, no lo infiere y el esquema del log no tiene ese campo.

**Pruebas y entrega**
- **T1.** Las pruebas de parseo usan **salidas reales capturadas** de `opencode debug agents` en el Omarchy (2.4.5) y en la Mac (2.5.1), saneadas y sin secretos. Si el formato no se reconoce, el test falla.
- **T2.** Las pruebas de render y de guardia usan directorios temporales; ninguna toca la config real ni procesos reales.
- **T3.** Solo biblioteca estándar de Python; versión mínima confirmada contra ambas máquinas.
- **T4.** Doc = código: README, CHANGELOG y mensajes dicen las mismas reglas, textos y números.

## 7. Casos borde (producto)

- **Servicio cacheado:** cambiar el puntero no cambia lo que corre hasta reiniciar. El chequeo lo detecta (C8) y manda a la guardia, no reinicia.
- **TUI abierto con sesión vieja:** cerrar la pestaña de Orca no detiene la sesión (`POST /session/<id>/abort` dio 405). La guardia lista sesiones por proceso y por base, no por pestaña.
- **Dos servicios en la Mac** (el de OpenCode.app y el de `~/.opencode/bin`): se listan ambos. Reiniciar uno puede cortar sesiones del otro.
- **Preset retirado pero referenciado** (puntero de worktree viejo): no se borra (G6).
- **Variante cambiada con sesión abierta en el mismo directorio:** el servicio cachea por directorio. Una variante se define al crear el worktree, antes de la primera sesión. Cambiarla después exige reiniciar, y por lo tanto la guardia.
- **Puntero más cercano gana:** un puntero en un subdirectorio pisa al del proyecto. Se informa cuál ganó.
- **Mac sin `timeout`, Python distinto, rutas con espacios, `~` vs ruta absoluta, symlinks:** todos cubiertos con `realpath` y pruebas.
- **Dos bots lanzando a la vez:** append atómico en el log y sin estado compartido que se pise.
- **El json global lo toca Slim** (por ejemplo una clave nueva en una versión futura): se conserva (G2).
- **Salida de `debug agents` cambia con una versión nueva:** falla en 16, no pasa por error. Slim 3.0.9 y OpenCode futuros requieren recapturar fixtures.
- **Manifiesto con una máquina que no existe o iMac desconectado:** `drift` y `render` avisan y siguen con las demás.
- **Un override habitual** es una señal de que la regla está mal: el `report` cuenta overrides por razón.
- **Posibles mejoras:** `drift` automático al arrancar un TUI, un hook de `cstack-launch` que llame a `oc-check` solo, y un aviso en el tablero cuando un proyecto lleva días sin chequeos.

## 8. Entrega en porciones chicas (cada una termina en un PR listo para review)

Un issue padre y una porción por PR, en este orden:
- **P0** docs: `docs/specs/0004-oc-check.md` (sale de esta propuesta), la línea de referencia en la 0003 §5.1 y el manifiesto de ejemplo genérico. Sin código.
- **P1** captura de salidas reales en ambas máquinas (con OK de Cristian) y fixtures saneadas.
- **P2** esquema del manifiesto y `lint`.
- **P3** `check` y el log.
- **P4** `restart-guard`.
- **P5** `render` (diff, backup, apply, rollback, variantes).
- **P6** `drift`.
- **P7** `report` y métricas.

## 9. Fuera de alcance

- Reiniciar el servicio, lanzar agentes, abrir PR, mergear, o cambiar un modelo por cuenta propia.
- Elegir modelos o decidir presets (lo decide Cristian; Tuner propone).
- **El valor del issue (1 a 3): lo pone Cristian, nunca un bot.**
- Recolectar los logs entre máquinas y el diseño del tablero (el tablero lee el log o el `report`; se arma aparte).
- Otros agentes (Codex, Claude Code) y otros plugins distintos de Slim.
- Leer cuota o costo de proveedores por API.
- Una matriz completa proyecto × tipo de tarea: máximo 3 variantes.
- La Fase 2 (§11): no se implementa con este issue.

## 10. Preguntas abiertas para Cristian

1. **Variantes:** ¿confirmás `diseno`, `mecanico` e `investigacion` como las tres? Antes hablamos de `explore-plan`, `implement` y `review-fix`: las dejé afuera porque son fases y no parches sobre el preset.
2. **Investigación:** ¿qué rol hace la síntesis, el orchestrator o el oracle? Ahí se exige Opus.
3. **Sesiones solo adjuntas e inactivas** (sin turno ni escritura en 30 min): ¿la guardia las deja pasar con aviso, o también las frena? Recomiendo aviso, para que el override no se vuelva rutina.
4. **Python de la Mac:** si no trae `tomllib`, ¿TOML con una versión mínima fija o JSON para el manifiesto? Recomiendo TOML con mínimo fijo.
5. **Repo del manifiesto:** ¿privado y local primero (sin push), con nombre a decidir con Lead?
6. En los lanzamientos fallidos también se escribe una línea. Lo propongo porque da la tasa de errores y reintentos; avisame si preferís solo los éxitos.

## 11. Fase 2 (no implementar todavía)

**Etiqueta opcional `design-variant` en el issue**, para excepciones de diseño.

- La pone un experto de dominio solo cuando hace falta: Trazo · UX/UI en issues de UI, Sonda · 3D & Sim Review en issues de 3D.
- Elige entre **2 variantes de diseño como máximo por proyecto**, las que el manifiesto declara para ese proyecto. **Sin etiqueta rige la variante base del proyecto.**
- Cristian puede cambiarla en el issue; lo que pone Cristian manda.
- `oc-check` valida que la etiqueta sea una variante declarada y permitida para el proyecto (si no, sale con 11 o 12). En el log suma `design_variant` y `chosen_by` (experto, Cristian o base), para saber quién eligió qué.
- **Condición de arranque:** recién empieza cuando la medición de base y la prueba de 6.3 Astra contra Sonnet como designer muestren que la elección importa.
- **Condición de salida:** si después de unos pocos issues no supera a la variante base, se elimina (etiqueta, validación y campos del log).
- No cambia nada de lo anterior: el esquema v1 del log no reserva estos campos y la etiqueta no la lee ningún bot hasta que Cristian apruebe esta fase.

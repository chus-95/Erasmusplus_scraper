# Puente Erasmus

Puente Erasmus es una herramienta local para encontrar oportunidades Erasmus+, cursos SALTO y rutas reales de participación a partir de un perfil personal. Está pensada para una persona que quiere participar, formarse o colaborar con organizaciones europeas, pero no sabe todavía qué vía le encaja ni cómo convertir su experiencia en una candidatura útil.

La herramienta no sustituye la decisión final de una Agencia Nacional, SALTO, una entidad organizadora o una organización de envío/acogida. Su trabajo es reducir fricción: leer oportunidades, explicar encaje, detectar bloqueos, proponer rutas alternativas y ayudarte a preparar respuestas revisables.

## Qué resuelve

- Construye un perfil personal desde texto libre o CV: experiencia, objetivos, idiomas, temas, edad, país, tipo de organización que necesitas y datos que faltan.
- Busca y guarda oportunidades Erasmus+ abiertas desde fuentes públicas estructuradas.
- Extrae cursos del SALTO European Training Calendar, incluyendo ficha, deadline, país, idioma, `for whom`, costes, alojamiento/comida, reembolso y enlace de solicitud.
- Ejecuta dos sincronizaciones SALTO diarias por defecto (`09:00` y `18:00`) para detectar cursos nuevos y recalcular matches.
- Permite buscar cursos SALTO por mensaje natural en el chat, sin tener que pegar el enlace del curso.
- Evalúa rutas de participación para perfiles adultos: SALTO trainings, European Solidarity Corps estándar, ESC Humanitarian Aid, Youth Exchanges como participante y Youth Exchanges como group leader/facilitator.
- Si un curso no encaja todavía, propone pasos concretos para construir perfil: colaborar con una youth NGO, entrar en ecosistemas ESC, hacer mentoring, facilitar talleres, ganar experiencia en preparedness, primeros auxilios, bienestar digital o privacidad.
- Ayuda a analizar formularios y redactar respuestas con el perfil y la oportunidad seleccionada.
- Guarda proyectos, cursos, scores, estados, formularios, PDFs y borradores en SQLite.

## Flujo de uso

1. Entra en `Tu caso`.
2. Pega una explicación personal, carta de motivación o sube un CV.
3. El asistente rellena el perfil y pregunta lo que falte.
4. Revisa las rutas accionables que aparecen en Paso 1.
5. Busca cursos SALTO o proyectos Erasmus+.
6. Abre una ficha, revisa `for whom`, costes, deadline, elegibilidad y enlace de aplicación.
7. Pregunta al asistente por encaje o alternativas. Ejemplo:

```text
Tengo 31 años y busco opciones de preparacionismo, primeros auxilios, ESC y youth exchanges. ¿Qué rutas reales tengo?
```

8. Si el curso no es directo para ti, usa la recomendación de ruta: organización, rol puente, group leader, ESC Humanitarian Aid, mentoring, talleres o contacto con organiser/National Agency.
9. Analiza formularios y genera borradores para revisión manual.

## Rutas de participación modeladas

La lógica de rutas está en `app/pathways.py`.

- `SALTO Training Courses`: muchas formaciones son para youth workers, trainers, mentors, project coordinators, NGO staff o facilitadores adultos. La edad suele importar menos que el rol/experiencia.
- `European Solidarity Corps normal`: se modela como ruta principal para 18-30 al inicio de la actividad.
- `European Solidarity Corps Humanitarian Aid`: se modela como posible hasta 35.
- `Youth Exchange como participante`: se modela como 13-30.
- `Youth Exchange como group leader`: se modela como ruta adulta con mínimo 18, si una organización o grupo te incorpora.
- `Ruta puente hacia trainings senior`: aparece cuando un training pide trainers/mentors/coordinators y el perfil todavía no demuestra ese rol.

Paso 1 muestra solo rutas accionables para no llenar la pantalla con descartes. El chat sí puede enumerar todas las rutas, incluyendo las no principales, cuando preguntas explícitamente por edad, opciones o alternativas.

## Arrancar con Docker

```bash
cp .env.example .env
docker compose up --build
```

Abre:

```text
http://localhost:8000
```

Carpetas persistentes:

- `./data`: base SQLite.
- `./profiles`: perfiles YAML/JSON.
- `./downloads`: PDFs de Project Card descargados bajo demanda.

## Arrancar en local

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Si quieres evitar llamadas de IA mientras desarrollas:

```bash
AI_PROVIDER=none uvicorn app.main:app --reload
```

## Configuración principal

Variables útiles en `.env`:

```env
DATA_DIR=/app/data
DB_PATH=/app/data/radar.sqlite3
PROFILE_PATH=/app/profiles/default.yaml
DOWNLOADS_DIR=/app/downloads

DEFAULT_CALL_YEAR=2024
DEFAULT_PROJECT_STATUS=ongoing
PAGE_SIZE=100
RATE_LIMIT_SECONDS=0.25

SALTO_PAGE_SIZE=10
SALTO_DEFAULT_MAX_PAGES=2
SALTO_DAILY_TIMES=09:00,18:00
SALTO_SCHEDULER_ENABLED=1

AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=gemma4:31b

OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini

ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-sonnet-4-5-20250929
```

`AI_PROVIDER` puede ser:

- `none`: respuesta determinística sin modelo externo.
- `ollama`: modelo local vía Ollama.
- `openai`: OpenAI API.
- `anthropic`: Claude API.

## IA local con Ollama

En host:

```bash
ollama serve
ollama pull gemma4:31b
```

En Docker, deja:

```env
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=gemma4:31b
```

La app sigue funcionando con `AI_PROVIDER=none`; esto es útil para tests, demos y desarrollo offline.

## Selector de IA en la interfaz

El panel del asistente incluye un selector de proveedor y modelo:

- `Sin IA`: usa el fallback determinístico.
- `Ollama local`: consulta `OLLAMA_BASE_URL/api/tags` y, si no responde, prueba `localhost:11434` y `127.0.0.1:11434` para mostrar modelos instalados.
- `OpenAI`: usa `OPENAI_API_KEY` desde entorno o una key temporal pegada en la UI.
- `Claude`: usa `ANTHROPIC_API_KEY` desde entorno o una key temporal pegada en la UI.

El selector de modelo es un desplegable real. Para Ollama se rellena con los modelos locales detectados. Las claves temporales enviadas desde la UI solo se usan en esa petición de chat. No se guardan en disco, SQLite, perfil ni `.env`.

## Datos y fuentes

SALTO European Training Calendar:

- Browse: `https://www.salto-youth.net/tools/european-training-calendar/browse/`
- Detalle: `https://www.salto-youth.net/tools/european-training-calendar/training/<slug>.<id>/`
- Se guardan datos normalizados y datos crudos para poder revisar cambios de HTML.
- Se extraen campos como título, país, fechas, deadline, idiomas, grupos elegibles, `for whom`, costes, participación, alojamiento/comida, reembolso, organiser, contacto y enlace de aplicación.

Erasmus+ Project Results Platform:

- Search: `POST https://ec.europa.eu/programmes/service/search/project/search`
- Detail: `GET https://ec.europa.eu/programmes/service/search/projectByReference/eplus2021/{reference}`
- Project Card JSON: `GET https://ec.europa.eu/programmes/service/es/project/projectCard?projectId=workspace://SpacesStore/{projectId}`
- PDF export: `GET https://ec.europa.eu/programmes/service/search/exportPDF?nodeRef={nodeRef}&projectName={reference}`

Los PDFs se descargan solo cuando marcas una oportunidad como interesante.

## Endpoints principales

- `GET /`: dashboard.
- `GET /health`: healthcheck.
- `POST /api/profile/intake`: procesa texto/CV y actualiza perfil.
- `POST /api/profile/save`: guarda perfil manual.
- `POST /api/sync/run`: sincroniza proyectos Erasmus+.
- `POST /api/salto/sync/run`: sincroniza cursos SALTO.
- `GET /api/opportunities`: lista oportunidades.
- `GET /api/opportunities/{reference}/data`: detalle de proyecto.
- `POST /api/opportunities/{reference}/interesting`: guarda lead y descarga PDF.
- `GET /api/training-offers`: lista cursos SALTO.
- `GET /api/training-offers/{external_id}/data`: detalle SALTO.
- `POST /api/training-offers/{external_id}/status`: cambia estado de un curso.
- `GET /api/ai/status`: proveedor activo, modelos Ollama disponibles y estado de configuración sin exponer claves.
- `POST /api/forms/analyze`: analiza formulario pegado/subido.
- `POST /api/forms/{form_id}/draft-answers`: genera borrador de respuestas.
- `POST /api/chat`: asistente contextual.
- `POST /api/generate/contact`: borrador de contacto a organización.

## Perfil

El perfil por defecto vive en:

```text
profiles/default.yaml
```

Campos importantes:

- `person`: nombre, país, ciudad, email, edad, rol, bio, objetivos.
- `languages`: idiomas de trabajo.
- `expertise`: experiencia y competencias.
- `target_groups`: colectivos con los que trabajas.
- `preferred_topics`: temas de interés.
- `preferred_countries`: países objetivo.
- `preferred_action_types`: tipos de acción.
- `support_needs`: ayuda que necesitas.
- `partner_preferences`: tipo de organización o rol que buscas.
- `participation`: ruta actual y si necesitas organización.

Puedes editarlo a mano, desde la UI o generarlo desde texto/CV.

## Seguridad y datos privados

El repositorio incluye `.gitignore` para evitar commits accidentales de:

- `.env` y variantes locales.
- SQLite, `data/`, `downloads/` y logs.
- perfiles locales privados como `profiles/*.local.yaml` o `profiles/*.private.yaml`.
- caches de Python, Playwright y sistema.

`profiles/default.yaml` es un perfil de ejemplo sin datos personales reales. Para trabajar con un perfil privado, usa un archivo ignorado, por ejemplo:

```bash
cp profiles/default.yaml profiles/me.local.yaml
PROFILE_PATH=profiles/me.local.yaml uvicorn app.main:app --reload
```

No subas CVs, PDFs personales, claves API ni bases SQLite al repositorio.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall app
```

Los tests no requieren red. Hay cobertura para:

- Parser SALTO.
- Scoring SALTO.
- Descubrimiento de cursos desde mensaje natural.
- Scheduler de dos llamadas diarias.
- Rutas de edad y perfil.
- Chat contextual.
- Intake de perfil.
- Formularios.
- Workflows de proyectos, leads y PDFs.

## Desarrollo

Estructura principal:

```text
app/main.py              FastAPI, rutas HTTP y dashboard
app/profile_intake.py    extracción de perfil desde texto/CV
app/pathways.py          rutas SALTO/ESC/Youth Exchanges
app/chat/service.py      asistente contextual y fallback determinístico
app/salto/               cliente, parser, scoring, discovery y scheduler SALTO
app/erasmus/             cliente y modelos Erasmus+
app/forms/service.py     análisis y borrador de formularios
app/db.py                SQLite y persistencia
app/templates/index.html UI principal
app/static/              CSS y JS
tests/                   unittest
```

Antes de cerrar cambios:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall app
```

## Limitaciones actuales

- La herramienta prepara y recomienda; no aplica ni envía formularios automáticamente.
- Las reglas de edad y elegibilidad son una ayuda de matching, no una decisión legal final.
- Los cambios de HTML en SALTO pueden requerir ajustar el parser.
- El email digest está reservado en configuración, pero todavía no está implementado.
- La búsqueda general en internet fuera de las fuentes integradas debe añadirse como siguiente capa si se quiere descubrir organizaciones, guías o convocatorias externas.

## Objetivo de producto

El objetivo es convertir una búsqueda confusa de cursos y oportunidades europeas en un flujo guiado:

1. entender a la persona,
2. encontrar oportunidades reales,
3. explicar si encajan,
4. proponer caminos alternativos cuando no encajan,
5. preparar la solicitud sin inventar datos,
6. mantener el control humano antes de enviar nada.

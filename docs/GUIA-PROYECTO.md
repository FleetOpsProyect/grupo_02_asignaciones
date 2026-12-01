# Guía sencilla del proyecto

Esta guía explica con palabras simples qué hace el microservicio, cómo se
organiza y cómo seguir el recorrido de una solicitud. No es necesario conocer
Python ni arquitectura de software para empezar.

## 1. ¿Qué hace este proyecto?

Este proyecto es el microservicio de **Asignaciones** de FleetOps. Su trabajo es
crear y consultar asignaciones de vehículos y conductores para empleados.

Por ejemplo, una solicitud puede decir:

> “Necesito una camioneta del 1 al 5 de marzo”.

El servicio busca vehículos y conductores disponibles, revisa que no tengan
otra asignación activa durante esas fechas y, si encuentra ambos, guarda una
nueva asignación.

El proyecto no administra toda la plataforma FleetOps. Vehículos y Conductores
son servicios separados; Asignaciones les pregunta por HTTP qué opciones hay.

## 2. Palabras que conviene conocer

| Palabra | Significado sencillo |
|---|---|
| **Microservicio** | Una aplicación pequeña que se ocupa de una parte concreta del sistema. |
| **API** | La puerta por la que otros programas envían solicitudes al servicio. |
| **Endpoint** | Una dirección de la API, como `/assignment`. |
| **Base de datos** | El lugar donde se guardan las asignaciones para consultarlas después. |
| **Adaptador** | El código que conecta la lógica del servicio con una tecnología externa, como HTTP o PostgreSQL. |
| **Prueba** | Código que comprueba que una parte del sistema se comporta como se espera. |

## 3. ¿Qué tecnologías usa?

- **Python** es el lenguaje del proyecto.
- **Flask** recibe las solicitudes HTTP y devuelve respuestas.
- **PostgreSQL** guarda las asignaciones.
- **SQLAlchemy** ayuda al código Python a leer y guardar datos en PostgreSQL.
- **Alembic** registra y aplica cambios a la estructura de la base de datos.
- **Redis** puede usarse para comprobar que la caché responde; actualmente se
  comprueba en `/ready` cuando está configurado.
- **Docker** permite ejecutar la aplicación y algunos servicios en contenedores.
- **pytest** ejecuta las pruebas.

## 4. Cómo está organizado el código

El código principal está en `src/assignments/`. Se divide en piezas con
responsabilidades diferentes:

```text
src/assignments/
├── domain/          Reglas del negocio
├── application/     Acciones que el servicio sabe realizar
├── adapters/        Conexiones con HTTP, PostgreSQL, Redis y eventos
└── main.py          Construye la aplicación y conecta sus piezas
```

### `domain/`: las reglas

El dominio representa una asignación y sus reglas. La entidad principal es
`Assignment`, que aparece en
[assignment.py](../src/assignments/domain/assignment.py).

Una asignación guarda datos como el empleado, el vehículo, el conductor, las
fechas y el estado. También define qué cambios de estado son válidos:

```text
PENDIENTE → EN_CURSO → FINALIZADA
                  └→ INTERRUMPIDA_POR_INCIDENTE
```

El dominio no depende de Flask ni de la base de datos. Así, las reglas se
pueden probar sin levantar toda la aplicación.

### `application/`: las acciones

Aquí están los **casos de uso**: las acciones que el sistema realiza. Por
ejemplo, `CreateAssignmentUseCase` crea una asignación. Su código está en
[create_assignment.py](../src/assignments/application/use_cases/create_assignment.py).

Para crearla, el caso de uso valida las fechas, consulta vehículos y
conductores, comprueba si están ocupados, crea la asignación, la guarda y
registra el evento de creación.

### `adapters/`: las conexiones

Los adaptadores traducen entre el programa y lo que hay fuera de él:

- `adapters/inbound/http/`: recibe solicitudes HTTP y las dirige a los casos de
  uso.
- `adapters/outbound/persistence/`: guarda y consulta asignaciones en
  PostgreSQL.
- `adapters/outbound/http_clients/`: consulta los servicios de Vehículos y
  Conductores.
- `adapters/outbound/cache/`: crea el cliente de Redis y permite verificar su
  estado.
- `adapters/outbound/messaging/`: actualmente deja constancia del evento en el
  registro del servicio; todavía no lo envía a Kafka ni a RabbitMQ.

### `main.py`: conecta las piezas

[main.py](../src/assignments/main.py) crea Flask, prepara los adaptadores y los
conecta con los casos de uso. Por eso sabe qué implementación concreta usar
para PostgreSQL, los servicios externos y la publicación de eventos.

## 5. Recorrido de una solicitud para crear una asignación

La ruta para crear una asignación es:

```http
POST /assignment
```

El cuerpo de la solicitud puede ser:

```json
{
  "employee_id": "emp-1",
  "vehicle_type": "CAMIONETA",
  "start_date": "2026-03-01",
  "end_date": "2026-03-05"
}
```

El recorrido, paso a paso, es:

1. Flask recibe la solicitud.
2. El adaptador HTTP valida que los datos tengan el formato esperado.
3. `CreateAssignmentUseCase` revisa que la fecha final sea posterior a la
   inicial.
4. El caso de uso pide a los servicios de Vehículos y Conductores opciones
   activas y vigentes.
5. El repositorio consulta PostgreSQL para descartar vehículos o conductores
   que ya estén asignados en fechas que se crucen.
6. El dominio crea una asignación nueva con estado `PENDIENTE`.
7. El repositorio la guarda y el publicador actual registra el evento en los
   logs.
8. Flask devuelve la asignación como JSON.

Si todo sale bien, la respuesta usa el código HTTP `201` (“creado”). Otros
resultados posibles son:

| Código | Qué significa |
|---|---|
| `400` | La solicitud tiene datos inválidos, por ejemplo, fechas incorrectas. |
| `409` | No hay un vehículo o conductor disponible para esas fechas. |
| `503` | Un servicio externo necesario no está disponible o no está configurado. |

En el repositorio de asignaciones, los cruces de fechas se buscan en
[assignment_repository.py](../src/assignments/adapters/outbound/persistence/assignment_repository.py).

## 6. Rutas disponibles

Las rutas implementadas en el código son:

| Método | Ruta | Para qué sirve |
|---|---|---|
| `POST` | `/assignment` | Crear una asignación. |
| `GET` | `/assignment/{id}` | Consultar una asignación por su identificador. |
| `GET` | `/assignment` | Listar asignaciones, con filtros y paginación. |
| `GET` | `/assignment/active` | Listar asignaciones pendientes o en curso. |
| `GET` | `/health` | Comprobar que el proceso responde. |
| `GET` | `/ready` | Comprobar que las dependencias configuradas responden. |
| `GET` | `/metrics` | Consultar métricas del servicio. |
| `GET` | `/swagger-ui` | Ver documentación interactiva, si se habilitó Swagger. |

**Importante:** el README menciona rutas como `/asignaciones`, pero el código
actual registra las rutas de negocio como `/assignment` (singular). La lista de
arriba refleja lo que implementa
[assignments.py](../src/assignments/adapters/inbound/http/assignments.py).

La lista general acepta filtros como estado, empleado, conductor, vehículo y
fechas. También permite elegir página y cantidad de resultados. `/ready`
comprueba PostgreSQL y, si Redis está configurado, también Redis.

## 7. Base de datos y estados

La tabla principal se llama `assignments`. Cada fila representa una
asignación. Su modelo está en
[models.py](../src/assignments/adapters/outbound/persistence/models.py).

Los estados tienen estos significados:

- **`PENDIENTE`**: la asignación fue creada, pero la ruta aún no comenzó.
- **`EN_CURSO`**: la ruta comenzó.
- **`FINALIZADA`**: la ruta terminó.
- **`INTERRUMPIDA_POR_INCIDENTE`**: la ruta se interrumpió por un incidente.

El código del dominio conoce las reglas para cambiar de estado. Sin embargo,
los consumidores de eventos que deberían iniciar esos cambios todavía no
están conectados.

Los cambios a la estructura de la base de datos se guardan como migraciones en
`alembic/versions/`. La primera está en
[cabb8d426647_crea_tabla_assignments.py](../alembic/versions/cabb8d426647_crea_tabla_assignments.py).

## 8. Qué está implementado y qué falta

### Implementado

- Crear una asignación y validar sus fechas.
- Consultar una asignación por ID.
- Listar y filtrar asignaciones.
- Comprobar disponibilidad frente a asignaciones existentes.
- Conectar con Vehículos y Conductores mediante HTTP cuando sus URL están
  configuradas.
- Guardar asignaciones en PostgreSQL.
- Comprobar el estado del servicio y sus dependencias.
- Aplicar un límite de solicitudes a la creación de asignaciones.

### Pendiente o provisional

- Las URL de Vehículos y Conductores deben configurarse; sin ellas, crear
  asignaciones devuelve `503`.
- El formato exacto de las respuestas de esos servicios podría requerir ajustes
  cuando se acuerde su contrato real.
- La publicación de eventos solo escribe en los logs: aún no usa un broker
  como Kafka o RabbitMQ.
- Falta conectar los eventos de inicio y fin de ruta y de incidentes para que
  cambien automáticamente los estados.
- No está implementado el endpoint para reasignar vehículo o conductor.
- No hay autenticación de usuarios implementada en este servicio.

## 9. Pruebas

Las pruebas unitarias comprueban reglas y casos de uso con objetos falsos en
memoria; no necesitan PostgreSQL ni otros microservicios:

```bash
uv run pytest tests/unit
```

Las pruebas de integración usan PostgreSQL en un contenedor, por lo que Docker
debe estar funcionando:

```bash
uv run pytest tests/integration
```

Para ejecutar toda la suite con el mínimo de cobertura configurado:

```bash
uv run pytest --cov=src --cov-report=term-missing --cov-fail-under=80
```

## 10. Cómo empezar a ejecutarlo

El proyecto usa `uv` para instalar y ejecutar las dependencias. En términos
generales:

1. Instala Python 3.12, `uv` y Docker.
2. Desde la carpeta del proyecto, ejecuta `uv sync`.
3. Prepara el archivo `.env` siguiendo el ejemplo del
   [README](../README.md). No compartas ni subas ese archivo: contiene
   configuración local.
4. Levanta los servicios con Docker. Para usar PostgreSQL local, el README
   documenta `docker compose --profile local-db up`.
5. Sigue la sección **Migraciones** del README para crear la tabla en
   PostgreSQL antes de usarla.

Una vez levantado el servicio, las direcciones locales documentadas son
`http://localhost:8000/health` y `http://localhost:8000/ready`. Swagger está
deshabilitado por defecto y debe activarse explícitamente en la configuración
de desarrollo.

Para los comandos exactos y los detalles de configuración, consulta el
[README del proyecto](../README.md).

## 11. ¿En qué orden leer el código?

Si quieres explorar el proyecto desde el inicio, este orden sigue el recorrido
de una solicitud:

1. [assignment.py](../src/assignments/domain/assignment.py): qué es una
   asignación y cuáles son sus reglas.
2. [create_assignment.py](../src/assignments/application/use_cases/create_assignment.py):
   cómo se crea.
3. [assignments.py](../src/assignments/adapters/inbound/http/assignments.py):
   cómo se recibe la petición HTTP.
4. [assignment_repository.py](../src/assignments/adapters/outbound/persistence/assignment_repository.py):
   cómo se guardan y consultan los datos.
5. [main.py](../src/assignments/main.py): cómo se conectan las piezas.
6. `tests/unit/`: ejemplos que muestran cómo se espera que funcione el código.

La idea principal es:

```text
domain      = reglas del negocio
application = acciones del servicio
adapters    = conexiones con otros sistemas
main.py     = conecta todo
```

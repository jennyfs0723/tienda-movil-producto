# Tienda Móvil · Flet + API v1/v2 (Producto)

Tienda Movil es una aplicación móvil desarrollada en **Python** con **Flet 1.1.4** y **flet-charts 1.1.4**, conectada por **HTTPS** a la API REST (`v1` y `v2`) para la gestión de prendas, variantes e inventario, con soporte sin conexión mediante **SQLite**, exportación de reportes pdf y excel y monitoreo de errores con sentry y betterstack.

## Características principales

- **Modo sin conexión con SQLite:** almacenamiento local de prendas y variantes, indicador visual de estado (*En línea* / *Sin conexión*) con fecha y hora de última sincronización, y cola de operaciones pendientes (`create`, `update`, `delete`) al recuperar conexión.
- **Ciclo completo de sesión:** autenticación por token, manejo de sesión expirada (`401`) llevando al inicio de sesión sin cerrar la app ni perder el contexto en pantalla, y revocación de token con limpieza de datos locales al cerrar sesión.
- **Exportación de reportes con filtros:** generación de historial y resumen en **Excel** y **PDF** con filtros aplicados (por rango de fechas, clasificación/tipo, estado o disponibilidad) y guardado en **Descargas** en Android.
- **Gestión de prendas, variantes y regla de negocio:** CRUD de prendas y variantes (tallas alfanuméricas/numéricas como `S`, `M`, `10`, color y disponibilidad) y alerta de stock crítico.
- **Monitoreo:** registro de errores de peticiones móviles en **Sentry** y **Better Stack**.

---

## Enlaces del sistema en producción

- **API en producción (HTTPS):** `[https://api-practica-production-298b2712.up.railway.app](https://api-practica-production-298b2712.up.railway.app)`
- **Documentación API v1 (Scramble):** `[https://api-practica-production-298b2712.up.railway.app/docs/api#/](https://api-practica-production-298b2712.up.railway.app/docs/api#/)`
- **Documentación API v2 (Scramble):** `[https://api-practica-production-298b2712.up.railway.app/docs/v2](https://api-practica-production-298b2712.up.railway.app/docs/v2)`
- **Release del APK (`v1.0.0`):** `[https://github.com/jennyfs0723/tienda-movil-producto/releases/tag/v1.0.0](https://github.com/jennyfs0723/tienda-movil-producto/releases/tag/v1.0.0)`

---

## Instalación del APK en Android

1. Descarga el archivo `.apk` desde la sección **Releases** de este repositorio.
2. En el teléfono o emulador Android, abre el archivo descargado desde **Descargas**.
3. Si Android lo solicita, permite instalar aplicaciones desde esa fuente/origen desconocido.
4. Instala y abre la aplicación conectada a la API en producción por **HTTPS**.

### Compilación del instalable (desarrollo)

Para generar el paquete instalable desde el proyecto Flet:

```powershell
flet build apk
```

---

## Funcionamiento sin conexión y conflictos con la web

- **Sin conexión:** la aplicación lee los datos almacenados en la base de datos SQLite local e indica si está *Sin conexión* junto con la última sincronización, sin fallar ni cerrarse.
- **Cola de cambios pendientes:** los cambios creados o editados sin conexión se pondran en SQLite y se envían a la API al recuperar la conexión.
- **¿Qué pasa si el mismo registro se modificó en la web mientras estabas sin conexión?**
  - Al volver a tener conexión, las operaciones encoladas se envían al servidor y se refresca la copia local desde la API; el último cambio que impacta en el servidor prevalece (*última escritura gana*), por lo que conviene revisar los datos tras sincronizar si hubo edición simultánea en la web.

---

## Diferencias entre API v1 y API v2

- **`/api/v1`:** mantiene la estructura y endpoints estables para los clientes actuales sin romper compatibilidad.
- **`/api/v2`:** incorpora cambios de contrato (estructura de respuesta, campos o paginación) sin afectar a quienes consumen la `v1`.
- Ambas versiones están documentadas por separado en **Scramble** (`/docs/api` y `/docs/v2`) y organizadas en carpetas `v1` y `v2` dentro de la colección de **Bruno**.

---

## Autenticación y usuarios de prueba

- Obtén el token mediante `POST /api/v1/login` enviando `email`, `password` y `device_name` en el cuerpo JSON, y envíalo en el encabezado `Authorization: Bearer <token>` en las peticiones protegidas.

| Rol | Correo de prueba | Contraseña de prueba | Alcance |
|---|---|---|---|
| Administrador | `prueba@correo.com`  | `12345678`  | Gestión completa de inventario, variantes, usuarios/roles y reportes. |
| Usuario estándar | `cliente@correo.com` | `Password123!`  | Consulta de inventario, movimientos y exportación según permisos. |

---

## Comandos del repositorio

Para inicializar y subir cambios desde la carpeta local del proyecto (`C:\Cursos\API\tienda-movil-producto`):


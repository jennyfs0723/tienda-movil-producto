# Tienda Móvil · Flet + API v1

Tienda Movil (flet-api-practica) es una aplicación desarrollada en **Python** con **Flet 1.1.4** y **flet-charts 1.1.4** conectada a una **API REST v1** para la gestión de prendas, variantes e inventario, con soporte de modo claro/oscuro, navegación mediante rol y regla de negocio de stock crítico, en la cual si nosotros por ejemplo ponemos el stock en 0 y la regla de negocio es que no puede 
estar en cero entonces el sistema envia una alerta.

## Características principales

- **Autenticación y sesión persistente:** inicio de sesión con token integrado de la API v1, respaldo local en disco y manejo de sesión expirada (`401`).
- **Navegación responsiva por rol:** `NavigationRail` en pantallas amplias, `NavigationBar` en pantallas compactas y `NavigationDrawer` lateral, ajustando vistas según el rol del usuario.
- **Dashboard con KPIs y gráficos:** indicadores principales, `BarChart`, `PieChart` y `LineChart` (`flet-charts`), últimos registros y consulta de departamentos desde la API.
- **CRUD de Prendas y Variantes:** creación, consulta, edición y eliminación con validaciones y mensajes de estado.
- **Historial con filtros y acciones:** búsqueda, ordenamiento, paginación y acceso directo a edición o borrado con confirmación.
- **Regla de negocio (Stock Crítico):** umbral configurable de unidades (`<= umbral`), detección de variantes agotadas (`0` unidades) o bajas, aviso visual destacado, filtro por fecha (`DatePicker`) y el historial local persistente de eventos generados.
- **Manejo de errores y roles:** captura controlada de errores de conexión, permisos (`403`), validación y sesión expirada (`401`), con adaptación de destinos de navegación según el rol.

## Estructura del proyecto

.
├── main.py
├── config.py
├── models.py
├── validators.py
├── requirements.txt
├── .gitignore
├── README.md
├── services/
│   ├── api_client.py
│   ├── auth_service.py
│   ├── dashboard_service.py
│   ├── prendas_service.py
│   └── variantes_service.py
└── ui/
    ├── components.py
    └── screens/
        ├── login_screen.py
        ├── dashboard_screen.py
        ├── prendas_screen.py
        ├── clasificacion_screen.py
        ├── historial_screen.py
        └── regla_negocio_screen.py

## Instalación y ejecución

1. Crear y activar el entorno virtual:

python -m venv .venv
.\.venv\Scripts\Activate.ps1

2. Instalar dependencias:

pip install -r requirements.txt

3. Configurar la API v1:

Revisa `config.py` o define la variable de entorno de la URL base de tu API antes de ejecutar (ejemplo en PowerShell):


dado que se desplego desde railway, la ruta que usamos en config es la destinada para poder navegar con los endpoints subidos. 
$env: api_base_url: str = "https://api-practica-production-298b2712.up.railway.app/api/v1"

4. Ejecutar la aplicación:

python main.py
'@ | Set-Content -Path ".\README.md" -Encoding utf8
Get-Content ".\README.md" | Select-Object -Last 15
# HKRELHR - Sistema de Gestión de Usuarios

Sistema web para gestión de usuarios con autenticación JWT y manejo de sesiones.

## 🚀 Inicio Rápido

### 1. Instalar Dependencias

```bash
# Activar entorno virtual
.\env\Scripts\Activate.ps1

# Instalar dependencias
pip install -r backend/requirements.txt
```

### 2. Configurar Base de Datos

Edita el archivo `.env` con tu configuración:

```env
DATABASE_URL=postgresql://postgres:TU_PASSWORD_AQUI@localhost:5432/orm_db
SECRET_KEY=tu_clave_secreta_muy_segura_aqui_cambia_esto
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

### 3. Inicializar Base de Datos

```bash
python scripts/init_db.py
```

### 4. Ejecutar Servidor

```bash
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

### 5. Probar API

```bash
python scripts/test_api.py
```

## 📊 Estructura de Base de Datos

### Tabla `main` (Usuarios)
- `id`: INTEGER (PK)
- `tlg_id`: BIGINT (Telegram ID, único)
- `username`: VARCHAR (único, requerido)
- `pass`: VARCHAR (hash de contraseña)
- `membership_level`: VARCHAR (nivel de membresía)
- `ally_id`: VARCHAR
- `active`: BOOLEAN
- `last_activity`: TIMESTAMP
- `banned`: BOOLEAN
- `created_at`: TIMESTAMP

### Tabla `sessions` (Sesiones)
- `id`: INTEGER (PK)
- `user_id`: INTEGER (FK → main.id)
- `tlg_id`: BIGINT
- `session_id`: VARCHAR (único)
- `refresh_token`: VARCHAR (único)
- `fingerprint`: VARCHAR
- `ip`: VARCHAR
- `user_agent`: VARCHAR
- `created_at`: TIMESTAMP
- `expires_at`: TIMESTAMP
- `is_active`: BOOLEAN

## 🔐 API Endpoints

### Autenticación
- `POST /api/v1/users/register` - Registrar usuario
- `POST /api/v1/users/login` - Iniciar sesión
- `POST /api/v1/users/refresh` - Refrescar tokens
- `GET /api/v1/users/me` - Obtener usuario actual
- `PUT /api/v1/users/me` - Actualizar usuario actual

### Sesiones
Las sesiones tienen una duración de **1 día** y se generan automáticamente al hacer login.

Cada sesión incluye:
- `session_id`: Identificador único de sesión
- `refresh_token`: Token para refrescar la sesión
- `fingerprint`: Hash basado en IP + User-Agent
- `expires_at`: Fecha de expiración (24 horas)

## 🧪 Testing

### Ejecutar Pruebas Automáticas
```bash
python scripts/test_api.py
```

### Manual Testing con cURL

```bash
# Registrar usuario
curl -X POST "http://localhost:8000/api/v1/users/register" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "testpass123",
    "tlg_id": 123456789
  }'

# Login
curl -X POST "http://localhost:8000/api/v1/users/login" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "testpass123"
  }'

# Obtener usuario actual (usar token del login)
curl -X GET "http://localhost:8000/api/v1/users/me" \
  -H "Authorization: Bearer TU_ACCESS_TOKEN_AQUI"
```

## 🔧 Configuración

### Variables de Entorno
- `DATABASE_URL`: URL de conexión a PostgreSQL
- `SECRET_KEY`: Clave secreta para JWT (¡cámbiala!)
- `ALGORITHM`: Algoritmo JWT (HS256)
- `ACCESS_TOKEN_EXPIRE_MINUTES`: Minutos de expiración del access token

### Seguridad
- Contraseñas hasheadas con bcrypt
- Tokens JWT con expiración
- Sessions con fingerprinting (IP + User-Agent)
- CORS configurado (modificar en producción)

## 📁 Estructura del Proyecto

```
backend/
├── core/
│   ├── auth.py          # Lógica de autenticación
│   ├── config.py        # Configuración
│   └── database.py      # Conexión DB
├── models/
│   └── __init__.py      # Modelos SQLAlchemy
├── schemas/
│   └── __init__.py      # Esquemas Pydantic
├── api/v1/
│   ├── api.py           # Router principal
│   └── endpoints/
│       └── users.py     # Endpoints de usuarios
└── main.py              # Punto de entrada FastAPI

scripts/
├── init_db.py           # Inicializar BD
└── test_api.py          # Pruebas automáticas
```

## 🚀 Despliegue

### Desarrollo
```bash
uvicorn backend.main:app --reload
```

### Producción
```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 4
```

### Con Gunicorn
```bash
gunicorn backend.main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

## 📚 Documentación API

Una vez ejecutando el servidor, visita:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## 🤝 Contribuir

1. Fork el proyecto
2. Crea una rama (`git checkout -b feature/nueva-funcionalidad`)
3. Commit cambios (`git commit -am 'Agrega nueva funcionalidad'`)
4. Push (`git push origin feature/nueva-funcionalidad`)
5. Abre un Pull Request

## 📄 Licencia

Este proyecto está bajo la Licencia MIT.
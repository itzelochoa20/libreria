# Librería

Librería en línea hecha con Django 5.2, PostgreSQL 18 y Docker para la materia de Desarrollo Web Full Stack 2.

## Requisitos

- Docker Desktop (con Docker Compose)
- Git

## Cómo arrancar el proyecto

1. Clona el repositorio y entra a la carpeta:

   ```
   git clone https://github.com/itzelochoa20/libreria.git
   cd libreria
   ```

2. Crea tu archivo `.env` a partir del ejemplo:

   ```
   cp .env.ejemplo .env
   ```

3. **Genera una `SECRET_KEY` y pégala en `.env`.** En el ejemplo viene vacía y, si la dejas así,
   todas las páginas fallan con `ImproperlyConfigured: The SECRET_KEY setting must not be empty.`

   ```
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```

4. **Borra de `.env` las líneas `EMAIL_...=` que estén vacías** (`EMAIL_BACKEND`, `EMAIL_HOST`,
   `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`). Si se quedan vacías, Django
   recibe un texto vacío en lugar del valor por defecto y truena al enviar cualquier correo
   (`ImportError: doesn't look like a module path`). Sin esas líneas, los correos se muestran
   en `docker compose logs web`.

5. Levanta los contenedores. La primera vez descarga la imagen de PostgreSQL:

   ```
   docker compose up -d --build
   ```

6. Aplica las migraciones:

   ```
   docker compose exec web python manage.py migrate
   ```

7. Crea un superusuario:

   ```
   docker compose exec web python manage.py createsuperuser
   ```

8. **Verifica el correo del superusuario.** El sitio exige confirmar el correo para entrar en
   `/cuentas/login/`, y `createsuperuser` no lo confirma. Entra a http://127.0.0.1:8000/admin/
   (el admin sí deja pasar al superusuario) y en *Cuentas › Direcciones de correo electrónico*
   agrega su correo marcando **Verificado** y **Principal**.

9. Abre http://127.0.0.1:8000/

## Opcional

- **Otro puerto:** si el 8000 está ocupado, pon `PUERTO=8001` (u otro) en `.env` y ejecuta
  `docker compose up -d`.
- **Ingreso con redes sociales:** llena las parejas `..._CLIENT_ID` y `..._SECRET` del proveedor
  que quieras usar. Solo aparecen los botones de los proveedores que tengan llaves.
- **Correos reales:** configura las variables `EMAIL_*` con los datos de OCI Email Delivery.
  La contraseña va entre comillas simples.

## Comandos útiles

| Para… | Comando |
|---|---|
| Correr las pruebas | `docker compose exec web python manage.py test` |
| Ver los registros (y los correos) | `docker compose logs web` |
| Detener el proyecto | `docker compose down` |
| Aplicar cambios del `.env` | `docker compose up -d` |

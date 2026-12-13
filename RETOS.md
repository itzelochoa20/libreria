# Retos – Unidad 3.2 PostgreSQL (Librería)

> Superusuario de desarrollo: usuario `admin`, correo `admin@ejemplo.mx`.

## Reto 3.2.1 – Explorar el contenedor

```
docker compose exec web bash
```

| Comando | Resultado | ¿Coincide con el Dockerfile? |
|---|---|---|
| `pwd` | `/code` | Sí, es el `WORKDIR /code`. |
| `ls` | `Dockerfile  compose.yaml  config  db.sqlite3  manage.py  requirements.txt` | Sí, es el `COPY . .`. No aparece `.venv` porque está en `.dockerignore`. |
| `python --version` | `Python 3.13.18` | Sí, la imagen base es `python:3.13-slim-trixie`. |
| `pip list` | asgiref, Django 5.2.20, pip, sqlparse, tzdata | Sí, solo lo de `requirements.txt` (`RUN pip install -r requirements.txt`). |

**`touch prueba.txt`**: sí aparece en la carpeta de mi computadora, porque en `compose.yaml` el volumen
`.:/code` monta la carpeta del proyecto dentro del contenedor (bind mount): `/code` y la carpeta
`libreria` son la misma carpeta. Lo borré con `rm prueba.txt` y salí con `exit`.

**Consola de Django:**

```
docker compose exec web python manage.py shell
>>> User.objects.count()
1
```

Hay 1 usuario: el superusuario `admin` que se creó con `createsuperuser`.

## Reto 3.2.2 – psql

```
docker compose exec db psql -U postgres
```

- `SELECT version();` → `PostgreSQL 18.7 (Debian 18.7-1.pgdg13+5) on x86_64-pc-linux-gnu ...`
- `\l` → 3 bases de datos: `postgres`, `template0` y `template1`.
- `\dt` → `Did not find any tables.` Hay **0 tablas** porque la base de datos de PostgreSQL es nueva
  y todavía no se han aplicado las migraciones: las tablas que creó `migrate` en el tema 3.2.1
  están en `db.sqlite3`, no en PostgreSQL.
- `\q` para salir. `docker volume ls` muestra `local  libreria_postgres_data`
  (Compose antepone el nombre del proyecto, `libreria`, al nombre del volumen).

## Reto 3.2.3 – Campo `fecha_nacimiento`

1. **Modelo** (`cuentas/models.py`): `fecha_nacimiento = models.DateField(null=True, blank=True)`.
2. **Migración**:
   ```
   docker compose exec web python manage.py makemigrations cuentas
     cuentas/migrations/0002_usuariopersonalizado_fecha_nacimiento.py
       + Add field fecha_nacimiento to usuariopersonalizado
   docker compose exec web python manage.py migrate
   ```
3. **Comprobación con psql**: `\d cuentas_usuariopersonalizado` muestra la columna
   `fecha_nacimiento | date |` (sin `not null`, porque es opcional).
4. **Formularios** (`cuentas/forms.py`): se agregó `"fecha_nacimiento"` a `fields` de los dos formularios.
5. **Administrador** (`cuentas/admin.py`): se agregó a `list_display`, y también a `fieldsets`
   y `add_fieldsets` para que se pueda capturar al crear y editar usuarios.
   - Nota: en Django 5.2 los `add_fieldsets` de `UserAdmin` traen el campo `usable_password`,
     que no existe en un formulario que hereda de `UserCreationForm`; por eso `add_fieldsets`
     se escribió completo (si no, la página "Agregar usuario" da `FieldError`).
6. **Prueba** (`cuentas/tests.py`): en `test_crear_usuario` se agregó
   `self.assertIsNone(usuario.fecha_nacimiento)`.

```
docker compose exec web python manage.py test
Found 2 test(s).
..
Ran 2 tests in 0.364s
OK
```

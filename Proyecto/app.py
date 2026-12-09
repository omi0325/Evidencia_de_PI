# Importamos las librerías de Flask
import secrets
from datetime import date, datetime, timedelta
from flask import Flask, abort, redirect, render_template, request, session, url_for, flash

# Importar la librería de MySQL para Flask
from flask_mysqldb import MySQL

# Importamos librerías para generar y comprobar hashes de contraseña
from werkzeug.security import generate_password_hash, check_password_hash

# Creamos una instancia del proyecto
app = Flask(__name__, template_folder=".")

# Permite cargar las vistas cuando se modifican
app.config["TEMPLATES_AUTO_RELOAD"] = True

# Configuración de la conexión MySQL
app.config["MYSQL_HOST"] = "localhost"
app.config["MYSQL_USER"] = "root"
app.config["MYSQL_PASSWORD"] = ""
app.config["MYSQL_DB"] = "db_pedicare"
app.secret_key = "pedicare_secret_key"

mysql = MySQL(app)


# =========================================================================
# FUNCIONES AUXILIARES DE AUTORIZACIÓN Y MENÚ
# =========================================================================
def es_administrador():
    return session.get("rol") == "administrador"


def es_medico():
    return session.get("rol") == "medico"


def es_paciente():
    return session.get("rol") == "paciente"


def calcular_edad(fecha_nac):
    if not fecha_nac:
        return "N/D"
    if isinstance(fecha_nac, str):
        fecha_nac = datetime.strptime(fecha_nac, "%Y-%m-%d").date()
    hoy = date.today()
    anios = hoy.year - fecha_nac.year - ((hoy.month, hoy.day) < (fecha_nac.month, fecha_nac.day))
    if anios < 1:
        meses = (hoy.year - fecha_nac.year) * 12 + hoy.month - fecha_nac.month
        return f"{max(meses, 0)} meses"
    return f"{anios} años"


def contexto_panel(pagina):
    rol_sesion = session.get("rol", "paciente")
    # En PanelBase.html las rutas usan el prefijo 'admin_', 'medico_' o 'paciente_'
    prefijo = "admin" if rol_sesion == "administrador" else rol_sesion

    menus = {
        "paciente": [
            ("inicio", "Inicio", "house"),
            ("pacientes", "Mis pacientes", "heart-pulse"),
            ("citas", "Mis citas", "calendar-check"),
            ("agendar", "Agendar cita", "calendar-plus"),
            ("perfil", "Mi perfil", "person"),
        ],
        "medico": [
            ("inicio", "Inicio", "house"),
            ("agenda", "Mi agenda", "calendar-week"),
            ("consultas", "Consultas", "clipboard2-pulse"),
            ("pacientes", "Mis pacientes", "people"),
            ("perfil", "Mi perfil", "person"),
        ],
        "admin": [
            ("inicio", "Panel", "speedometer2"),
            ("medicos", "Validar médicos", "person-check"),
            ("pacientes", "Pacientes", "people"),
            ("citas", "Citas del centro", "calendar3"),
            ("invitaciones", "Invitaciones", "envelope-paper"),
            ("reportes", "Reportes", "bar-chart-line"),
        ],
    }

    espacios = {
        "paciente": "Portal Familiar",
        "medico": "Portal Médico",
        "admin": "Administración del Centro",
    }

    return {
        "rol": prefijo,
        "pagina": pagina,
        "menu": menus.get(prefijo, []),
        "espacio": espacios.get(prefijo, "PediCare"),
        "persona": session.get("nombre", "Usuario"),
    }


# =========================================================================
# RUTAS DE INICIO DE SESIÓN Y REGISTRO
# =========================================================================
@app.route("/")
def home():
    return render_template("login.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        correo = request.form["correo"].strip().lower()
        password = request.form["password"]

        cursor = mysql.connection.cursor()
        sql = """
            SELECT
                usuarios.id,
                usuarios.nombre,
                usuarios.apellido_p,
                usuarios.apellido_m,
                usuarios.correo,
                usuarios.password_hash,
                roles.nombre,
                usuarios.estado
            FROM usuarios
            INNER JOIN roles ON usuarios.id_rol = roles.id_rd
            WHERE usuarios.correo = %s
        """
        cursor.execute(sql, (correo,))
        usuario = cursor.fetchone()
        cursor.close()

        if usuario and check_password_hash(usuario[5], password):
            if usuario[7] == "Pendiente":
                flash("Tu cuenta de médico aún está pendiente de validación.")
                return render_template("login.html")

            if usuario[7] == "Rechazado":
                flash("Tu solicitud de registro fue rechazada.")
                return render_template("login.html")

            session["id_usuario"] = usuario[0]
            session["nombre"] = f"{usuario[1]} {usuario[2]}".strip()
            session["rol"] = usuario[6]

            if session["rol"] == "administrador":
                return redirect(url_for("admin_inicio"))
            if session["rol"] == "medico":
                return redirect(url_for("medico_inicio"))
            return redirect(url_for("paciente_inicio"))

        flash("Correo o contraseña incorrectos.")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/registro")
def registro():
    return render_template("Registro.html")


# Registro de Paciente / Tutor (y alta de nuevo hijo si ya inició sesión)
@app.route("/paciente", methods=["GET", "POST"])
def paciente():
    if request.method == "POST":
        nombre_nino = request.form["nombre_nino"].strip()
        fecha_nacimiento = request.form["fecha_nacimiento"]
        sexo = request.form["sexo"]
        curp = request.form.get("curp", "").strip().upper() or None

        con = mysql.connection.cursor()

        # Si el tutor ya tiene sesión activa, solo registra otro hijo
        if "id_usuario" in session and es_paciente():
            con.execute("SELECT id FROM tutores WHERE id_usuario = %s", (session["id_usuario"],))
            tutor = con.fetchone()
            if tutor:
                con.execute(
                    """
                    INSERT INTO pacientes (id_tutor, nombre_completo, fecha_nacimiento, sexo, curp)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (tutor[0], nombre_nino, fecha_nacimiento, sexo, curp),
                )
                mysql.connection.commit()
                con.close()
                flash("El paciente fue agregado correctamente.")
                return redirect(url_for("paciente_pacientes"))

        nombre_tutor = request.form["nombre_tutor"].strip()
        parentesco = request.form["parentesco"]
        telefono = request.form["telefono"].strip()
        correo = request.form["correo"].strip().lower()
        password = request.form["password"]

        # Comprobar si el correo ya existe
        con.execute("SELECT id FROM usuarios WHERE correo = %s", (correo,))
        if con.fetchone():
            con.close()
            flash("El correo ya está registrado.")
            return redirect(url_for("paciente"))

        password_hash = generate_password_hash(password)

        # Insertar usuario con rol 3 (paciente)
        con.execute(
            """
            INSERT INTO usuarios (nombre, correo, telefono, password_hash, id_rol, estado)
            VALUES (%s, %s, %s, %s, 3, 'Activo')
            """,
            (nombre_tutor, correo, telefono, password_hash),
        )
        id_usuario = con.lastrowid

        # Insertar tutor
        con.execute(
            "INSERT INTO tutores (id_usuario, parentesco) VALUES (%s, %s)",
            (id_usuario, parentesco),
        )
        id_tutor = con.lastrowid

        # Insertar primer niño
        con.execute(
            """
            INSERT INTO pacientes (id_tutor, nombre_completo, fecha_nacimiento, sexo, curp)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (id_tutor, nombre_nino, fecha_nacimiento, sexo, curp),
        )

        mysql.connection.commit()
        con.close()

        flash("Tu cuenta familiar fue creada correctamente. Inicia sesión.")
        return redirect(url_for("login"))

    return render_template("Paciente.html")


# Registro de Médico
@app.route("/medico", methods=["GET", "POST"])
def medico():
    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        correo = request.form["correo"].strip().lower()
        telefono = request.form["telefono"].strip()
        cedula = request.form["cedula"].strip()
        especialidad = request.form["especialidad"]
        experiencia = request.form["experiencia"]
        password = request.form["password"]

        con = mysql.connection.cursor()

        con.execute("SELECT id FROM usuarios WHERE correo = %s", (correo,))
        if con.fetchone():
            con.close()
            flash("El correo ya está registrado.")
            return redirect(url_for("medico"))

        con.execute("SELECT id FROM medicos WHERE cedula = %s", (cedula,))
        if con.fetchone():
            con.close()
            flash("La cédula profesional ya está registrada.")
            return redirect(url_for("medico"))

        password_hash = generate_password_hash(password)

        # Insertar usuario con rol 2 (medico) en estado 'Pendiente'
        con.execute(
            """
            INSERT INTO usuarios (nombre, correo, telefono, password_hash, id_rol, estado)
            VALUES (%s, %s, %s, %s, 2, 'Pendiente')
            """,
            (nombre, correo, telefono, password_hash),
        )
        id_usuario = con.lastrowid

        con.execute(
            """
            INSERT INTO medicos (id_usuario, cedula, especialidad, experiencia)
            VALUES (%s, %s, %s, %s)
            """,
            (id_usuario, cedula, especialidad, experiencia),
        )

        mysql.connection.commit()
        con.close()

        flash("Solicitud enviada. Tu perfil quedará pendiente de validación.")
        return redirect(url_for("login"))

    return render_template("Medico.html")


# Registro de Administrador con invitación
@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        correo = request.form["correo"].strip().lower()
        password = request.form["password"]
        codigo = request.form["codigo"].strip()

        con = mysql.connection.cursor()

        # Verificar invitación válida para rol administrador (id_rol = 1)
        con.execute(
            """
            SELECT id, expira_en FROM invitaciones
            WHERE codigo = %s AND id_rol = 1 AND estado IN ('Activo', 'Pendiente')
            """,
            (codigo,),
        )
        invitacion = con.fetchone()

        if not invitacion:
            con.close()
            flash("Código de invitación inválido o ya utilizado.")
            return redirect(url_for("admin"))

        if invitacion[1] < datetime.now():
            con.execute("UPDATE invitaciones SET estado = 'Expirado' WHERE id = %s", (invitacion[0],))
            mysql.connection.commit()
            con.close()
            flash("El código de invitación ha expirado.")
            return redirect(url_for("admin"))

        con.execute("SELECT id FROM usuarios WHERE correo = %s", (correo,))
        if con.fetchone():
            con.close()
            flash("Ese correo ya está registrado.")
            return redirect(url_for("admin"))

        nombre_admin = correo.split("@")[0].capitalize()
        password_hash = generate_password_hash(password)

        con.execute(
            """
            INSERT INTO usuarios (nombre, correo, password_hash, id_rol, estado)
            VALUES (%s, %s, %s, 1, 'Activo')
            """,
            (nombre_admin, correo, password_hash),
        )
        con.execute("UPDATE invitaciones SET estado = 'Usado' WHERE id = %s", (invitacion[0],))

        mysql.connection.commit()
        con.close()

        flash("Cuenta de administrador creada correctamente.")
        return redirect(url_for("login"))

    return render_template("Administrador.html")


# =========================================================================
# MÓDULO PACIENTE / TUTOR
# =========================================================================
@app.route("/paciente/inicio")
def paciente_inicio():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_paciente():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id FROM tutores WHERE id_usuario = %s", (session["id_usuario"],))
    tutor = cursor.fetchone()

    cursor.execute("SELECT COUNT(*) FROM pacientes WHERE id_tutor = %s", (tutor[0],))
    total_ninos = cursor.fetchone()[0]

    cursor.execute(
        """
        SELECT citas.id, citas.fecha, citas.hora, pacientes.nombre_completo,
               CONCAT(usuarios.nombre, ' ', usuarios.apellido_p), citas.motivo, citas.estado
        FROM citas
        INNER JOIN pacientes ON citas.id_paciente = pacientes.id
        INNER JOIN medicos ON citas.id_medico = medicos.id
        INNER JOIN usuarios ON medicos.id_usuario = usuarios.id
        WHERE pacientes.id_tutor = %s
        ORDER BY citas.fecha ASC, citas.hora ASC
        """,
        (tutor[0],),
    )
    citas = cursor.fetchall()
    cursor.close()

    pendientes = sum(1 for c in citas if c[6] == "Pendiente")
    proxima = next((c for c in citas if c[6] in ("Confirmada", "Pendiente")), None)

    return render_template(
        "paciente_inicio.html",
        **contexto_panel("inicio"),
        total_ninos=total_ninos,
        pendientes=pendientes,
        proxima=proxima,
    )


@app.route("/paciente/pacientes")
def paciente_pacientes():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_paciente():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id FROM tutores WHERE id_usuario = %s", (session["id_usuario"],))
    tutor = cursor.fetchone()

    cursor.execute(
        "SELECT id, nombre_completo, fecha_nacimiento, sexo, curp FROM pacientes WHERE id_tutor = %s",
        (tutor[0],),
    )
    filas = cursor.fetchall()
    cursor.close()

    ninos = [(f[0], f[1], f[2], calcular_edad(f[2]), f[3], f[4]) for f in filas]
    return render_template("paciente_pacientes.html", **contexto_panel("pacientes"), ninos=ninos)


@app.route("/paciente/citas")
def paciente_citas():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_paciente():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id FROM tutores WHERE id_usuario = %s", (session["id_usuario"],))
    tutor = cursor.fetchone()

    cursor.execute(
        """
        SELECT citas.id, citas.fecha, citas.hora, pacientes.nombre_completo,
               CONCAT(usuarios.nombre, ' ', usuarios.apellido_p), citas.motivo, citas.estado, citas.lugar
        FROM citas
        INNER JOIN pacientes ON citas.id_paciente = pacientes.id
        INNER JOIN medicos ON citas.id_medico = medicos.id
        INNER JOIN usuarios ON medicos.id_usuario = usuarios.id
        WHERE pacientes.id_tutor = %s
        ORDER BY citas.fecha DESC, citas.hora DESC
        """,
        (tutor[0],),
    )
    citas = cursor.fetchall()
    cursor.close()

    return render_template("paciente_citas.html", **contexto_panel("citas"), citas=citas)


@app.route("/paciente/agendar", methods=["GET", "POST"])
def paciente_agendar():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_paciente():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id FROM tutores WHERE id_usuario = %s", (session["id_usuario"],))
    tutor = cursor.fetchone()

    if request.method == "POST":
        id_paciente = request.form["id_paciente"]
        id_medico = request.form["id_medico"]
        fecha = request.form["fecha"]
        hora = request.form["hora"]
        motivo = request.form.get("motivo", "Consulta de control").strip()

        cursor.execute("SELECT consultorio FROM medicos WHERE id = %s", (id_medico,))
        med = cursor.fetchone()
        lugar = f"Centro PediCare · {med[0]}" if med else "Centro PediCare · Consultorio 04"

        cursor.execute(
            """
            INSERT INTO citas (id_paciente, id_medico, fecha, hora, motivo, lugar, estado)
            VALUES (%s, %s, %s, %s, %s, %s, 'Pendiente')
            """,
            (id_paciente, id_medico, fecha, hora, motivo, lugar),
        )
        mysql.connection.commit()
        cursor.close()
        flash("Tu cita fue agendada correctamente.")
        return redirect(url_for("paciente_citas"))

    cursor.execute("SELECT id, nombre_completo FROM pacientes WHERE id_tutor = %s", (tutor[0],))
    ninos = cursor.fetchall()

    cursor.execute(
        """
        SELECT medicos.id, CONCAT(usuarios.nombre, ' ', usuarios.apellido_p), medicos.especialidad
        FROM medicos
        INNER JOIN usuarios ON medicos.id_usuario = usuarios.id
        WHERE usuarios.estado = 'Activo'
        """
    )
    medicos = cursor.fetchall()
    cursor.close()

    return render_template(
        "paciente_agendar.html", **contexto_panel("agendar"), ninos=ninos, medicos=medicos
    )


@app.route("/paciente/perfil", methods=["GET", "POST"])
def paciente_perfil():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_paciente():
        abort(403)

    cursor = mysql.connection.cursor()
    id_usuario = session["id_usuario"]

    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        apellido_p = request.form["apellido"].strip()
        correo = request.form["correo"].strip().lower()
        telefono = request.form["telefono"].strip()
        direccion = request.form.get("direccion", "").strip()
        password = request.form.get("password", "")

        cursor.execute(
            "SELECT id FROM usuarios WHERE correo = %s AND id <> %s", (correo, id_usuario)
        )
        if cursor.fetchone():
            cursor.close()
            flash("Ese correo ya está registrado.")
            return redirect(url_for("paciente_perfil"))

        if password:
            password_hash = generate_password_hash(password)
            cursor.execute(
                """
                UPDATE usuarios SET nombre = %s, apellido_p = %s, correo = %s, telefono = %s, password_hash = %s
                WHERE id = %s
                """,
                (nombre, apellido_p, correo, telefono, password_hash, id_usuario),
            )
        else:
            cursor.execute(
                """
                UPDATE usuarios SET nombre = %s, apellido_p = %s, correo = %s, telefono = %s
                WHERE id = %s
                """,
                (nombre, apellido_p, correo, telefono, id_usuario),
            )

        cursor.execute(
            "UPDATE tutores SET direccion = %s WHERE id_usuario = %s", (direccion, id_usuario)
        )
        mysql.connection.commit()
        cursor.close()

        session["nombre"] = f"{nombre} {apellido_p}".strip()
        flash("Tus datos fueron actualizados.")
        return redirect(url_for("paciente_perfil"))

    cursor.execute(
        """
        SELECT usuarios.nombre, usuarios.apellido_p, usuarios.correo, usuarios.telefono, tutores.direccion
        FROM usuarios
        INNER JOIN tutores ON tutores.id_usuario = usuarios.id
        WHERE usuarios.id = %s
        """,
        (id_usuario,),
    )
    perfil = cursor.fetchone()
    cursor.close()

    return render_template("paciente_perfil.html", **contexto_panel("perfil"), perfil=perfil)


# =========================================================================
# MÓDULO MÉDICO
# =========================================================================
@app.route("/medico/inicio")
def medico_inicio():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_medico():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id FROM medicos WHERE id_usuario = %s", (session["id_usuario"],))
    medico = cursor.fetchone()

    cursor.execute(
        """
        SELECT citas.id, citas.fecha, citas.hora, pacientes.nombre_completo,
               CONCAT(usuarios.nombre, ' ', usuarios.apellido_p), citas.motivo, citas.estado
        FROM citas
        INNER JOIN pacientes ON citas.id_paciente = pacientes.id
        INNER JOIN medicos ON citas.id_medico = medicos.id
        INNER JOIN usuarios ON medicos.id_usuario = usuarios.id
        WHERE citas.id_medico = %s
        ORDER BY citas.fecha ASC, citas.hora ASC
        """,
        (medico[0],),
    )
    citas = cursor.fetchall()

    cursor.execute(
        "SELECT COUNT(DISTINCT id_paciente) FROM citas WHERE id_medico = %s", (medico[0],)
    )
    total_pacientes = cursor.fetchone()[0]
    cursor.close()

    return render_template(
        "medico_inicio.html",
        **contexto_panel("inicio"),
        citas=citas,
        total_pacientes=total_pacientes,
    )


@app.route("/medico/agenda")
def medico_agenda():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_medico():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id FROM medicos WHERE id_usuario = %s", (session["id_usuario"],))
    medico = cursor.fetchone()

    cursor.execute(
        """
        SELECT citas.id, citas.fecha, citas.hora, pacientes.nombre_completo,
               CONCAT(usuarios.nombre, ' ', usuarios.apellido_p), citas.motivo, citas.estado, citas.lugar
        FROM citas
        INNER JOIN pacientes ON citas.id_paciente = pacientes.id
        INNER JOIN medicos ON citas.id_medico = medicos.id
        INNER JOIN usuarios ON medicos.id_usuario = usuarios.id
        WHERE citas.id_medico = %s
        ORDER BY citas.fecha ASC, citas.hora ASC
        """,
        (medico[0],),
    )
    citas = cursor.fetchall()
    cursor.close()

    return render_template("medico_agenda.html", **contexto_panel("agenda"), citas=citas)


@app.route("/medico/consultas")
def medico_consultas():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_medico():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id FROM medicos WHERE id_usuario = %s", (session["id_usuario"],))
    medico = cursor.fetchone()

    cursor.execute(
        """
        SELECT citas.id, citas.fecha, citas.hora, pacientes.nombre_completo,
               CONCAT(usuarios.nombre, ' ', usuarios.apellido_p), citas.motivo, citas.estado, citas.lugar
        FROM citas
        INNER JOIN pacientes ON citas.id_paciente = pacientes.id
        INNER JOIN medicos ON citas.id_medico = medicos.id
        INNER JOIN usuarios ON medicos.id_usuario = usuarios.id
        WHERE citas.id_medico = %s
        ORDER BY citas.fecha DESC, citas.hora DESC
        """,
        (medico[0],),
    )
    citas = cursor.fetchall()
    cursor.close()

    return render_template("medico_consultas.html", **contexto_panel("consultas"), citas=citas)


@app.route("/medico/pacientes")
def medico_pacientes():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_medico():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute(
        "SELECT id, nombre_completo, fecha_nacimiento, sexo FROM pacientes WHERE estado = 'Activo'"
    )
    filas = cursor.fetchall()
    cursor.close()

    pacientes = [(f[0], f[1], f[2], calcular_edad(f[2]), f[3]) for f in filas]
    return render_template("medico_pacientes.html", **contexto_panel("pacientes"), pacientes=pacientes)


@app.route("/medico/expediente", methods=["GET", "POST"])
def medico_expediente():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_medico():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id FROM medicos WHERE id_usuario = %s", (session["id_usuario"],))
    medico = cursor.fetchone()

    id_paciente = request.args.get("id_paciente", type=int)
    if not id_paciente:
        cursor.execute("SELECT id FROM pacientes LIMIT 1")
        primero = cursor.fetchone()
        id_paciente = primero[0] if primero else None

    if request.method == "POST" and id_paciente:
        peso = request.form.get("peso") or None
        talla = request.form.get("talla") or None
        temperatura = request.form.get("temperatura") or None
        frecuencia = request.form.get("frecuencia") or None
        motivo = request.form["motivo"].strip()
        diagnostico = request.form["diagnostico"].strip()

        cursor.execute(
            """
            INSERT INTO consultas (id_paciente, id_medico, peso, talla, temperatura, frecuencia_cardiaca, motivo_consulta, diagnostico)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (id_paciente, medico[0], peso, talla, temperatura, frecuencia, motivo, diagnostico),
        )
        mysql.connection.commit()
        cursor.close()
        flash("La consulta fue registrada en el expediente.")
        return redirect(url_for("medico_consultas"))

    paciente_info = None
    historial = []
    if id_paciente:
        cursor.execute(
            "SELECT id, nombre_completo, fecha_nacimiento, sexo FROM pacientes WHERE id = %s",
            (id_paciente,),
        )
        pac = cursor.fetchone()
        if pac:
            paciente_info = (pac[0], pac[1], pac[2], calcular_edad(pac[2]), pac[3])

        cursor.execute(
            """
            SELECT fecha_consulta, peso, talla, temperatura, frecuencia_cardiaca, motivo_consulta, diagnostico
            FROM consultas
            WHERE id_paciente = %s
            ORDER BY fecha_consulta DESC
            """,
            (id_paciente,),
        )
        historial = cursor.fetchall()

    cursor.close()
    return render_template(
        "medico_expediente.html",
        **contexto_panel("consultas"),
        paciente=paciente_info,
        historial=historial,
    )


@app.route("/medico/perfil", methods=["GET", "POST"])
def medico_perfil():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_medico():
        abort(403)

    cursor = mysql.connection.cursor()
    id_usuario = session["id_usuario"]

    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        apellido_p = request.form["apellido"].strip()
        correo = request.form["correo"].strip().lower()
        telefono = request.form["telefono"].strip()
        especialidad = request.form["especialidad"].strip()
        cedula = request.form["cedula"].strip()
        password = request.form.get("password", "")

        cursor.execute(
            "SELECT id FROM usuarios WHERE correo = %s AND id <> %s", (correo, id_usuario)
        )
        if cursor.fetchone():
            cursor.close()
            flash("Ese correo ya está registrado.")
            return redirect(url_for("medico_perfil"))

        if password:
            password_hash = generate_password_hash(password)
            cursor.execute(
                """
                UPDATE usuarios SET nombre = %s, apellido_p = %s, correo = %s, telefono = %s, password_hash = %s
                WHERE id = %s
                """,
                (nombre, apellido_p, correo, telefono, password_hash, id_usuario),
            )
        else:
            cursor.execute(
                """
                UPDATE usuarios SET nombre = %s, apellido_p = %s, correo = %s, telefono = %s
                WHERE id = %s
                """,
                (nombre, apellido_p, correo, telefono, id_usuario),
            )

        cursor.execute(
            "UPDATE medicos SET especialidad = %s, cedula = %s WHERE id_usuario = %s",
            (especialidad, cedula, id_usuario),
        )
        mysql.connection.commit()
        cursor.close()

        session["nombre"] = f"{nombre} {apellido_p}".strip()
        flash("Los datos del perfil fueron actualizados.")
        return redirect(url_for("medico_perfil"))

    cursor.execute(
        """
        SELECT usuarios.nombre, usuarios.apellido_p, usuarios.correo, usuarios.telefono,
               medicos.especialidad, medicos.cedula
        FROM usuarios
        INNER JOIN medicos ON medicos.id_usuario = usuarios.id
        WHERE usuarios.id = %s
        """,
        (id_usuario,),
    )
    perfil = cursor.fetchone()
    cursor.close()

    return render_template("medico_perfil.html", **contexto_panel("perfil"), perfil=perfil)


# =========================================================================
# MÓDULO ADMINISTRADOR
# =========================================================================
@app.route("/admin/inicio")
def admin_inicio():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_administrador():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT COUNT(*) FROM usuarios WHERE id_rol = 2 AND estado = 'Activo'")
    medicos_activos = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM usuarios WHERE id_rol = 2 AND estado = 'Pendiente'")
    pendientes = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM citas")
    citas_mes = cursor.fetchone()[0]

    cursor.execute(
        """
        SELECT CONCAT(usuarios.nombre, ' ', usuarios.apellido_p), medicos.especialidad
        FROM usuarios
        INNER JOIN medicos ON medicos.id_usuario = usuarios.id
        WHERE usuarios.id_rol = 2 AND usuarios.estado = 'Pendiente'
        LIMIT 1
        """
    )
    solicitud = cursor.fetchone()
    cursor.close()

    return render_template(
        "admin_inicio.html",
        **contexto_panel("inicio"),
        medicos_activos=medicos_activos,
        pendientes=pendientes,
        citas_mes=citas_mes,
        solicitud=solicitud,
    )


@app.route("/admin/medicos")
def admin_medicos():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_administrador():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute(
        """
        SELECT usuarios.id, CONCAT(usuarios.nombre, ' ', usuarios.apellido_p),
               medicos.especialidad, medicos.cedula, usuarios.estado
        FROM usuarios
        INNER JOIN medicos ON medicos.id_usuario = usuarios.id
        WHERE usuarios.id_rol = 2
        ORDER BY usuarios.id DESC
        """
    )
    medicos = cursor.fetchall()
    cursor.close()

    return render_template("admin_medicos.html", **contexto_panel("medicos"), medicos=medicos)


@app.route("/admin/medicos/<int:id_usuario>/validar", methods=["POST"])
def validar_medico(id_usuario):
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_administrador():
        abort(403)

    nuevo_estado = request.form.get("estado")  # 'Activo' o 'Rechazado'
    if nuevo_estado not in ("Activo", "Rechazado"):
        abort(400)

    cursor = mysql.connection.cursor()
    cursor.execute("UPDATE usuarios SET estado = %s WHERE id = %s AND id_rol = 2", (nuevo_estado, id_usuario))
    mysql.connection.commit()
    cursor.close()

    flash("El estado del médico fue actualizado.")
    return redirect(url_for("admin_medicos"))


@app.route("/admin/pacientes")
def admin_pacientes():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_administrador():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT id, nombre_completo, fecha_nacimiento, sexo, estado FROM pacientes ORDER BY id DESC")
    filas = cursor.fetchall()
    cursor.close()

    pacientes = [(f[0], f[1], f[2], calcular_edad(f[2]), f[3], f[4]) for f in filas]
    return render_template("admin_pacientes.html", **contexto_panel("pacientes"), pacientes=pacientes)


@app.route("/admin/citas")
def admin_citas():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_administrador():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute(
        """
        SELECT citas.id, citas.fecha, citas.hora, pacientes.nombre_completo,
               CONCAT(usuarios.nombre, ' ', usuarios.apellido_p), citas.motivo, citas.estado, citas.lugar
        FROM citas
        INNER JOIN pacientes ON citas.id_paciente = pacientes.id
        INNER JOIN medicos ON citas.id_medico = medicos.id
        INNER JOIN usuarios ON medicos.id_usuario = usuarios.id
        ORDER BY citas.fecha DESC, citas.hora DESC
        """
    )
    citas = cursor.fetchall()
    cursor.close()

    return render_template("admin_citas.html", **contexto_panel("citas"), citas=citas)


@app.route("/admin/invitaciones", methods=["GET", "POST"])
def admin_invitaciones():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_administrador():
        abort(403)

    cursor = mysql.connection.cursor()

    if request.method == "POST":
        correo = request.form["correo"].strip().lower()
        tipo = request.form["tipo"]
        vigencia = request.form["vigencia"]

        id_rol = 1 if tipo == "Administrador" else 2
        dias_map = {"24 horas": 1, "7 días": 7, "30 días": 30}
        dias = dias_map.get(vigencia, 7)

        codigo = f"PEDI-{secrets.token_hex(3).upper()}"
        expira_en = datetime.now() + timedelta(days=dias)

        cursor.execute(
            """
            INSERT INTO invitaciones (correo, codigo, id_rol, vigencia, estado, expira_en)
            VALUES (%s, %s, %s, %s, 'Activo', %s)
            """,
            (correo, codigo, id_rol, vigencia, expira_en),
        )
        mysql.connection.commit()
        flash(f"Invitación generada: {codigo}")
        return redirect(url_for("admin_invitaciones"))

    cursor.execute(
        """
        SELECT invitaciones.codigo, roles.nombre, invitaciones.estado
        FROM invitaciones
        INNER JOIN roles ON invitaciones.id_rol = roles.id_rd
        ORDER BY invitaciones.id DESC
        """
    )
    invitaciones = cursor.fetchall()
    cursor.close()

    return render_template(
        "admin_invitaciones.html", **contexto_panel("invitaciones"), invitaciones=invitaciones
    )


@app.route("/admin/reportes")
def admin_reportes():
    if "id_usuario" not in session:
        return redirect(url_for("login"))
    if not es_administrador():
        abort(403)

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT COUNT(*) FROM citas")
    total_citas = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM citas WHERE estado = 'Completada'")
    completadas = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM citas WHERE estado = 'Pendiente'")
    pendientes = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM citas WHERE estado = 'Cancelada'")
    canceladas = cursor.fetchone()[0]
    cursor.close()

    return render_template(
        "admin_reportes.html",
        **contexto_panel("reportes"),
        total_citas=total_citas,
        completadas=completadas,
        pendientes=pendientes,
        canceladas=canceladas,
    )


# Ejecutar el proyecto en el puerto 5000
if __name__ == "__main__":
    app.run(port=5000, debug=True)
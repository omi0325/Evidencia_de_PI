from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)

@app.route("/")
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        # Solo navegación de demostración, no autentica usuarios.
        perfil = request.form.get("perfil", "paciente")
        if perfil in ["paciente", "medico", "admin"]:
            return redirect(url_for(perfil + "_inicio"))
    return render_template("login.html")

@app.route("/registro")
def registro():
    return render_template("Registro.html")

@app.route("/paciente", methods=["GET", "POST"])
@app.route("/Paciente", methods=["GET", "POST"])
def paciente():
    if request.method == "POST":
        return redirect(url_for("paciente_inicio"))
    return render_template("Paciente.html")

@app.route("/medico", methods=["GET", "POST"])
@app.route("/Medico", methods=["GET", "POST"])
def medico():
    if request.method == "POST":
        return redirect(url_for("medico_inicio"))
    return render_template("Medico.html")

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        return redirect(url_for("admin_inicio"))
    return render_template("Administrador.html")

# Menús de cada perfil
menus = {'paciente': [('inicio', 'Inicio', 'house'), ('perfil', 'Mi perfil', 'person'), ('pacientes', 'Mis pacientes', 'people'), ('agendar', 'Agendar cita', 'calendar-plus'), ('citas', 'Mis citas', 'calendar-check')], 'medico': [('inicio', 'Inicio', 'house'), ('perfil', 'Mi perfil', 'person'), ('pacientes', 'Mis pacientes', 'people'), ('agenda', 'Mi agenda', 'calendar'), ('consultas', 'Consultas', 'clipboard2-pulse'), ('expediente', 'Expediente', 'folder2-open')], 'admin': [('inicio', 'Panel', 'house'), ('medicos', 'Validación de médicos', 'person-check'), ('pacientes', 'Pacientes', 'people'), ('citas', 'Citas del centro', 'calendar'), ('invitaciones', 'Invitaciones', 'envelope'), ('reportes', 'Reportes', 'bar-chart')]}

@app.route("/paciente/inicio")
def paciente_inicio():
    return render_template("paciente_inicio.html", rol="paciente", pagina="inicio", menu=menus["paciente"], persona="Ana Martínez López", espacio="Mi espacio de cuidado")

@app.route("/paciente/perfil")
def paciente_perfil():
    return render_template("paciente_perfil.html", rol="paciente", pagina="perfil", menu=menus["paciente"], persona="Ana Martínez López", espacio="Mi espacio de cuidado")

@app.route("/paciente/pacientes")
def paciente_pacientes():
    return render_template("paciente_pacientes.html", rol="paciente", pagina="pacientes", menu=menus["paciente"], persona="Ana Martínez López", espacio="Mi espacio de cuidado")

@app.route("/paciente/agendar")
def paciente_agendar():
    return render_template("paciente_agendar.html", rol="paciente", pagina="agendar", menu=menus["paciente"], persona="Ana Martínez López", espacio="Mi espacio de cuidado")

@app.route("/paciente/citas")
def paciente_citas():
    return render_template("paciente_citas.html", rol="paciente", pagina="citas", menu=menus["paciente"], persona="Ana Martínez López", espacio="Mi espacio de cuidado")

@app.route("/medico/inicio")
def medico_inicio():
    return render_template("medico_inicio.html", rol="medico", pagina="inicio", menu=menus["medico"], persona="Dra. Mariana Torres", espacio="Mi consultorio")

@app.route("/medico/perfil")
def medico_perfil():
    return render_template("medico_perfil.html", rol="medico", pagina="perfil", menu=menus["medico"], persona="Dra. Mariana Torres", espacio="Mi consultorio")

@app.route("/medico/pacientes")
def medico_pacientes():
    return render_template("medico_pacientes.html", rol="medico", pagina="pacientes", menu=menus["medico"], persona="Dra. Mariana Torres", espacio="Mi consultorio")

@app.route("/medico/agenda")
def medico_agenda():
    return render_template("medico_agenda.html", rol="medico", pagina="agenda", menu=menus["medico"], persona="Dra. Mariana Torres", espacio="Mi consultorio")

@app.route("/medico/consultas")
def medico_consultas():
    return render_template("medico_consultas.html", rol="medico", pagina="consultas", menu=menus["medico"], persona="Dra. Mariana Torres", espacio="Mi consultorio")

@app.route("/medico/expediente")
def medico_expediente():
    return render_template("medico_expediente.html", rol="medico", pagina="expediente", menu=menus["medico"], persona="Dra. Mariana Torres", espacio="Mi consultorio")

@app.route("/admin/inicio")
def admin_inicio():
    return render_template("admin_inicio.html", rol="admin", pagina="inicio", menu=menus["admin"], persona="Laura Méndez", espacio="Centro médico")

@app.route("/admin/medicos")
def admin_medicos():
    return render_template("admin_medicos.html", rol="admin", pagina="medicos", menu=menus["admin"], persona="Laura Méndez", espacio="Centro médico")

@app.route("/admin/pacientes")
def admin_pacientes():
    return render_template("admin_pacientes.html", rol="admin", pagina="pacientes", menu=menus["admin"], persona="Laura Méndez", espacio="Centro médico")

@app.route("/admin/citas")
def admin_citas():
    return render_template("admin_citas.html", rol="admin", pagina="citas", menu=menus["admin"], persona="Laura Méndez", espacio="Centro médico")

@app.route("/admin/invitaciones")
def admin_invitaciones():
    return render_template("admin_invitaciones.html", rol="admin", pagina="invitaciones", menu=menus["admin"], persona="Laura Méndez", espacio="Centro médico")

@app.route("/admin/reportes")
def admin_reportes():
    return render_template("admin_reportes.html", rol="admin", pagina="reportes", menu=menus["admin"], persona="Laura Méndez", espacio="Centro médico")

if __name__ == "__main__":
    app.run(port=5000)

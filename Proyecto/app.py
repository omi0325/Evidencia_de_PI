from flask import Flask, render_template
app = Flask(__name__)
# Ruta de inicio de sesión
@app.route("/")
@app.route("/login", methods=["GET", "POST"])
def login():
    return render_template("login.html")

# Ruta de registro
@app.route("/registro")
def registro():
    return render_template("Registro.html")


# Ruta de administrador
@app.route("/admin")
def admin():
    return render_template("Administrador.html")

# Ruta de paciente
@app.route("/Paciente")
def paciente():
    return render_template("Paciente.html")


# Ruta de médico
@app.route("/Medico")
def medico():
    return render_template("Medico.html")


if __name__ == "__main__":
    app.run(port=5000)
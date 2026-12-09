from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from flask_mysqldb import MySQL
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date
import os
import re
import secrets

app = Flask(__name__)
app.secret_key = os.environ.get("PEDICARE_SECRET") or secrets.token_hex(32)
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = os.environ.get('PEDICARE_DB_PASSWORD', '')
app.config['MYSQL_DB'] = 'pedicare'
mysql = MySQL(app)

@app.route('/', methods=['GET', 'POST'])
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        correo = request.form['correo'].strip()
        password = request.form['password']
        con = mysql.connection.cursor()
        con.execute("""SELECT u.id_usuario, u.nombre, u.password_hash, r.nombre, u.estado
                       FROM usuarios u JOIN roles r ON u.id_rol = r.id_rol
                       WHERE u.correo = %s""", (correo,))
        usuario = con.fetchone()
        con.close()
        if usuario and check_password_hash(usuario[2], password):
            if usuario[4] != 'Activo':
                flash('Tu cuenta todavía no está habilitada.')
            else:
                session.clear()
                session['id_usuario'] = usuario[0]
                session['nombre'] = usuario[1]
                session['rol'] = usuario[3]
                destinos = {'Paciente': 'paciente_inicio', 'Medico': 'medico_inicio', 'Administrador': 'admin_inicio'}
                return redirect(url_for(destinos[usuario[3]]))
        else:
            flash('Correo o contraseña incorrectos.')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/registro')
def registro():
    return render_template('Registro.html')

def nombre_valido(nombre):
    return len(nombre) <= 150 and bool(re.fullmatch(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?: +[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)+', nombre.strip()))

def crear_usuario(con, rol, nombre, correo, telefono, password, estado):
    if not nombre_valido(nombre) or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', correo) or len(correo) > 150 or not re.fullmatch(r'[0-9]{10,15}', telefono.replace(' ', '')) or len(password) < 8:
        raise ValueError('Revisa el nombre, correo, teléfono y contraseña (mínimo 8 caracteres).')
    con.execute('SELECT id_rol FROM roles WHERE nombre = %s', (rol,))
    id_rol = con.fetchone()[0]
    con.execute("""INSERT INTO usuarios (id_rol,nombre,correo,telefono,password_hash,estado)
                   VALUES (%s,%s,%s,%s,%s,%s)""", (id_rol,nombre,correo,telefono,generate_password_hash(password),estado))
    return con.lastrowid

@app.route('/paciente', methods=['GET','POST'])
@app.route('/Paciente', methods=['GET','POST'])
def paciente():
    if request.method == 'POST':
        con = mysql.connection.cursor()
        try:
            f = request.form
            nacimiento = date.fromisoformat(f['fecha_nacimiento'])
            curp = f.get('curp','').strip().upper() or None
            if not nombre_valido(f['nombre_nino']) or nacimiento > date.today() or f['sexo'] not in ('Femenino','Masculino') or f['parentesco'] not in ('Madre','Padre','Tutor','Otro') or not f.get('terminos') or (curp and not re.fullmatch(r'[A-Z0-9]{18}',curp)):
                raise ValueError('Revisa los datos del niño y acepta los términos.')
            uid = crear_usuario(con,'Paciente',f['nombre_tutor'].strip(),f['correo'].strip(),f['telefono'],f['password'],'Activo')
            con.execute('INSERT INTO tutores (id_usuario,fecha_aceptacion) VALUES (%s,NOW())',(uid,))
            tutor = con.lastrowid
            con.execute('INSERT INTO pacientes (nombre,fecha_nacimiento,sexo,curp) VALUES (%s,%s,%s,%s)',(f['nombre_nino'].strip(),nacimiento,f['sexo'],curp))
            con.execute('INSERT INTO tutor_paciente VALUES (%s,%s,%s)',(tutor,con.lastrowid,f['parentesco']))
            mysql.connection.commit()
            flash('Cuenta familiar creada. Inicia sesión.')
            return redirect(url_for('login'))
        except ValueError as e:
            mysql.connection.rollback()
            flash(str(e))
        except Exception:
            mysql.connection.rollback()
            flash('No se pudo registrar. Revisa si el correo o CURP ya existen.')
        finally:
            con.close()
    return render_template('Paciente.html')

@app.route('/medico', methods=['GET','POST'])
@app.route('/Medico', methods=['GET','POST'])
def medico():
    if request.method == 'POST':
        con = mysql.connection.cursor()
        try:
            f = request.form
            if not re.fullmatch(r'[0-9]{6,12}',f['cedula']) or f['experiencia'] not in ('0-2','3-5','6-10','11-15','16+'):
                raise ValueError('Revisa la cédula y experiencia.')
            con.execute('SELECT id_especialidad FROM especialidades WHERE nombre=%s',(f['especialidad'],))
            especialidad = con.fetchone()
            if not especialidad:
                raise ValueError('Selecciona una especialidad válida.')
            uid = crear_usuario(con,'Medico',f['nombre'].strip(),f['correo'].strip(),f['telefono'],f['password'],'Pendiente')
            con.execute('INSERT INTO medicos (id_usuario,id_especialidad,cedula,experiencia) VALUES (%s,%s,%s,%s)',(uid,especialidad[0],f['cedula'],f['experiencia']))
            mysql.connection.commit()
            flash('Solicitud recibida. Tu cuenta está pendiente de validación.')
            return redirect(url_for('login'))
        except ValueError as e:
            mysql.connection.rollback()
            flash(str(e))
        except Exception:
            mysql.connection.rollback()
            flash('No se pudo registrar. Revisa si el correo o cédula ya existen.')
        finally:
            con.close()
    return render_template('Medico.html')

@app.route('/admin')
def admin():
    return redirect(url_for('admin_inicio'))

# Verificar sesión y rol antes de mostrar cualquier panel.
def panel(rol, pagina):
    if 'id_usuario' not in session:
        return redirect(url_for('login'))
    roles = {'paciente':'Paciente','medico':'Medico','admin':'Administrador'}
    if session.get('rol') != roles[rol]:
        abort(403)
    espacios = {'paciente':'Mi espacio de cuidado','medico':'Mi consultorio','admin':'Centro médico'}
    return render_template(rol+'_'+pagina+'.html', rol=rol, pagina=pagina,
                           menu=menus[rol], persona=session['nombre'], espacio=espacios[rol], **datos(rol))


menus = {'paciente': [('inicio', 'Inicio', 'house'), ('perfil', 'Mi perfil', 'person'), ('pacientes', 'Mis pacientes', 'people'), ('agendar', 'Agendar cita', 'calendar-plus'), ('citas', 'Mis citas', 'calendar-check')], 'medico': [('inicio', 'Inicio', 'house'), ('perfil', 'Mi perfil', 'person'), ('pacientes', 'Mis pacientes', 'people'), ('agenda', 'Mi agenda', 'calendar'), ('consultas', 'Consultas', 'clipboard2-pulse'), ('expediente', 'Expediente', 'folder2-open')], 'admin': [('inicio', 'Panel', 'house'), ('medicos', 'Validación de médicos', 'person-check'), ('pacientes', 'Pacientes', 'people'), ('citas', 'Citas del centro', 'calendar'), ('invitaciones', 'Invitaciones', 'envelope'), ('reportes', 'Reportes', 'bar-chart')]}

@app.route("/paciente/inicio")
def paciente_inicio():
    return panel("paciente", "inicio")

@app.route("/paciente/perfil")
def paciente_perfil():
    return panel("paciente", "perfil")

@app.route("/paciente/pacientes")
def paciente_pacientes():
    return panel("paciente", "pacientes")

@app.route('/paciente/pacientes/agregar', methods=['POST'])
def agregar_paciente():
    if 'id_usuario' not in session:
        return redirect(url_for('login'))
    if session.get('rol') != 'Paciente':
        abort(403)
    con = mysql.connection.cursor()
    try:
        nombre = request.form.get('nombre', '').strip()
        nacimiento = date.fromisoformat(request.form.get('fecha_nacimiento', ''))
        sexo = request.form.get('sexo')
        parentesco = request.form.get('parentesco')
        curp = request.form.get('curp', '').strip().upper() or None
        if not nombre_valido(nombre):
            raise ValueError('Escribe al menos dos palabras, solo letras y espacios.')
        if nacimiento > date.today() or sexo not in ('Femenino', 'Masculino') or parentesco not in ('Madre', 'Padre', 'Tutor', 'Otro'):
            raise ValueError('Revisa la fecha, sexo y parentesco.')
        if curp and not re.fullmatch(r'[A-Z0-9]{18}', curp):
            raise ValueError('La CURP debe tener 18 caracteres alfanuméricos.')
        con.execute('SELECT id_tutor FROM tutores WHERE id_usuario=%s', (session['id_usuario'],))
        tutor = con.fetchone()
        if not tutor:
            raise ValueError('No se encontró tu cuenta de tutor.')
        con.execute('INSERT INTO pacientes (nombre,fecha_nacimiento,sexo,curp) VALUES (%s,%s,%s,%s)', (nombre,nacimiento,sexo,curp))
        id_paciente = con.lastrowid
        con.execute('INSERT INTO tutor_paciente (id_tutor,id_paciente,parentesco) VALUES (%s,%s,%s)', (tutor[0],id_paciente,parentesco))
        mysql.connection.commit()
        flash('Paciente agregado correctamente.')
    except ValueError as e:
        mysql.connection.rollback()
        flash(str(e))
    except Exception:
        mysql.connection.rollback()
        app.logger.exception('Error al agregar paciente')
        flash('No se pudo agregar el paciente. Revisa si la CURP ya existe.')
    finally:
        con.close()
    return redirect(url_for('paciente_pacientes'))

@app.route("/paciente/agendar")
def paciente_agendar():
    return panel("paciente", "agendar")

@app.route("/paciente/citas")
def paciente_citas():
    return panel("paciente", "citas")

@app.route("/medico/inicio")
def medico_inicio():
    return panel("medico", "inicio")

@app.route("/medico/perfil")
def medico_perfil():
    return panel("medico", "perfil")

@app.route("/medico/pacientes")
def medico_pacientes():
    return panel("medico", "pacientes")

@app.route("/medico/agenda")
def medico_agenda():
    return panel("medico", "agenda")

@app.route("/medico/consultas")
def medico_consultas():
    return panel("medico", "consultas")

@app.route("/medico/expediente")
def medico_expediente():
    return panel("medico", "expediente")

@app.route("/admin/inicio")
def admin_inicio():
    return panel("admin", "inicio")

@app.route("/admin/medicos")
def admin_medicos():
    return panel("admin", "medicos")

@app.route("/admin/pacientes")
def admin_pacientes():
    return panel("admin", "pacientes")

@app.route("/admin/citas")
def admin_citas():
    return panel("admin", "citas")

@app.route("/admin/invitaciones")
def admin_invitaciones():
    return panel("admin", "invitaciones")

@app.route("/admin/reportes")
def admin_reportes():
    return panel("admin", "reportes")

def consulta(sql, args=()):
    con = mysql.connection.cursor()
    con.execute(sql,args)
    nombres = [c[0] for c in con.description]
    filas = [dict(zip(nombres,f)) for f in con.fetchall()]
    con.close()
    return filas

def datos(rol):
    uid = session['id_usuario']
    perfil = consulta('SELECT nombre,correo,telefono,direccion FROM usuarios WHERE id_usuario=%s',(uid,))[0]
    filtro = {'admin':('1=1',()), 'paciente':('t.id_usuario=%s',(uid,)), 'medico':('m.id_usuario=%s',(uid,))}[rol]
    citas = consulta("""SELECT c.*, p.nombre paciente,u.nombre medico, TIMESTAMPDIFF(YEAR,p.fecha_nacimiento,CURDATE()) edad
        FROM citas c JOIN pacientes p USING(id_paciente) JOIN medicos m USING(id_medico)
        JOIN usuarios u ON u.id_usuario=m.id_usuario JOIN tutores t USING(id_tutor)
        WHERE """+filtro[0]+" ORDER BY c.fecha DESC,c.hora DESC",filtro[1])
    base = 'SELECT DISTINCT p.*,TIMESTAMPDIFF(YEAR,p.fecha_nacimiento,CURDATE()) edad FROM pacientes p '
    if rol=='paciente':
        pacientes=consulta(base+'JOIN tutor_paciente tp USING(id_paciente) JOIN tutores t USING(id_tutor) WHERE t.id_usuario=%s',(uid,))
    elif rol=='medico':
        pacientes=consulta(base+'JOIN citas c USING(id_paciente) JOIN medicos m USING(id_medico) WHERE m.id_usuario=%s',(uid,))
    else:
        pacientes=consulta(base)
    medicos=consulta("SELECT m.*,u.nombre,u.correo,u.telefono,e.nombre especialidad FROM medicos m JOIN usuarios u USING(id_usuario) JOIN especialidades e USING(id_especialidad) WHERE "+('1=1' if rol=='admin' else "m.estado_validacion='Aprobado' AND u.estado='Activo'"))
    consultas=consulta('SELECT co.*,p.nombre paciente,c.fecha FROM consultas co JOIN citas c USING(id_cita) JOIN pacientes p USING(id_paciente) JOIN medicos m USING(id_medico) JOIN tutores t USING(id_tutor) WHERE '+filtro[0],filtro[1]) if rol!='admin' else []
    invitaciones=consulta('SELECT i.*,r.nombre rol FROM invitaciones i JOIN roles r USING(id_rol) ORDER BY id_invitacion DESC') if rol=='admin' else []
    return dict(perfil=perfil,pacientes=pacientes,medicos=medicos,citas=citas,consultas=consultas,invitaciones=invitaciones,hoy=date.today(),nuevos=sum(x['fecha_registro'].date().strftime('%Y-%m')==date.today().strftime('%Y-%m') for x in pacientes))

@app.route('/accion/<accion>', methods=['POST'])
def accion(accion):
    if 'id_usuario' not in session: abort(403)
    uid=session['id_usuario']; rol=session['rol']; f=request.form
    con=mysql.connection.cursor()
    destino={'Paciente':'paciente_inicio','Medico':'medico_inicio','Administrador':'admin_inicio'}[rol]
    try:
        if accion=='perfil' and rol in ('Paciente','Medico'):
            destino='paciente_perfil' if rol=='Paciente' else 'medico_perfil'
            if not nombre_valido(f['nombre']) or not re.fullmatch(r'[0-9 ]{10,20}',f['telefono']): raise ValueError('Revisa tus datos.')
            con.execute('UPDATE usuarios SET nombre=%s,telefono=%s,direccion=%s WHERE id_usuario=%s',(f['nombre'],f['telefono'],f['direccion'],uid))
            session['nombre']=f['nombre']
        elif accion=='validar' and rol=='Administrador':
            destino='admin_medicos'; estado=f['estado']
            if estado not in ('Aprobado','Rechazado'): raise ValueError('Estado inválido')
            con.execute('UPDATE medicos m JOIN usuarios u USING(id_usuario) SET m.estado_validacion=%s,m.validado_por=%s,m.fecha_validacion=NOW(),u.estado=%s WHERE m.id_medico=%s',(estado,uid,'Activo' if estado=='Aprobado' else 'Inactivo',f['id']))
        elif accion=='agendar' and rol=='Paciente':
            destino='paciente_agendar'
            if date.fromisoformat(f['fecha'])<date.today(): raise ValueError('Fecha pasada')
            con.execute('SELECT tp.id_tutor FROM tutor_paciente tp JOIN tutores t USING(id_tutor) WHERE t.id_usuario=%s AND tp.id_paciente=%s',(uid,f['paciente']))
            tutor=con.fetchone()
            if not tutor: raise ValueError('Paciente inválido')
            con.execute("SELECT m.id_medico FROM medicos m JOIN usuarios u USING(id_usuario) WHERE m.id_medico=%s AND m.estado_validacion='Aprobado' AND u.estado='Activo' FOR UPDATE",(f['medico'],))
            if not con.fetchone(): raise ValueError('Médico no disponible')
            con.execute("SELECT id_cita FROM citas WHERE id_medico=%s AND fecha=%s AND hora=%s AND estado!='Cancelada'",(f['medico'],f['fecha'],f['hora']))
            if con.fetchone(): raise ValueError('Horario ocupado')
            con.execute('INSERT INTO citas(id_paciente,id_medico,id_tutor,fecha,hora,motivo) VALUES (%s,%s,%s,%s,%s,%s)',(f['paciente'],f['medico'],tutor[0],f['fecha'],f['hora'],f['motivo']))
            destino='paciente_citas'
        elif accion=='cita':
            destino={'Paciente':'paciente_citas','Medico':'medico_agenda','Administrador':'admin_citas'}[rol]
            estado=f['estado']; permitido=('Cancelada',) if rol=='Paciente' else ('Confirmada','Cancelada')
            if estado not in permitido: raise ValueError('Estado inválido')
            filtro={'Paciente':'t.id_usuario=%s','Medico':'m.id_usuario=%s','Administrador':'%s IS NOT NULL'}[rol]
            con.execute("UPDATE citas c JOIN tutores t USING(id_tutor) JOIN medicos m USING(id_medico) SET c.estado=%s WHERE c.id_cita=%s AND c.estado IN ('Pendiente','Confirmada') AND "+filtro,(estado,f['id'],uid))
        elif accion=='consulta' and rol=='Medico':
            destino='medico_expediente'
            con.execute("SELECT c.id_cita FROM citas c JOIN medicos m USING(id_medico) WHERE c.id_cita=%s AND m.id_usuario=%s AND c.estado='Confirmada' FOR UPDATE",(f['id'],uid))
            if not con.fetchone(): raise ValueError('Cita no disponible')
            if not f['motivo'].strip() or not f['diagnostico'].strip(): raise ValueError('Completa motivo y diagnóstico')
            con.execute('INSERT INTO consultas(id_cita,motivo,diagnostico,indicaciones,peso,talla,temperatura,frecuencia) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',(f['id'],f['motivo'],f['diagnostico'],f['indicaciones'],*[f.get(k) or None for k in ('peso','talla','temperatura','frecuencia')]))
            con.execute("UPDATE citas SET estado='Completada' WHERE id_cita=%s",(f['id'],)); destino='medico_consultas'
        else: abort(403)
        mysql.connection.commit(); flash('Cambios guardados.')
    except ValueError as e:
        mysql.connection.rollback(); flash(str(e))
    except Exception:
        mysql.connection.rollback(); raise
    finally: con.close()
    return redirect(url_for(destino))

if __name__ == "__main__":
    app.run(port=5000)

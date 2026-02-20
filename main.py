from fastapi import FastAPI, Request, Body
from fastapi.responses import FileResponse
from sqlalchemy import text
from app.db import get_engine
from app.services.pdf_service import render_pdf
import requests
import os

# ====================================
# CONFIGURACIÓN
# ====================================
app = FastAPI(title="Bot de Vacunación")

# Tokens de WhatsApp (REEMPLAZA CON TUS VALORES REALES)
VERIFY_TOKEN = "bot_vacunacion_token"
WHATSAPP_TOKEN = "EAAxHuntATZCsBQ3jtdLUKeMGALZAIykTRZAVNXaMqZBfQiQM5yd1BqoZAOPjIHAAUYxmQBGfLfvmZB0QUEhxWBMqHMIKh6pu5DhumzrUcfICZAsac9dTUvkr2Fo5DTQGKXb2aZAwEbCccse04ZANrtWPetKw78AEZCNEsdK67HEWyPtC2AS1flkiUNrIUOxwD31vWzqgZDZD"  # Token de Meta
PHONE_NUMBER_ID = "1061691730351104"  # Phone Number ID

# Motor de base de datos
engine = get_engine()

# Almacenamiento de sesiones de conversación
sessions = {}

# ====================================
# RUTAS DE SALUD Y VERIFICACIÓN
# ====================================

@app.get("/")
def inicio():
    return {"mensaje": "FastAPI funciona correctamente 🚀"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/health/db")
def health_db():
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1 AS ok")).mappings().first()
    return {"db": result["ok"]}

@app.get("/db/tables")
def db_tables():
    query = """
    SELECT TABLE_SCHEMA, TABLE_NAME
    FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_TYPE = 'BASE TABLE'
    ORDER BY TABLE_SCHEMA, TABLE_NAME
    """
    with engine.connect() as conn:
        rows = conn.execute(text(query)).mappings().all()
    return {"tables": rows}

# ====================================
# RUTAS DE PACIENTES (API REST)
# ====================================

@app.get("/paciente/{dni}/vacunas")
def paciente_vacunas(dni: str):
    query = text("""
        SELECT
            p.Numero_Documento_Paciente AS numero_DNI,
            n.Id_Paciente,
            n.Edad_Reg AS Edad,
            n.Fecha_Atencion,
            m.Codigo_Item,
            m.Descripcion_Item AS Descripcion
        FROM dbo.NOMINAL_TRAMA_NUEVO n
        INNER JOIN dbo.MAESTRO_HIS_CIE_CPMS m
            ON n.Codigo_Item = m.Codigo_Item
        INNER JOIN dbo.MAESTRO_PACIENTE p
            ON p.Id_Paciente = n.Id_Paciente
        WHERE p.Numero_Documento_Paciente = :dni
          AND (
              UPPER(m.Descripcion_Item) LIKE '%VACUNA%'
              OR UPPER(m.Descripcion_Item) LIKE '%CONTROL%'
              )
        ORDER BY
            n.Fecha_Atencion DESC,
            n.Id_Paciente
    """)

    with engine.connect() as conn:
        rows = conn.execute(query, {"dni": dni}).mappings().all()

    if not rows:
        return {"dni": dni, "vacunas": [], "mensaje": "No se encontraron vacunas"}

    paciente = {
        "numero_DNI": rows[0]["numero_DNI"],
        "Id_Paciente": rows[0]["Id_Paciente"],
        "Edad": rows[0]["Edad"],
    }

    vacunas = []
    controles = []
    otros = []

    for r in rows:
        desc = (r["Descripcion"] or "").upper()
        
        item = {
            "Fecha_Atencion": str(r["Fecha_Atencion"]),
            "Codigo_Item": str(r["Codigo_Item"]),
            "Descripcion": r["Descripcion"],
        }

        if "VACUNA" in desc:
            vacunas.append(item)
        elif "CONTROL" in desc:
            controles.append(item)
        else:
            otros.append(item)

    return {
        "paciente": paciente,
        "vacunas": vacunas,
        "controles": controles,
        "otros": otros
    }

@app.get("/paciente/{dni}/pdf")
def paciente_pdf(dni: str):
    """Genera y descarga el PDF de la tarjeta de vacunación"""
    query = text("""
        SELECT
            p.Numero_Documento_Paciente AS numero_DNI,
            n.Id_Paciente,
            n.Edad_Reg AS Edad,
            n.Fecha_Atencion,
            m.Codigo_Item,
            m.Descripcion_Item AS Descripcion
        FROM dbo.NOMINAL_TRAMA_NUEVO n
        INNER JOIN dbo.MAESTRO_HIS_CIE_CPMS m
            ON n.Codigo_Item = m.Codigo_Item
        INNER JOIN dbo.MAESTRO_PACIENTE p
            ON p.Id_Paciente = n.Id_Paciente
        WHERE p.Numero_Documento_Paciente = :dni
        ORDER BY n.Fecha_Atencion DESC, n.Id_Paciente
    """)

    with engine.connect() as conn:
        rows = conn.execute(query, {"dni": dni}).mappings().all()

    if not rows:
        return {"dni": dni, "mensaje": "No se encontraron registros"}

    paciente = {
        "numero_DNI": rows[0]["numero_DNI"],
        "Id_Paciente": rows[0]["Id_Paciente"],
        "Edad": rows[0]["Edad"],
    }

    vacunas, controles, otros = [], [], []

    for r in rows:
        desc_txt = (r["Descripcion"] or "").upper()
        item = {
            "Fecha_Atencion": str(r["Fecha_Atencion"]),
            "Codigo_Item": str(r["Codigo_Item"]),
            "Descripcion": r["Descripcion"],
        }
        if "VACUNA" in desc_txt:
            vacunas.append(item)
        elif "CONTROL" in desc_txt:
            controles.append(item)
        else:
            otros.append(item)

    output_path = os.path.abspath(f"tarjeta_{dni}.pdf")
    render_pdf(paciente, vacunas, controles, otros, output_path)

    return FileResponse(
        output_path,
        media_type="application/pdf",
        filename=f"tarjeta_{dni}.pdf"
    )

# ====================================
# WEBHOOK DE WHATSAPP (META)
# ====================================

@app.get("/webhook")
async def verify_webhook(request: Request):
    """Verifica el webhook con Meta"""
    mode = request.query_params.get("hub.mode")
    challenge = request.query_params.get("hub.challenge")
    token = request.query_params.get("hub.verify_token")

    print(f"📞 Verificación - Mode: {mode}, Token recibido: {token}")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        print("✅ Webhook verificado exitosamente")
        return int(challenge)

    print("❌ Token de verificación incorrecto")
    return {"error": "Token inválido"}

@app.post("/webhook")
async def receive_message(request: Request):
    """Recibe mensajes de WhatsApp y procesa con lógica del bot"""
    body = await request.json()
    
    print("📨 Webhook recibido:", body)

    try:
        # Extraer el mensaje
        message = body["entry"][0]["changes"][0]["value"]["messages"][0]
        from_number = message["from"]
        text = message["text"]["body"].strip()

        print(f"👤 De: {from_number}")
        print(f"💬 Mensaje: {text}")

        # Procesar el mensaje con la lógica del bot
        response = process_bot_message(from_number, text)
        
        # Enviar respuesta
        send_whatsapp_message(from_number, response)

    except Exception as e:
        print(f"❌ Error al procesar mensaje: {e}")

    return {"status": "ok"}

# ====================================
# LÓGICA DEL BOT
# ====================================

def process_bot_message(from_number: str, message: str) -> str:
    """
    Procesa el mensaje del usuario y devuelve la respuesta apropiada
    """
    msg = message.strip().lower()

    # ====================================
    # COMANDO: Reiniciar / Hola
    # ====================================
    if msg in ["hola", "inicio", "start", "reiniciar", "reset", "hi", "hello"]:
        sessions[from_number] = {"step": "WAIT_DNI"}
        return """👋 ¡Hola! Bienvenido al sistema de *Tarjetas de Vacunación del MINSA*.

📋 Por favor envíame tu *DNI* (8 dígitos) para generar tu tarjeta de vacunación.

_Escribe *ayuda* si necesitas más información._"""

    # ====================================
    # COMANDO: Ayuda
    # ====================================
    if msg in ["ayuda", "help", "menu"]:
        return """📖 *AYUDA*

*¿Cómo funciona?*
1. Escribe *hola* para iniciar
2. Envía tu DNI (8 dígitos)
3. Recibirás tu tarjeta de vacunación

*Comandos:*
• *hola* - Iniciar
• *ayuda* - Ver esta ayuda

¿Dudas? Contacta tu centro de salud."""

    # ====================================
    # COMANDO: Cancelar
    # ====================================
    if msg in ["cancelar", "cancel", "salir"]:
        if from_number in sessions:
            del sessions[from_number]
        return "❌ Proceso cancelado. Escribe *hola* para comenzar de nuevo."

    # ====================================
    # Verificar si hay sesión activa
    # ====================================
    state = sessions.get(from_number)

    if not state:
        return """👋 Escribe *hola* para comenzar a solicitar tu tarjeta de vacunación.

_Escribe *ayuda* para más información._"""

    # ====================================
    # ESTADO: Esperando DNI
    # ====================================
    if state["step"] == "WAIT_DNI":
        # Extraer solo números
        dni = "".join(c for c in message if c.isdigit())

        # Validar longitud
        if len(dni) != 8:
            return f"""❌ El DNI debe tener exactamente 8 dígitos.

Tú enviaste {len(dni)} dígito(s). 

Por favor, envía un DNI válido o escribe *hola* para reiniciar."""

        # DNI válido - Marcar como procesando
        sessions[from_number] = {"step": "PROCESSING", "dni": dni}
        
        # Enviar mensaje de confirmación
        send_whatsapp_message(from_number, f"✅ DNI recibido: *{dni}*\n\n⏳ Buscando tu información de vacunación...")

        # Procesar la solicitud
        try:
            # Consultar base de datos
            query = text("""
                SELECT
                    p.Numero_Documento_Paciente AS numero_DNI,
                    n.Id_Paciente,
                    n.Edad_Reg AS Edad,
                    n.Fecha_Atencion,
                    m.Codigo_Item,
                    m.Descripcion_Item AS Descripcion
                FROM dbo.NOMINAL_TRAMA_NUEVO n
                INNER JOIN dbo.MAESTRO_HIS_CIE_CPMS m
                    ON n.Codigo_Item = m.Codigo_Item
                INNER JOIN dbo.MAESTRO_PACIENTE p
                    ON p.Id_Paciente = n.Id_Paciente
                WHERE p.Numero_Documento_Paciente = :dni
                ORDER BY n.Fecha_Atencion DESC, n.Id_Paciente
            """)

            with engine.connect() as conn:
                rows = conn.execute(query, {"dni": dni}).mappings().all()

            # Verificar si hay datos
            if not rows:
                sessions[from_number] = {"step": "DONE"}
                return f"""❌ No se encontraron registros de vacunación para el DNI: *{dni}*

Por favor verifica que:
• El DNI sea correcto
• Tengas vacunas registradas

Si el problema persiste, contacta tu centro de salud.

Escribe *hola* para intentar con otro DNI."""

            # Procesar datos
            paciente = {
                "numero_DNI": rows[0]["numero_DNI"],
                "Id_Paciente": rows[0]["Id_Paciente"],
                "Edad": rows[0]["Edad"],
            }

            vacunas, controles, otros = [], [], []

            for r in rows:
                desc_txt = (r["Descripcion"] or "").upper()
                item = {
                    "Fecha_Atencion": str(r["Fecha_Atencion"]),
                    "Codigo_Item": str(r["Codigo_Item"]),
                    "Descripcion": r["Descripcion"],
                }
                if "VACUNA" in desc_txt:
                    vacunas.append(item)
                elif "CONTROL" in desc_txt:
                    controles.append(item)
                else:
                    otros.append(item)

            total_registros = len(vacunas) + len(controles) + len(otros)

            # Generar PDF
            send_whatsapp_message(from_number, f"✅ ¡Encontrado! Se encontraron *{total_registros} registros*.\n\n📄 Generando tu tarjeta de vacunación...")

            output_path = os.path.abspath(f"tarjeta_{dni}.pdf")
            render_pdf(paciente, vacunas, controles, otros, output_path)

            # Enviar PDF
            send_whatsapp_pdf(from_number, output_path, dni)

            # Limpiar sesión
            sessions[from_number] = {"step": "DONE"}

            return f"""✅ *¡Listo!* Tu tarjeta de vacunación ha sido enviada.

📋 *Resumen:*
• DNI: {dni}
• Vacunas: {len(vacunas)}
• Controles: {len(controles)}
• Otros: {len(otros)}

Guarda este documento en un lugar seguro. 🏥

¿Necesitas otra tarjeta? Escribe *hola* 😊"""

        except Exception as e:
            print(f"❌ Error al procesar DNI {dni}: {e}")
            sessions[from_number] = {"step": "DONE"}
            return """❌ Ocurrió un error al procesar tu solicitud.

Por favor intenta nuevamente más tarde.

Escribe *hola* para reintentar."""

    # ====================================
    # ESTADO: Ya procesado
    # ====================================
    return """Si deseas consultar otro DNI, escribe *hola* para comenzar de nuevo 👋"""

# ====================================
# FUNCIONES DE ENVÍO DE WHATSAPP
# ====================================

def send_whatsapp_message(to: str, message: str):
    """Envía un mensaje de texto por WhatsApp"""
    url = f"https://graph.facebook.com/v18.0/{PHONE_NUMBER_ID}/messages"

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }

    data = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": message},
    }

    try:
        response = requests.post(url, headers=headers, json=data)
        print(f"📤 Mensaje enviado. Status: {response.status_code}")
        if response.status_code != 200:
            print(f"⚠️ Respuesta: {response.text}")
        return response.json()
    except Exception as e:
        print(f"❌ Error al enviar mensaje: {e}")
        return None

def send_whatsapp_pdf(to: str, pdf_path: str, dni: str):
    """Envía un archivo PDF por WhatsApp"""
    
    # Nota: La API de WhatsApp Cloud requiere que primero subas el archivo
    # y luego envíes el ID del medio. Aquí hay dos opciones:
    
    # OPCIÓN 1: Enviar enlace de descarga (más simple)
    # Necesitas que tu servidor sea accesible públicamente
    BASE_URL = "https://funest-conformingly-tamar.ngrok-free.dev"
    public_url = f"{BASE_URL}/paciente/{dni}/pdf"
    
    message = f"""📄 *Tu tarjeta de vacunación está lista*

Descárgala aquí: {public_url}

_Este enlace es válido por 24 horas._"""
    
    send_whatsapp_message(to, message)
    
    # OPCIÓN 2: Subir archivo a Meta y enviar (requiere más pasos)
    # Ver documentación: https://developers.facebook.com/docs/whatsapp/cloud-api/reference/media

# ====================================
# ENDPOINT DE PRUEBA LOCAL
# ====================================

@app.post("/chat")
def chat(from_number: str = Body(...), message: str = Body(...)):
    """Endpoint de prueba local para simular conversaciones"""
    response = process_bot_message(from_number, message)
    return {"reply": response}


@app.get("/paciente/{dni}/pdf")
def descargar_pdf(dni: str):
    file_path = f"tarjeta_{dni}.pdf"
    
    if os.path.exists(file_path):
        return FileResponse(
            path=file_path,
            media_type="application/pdf",
            filename=file_path
        )
    
    return {"error": "Archivo no encontrado"}
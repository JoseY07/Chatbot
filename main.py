# main.py
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import datetime

app = FastAPI(
    title="Chatbot PGN – API",
    description="API de referencia en Python para el Chatbot PGN (horarios, sedes y denuncias).",
    version="1.0.0"
)

# =========================
# Base de datos (SQLite)
# =========================
DATABASE_URL = "sqlite:///./pgn_chatbot.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class Denuncia(Base):
    __tablename__ = "denuncias"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(120), nullable=False)
    dpi = Column(String(30), nullable=True)
    telefono = Column(String(30), nullable=True)
    departamento = Column(String(60), nullable=True)
    tipo = Column(String(80), nullable=False)  # violencia, maltrato, etc.
    descripcion = Column(Text, nullable=False)
    fecha = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

# =========================
# Modelos (Pydantic)
# =========================
class RespuestaSimple(BaseModel):
    status: str = "ok"
    respuesta: str

class DenunciaIn(BaseModel):
    nombre: str = Field(..., description="Nombre del ciudadano")
    dpi: Optional[str] = Field(None, description="Documento de identificación (opcional)")
    telefono: Optional[str] = Field(None, description="Teléfono de contacto (opcional)")
    departamento: Optional[str] = Field(None, description="Departamento donde ocurrió el hecho")
    tipo: str = Field(..., description="Tipo de denuncia (e.g., violencia, maltrato, omisión de deberes)")
    descripcion: str = Field(..., description="Descripción preliminar de los hechos")

class DenunciaOut(BaseModel):
    status: str
    id: int
    mensaje: str

class Sede(BaseModel):
    departamento: str
    nombre_sede: str
    direccion: str
    telefono: Optional[str] = None
    horario: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None

class SedesResponse(BaseModel):
    status: str = "ok"
    sedes: List[Sede]

class ChatIn(BaseModel):
    mensaje: str

class ChatOut(BaseModel):
    status: str = "ok"
    intent_detectado: str
    respuesta: str

# =========================
# Datos en memoria (sedes)
# =========================
SEDES = [
    {
        "departamento": "Guatemala",
        "nombre_sede": "Sede Central PGN",
        "direccion": "Zona 1, Ciudad de Guatemala",
        "telefono": "1234-5678",
        "horario": "Lunes a viernes de 8:00 a 16:00",
        "lat": 14.6349, "lng": -90.5069
    },
    {
        "departamento": "Quetzaltenango",
        "nombre_sede": "Sede PGN Quetzaltenango",
        "direccion": "Zona 3, Quetzaltenango",
        "telefono": "7766-1122",
        "horario": "Lunes a viernes de 8:00 a 16:00",
        "lat": 14.8347, "lng": -91.5180
    },
    {
        "departamento": "Huehuetenango",
        "nombre_sede": "Sede PGN Huehuetenango",
        "direccion": "Zona 1, Huehuetenango",
        "telefono": "7765-0099",
        "horario": "Lunes a viernes de 8:00 a 16:00",
        "lat": 15.3190, "lng": -91.4700
    },
]

# =========================
# Helpers
# =========================
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

HORARIO_OFICIAL = "La PGN atiende de lunes a viernes de 8:00 a 16:00 horas."

def detectar_intent(mensaje: str) -> str:
    """
    Detección simple de 'intents' por palabras clave (demo).
    En producción, reemplazar por un NLU (spaCy/transformers/Rasa).
    """
    msg = mensaje.lower()

    # Horarios
    if any(k in msg for k in ["horario", "horarios", "atención", "atienden", "abren", "abierto", "cierra"]):
        return "consulta_horarios"

    # Sedes / ubicaciones
    if any(k in msg for k in ["sede", "sedes", "ubicación", "direccion", "dirección", "departamento", "mapa", "dónde"]):
        return "ubicacion_sedes"

    # Denuncia preliminar
    if any(k in msg for k in ["denuncia", "denunciar", "maltrato", "violencia", "abuso", "reportar", "presentar"]):
        return "denuncia_preliminar"

    return "desconocido"

# =========================
# Endpoints
# =========================

@app.get("/api/horarios", response_model=RespuestaSimple)
def obtener_horarios():
    """
    Flujo 1: Consulta de horarios de atención.
    """
    return {"status": "ok", "respuesta": HORARIO_OFICIAL}


@app.get("/api/sedes", response_model=SedesResponse)
def obtener_sedes(departamento: Optional[str] = Query(None, description="Filtra por nombre de departamento")):
    """
    Flujo 2: Ubicación de sedes departamentales.
    - /api/sedes              -> lista todas las sedes
    - /api/sedes?departamento=Guatemala -> filtra por departamento
    """
    if departamento:
        filtradas = [Sede(**s) for s in SEDES if s["departamento"].lower() == departamento.lower()]
    else:
        filtradas = [Sede(**s) for s in SEDES]

    return {"status": "ok", "sedes": filtradas}


@app.post("/api/denuncias", response_model=DenunciaOut)
def crear_denuncia(payload: DenunciaIn):
    """
    Flujo 3: Presentación de una denuncia preliminar.
    Guarda registro en SQLite.
    """
    db = next(get_db())
    registro = Denuncia(
        nombre=payload.nombre,
        dpi=payload.dpi,
        telefono=payload.telefono,
        departamento=payload.departamento,
        tipo=payload.tipo,
        descripcion=payload.descripcion
    )
    db.add(registro)
    db.commit()
    db.refresh(registro)

    return {
        "status": "ok",
        "id": registro.id,
        "mensaje": (
            "Su denuncia preliminar fue registrada. "
            "Un operador de la PGN revisará la información y podría contactarle para ampliar detalles."
        )
    }


@app.post("/api/chat", response_model=ChatOut)
def chat_router(entrada: ChatIn):
    """
    Endpoint de 'chat' (demo) que detecta intents y responde usando los flujos.
    """
    intent = detectar_intent(entrada.mensaje)

    if intent == "consulta_horarios":
        return {
            "status": "ok",
            "intent_detectado": intent,
            "respuesta": HORARIO_OFICIAL
        }

    if intent == "ubicacion_sedes":
        # Sugerimos al usuario cómo filtrar por departamento
        hint = "Puedes pedir: 'Sedes en Guatemala', 'Ubicación sedes Quetzaltenango', etc."
        return {
            "status": "ok",
            "intent_detectado": intent,
            "respuesta": f"Tengo {len(SEDES)} sedes registradas. {hint} También puedes usar /api/sedes?departamento=Guatemala"
        }

    if intent == "denuncia_preliminar":
        ejemplo = {
            "nombre": "Juan Pérez",
            "dpi": "1234567890101",
            "telefono": "5555-5555",
            "departamento": "Guatemala",
            "tipo": "violencia",
            "descripcion": "Descripción breve de los hechos..."
        }
        return {
            "status": "ok",
            "intent_detectado": intent,
            "respuesta": (
                "Para presentar una denuncia preliminar envía un POST a /api/denuncias con un JSON similar a este ejemplo: "
                f"{ejemplo}"
            )
        }

    # Intent desconocido
    return {
        "status": "ok",
        "intent_detectado": "desconocido",
        "respuesta": (
            "No pude reconocer tu solicitud. "
            "Puedo ayudarte con: horarios, ubicación de sedes y denuncias preliminares."
        )
    }

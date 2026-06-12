from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "banco.db"
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"

UNITS = [
    "Posto Centro",
    "Posto Bangue",
    "UBS Croatá",
    "Clínica Vitta Pacajus",
]

TIME_SLOTS = [
    "08:00",
    "08:30",
    "09:00",
    "09:30",
    "10:00",
    "10:30",
    "11:00",
    "13:30",
    "14:00",
    "14:30",
    "15:00",
    "15:30",
    "16:00",
    "16:30",
]

SPECIALTIES = {
    "Clínico Geral": {
        "keywords": ["clinico", "clinico geral", "febre", "mal estar", "gripe", "checkup"],
        "doctors": [
            {"nome": "Dra. Marina Tavares", "unidades": ["Posto Centro", "UBS Croatá"]},
            {"nome": "Dr. Lucas Menezes", "unidades": ["Posto Bangue", "Clínica Vitta Pacajus"]},
        ],
    },
    "Cardiologista": {
        "keywords": ["cardiologista", "cardio", "coracao", "peito", "pressao", "palpitacao"],
        "doctors": [
            {"nome": "Dr. Rafael Vieira", "unidades": ["Posto Centro", "Clínica Vitta Pacajus"]},
            {"nome": "Dra. Helena Costa", "unidades": ["Posto Bangue"]},
        ],
    },
    "Ortopedista": {
        "keywords": ["ortopedista", "costas", "coluna", "joelho", "ombro", "fratura"],
        "doctors": [
            {"nome": "Dr. Caio Sampaio", "unidades": ["Posto Bangue", "Clínica Vitta Pacajus"]},
            {"nome": "Dra. Ana Beatriz Leite", "unidades": ["Posto Centro"]},
        ],
    },
    "Pediatra": {
        "keywords": ["pediatra", "crianca", "bebe", "filho", "filha", "infantil"],
        "doctors": [
            {"nome": "Dra. Fernanda Matos", "unidades": ["Posto Centro", "UBS Croatá"]},
            {"nome": "Dr. Daniel Lima", "unidades": ["Clínica Vitta Pacajus"]},
        ],
    },
    "Dermatologista": {
        "keywords": ["dermatologista", "pele", "alergia", "mancha", "coceira"],
        "doctors": [
            {"nome": "Dra. Elisa Nogueira", "unidades": ["Clínica Vitta Pacajus", "Posto Centro"]},
        ],
    },
    "Ginecologista": {
        "keywords": ["ginecologista", "gineco", "gravidez", "mulher", "preventivo"],
        "doctors": [
            {"nome": "Dra. Juliana Farias", "unidades": ["Posto Bangue", "Clínica Vitta Pacajus"]},
        ],
    },
}

SYMPTOM_SPECIALTY = {
    "dor nas costas": "Ortopedista",
    "costas": "Ortopedista",
    "coluna": "Ortopedista",
    "dor no peito": "Cardiologista",
    "coracao": "Cardiologista",
    "pressao alta": "Cardiologista",
    "meu filho": "Pediatra",
    "minha filha": "Pediatra",
    "crianca": "Pediatra",
    "bebe": "Pediatra",
    "pele": "Dermatologista",
    "alergia": "Dermatologista",
    "febre": "Clínico Geral",
}

CHAT_QUICK_REPLIES = [
    "Quero agendar uma consulta",
    "Quais horários têm hoje?",
    "Quero cancelar minha consulta",
    "Estou com dor nas costas",
]


app = Flask(__name__)
app.config["SECRET_KEY"] = "vitta-seguro-2026"


def normalize_text(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFD", value.lower())
        if unicodedata.category(char) != "Mn"
    )


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(DATABASE_PATH)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        g.db = connection
    return g.db


@app.teardown_appcontext
def close_db(_error=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    db = sqlite3.connect(DATABASE_PATH)
    db.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    db.commit()
    db.close()


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if "usuario_id" not in session:
            flash("Faça login para continuar.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


def current_user() -> sqlite3.Row | None:
    user_id = session.get("usuario_id")
    if not user_id:
        return None
    return get_db().execute("SELECT id, nome, email FROM usuarios WHERE id = ?", (user_id,)).fetchone()


def parse_iso_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def format_date_br(value: str) -> str:
    return parse_iso_date(value).strftime("%d/%m/%Y")


def display_status(row: sqlite3.Row | dict) -> str:
    status = row["status"] if isinstance(row, sqlite3.Row) else row["status"]
    if status == "cancelada":
        return "Cancelada"
    consulta_date = row["data"] if isinstance(row, sqlite3.Row) else row["data"]
    if parse_iso_date(consulta_date) < date.today():
        return "Concluída"
    if status == "reagendada":
        return "Reagendada"
    return "Agendada"


def serialize_consulta(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "especialidade": row["especialidade"],
        "medico": row["medico"],
        "unidade": row["unidade"],
        "data": row["data"],
        "data_br": format_date_br(row["data"]),
        "horario": row["horario"],
        "status": row["status"],
        "status_label": display_status(row),
    }


def get_future_active_consultas(user_id: int) -> list[sqlite3.Row]:
    return get_db().execute(
        """
        SELECT *
        FROM consultas
        WHERE usuario_id = ?
          AND status IN ('agendada', 'reagendada')
          AND date(data) >= date('now')
        ORDER BY data, horario
        """,
        (user_id,),
    ).fetchall()


def detect_specialty(message: str) -> str | None:
    normalized = normalize_text(message)
    for specialty, config in SPECIALTIES.items():
        if any(keyword in normalized for keyword in config["keywords"]):
            return specialty
    for keyword, specialty in SYMPTOM_SPECIALTY.items():
        if keyword in normalized:
            return specialty
    return None


def detect_unit(message: str) -> str | None:
    normalized = normalize_text(message)
    for unit in UNITS:
        if normalize_text(unit) in normalized:
            return unit
    aliases = {
        "centro": "Posto Centro",
        "bangue": "Posto Bangue",
        "croata": "UBS Croatá",
        "pacajus": "Clínica Vitta Pacajus",
        "clinica": "Clínica Vitta Pacajus",
    }
    for keyword, unit in aliases.items():
        if keyword in normalized:
            return unit
    return None


def extract_date_from_text(message: str) -> str | None:
    normalized = normalize_text(message)
    if "hoje" in normalized:
        return date.today().isoformat()
    if "amanha" in normalized:
        return (date.today() + timedelta(days=1)).isoformat()

    match = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", message)
    if not match:
        return None

    day, month, year = map(int, match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def extract_time_from_text(message: str) -> str | None:
    match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", message)
    if not match:
        return None
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def extract_consulta_id(message: str) -> int | None:
    match = re.search(r"(?:consulta|id|#)\s*(\d+)", normalize_text(message))
    if match:
        return int(match.group(1))
    only_number = re.fullmatch(r"\s*(\d+)\s*", message)
    return int(only_number.group(1)) if only_number else None


def get_candidate_doctors(especialidade: str, unidade: str) -> list[str]:
    doctors = SPECIALTIES.get(especialidade, {}).get("doctors", [])
    filtered = [doctor["nome"] for doctor in doctors if unidade in doctor["unidades"]]
    return filtered or [doctor["nome"] for doctor in doctors]


def get_available_slots(especialidade: str, unidade: str, data_consulta: str, exclude_consulta_id: int | None = None) -> list[str]:
    doctors = get_candidate_doctors(especialidade, unidade)
    if not doctors:
        return []

    db = get_db()
    occupied_by_slot: dict[str, set[str]] = {slot: set() for slot in TIME_SLOTS}

    placeholders = ",".join("?" for _ in doctors)
    params: list = [data_consulta, *doctors]
    query = f"""
        SELECT medico, horario
        FROM consultas
        WHERE data = ?
          AND medico IN ({placeholders})
          AND status IN ('agendada', 'reagendada')
    """

    if exclude_consulta_id:
        query += " AND id != ?"
        params.append(exclude_consulta_id)

    for row in db.execute(query, params).fetchall():
        occupied_by_slot[row["horario"]].add(row["medico"])

    return [slot for slot in TIME_SLOTS if len(occupied_by_slot[slot]) < len(doctors)]


def choose_doctor(especialidade: str, unidade: str, data_consulta: str, horario: str, exclude_consulta_id: int | None = None) -> str | None:
    doctors = get_candidate_doctors(especialidade, unidade)
    db = get_db()
    for doctor in doctors:
        row = db.execute(
            """
            SELECT id
            FROM consultas
            WHERE medico = ?
              AND data = ?
              AND horario = ?
              AND status IN ('agendada', 'reagendada')
              AND (? IS NULL OR id != ?)
            """,
            (doctor, data_consulta, horario, exclude_consulta_id, exclude_consulta_id),
        ).fetchone()
        if row is None:
            return doctor
    return None


def validate_consulta_payload(data: dict) -> tuple[bool, str]:
    required_fields = ["especialidade", "unidade", "data", "horario"]
    if any(not data.get(field) for field in required_fields):
        return False, "Preencha especialidade, unidade, data e horário."

    if data["especialidade"] not in SPECIALTIES:
        return False, "Selecione uma especialidade válida."

    if data["unidade"] not in UNITS:
        return False, "Selecione uma unidade válida."

    try:
        consulta_date = parse_iso_date(data["data"])
    except ValueError:
        return False, "A data informada é inválida."

    if consulta_date < date.today():
        return False, "Não é possível agendar consultas em datas passadas."

    if data["horario"] not in TIME_SLOTS:
        return False, "Escolha um horário disponível na lista."

    return True, ""


def create_consulta(user_id: int, payload: dict) -> tuple[bool, str, dict | None]:
    ok, message = validate_consulta_payload(payload)
    if not ok:
        return False, message, None

    db = get_db()
    duplicate = db.execute(
        """
        SELECT id
        FROM consultas
        WHERE usuario_id = ?
          AND especialidade = ?
          AND data = ?
          AND horario = ?
          AND status IN ('agendada', 'reagendada')
        """,
        (user_id, payload["especialidade"], payload["data"], payload["horario"]),
    ).fetchone()
    if duplicate:
        return False, "Você já possui uma consulta ativa nesse mesmo horário.", None

    available_slots = get_available_slots(payload["especialidade"], payload["unidade"], payload["data"])
    if payload["horario"] not in available_slots:
        return False, "Esse horário já foi ocupado. Escolha outro horário disponível.", None

    doctor = choose_doctor(payload["especialidade"], payload["unidade"], payload["data"], payload["horario"])
    if not doctor:
        return False, "Não encontramos médico disponível nesse horário. Tente outro horário.", None

    cursor = db.execute(
        """
        INSERT INTO consultas (usuario_id, especialidade, medico, unidade, data, horario, status)
        VALUES (?, ?, ?, ?, ?, ?, 'agendada')
        """,
        (
            user_id,
            payload["especialidade"],
            doctor,
            payload["unidade"],
            payload["data"],
            payload["horario"],
        ),
    )
    db.commit()

    row = db.execute("SELECT * FROM consultas WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return True, "Consulta agendada com sucesso.", serialize_consulta(row)


def cancel_consulta(user_id: int, consulta_id: int) -> tuple[bool, str]:
    db = get_db()
    row = db.execute(
        """
        SELECT id
        FROM consultas
        WHERE id = ? AND usuario_id = ?
        """,
        (consulta_id, user_id),
    ).fetchone()
    if row is None:
        return False, "Consulta não encontrada."

    db.execute("UPDATE consultas SET status = 'cancelada' WHERE id = ?", (consulta_id,))
    db.commit()
    return True, "Consulta cancelada com sucesso."


def reschedule_consulta(user_id: int, consulta_id: int, payload: dict) -> tuple[bool, str, dict | None]:
    ok, message = validate_consulta_payload(payload)
    if not ok:
        return False, message, None

    db = get_db()
    current = db.execute(
        "SELECT * FROM consultas WHERE id = ? AND usuario_id = ?",
        (consulta_id, user_id),
    ).fetchone()
    if current is None:
        return False, "Consulta não encontrada para reagendamento.", None

    available_slots = get_available_slots(payload["especialidade"], payload["unidade"], payload["data"], consulta_id)
    if payload["horario"] not in available_slots:
        return False, "Esse novo horário já foi reservado por outro paciente.", None

    doctor = choose_doctor(
        payload["especialidade"],
        payload["unidade"],
        payload["data"],
        payload["horario"],
        consulta_id,
    )
    if not doctor:
        return False, "Nenhum médico ficou livre nesse horário. Escolha outro horário.", None

    db.execute(
        """
        UPDATE consultas
        SET especialidade = ?, medico = ?, unidade = ?, data = ?, horario = ?, status = 'reagendada'
        WHERE id = ?
        """,
        (
            payload["especialidade"],
            doctor,
            payload["unidade"],
            payload["data"],
            payload["horario"],
            consulta_id,
        ),
    )
    db.commit()
    updated = db.execute("SELECT * FROM consultas WHERE id = ?", (consulta_id,)).fetchone()
    return True, "Consulta reagendada com sucesso.", serialize_consulta(updated)


def get_dashboard_data(user_id: int) -> dict:
    db = get_db()
    rows = db.execute(
        """
        SELECT *
        FROM consultas
        WHERE usuario_id = ?
        ORDER BY data, horario
        """,
        (user_id,),
    ).fetchall()

    agendadas = 0
    canceladas = 0
    concluidas = 0
    next_consulta = None

    for row in rows:
        status_label = display_status(row)
        if status_label in {"Agendada", "Reagendada"}:
            agendadas += 1
            if next_consulta is None and parse_iso_date(row["data"]) >= date.today():
                next_consulta = row
        elif status_label == "Cancelada":
            canceladas += 1
        else:
            concluidas += 1

    specialty_rows = db.execute(
        """
        SELECT especialidade, COUNT(*) AS total
        FROM consultas
        WHERE usuario_id = ? AND status != 'cancelada'
        GROUP BY especialidade
        ORDER BY total DESC
        """,
        (user_id,),
    ).fetchall()

    monthly_rows = db.execute(
        """
        SELECT substr(data, 1, 7) AS mes, COUNT(*) AS total
        FROM consultas
        WHERE usuario_id = ? AND status != 'cancelada'
        GROUP BY substr(data, 1, 7)
        ORDER BY mes
        """,
        (user_id,),
    ).fetchall()

    return {
        "cards": {
            "agendadas": agendadas,
            "concluidas": concluidas,
            "canceladas": canceladas,
            "proxima_consulta": (
                {
                    "especialidade": next_consulta["especialidade"],
                    "medico": next_consulta["medico"],
                    "data_br": format_date_br(next_consulta["data"]),
                    "horario": next_consulta["horario"],
                }
                if next_consulta
                else None
            ),
        },
        "charts": {
            "especialidades": {
                "labels": [row["especialidade"] for row in specialty_rows],
                "values": [row["total"] for row in specialty_rows],
            },
            "meses": {
                "labels": [datetime.strptime(row["mes"], "%Y-%m").strftime("%m/%Y") for row in monthly_rows],
                "values": [row["total"] for row in monthly_rows],
            },
        },
    }


def get_chat_state() -> dict:
    if "chat_state" not in session:
        session["chat_state"] = {
            "intent": None,
            "especialidade": None,
            "unidade": None,
            "data": None,
            "horario": None,
            "consulta_id": None,
        }
    return session["chat_state"]


def reset_chat_state() -> None:
    session["chat_state"] = {
        "intent": None,
        "especialidade": None,
        "unidade": None,
        "data": None,
        "horario": None,
        "consulta_id": None,
    }
    session.modified = True


def detect_intent(message: str, state: dict) -> str | None:
    normalized = normalize_text(message)
    if any(keyword in normalized for keyword in ["cancelar", "desmarcar"]):
        return "cancelar"
    if any(keyword in normalized for keyword in ["reagendar", "remarcar", "trocar horario"]):
        return "reagendar"
    if any(keyword in normalized for keyword in ["horario", "horarios", "disponivel", "disponiveis"]):
        return "horarios"
    if any(keyword in normalized for keyword in ["agendar", "consulta", "marcar"]):
        return "agendar"
    if normalized in {"sim", "quero", "vamos", "pode ser"}:
        return state.get("intent") or "agendar"
    return state.get("intent")


def format_consultas_for_chat(rows: list[sqlite3.Row]) -> str:
    return "\n".join(
        f"• Consulta #{row['id']} - {row['especialidade']} em {format_date_br(row['data'])} às {row['horario']}"
        for row in rows
    )


def handle_chat(user_id: int, message: str) -> str:
    normalized = normalize_text(message)
    if normalized in {"limpar", "reiniciar", "resetar", "novo atendimento"}:
        reset_chat_state()
        return "Pronto. Zerei nossa conversa e podemos começar de novo."

    state = get_chat_state()
    state["intent"] = detect_intent(message, state)

    specialty = detect_specialty(message)
    if specialty:
        state["especialidade"] = specialty

    unit = detect_unit(message)
    if unit:
        state["unidade"] = unit

    consultation_date = extract_date_from_text(message)
    if consultation_date:
        state["data"] = consultation_date

    consultation_time = extract_time_from_text(message)
    if consultation_time:
        state["horario"] = consultation_time

    consultation_id = extract_consulta_id(message)
    if consultation_id:
        state["consulta_id"] = consultation_id

    session["chat_state"] = state
    session.modified = True

    if any(keyword in normalized for keyword in ["oi", "ola", "olá", "bom dia", "boa tarde", "boa noite"]):
        return "Olá! Sou a Vitta IA. Posso agendar, cancelar, reagendar consultas e consultar horários disponíveis para você."

    if state["especialidade"] and not any(keyword in normalized for keyword in ["agendar", "marcar"]) and specialty in {"Cardiologista", "Ortopedista", "Pediatra"}:
        prompts = {
            "Cardiologista": "Claro! Vamos marcar sua consulta com cardiologista. Qual unidade você prefere?",
            "Ortopedista": "Recomendo um ortopedista. Deseja agendar? Se quiser, me diga a unidade ou a data.",
            "Pediatra": "Posso marcar uma consulta com pediatra. Informe a unidade ou a data desejada.",
        }
        if state["intent"] is None:
            state["intent"] = "agendar"
            session["chat_state"] = state
        if specialty in prompts:
            return prompts[specialty]

    if state["intent"] in {"horarios", "agendar"}:
        if not state["especialidade"]:
            return "Posso ajudar com clínico geral, cardiologista, ortopedista, pediatra, dermatologista e ginecologista. Qual especialidade você deseja?"
        if not state["unidade"]:
            return f"Perfeito. Para {state['especialidade']}, escolha uma unidade: {', '.join(UNITS)}."
        if not state["data"]:
            return "Qual data você deseja? Pode me responder no formato dd/mm/aaaa."

        available_slots = get_available_slots(state["especialidade"], state["unidade"], state["data"])
        if not available_slots:
            return "Não encontrei horários livres nessa data. Quer que eu procure no próximo dia útil?"

        if state["intent"] == "horarios" and not state["horario"]:
            return f"Os horários disponíveis para {state['especialidade']} em {format_date_br(state['data'])} são: {', '.join(available_slots[:8])}."

        if not state["horario"]:
            return f"Tenho estes horários livres em {format_date_br(state['data'])}: {', '.join(available_slots[:8])}. Qual você prefere?"

        success, response_message, consulta = create_consulta(user_id, state)
        if success and consulta:
            reset_chat_state()
            return (
                f"Consulta confirmada. {consulta['especialidade']} com {consulta['medico']} "
                f"em {consulta['data_br']} às {consulta['horario']} na unidade {consulta['unidade']}."
            )
        return response_message

    if state["intent"] == "cancelar":
        active_rows = get_future_active_consultas(user_id)
        if not active_rows:
            reset_chat_state()
            return "Você não possui consultas futuras para cancelar."

        if not state["consulta_id"]:
            if len(active_rows) == 1:
                state["consulta_id"] = active_rows[0]["id"]
                session["chat_state"] = state
            else:
                return (
                    "Me diga o número da consulta que deseja cancelar:\n"
                    f"{format_consultas_for_chat(active_rows)}"
                )

        success, response_message = cancel_consulta(user_id, int(state["consulta_id"]))
        if success:
            reset_chat_state()
        return response_message

    if state["intent"] == "reagendar":
        active_rows = get_future_active_consultas(user_id)
        if not active_rows:
            reset_chat_state()
            return "Você não possui consultas futuras para reagendar."

        if not state["consulta_id"]:
            if len(active_rows) == 1:
                selected = active_rows[0]
                state["consulta_id"] = selected["id"]
                state["especialidade"] = selected["especialidade"]
                state["unidade"] = selected["unidade"]
                session["chat_state"] = state
            else:
                return (
                    "Qual consulta você quer remarcar? Me envie o número dela.\n"
                    f"{format_consultas_for_chat(active_rows)}"
                )

        selected = get_db().execute(
            "SELECT * FROM consultas WHERE id = ? AND usuario_id = ?",
            (state["consulta_id"], user_id),
        ).fetchone()
        if selected is None:
            reset_chat_state()
            return "Não encontrei essa consulta para reagendamento."

        state["especialidade"] = state["especialidade"] or selected["especialidade"]
        state["unidade"] = state["unidade"] or selected["unidade"]
        session["chat_state"] = state

        if not state["data"]:
            return "Certo. Qual é a nova data? Pode enviar no formato dd/mm/aaaa."

        available_slots = get_available_slots(
            state["especialidade"],
            state["unidade"],
            state["data"],
            int(state["consulta_id"]),
        )
        if not available_slots:
            return "Essa data não tem horários livres. Quer tentar outro dia?"

        if not state["horario"]:
            return f"Para {format_date_br(state['data'])}, encontrei estes horários: {', '.join(available_slots[:8])}. Qual deseja?"

        success, response_message, consulta = reschedule_consulta(user_id, int(state["consulta_id"]), state)
        if success and consulta:
            reset_chat_state()
            return (
                f"Consulta reagendada para {consulta['data_br']} às {consulta['horario']} "
                f"com {consulta['medico']}."
            )
        return response_message

    if any(keyword in normalized for keyword in ["exame", "documento", "sus", "rg", "cpf"]):
        return "No dia da consulta, leve RG ou CPF, cartão do SUS, comprovante de residência e exames anteriores, se houver."

    return "Posso ajudar a agendar, reagendar, cancelar consultas e verificar horários disponíveis. O que você precisa agora?"


@app.route("/")
def login():
    if session.get("usuario_id"):
        return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/cadastro")
def cadastro():
    if session.get("usuario_id"):
        return redirect(url_for("dashboard"))
    return render_template("cadastro.html")


@app.post("/criar_conta")
def criar_conta():
    nome = request.form.get("nome", "").strip()
    email = request.form.get("email", "").strip().lower()
    senha = request.form.get("senha", "").strip()

    if not nome or not email or not senha:
        flash("Preencha nome, e-mail e senha para criar sua conta.", "error")
        return redirect(url_for("cadastro"))

    db = get_db()
    existing_user = db.execute("SELECT id FROM usuarios WHERE email = ?", (email,)).fetchone()
    if existing_user:
        flash("Esse e-mail já está cadastrado. Faça login ou use outro endereço.", "error")
        return redirect(url_for("cadastro"))

    db.execute(
        "INSERT INTO usuarios (nome, email, senha) VALUES (?, ?, ?)",
        (nome, email, generate_password_hash(senha)),
    )
    db.commit()
    flash("Conta criada com sucesso. Agora faça seu login.", "success")
    return redirect(url_for("login"))


@app.post("/entrar")
def entrar():
    email = request.form.get("email", "").strip().lower()
    senha = request.form.get("senha", "").strip()
    user = get_db().execute("SELECT * FROM usuarios WHERE email = ?", (email,)).fetchone()

    if user is None or not check_password_hash(user["senha"], senha):
        flash("E-mail ou senha inválidos. Tente novamente.", "error")
        return redirect(url_for("login"))

    session["usuario_id"] = user["id"]
    session["usuario_nome"] = user["nome"]
    reset_chat_state()
    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Sessão encerrada com sucesso.", "success")
    return redirect(url_for("login"))


@app.route("/home")
@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    return render_template(
        "index.html",
        usuario=user,
        units=UNITS,
        specialties=list(SPECIALTIES.keys()),
        quick_replies=CHAT_QUICK_REPLIES,
        min_date=date.today().isoformat(),
    )


@app.route("/consultas")
@login_required
def consultas_page():
    return redirect(url_for("dashboard", _anchor="consultas"))


@app.get("/api/dashboard")
@login_required
def api_dashboard():
    return jsonify(get_dashboard_data(session["usuario_id"]))


@app.get("/api/consultas")
@login_required
def api_consultas():
    rows = get_db().execute(
        """
        SELECT *
        FROM consultas
        WHERE usuario_id = ?
        ORDER BY data DESC, horario DESC
        """,
        (session["usuario_id"],),
    ).fetchall()
    return jsonify([serialize_consulta(row) for row in rows])


@app.get("/api/horarios-disponiveis")
@login_required
def api_horarios_disponiveis():
    especialidade = request.args.get("especialidade", "")
    unidade = request.args.get("unidade", "")
    data_consulta = request.args.get("data", "")

    ok, message = validate_consulta_payload(
        {
            "especialidade": especialidade,
            "unidade": unidade,
            "data": data_consulta,
            "horario": TIME_SLOTS[0],
        }
    )
    if not ok and "horário" not in message.lower():
        return jsonify({"horarios": [], "mensagem": message}), 400

    horarios = get_available_slots(especialidade, unidade, data_consulta)
    return jsonify({"horarios": horarios})


@app.post("/api/consultas")
@login_required
def api_agendar_consulta():
    payload = request.get_json(silent=True) or request.form.to_dict()
    success, message, consulta = create_consulta(session["usuario_id"], payload)
    status_code = 201 if success else 400
    return jsonify({"success": success, "mensagem": message, "consulta": consulta}), status_code


@app.post("/api/consultas/<int:consulta_id>/cancelar")
@login_required
def api_cancelar_consulta(consulta_id: int):
    success, message = cancel_consulta(session["usuario_id"], consulta_id)
    return jsonify({"success": success, "mensagem": message}), 200 if success else 404


@app.post("/api/consultas/<int:consulta_id>/reagendar")
@login_required
def api_reagendar_consulta(consulta_id: int):
    payload = request.get_json(silent=True) or request.form.to_dict()
    success, message, consulta = reschedule_consulta(session["usuario_id"], consulta_id, payload)
    return jsonify({"success": success, "mensagem": message, "consulta": consulta}), 200 if success else 400


@app.post("/api/chat")
@login_required
def api_chat():
    payload = request.get_json(silent=True) or {}
    message = payload.get("mensagem", "").strip()
    if not message:
        return jsonify({"resposta": "Digite uma mensagem para eu poder ajudar.", "quick_replies": CHAT_QUICK_REPLIES}), 400

    resposta = handle_chat(session["usuario_id"], message)
    return jsonify({"resposta": resposta, "quick_replies": CHAT_QUICK_REPLIES})


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(debug=False)

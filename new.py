import calendar
import csv
import email
import hashlib
import hmac
import imaplib
import io
import json
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, time, timedelta
from email.header import decode_header
from urllib import error, request

import streamlit as st
import streamlit.components.v1 as components

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None
    RealDictCursor = None

# --------------------------------
# GRUNDEINSTELLUNGEN
# --------------------------------

st.set_page_config(
    page_title="Goebel Planner",
    page_icon="📋",
    layout="wide"
)

DB_NAME = "followup.db"

SPRACHEN = ["DE", "EN"]

SEITEN = [
    "Dashboard",
    "Kalender",
    "Vorgänge",
    "Auswertung",
    "Neuer Vorgang",
    "Team",
    "Einstellungen"
]

THEME_MODI = ["system", "hell", "dunkel"]

VORLAUF_OPTIONEN = [0, 15, 30, 60, 120, 1440]

ROLLEN = ["chef", "mitarbeiter", "betrachter"]

PRIORITAETEN = [
    "Sehr wichtig",
    "Wichtig",
    "Weniger wichtig"
]

ARTEN = [
    "Kundenanfrage",
    "Angebot",
    "Auftrag",
    "Rückfrage",
    "Sonstiges"
]

STATI = [
    "Offen",
    "Warten auf Rückmeldung",
    "Erledigt"
]

FAELLIGKEITS_FILTER = [
    "Alle",
    "Offen",
    "Überfällig",
    "Heute fällig",
    "Bald fällig",
    "Erledigt"
]

SCHNELL_VORLAGEN = [
    {
        "id": "angebot",
        "label_de": "📄 Neues Angebot",
        "label_en": "📄 New Quote",
        "titel_de": "Angebot erstellen und nachfassen",
        "titel_en": "Create quote and follow up",
        "art": "Angebot",
        "prio": "Wichtig",
        "tage": 3,
        "notiz_de": "Standard-Wiedervorlage für Angebot.",
        "notiz_en": "Default follow-up for quote."
    },
    {
        "id": "anfrage",
        "label_de": "💬 Kundenanfrage",
        "label_en": "💬 Customer Inquiry",
        "titel_de": "Kundenanfrage bearbeiten",
        "titel_en": "Process customer inquiry",
        "art": "Kundenanfrage",
        "prio": "Sehr wichtig",
        "tage": 1,
        "notiz_de": "Rückmeldung an Kunden einplanen.",
        "notiz_en": "Plan response to customer."
    },
    {
        "id": "reklamation",
        "label_de": "⚠️ Reklamation",
        "label_en": "⚠️ Complaint",
        "titel_de": "Reklamation klären",
        "titel_en": "Resolve complaint",
        "art": "Rückfrage",
        "prio": "Sehr wichtig",
        "tage": 1,
        "notiz_de": "Prioritäre Klärung mit Kunde/Team.",
        "notiz_en": "Priority clarification with customer/team."
    }
]

WOCHENTAGE_KURZ_DE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
WOCHENTAGE_KURZ_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

MONATSNAMEN_DE = {
    1: "Januar", 2: "Februar", 3: "März", 4: "April",
    5: "Mai", 6: "Juni", 7: "Juli", 8: "August",
    9: "September", 10: "Oktober", 11: "November", 12: "Dezember"
}

MONATSNAMEN_EN = {
    1: "January", 2: "February", 3: "March", 4: "April",
    5: "May", 6: "June", 7: "July", 8: "August",
    9: "September", 10: "October", 11: "November", 12: "December"
}

PRIORITAET_SORTIERUNG = {
    "Sehr wichtig": 0,
    "Wichtig": 1,
    "Weniger wichtig": 2
}

# --------------------------------
# SPRACHE (DE / EN)
# --------------------------------

if "top_lang_select" not in st.session_state:
    st.session_state["top_lang_select"] = "DE"


def sprache_holen():
    wert = st.session_state.get("top_lang_select", "DE")
    return wert if wert in SPRACHEN else "DE"


def t(de_text, en_text):
    return en_text if sprache_holen() == "EN" else de_text


def seite_label(seite_key):
    mapping = {
        "Dashboard": t("Dashboard", "Dashboard"),
        "Kalender": t("Kalender", "Calendar"),
        "Vorgänge": t("Vorgänge", "Items"),
        "Auswertung": t("Auswertung", "Analytics"),
        "Neuer Vorgang": t("Neuer Vorgang", "New Item"),
        "Team": t("Team & Rollen", "Team & Roles"),
        "Einstellungen": t("Einstellungen", "Settings")
    }
    return mapping.get(seite_key, seite_key)


def theme_label(theme_key):
    mapping = {
        "system": t("System (Standard)", "System (Default)"),
        "hell": t("Hell", "Light"),
        "dunkel": t("Dunkel", "Dark")
    }
    return mapping.get(theme_key, theme_key)


def vorlauf_label(minuten):
    mapping = {
        0: t("Zum genauen Zeitpunkt", "At exact time"),
        15: t("15 Minuten vorher", "15 minutes before"),
        30: t("30 Minuten vorher", "30 minutes before"),
        60: t("1 Stunde vorher", "1 hour before"),
        120: t("2 Stunden vorher", "2 hours before"),
        1440: t("1 Tag vorher", "1 day before")
    }
    return mapping.get(int(minuten), f"{minuten} min")


def rollen_label(rolle_key):
    mapping = {
        "chef": t("Chef", "Owner / Lead"),
        "mitarbeiter": t("Mitarbeiter", "Member"),
        "betrachter": t("Betrachter", "Viewer")
    }
    return mapping.get((rolle_key or "").lower(), rolle_key or "mitarbeiter")


def prio_label(prio_key):
    mapping = {
        "Sehr wichtig": t("Sehr wichtig", "Very High"),
        "Wichtig": t("Wichtig", "Important"),
        "Weniger wichtig": t("Weniger wichtig", "Low")
    }
    return mapping.get(prio_key, prio_key)


def art_label(art_key):
    mapping = {
        "Kundenanfrage": t("Kundenanfrage", "Inquiry"),
        "Angebot": t("Angebot", "Quote"),
        "Auftrag": t("Auftrag", "Order"),
        "Rückfrage": t("Rückfrage", "Follow-up Question"),
        "Sonstiges": t("Sonstiges", "Other")
    }
    return mapping.get(art_key, art_key)


def status_label(status_key):
    mapping = {
        "Offen": t("Offen", "Open"),
        "Warten auf Rückmeldung": t("Warten auf Rückmeldung", "Waiting for Reply"),
        "Erledigt": t("Erledigt", "Done")
    }
    return mapping.get(status_key, status_key)


def faellig_label(faellig_key):
    mapping = {
        "Alle": t("Alle", "All"),
        "Offen": t("Offene Vorgänge", "Open Items"),
        "Überfällig": t("Überfällig", "Overdue"),
        "Heute fällig": t("Heute fällig", "Due Today"),
        "Bald fällig": t("Bald fällig", "Due Soon"),
        "Erledigt": t("Erledigt", "Done"),
        "Im Zeitplan": t("Im Zeitplan", "On Track")
    }
    return mapping.get(faellig_key, faellig_key)


def uhrzeit_normalisieren(uhrzeit_wert):
    if not uhrzeit_wert:
        return ""
    if isinstance(uhrzeit_wert, datetime):
        return uhrzeit_wert.strftime("%H:%M")
    if isinstance(uhrzeit_wert, time):
        return uhrzeit_wert.strftime("%H:%M")
    s = str(uhrzeit_wert).strip()
    if not s:
        return ""
    treffer = re.match(r"^(\d{1,2}):(\d{2})(?::\d{2})?$", s)
    if treffer:
        h, m = int(treffer.group(1)), int(treffer.group(2))
        if 0 <= h <= 23 and 0 <= m <= 59:
            return f"{h:02d}:{m:02d}"
    return ""


def uhrzeit_parsen(uhrzeit_wert, fallback=time(9, 0)):
    norm = uhrzeit_normalisieren(uhrzeit_wert)
    if not norm:
        return fallback
    h, m = map(int, norm.split(":"))
    return time(h, m)


def app_basis_url_erkennen(manuelle_url=""):
    sauber_manuell = (manuelle_url or "").strip().rstrip("/")
    if sauber_manuell:
        if not sauber_manuell.startswith(("http://", "https://")):
            sauber_manuell = "https://" + sauber_manuell
        return sauber_manuell

    env_url = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    if env_url:
        if not env_url.startswith(("http://", "https://")):
            env_url = "https://" + env_url
        return env_url

    try:
        headers = st.context.headers or {}
        host = (
            headers.get("X-Forwarded-Host")
            or headers.get("Host")
            or ""
        ).split(",")[0].strip()
        if host:
            proto = (
                headers.get("X-Forwarded-Proto")
                or headers.get("X-Scheme")
                or ("http" if "localhost" in host or host.startswith("127.0.0.1") else "https")
            ).split(",")[0].strip()
            return f"{proto}://{host}".rstrip("/")
    except Exception:
        pass

    return "http://localhost:8501"


def einladungs_url_bauen(code, manuelle_url=""):
    basis = app_basis_url_erkennen(manuelle_url)
    return f"{basis}/?einladung={code}"


def _popover_option_waehlen(val_key, pop_round_key, changed_key, neuer_wert):
    st.session_state[val_key] = neuer_wert
    st.session_state[changed_key] = True
    st.session_state[pop_round_key] = st.session_state.get(pop_round_key, 0) + 1


def auswahl_ohne_suche(label, optionen, aktueller_wert, key, format_func=str):
    if not optionen:
        return aktueller_wert

    val_key = f"_pop_val_{key}"
    pop_round_key = f"_pop_round_{key}"
    changed_key = f"_pop_changed_{key}"

    if pop_round_key not in st.session_state:
        st.session_state[pop_round_key] = 0

    if st.session_state.get(changed_key, False):
        st.session_state[changed_key] = False
    elif val_key not in st.session_state:
        st.session_state[val_key] = aktueller_wert if aktueller_wert in optionen else optionen[0]
    elif aktueller_wert in optionen and st.session_state[val_key] != aktueller_wert:
        st.session_state[val_key] = aktueller_wert

    gueltig = st.session_state[val_key] if st.session_state[val_key] in optionen else optionen[0]
    st.session_state[val_key] = gueltig

    anzeige = format_func(gueltig)
    button_text = f"{label}: {anzeige} ▾" if label else f"{anzeige} ▾"
    runde = st.session_state[pop_round_key]

    with st.popover(button_text, key=f"{key}_pop_{runde}", use_container_width=True):
        for idx, opt in enumerate(optionen):
            ist_aktiv = opt == gueltig
            st.button(
                format_func(opt),
                key=f"{key}_opt_{runde}_{idx}",
                type="primary" if ist_aktiv else "secondary",
                use_container_width=True,
                on_click=_popover_option_waehlen,
                args=(val_key, pop_round_key, changed_key, opt)
            )

    return st.session_state[val_key]


# --------------------------------
# DATENBANK (POSTGRESQL / SQLITE), TEAM, ROLLEN, EINLADUNGEN, EINSTELLUNGEN & HISTORIE
# --------------------------------

def _database_url():
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return url
    try:
        if "DATABASE_URL" in st.secrets:
            return str(st.secrets["DATABASE_URL"]).strip()
    except Exception:
        pass
    return ""


def ist_postgres():
    return bool(_database_url())


class DbVerbindung:
    def __init__(self, raw_conn, pg=False):
        self._conn = raw_conn
        self.pg = pg

    def _sql(self, query):
        return query.replace("?", "%s") if self.pg else query

    def execute(self, query, params=()):
        sql = self._sql(query)
        if self.pg:
            cur = self._conn.cursor(cursor_factory=RealDictCursor)
            cur.execute(sql, params)
            return cur
        return self._conn.execute(sql, params)

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def verbindung_holen():
    pg_url = _database_url()
    if pg_url:
        if psycopg2 is None:
            raise RuntimeError("psycopg2 ist nicht installiert. Bitte 'psycopg2-binary' in requirements.txt ergänzen.")
        conn = psycopg2.connect(pg_url)
        return DbVerbindung(conn, pg=True)
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return DbVerbindung(conn, pg=False)


def zeitstempel_jetzt():
    return datetime.now().strftime("%d.%m.%Y %H:%M")


def passwort_hashen(passwort, salt_hex=None):
    if not salt_hex:
        salt_hex = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        passwort.encode("utf-8"),
        bytes.fromhex(salt_hex),
        120_000
    )
    return salt_hex, dk.hex()


def passwort_pruefen(passwort, salt_hex, hash_hex):
    _, berechneter_hash = passwort_hashen(passwort, salt_hex)
    return hmac.compare_digest(berechneter_hash, hash_hex)


def aktueller_benutzer():
    return st.session_state.get("aktiver_benutzer")


def aktueller_benutzer_id():
    user = aktueller_benutzer()
    return user["id"] if user else None


def aktuelles_team_id():
    user = aktueller_benutzer()
    return user.get("team_id") if user else None


def aktuelle_rolle():
    user = aktueller_benutzer()
    rolle = (user.get("rolle") or "mitarbeiter").lower() if user else "betrachter"
    return rolle if rolle in ROLLEN else "mitarbeiter"


def ist_chef():
    return aktuelle_rolle() == "chef"


def darf_bearbeiten():
    return aktuelle_rolle() in ("chef", "mitarbeiter")


def darf_loeschen():
    return aktuelle_rolle() == "chef"


def benutzer_einstellungen_laden(benutzer_id_wert):
    standard = {
        "theme_mode": "system",
        "notif_enabled": True,
        "notif_lead_minutes": 60,
        "notif_browser": False
    }
    if not benutzer_id_wert:
        return standard
    conn = verbindung_holen()
    zeile = conn.execute("""
        SELECT theme_mode, notif_enabled, notif_lead_minutes, notif_browser
        FROM benutzer
        WHERE id = ?
    """, (int(benutzer_id_wert),)).fetchone()
    conn.close()
    if not zeile:
        return standard

    theme_val = (zeile["theme_mode"] or "system").lower()
    if theme_val not in THEME_MODI:
        theme_val = "system"

    lead_val = int(zeile["notif_lead_minutes"] if zeile["notif_lead_minutes"] is not None else 60)
    if lead_val not in VORLAUF_OPTIONEN:
        lead_val = 60

    return {
        "theme_mode": theme_val,
        "notif_enabled": bool(zeile["notif_enabled"] if zeile["notif_enabled"] is not None else 1),
        "notif_lead_minutes": lead_val,
        "notif_browser": bool(zeile["notif_browser"] if zeile["notif_browser"] is not None else 0)
    }


def benutzer_einstellungen_speichern(benutzer_id_wert, theme_mode, notif_enabled, notif_lead_minutes, notif_browser):
    if not benutzer_id_wert:
        return False
    theme_sauber = theme_mode if theme_mode in THEME_MODI else "system"
    lead_sauber = int(notif_lead_minutes) if int(notif_lead_minutes) in VORLAUF_OPTIONEN else 60

    conn = verbindung_holen()
    cur = conn.execute("""
        UPDATE benutzer
        SET theme_mode = ?, notif_enabled = ?, notif_lead_minutes = ?, notif_browser = ?
        WHERE id = ?
    """, (
        theme_sauber,
        1 if notif_enabled else 0,
        lead_sauber,
        1 if notif_browser else 0,
        int(benutzer_id_wert)
    ))
    aktualisiert = cur.rowcount > 0
    conn.commit()
    conn.close()
    return aktualisiert


def theme_css_anwenden(theme_mode="system"):
    if theme_mode == "hell":
        css = """
        <style>
            :root {
                --text-color: #0f172a;
                --background-color: #f1f5f9;
                --secondary-background-color: #ffffff;
            }
            html, body,
            [data-testid="stAppViewContainer"],
            [data-testid="stAppViewContainer"] > .main,
            [data-testid="stMain"],
            [data-testid="stMainBlockContainer"],
            [data-testid="stBottom"],
            [data-testid="stBottom"] > div {
                background-color: #f1f5f9 !important;
                color: #0f172a !important;
            }
            [data-testid="stHeader"] {
                background-color: #f8fafc !important;
                color: #0f172a !important;
                border-bottom: 1px solid #cbd5e1;
            }
            [data-testid="stSidebar"],
            [data-testid="stSidebar"] > div,
            [data-testid="stSidebarContent"] {
                background-color: #e2e8f0 !important;
                color: #0f172a !important;
            }
            [data-testid="stSidebar"] span,
            [data-testid="stSidebar"] label,
            [data-testid="stSidebar"] p,
            [data-testid="stSidebar"] div,
            [data-testid="stAppViewContainer"] h1,
            [data-testid="stAppViewContainer"] h2,
            [data-testid="stAppViewContainer"] h3,
            [data-testid="stAppViewContainer"] h4,
            [data-testid="stAppViewContainer"] label,
            [data-testid="stAppViewContainer"] .stMarkdown,
            [data-testid="stAppViewContainer"] .stMarkdown p,
            [data-testid="stAppViewContainer"] .stCaption,
            [data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"],
            [data-testid="stMetricValue"],
            [data-testid="stMetricLabel"],
            [data-testid="stCheckbox"] label span,
            [data-testid="stRadio"] label span {
                color: #0f172a !important;
            }
            [data-testid="stVerticalBlockBorderWrapper"] {
                background-color: #ffffff !important;
                color: #0f172a !important;
                border: 1px solid #cbd5e1 !important;
                border-radius: 10px !important;
                box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06) !important;
            }
            [data-testid="stVerticalBlockBorderWrapper"] > div,
            [data-testid="stVerticalBlockBorderWrapper"] [data-testid="stVerticalBlock"],
            [data-testid="stHorizontalBlock"],
            [data-testid="column"] > div {
                background-color: transparent !important;
                color: #0f172a !important;
            }
            [data-testid="stPopoverBody"],
            [data-testid="stPopoverBody"] > div,
            [data-testid="stPopoverBody"] [data-testid="stVerticalBlock"],
            div[data-baseweb="popover"],
            div[data-baseweb="popover"] > div,
            div[data-baseweb="menu"],
            ul[role="listbox"],
            [data-testid="stSelectboxVirtualDropdown"] {
                background-color: #ffffff !important;
                color: #0f172a !important;
                border: 1px solid #94a3b8 !important;
                box-shadow: 0 10px 25px rgba(15, 23, 42, 0.16) !important;
            }
            [data-testid="stTextInput"] > div > div,
            [data-testid="stTextArea"] > div > div,
            [data-testid="stNumberInput"] > div > div,
            [data-testid="stDateInput"] > div > div,
            [data-testid="stTimeInput"] > div > div,
            div[data-baseweb="input"],
            div[data-baseweb="textarea"],
            div[data-baseweb="select"] > div {
                background-color: #ffffff !important;
                color: #0f172a !important;
                border-color: #94a3b8 !important;
            }
            [data-testid="stTextInput"] input,
            [data-testid="stTextArea"] textarea,
            [data-testid="stNumberInput"] input,
            [data-testid="stDateInput"] input,
            [data-testid="stTimeInput"] input,
            div[data-baseweb="input"] input,
            div[data-baseweb="textarea"] textarea,
            div[data-baseweb="select"] span {
                background-color: #ffffff !important;
                color: #0f172a !important;
                -webkit-text-fill-color: #0f172a !important;
                font-weight: 500 !important;
            }
            [data-testid="stTextInput"] input::placeholder,
            [data-testid="stTextArea"] textarea::placeholder {
                color: #64748b !important;
                -webkit-text-fill-color: #64748b !important;
                opacity: 1 !important;
            }
            [data-testid="stNumberInput"] button {
                background-color: #e2e8f0 !important;
                color: #0f172a !important;
                border-color: #94a3b8 !important;
            }
            [data-testid="stExpander"],
            [data-testid="stExpander"] details,
            [data-testid="stExpander"] summary,
            [data-testid="stExpanderDetails"] {
                background-color: #f8fafc !important;
                color: #0f172a !important;
                border-color: #cbd5e1 !important;
                border-radius: 8px !important;
            }
            [data-testid="stExpander"] summary span,
            [data-testid="stExpander"] summary p {
                color: #0f172a !important;
                font-weight: 600 !important;
            }
            [data-testid="stForm"] {
                background-color: #ffffff !important;
                color: #0f172a !important;
                border: 1px solid #cbd5e1 !important;
                border-radius: 10px !important;
                padding: 12px !important;
            }
            [data-testid="stDataFrame"],
            [data-testid="stDataFrame"] > div {
                background-color: #ffffff !important;
                color: #0f172a !important;
            }
            .stButton > button,
            .stButton > button[kind="secondary"],
            button[data-testid="baseButton-secondary"],
            [data-testid="stPopover"] > div > button,
            [data-testid="stPopover"] button,
            [data-testid="stDownloadButton"] > button,
            [data-testid="stLinkButton"] > a {
                background-color: #ffffff !important;
                color: #0f172a !important;
                -webkit-text-fill-color: #0f172a !important;
                border: 1px solid #94a3b8 !important;
                font-weight: 600 !important;
                opacity: 1 !important;
            }
            .stButton > button *,
            .stButton > button[kind="secondary"] *,
            button[data-testid="baseButton-secondary"] *,
            [data-testid="stPopover"] > div > button *,
            [data-testid="stPopover"] button *,
            [data-testid="stDownloadButton"] > button *,
            [data-testid="stLinkButton"] > a * {
                color: #0f172a !important;
                -webkit-text-fill-color: #0f172a !important;
                opacity: 1 !important;
            }
            .stButton > button:hover,
            button[data-testid="baseButton-secondary"]:hover,
            [data-testid="stPopover"] > div > button:hover,
            [data-testid="stDownloadButton"] > button:hover,
            [data-testid="stLinkButton"] > a:hover {
                background-color: #e2e8f0 !important;
                color: #0f172a !important;
                -webkit-text-fill-color: #0f172a !important;
                border-color: #64748b !important;
            }
            .stButton > button[kind="primary"],
            button[data-testid="baseButton-primary"],
            .stFormSubmitButton > button {
                background-color: #1d4ed8 !important;
                color: #ffffff !important;
                -webkit-text-fill-color: #ffffff !important;
                border: 1px solid #1e40af !important;
                font-weight: 600 !important;
                opacity: 1 !important;
            }
            .stButton > button[kind="primary"] *,
            button[data-testid="baseButton-primary"] *,
            .stFormSubmitButton > button * {
                color: #ffffff !important;
                -webkit-text-fill-color: #ffffff !important;
                opacity: 1 !important;
            }
            .stButton > button[kind="primary"]:hover,
            button[data-testid="baseButton-primary"]:hover,
            .stFormSubmitButton > button:hover {
                background-color: #1e40af !important;
                color: #ffffff !important;
                -webkit-text-fill-color: #ffffff !important;
            }
            [data-testid="stSegmentedControl"] > div,
            [data-testid="stSegmentedControl"] button {
                background-color: #ffffff !important;
                color: #0f172a !important;
                border-color: #94a3b8 !important;
            }
            [data-testid="stSegmentedControl"] button[aria-pressed="true"] {
                background-color: #1d4ed8 !important;
                color: #ffffff !important;
            }
            [data-testid="stSegmentedControl"] button[aria-pressed="true"] * {
                color: #ffffff !important;
            }
        </style>
        """
    elif theme_mode == "dunkel":
        css = """
        <style>
            :root {
                --text-color: #f1f5f9;
            }
            [data-testid="stAppViewContainer"] {
                background-color: #0f172a;
                color: #f1f5f9;
            }
            [data-testid="stSidebar"] {
                background-color: #111827;
            }
        </style>
        """
    else:
        css = ""
    if css:
        st.markdown(css, unsafe_allow_html=True)


def faellige_erinnerungen_ermitteln(offen_liste, vorlauf_minuten=60):
    jetzt = datetime.now()
    heute_d = jetzt.date()
    grenze = jetzt + timedelta(minutes=int(vorlauf_minuten))
    treffer = []

    for v in offen_liste:
        d_obj = datum_parsen(v.get("faelligkeit"), None)
        if not d_obj:
            continue
        uhr_norm = uhrzeit_normalisieren(v.get("uhrzeit"))
        if uhr_norm:
            h, m = map(int, uhr_norm.split(":"))
            termin_dt = datetime.combine(d_obj, time(h, m))
            if termin_dt <= grenze:
                status_art = "Überfällig" if termin_dt < jetzt else "Bald fällig"
                treffer.append((v, status_art, f"{d_obj.strftime('%d.%m.%Y')} {uhr_norm}"))
        else:
            if d_obj < heute_d:
                treffer.append((v, "Überfällig", d_obj.strftime("%d.%m.%Y")))
            elif d_obj == heute_d:
                treffer.append((v, "Heute fällig", d_obj.strftime("%d.%m.%Y")))
            elif int(vorlauf_minuten) >= 1440 and d_obj == heute_d + timedelta(days=1):
                treffer.append((v, "Bald fällig", d_obj.strftime("%d.%m.%Y")))

    return treffer


def _browser_notification_js(meldungen):
    if not meldungen:
        return
    js_calls = []
    for titel_txt, body_txt in meldungen:
        titel_js = json.dumps(str(titel_txt))
        body_js = json.dumps(str(body_txt))
        js_calls.append(f"new Notification({titel_js}, {{ body: {body_js} }});")
    calls_block = "\n".join(js_calls)

    components.html(
        f"""
        <script>
        (function() {{
            try {{
                if (!("Notification" in window)) return;
                if (Notification.permission === "granted") {{
                    {calls_block}
                }} else if (Notification.permission !== "denied") {{
                    Notification.requestPermission().then(function(perm) {{
                        if (perm === "granted") {{
                            {calls_block}
                        }}
                    }});
                }}
            }} catch (e) {{}}
        }})();
        </script>
        """,
        height=0
    )


def benachrichtigungen_anzeigen(offen_liste, einstellungen):
    if not einstellungen.get("notif_enabled", True):
        return

    vorlauf = int(einstellungen.get("notif_lead_minutes", 60))
    erinnerungen = faellige_erinnerungen_ermitteln(offen_liste, vorlauf_minuten=vorlauf)
    if not erinnerungen:
        return

    with st.expander(
        t(
            f"🔔 {len(erinnerungen)} Erinnerung(en) aktiv (Vorlauf: {vorlauf_label(vorlauf)})",
            f"🔔 {len(erinnerungen)} reminder(s) active (Lead: {vorlauf_label(vorlauf)})"
        ),
        expanded=False
    ):
        for v, art_info, zeit_txt in erinnerungen[:10]:
            st.warning(
                f"**{v.get('titel', '')}** · {v.get('kunde', '')} — "
                f"{faellig_label(art_info)} ({zeit_txt})"
            )

    if einstellungen.get("notif_browser", False):
        st.session_state.setdefault("notif_gesendet_keys", set())
        neue_meldungen = []
        for v, art_info, zeit_txt in erinnerungen[:3]:
            key = f"{v.get('id')}_{zeit_txt}_{art_info}"
            if key not in st.session_state.notif_gesendet_keys:
                st.session_state.notif_gesendet_keys.add(key)
                neue_meldungen.append((
                    f"Goebel Planner: {v.get('titel', '')}",
                    f"{v.get('kunde', '')} · {faellig_label(art_info)} ({zeit_txt})"
                ))
        if neue_meldungen:
            _browser_notification_js(neue_meldungen)


def team_anlegen(team_name):
    sauber = (team_name or "").strip() or "Goebel Team"
    conn = verbindung_holen()
    if conn.pg:
        zeile = conn.execute("""
            INSERT INTO teams (name, erstellt_am)
            VALUES (?, ?)
            RETURNING id, name
        """, (sauber, zeitstempel_jetzt())).fetchone()
        team_id = zeile["id"]
    else:
        cur = conn.execute("""
            INSERT INTO teams (name, erstellt_am)
            VALUES (?, ?)
        """, (sauber, zeitstempel_jetzt()))
        team_id = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": team_id, "name": sauber}


def team_laden(team_id):
    if not team_id:
        return None
    conn = verbindung_holen()
    zeile = conn.execute("SELECT id, name, erstellt_am FROM teams WHERE id = ?", (team_id,)).fetchone()
    conn.close()
    return dict(zeile) if zeile else None


def team_mitglieder_laden(team_id):
    if not team_id:
        return []
    conn = verbindung_holen()
    zeilen = conn.execute("""
        SELECT id, benutzername, team_id, rolle, erstellt_am
        FROM benutzer
        WHERE team_id = ?
        ORDER BY id ASC
    """, (team_id,)).fetchall()
    conn.close()
    return [dict(z) for z in zeilen]


def benutzer_rolle_setzen(benutzer_id_ziel, team_id, neue_rolle):
    if neue_rolle not in ROLLEN:
        return False
    conn = verbindung_holen()
    conn.execute(
        "UPDATE benutzer SET rolle = ? WHERE id = ? AND team_id = ?",
        (neue_rolle, benutzer_id_ziel, team_id)
    )
    conn.commit()
    conn.close()
    if st.session_state.get("aktiver_benutzer", {}).get("id") == benutzer_id_ziel:
        st.session_state["aktiver_benutzer"]["rolle"] = neue_rolle
    return True


def einladung_erstellen(team_id, rolle, erstellt_von_id):
    rolle_sauber = rolle if rolle in ROLLEN else "mitarbeiter"
    code = secrets.token_urlsafe(12)
    conn = verbindung_holen()
    conn.execute("""
        INSERT INTO einladungen (code, team_id, rolle, erstellt_von, erstellt_am, verwendet)
        VALUES (?, ?, ?, ?, ?, 0)
    """, (code, team_id, rolle_sauber, erstellt_von_id, zeitstempel_jetzt()))
    conn.commit()
    conn.close()
    return code


def einladungen_laden(team_id):
    if not team_id:
        return []
    conn = verbindung_holen()
    zeilen = conn.execute("""
        SELECT e.id, e.code, e.team_id, e.rolle, e.erstellt_am, e.verwendet, e.verwendet_von
        FROM einladungen e
        WHERE e.team_id = ?
        ORDER BY e.id DESC
    """, (team_id,)).fetchall()
    conn.close()
    return [dict(z) for z in zeilen]


def einladung_pruefen(code):
    sauber = (code or "").strip()
    if not sauber:
        return None
    conn = verbindung_holen()
    zeile = conn.execute("""
        SELECT e.id, e.code, e.team_id, e.rolle, e.verwendet, t.name AS team_name
        FROM einladungen e
        LEFT JOIN teams t ON t.id = e.team_id
        WHERE e.code = ?
    """, (sauber,)).fetchone()
    conn.close()
    if not zeile or int(zeile["verwendet"] or 0) == 1:
        return None
    return dict(zeile)


def benutzer_mit_rolle_anlegen(benutzername, passwort, team_id, rolle="mitarbeiter", einladung_code=None):
    sauber = (benutzername or "").strip().lower()
    if len(sauber) < 3:
        return None, t(
            "Benutzername muss mindestens 3 Zeichen lang sein.",
            "Username must be at least 3 characters long."
        )
    if len(passwort or "") < 6:
        return None, t(
            "Passwort muss mindestens 6 Zeichen lang sein.",
            "Password must be at least 6 characters long."
        )
    rolle_sauber = rolle if rolle in ROLLEN else "mitarbeiter"

    conn = verbindung_holen()
    vorhanden = conn.execute(
        "SELECT id FROM benutzer WHERE benutzername = ?",
        (sauber,)
    ).fetchone()
    if vorhanden:
        conn.close()
        return None, t(
            "Dieser Benutzername ist bereits vergeben.",
            "This username is already taken."
        )

    salt_hex, hash_hex = passwort_hashen(passwort)
    if conn.pg:
        zeile = conn.execute("""
            INSERT INTO benutzer (benutzername, passwort_hash, salt, team_id, rolle, erstellt_am)
            VALUES (?, ?, ?, ?, ?, ?)
            RETURNING id
        """, (sauber, hash_hex, salt_hex, team_id, rolle_sauber, zeitstempel_jetzt())).fetchone()
        neue_id = zeile["id"]
    else:
        cur = conn.execute("""
            INSERT INTO benutzer (benutzername, passwort_hash, salt, team_id, rolle, erstellt_am)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (sauber, hash_hex, salt_hex, team_id, rolle_sauber, zeitstempel_jetzt()))
        neue_id = cur.lastrowid

    if einladung_code:
        conn.execute("""
            UPDATE einladungen
            SET verwendet = 1, verwendet_von = ?
            WHERE code = ?
        """, (sauber, einladung_code.strip()))

    conn.commit()
    conn.close()

    team_info = team_laden(team_id)
    return {
        "id": neue_id,
        "benutzername": sauber,
        "team_id": team_id,
        "team_name": team_info["name"] if team_info else "Goebel Team",
        "rolle": rolle_sauber
    }, None


def benutzer_registrieren(benutzername, passwort, team_name=None, einladung_code=None):
    if einladung_code:
        einladung = einladung_pruefen(einladung_code)
        if not einladung:
            return None, t(
                "Der Einladungs-Link ist ungültig oder wurde bereits verwendet.",
                "The invitation link is invalid or has already been used."
            )
        return benutzer_mit_rolle_anlegen(
            benutzername,
            passwort,
            team_id=einladung["team_id"],
            rolle=einladung["rolle"],
            einladung_code=einladung["code"]
        )

    erstelltes_team = team_anlegen(team_name or f"{(benutzername or 'Team').strip()} Team")
    return benutzer_mit_rolle_anlegen(
        benutzername,
        passwort,
        team_id=erstelltes_team["id"],
        rolle="chef"
    )


def benutzer_anmelden(benutzername, passwort):
    sauber = (benutzername or "").strip().lower()
    if not sauber or not passwort:
        return None, t(
            "Bitte Benutzername und Passwort eingeben.",
            "Please enter both username and password."
        )

    conn = verbindung_holen()
    zeile = conn.execute(
        "SELECT id, benutzername, passwort_hash, salt, team_id, rolle FROM benutzer WHERE benutzername = ?",
        (sauber,)
    ).fetchone()
    conn.close()

    if not zeile or not passwort_pruefen(passwort, zeile["salt"], zeile["passwort_hash"]):
        return None, t(
            "Benutzername oder Passwort ist falsch.",
            "Username or password is incorrect."
        )

    team_id = zeile["team_id"]
    rolle = (zeile["rolle"] or "mitarbeiter").lower()
    if rolle not in ROLLEN:
        rolle = "mitarbeiter"

    if not team_id:
        neues_team = team_anlegen(f"{sauber} Team")
        team_id = neues_team["id"]
        rolle = "chef"
        conn = verbindung_holen()
        conn.execute("UPDATE benutzer SET team_id = ?, rolle = ? WHERE id = ?", (team_id, rolle, zeile["id"]))
        conn.commit()
        conn.close()

    team_info = team_laden(team_id)
    return {
        "id": zeile["id"],
        "benutzername": zeile["benutzername"],
        "team_id": team_id,
        "team_name": team_info["name"] if team_info else "Goebel Team",
        "rolle": rolle
    }, None


def historie_eintragen(vorgang_id, aktion_text, benutzername=None):
    if not vorgang_id:
        return
    if not benutzername:
        user = aktueller_benutzer()
        benutzername = user.get("benutzername", "") if user else ""

    text_mit_user = f"[{benutzername}] {aktion_text}" if benutzername else aktion_text

    conn = verbindung_holen()
    conn.execute("""
        INSERT INTO vorgaenge_historie (vorgang_id, zeitpunkt, aktion)
        VALUES (?, ?, ?)
    """, (vorgang_id, zeitstempel_jetzt(), text_mit_user))
    conn.commit()
    conn.close()


def historie_laden(vorgang_id, team_id):
    if not team_id:
        return []
    conn = verbindung_holen()
    zeilen = conn.execute("""
        SELECT h.id, h.vorgang_id, h.zeitpunkt, h.aktion
        FROM vorgaenge_historie h
        JOIN vorgaenge v ON v.id = h.vorgang_id
        WHERE h.vorgang_id = ? AND v.team_id = ?
        ORDER BY h.id DESC
    """, (vorgang_id, team_id)).fetchall()
    conn.close()
    return [dict(z) for z in zeilen]


def datenbank_starten():
    conn = verbindung_holen()

    if conn.pg:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS teams (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                erstellt_am TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS einladungen (
                id SERIAL PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                team_id INTEGER NOT NULL,
                rolle TEXT NOT NULL DEFAULT 'mitarbeiter',
                erstellt_von INTEGER,
                erstellt_am TEXT NOT NULL,
                verwendet INTEGER DEFAULT 0,
                verwendet_von TEXT DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS benutzer (
                id SERIAL PRIMARY KEY,
                benutzername TEXT NOT NULL UNIQUE,
                passwort_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                team_id INTEGER,
                rolle TEXT DEFAULT 'chef',
                theme_mode TEXT DEFAULT 'system',
                notif_enabled INTEGER DEFAULT 1,
                notif_lead_minutes INTEGER DEFAULT 60,
                notif_browser INTEGER DEFAULT 0,
                erstellt_am TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vorgaenge (
                id SERIAL PRIMARY KEY,
                benutzer_id INTEGER,
                team_id INTEGER,
                kunde TEXT NOT NULL,
                titel TEXT NOT NULL,
                art TEXT NOT NULL,
                status TEXT NOT NULL,
                faelligkeit TEXT NOT NULL,
                uhrzeit TEXT DEFAULT '',
                notizen TEXT,
                prioritaet TEXT DEFAULT 'Wichtig',
                zustaendig TEXT DEFAULT '',
                erstellt_von TEXT DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vorgaenge_historie (
                id SERIAL PRIMARY KEY,
                vorgang_id INTEGER NOT NULL,
                zeitpunkt TEXT NOT NULL,
                aktion TEXT NOT NULL
            )
        """)
        conn.execute("ALTER TABLE benutzer ADD COLUMN IF NOT EXISTS team_id INTEGER")
        conn.execute("ALTER TABLE benutzer ADD COLUMN IF NOT EXISTS rolle TEXT DEFAULT 'chef'")
        conn.execute("ALTER TABLE benutzer ADD COLUMN IF NOT EXISTS theme_mode TEXT DEFAULT 'system'")
        conn.execute("ALTER TABLE benutzer ADD COLUMN IF NOT EXISTS notif_enabled INTEGER DEFAULT 1")
        conn.execute("ALTER TABLE benutzer ADD COLUMN IF NOT EXISTS notif_lead_minutes INTEGER DEFAULT 60")
        conn.execute("ALTER TABLE benutzer ADD COLUMN IF NOT EXISTS notif_browser INTEGER DEFAULT 0")
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS team_id INTEGER")
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS uhrzeit TEXT DEFAULT ''")
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS prioritaet TEXT DEFAULT 'Wichtig'")
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS zustaendig TEXT DEFAULT ''")
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS erstellt_von TEXT DEFAULT ''")
    else:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                erstellt_am TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS einladungen (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                team_id INTEGER NOT NULL,
                rolle TEXT NOT NULL DEFAULT 'mitarbeiter',
                erstellt_von INTEGER,
                erstellt_am TEXT NOT NULL,
                verwendet INTEGER DEFAULT 0,
                verwendet_von TEXT DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS benutzer (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                benutzername TEXT NOT NULL UNIQUE,
                passwort_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                team_id INTEGER,
                rolle TEXT DEFAULT 'chef',
                theme_mode TEXT DEFAULT 'system',
                notif_enabled INTEGER DEFAULT 1,
                notif_lead_minutes INTEGER DEFAULT 60,
                notif_browser INTEGER DEFAULT 0,
                erstellt_am TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vorgaenge (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                benutzer_id INTEGER,
                team_id INTEGER,
                kunde TEXT NOT NULL,
                titel TEXT NOT NULL,
                art TEXT NOT NULL,
                status TEXT NOT NULL,
                faelligkeit TEXT NOT NULL,
                uhrzeit TEXT DEFAULT '',
                notizen TEXT,
                prioritaet TEXT DEFAULT 'Wichtig',
                zustaendig TEXT DEFAULT '',
                erstellt_von TEXT DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vorgaenge_historie (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vorgang_id INTEGER NOT NULL,
                zeitpunkt TEXT NOT NULL,
                aktion TEXT NOT NULL
            )
        """)

        user_spalten = [
            zeile["name"]
            for zeile in conn.execute("PRAGMA table_info(benutzer)").fetchall()
        ]
        if "team_id" not in user_spalten:
            conn.execute("ALTER TABLE benutzer ADD COLUMN team_id INTEGER")
        if "rolle" not in user_spalten:
            conn.execute("ALTER TABLE benutzer ADD COLUMN rolle TEXT DEFAULT 'chef'")
        if "theme_mode" not in user_spalten:
            conn.execute("ALTER TABLE benutzer ADD COLUMN theme_mode TEXT DEFAULT 'system'")
        if "notif_enabled" not in user_spalten:
            conn.execute("ALTER TABLE benutzer ADD COLUMN notif_enabled INTEGER DEFAULT 1")
        if "notif_lead_minutes" not in user_spalten:
            conn.execute("ALTER TABLE benutzer ADD COLUMN notif_lead_minutes INTEGER DEFAULT 60")
        if "notif_browser" not in user_spalten:
            conn.execute("ALTER TABLE benutzer ADD COLUMN notif_browser INTEGER DEFAULT 0")

        spalten = [
            zeile["name"]
            for zeile in conn.execute("PRAGMA table_info(vorgaenge)").fetchall()
        ]
        if "benutzer_id" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN benutzer_id INTEGER")
        if "team_id" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN team_id INTEGER")
        if "uhrzeit" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN uhrzeit TEXT DEFAULT ''")
        if "prioritaet" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN prioritaet TEXT DEFAULT 'Wichtig'")
        if "zustaendig" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN zustaendig TEXT DEFAULT ''")
        if "erstellt_von" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN erstellt_von TEXT DEFAULT ''")

    conn.commit()
    conn.close()


def vorgang_speichern(
    benutzer_id, team_id, kunde, titel, art, status, faelligkeit,
    notizen, prioritaet, zustaendig, erstellt_von, uhrzeit=""
):
    uhrzeit_sauber = uhrzeit_normalisieren(uhrzeit)
    conn = verbindung_holen()
    if conn.pg:
        zeile = conn.execute("""
            INSERT INTO vorgaenge
            (benutzer_id, team_id, kunde, titel, art, status, faelligkeit, uhrzeit, notizen, prioritaet, zustaendig, erstellt_von)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
        """, (
            benutzer_id, team_id, kunde, titel, art, status, faelligkeit,
            uhrzeit_sauber, notizen, prioritaet, zustaendig, erstellt_von
        )).fetchone()
        neue_id = zeile["id"]
    else:
        cur = conn.execute("""
            INSERT INTO vorgaenge
            (benutzer_id, team_id, kunde, titel, art, status, faelligkeit, uhrzeit, notizen, prioritaet, zustaendig, erstellt_von)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            benutzer_id, team_id, kunde, titel, art, status, faelligkeit,
            uhrzeit_sauber, notizen, prioritaet, zustaendig, erstellt_von
        ))
        neue_id = cur.lastrowid
    conn.commit()
    conn.close()
    zeit_info = f", Uhrzeit: {uhrzeit_sauber}" if uhrzeit_sauber else ""
    historie_eintragen(neue_id, f"Angelegt (Status: {status}, Fällig: {faelligkeit}{zeit_info})")
    return neue_id


def vorgang_mit_id_einfuegen(vorgang_daten, benutzer_id, team_id):
    uhrzeit_sauber = uhrzeit_normalisieren(vorgang_daten.get("uhrzeit"))
    conn = verbindung_holen()
    if conn.pg:
        conn.execute("""
            INSERT INTO vorgaenge
            (id, benutzer_id, team_id, kunde, titel, art, status, faelligkeit, uhrzeit, notizen, prioritaet, zustaendig, erstellt_von)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (id) DO UPDATE SET
                benutzer_id = EXCLUDED.benutzer_id,
                team_id = EXCLUDED.team_id,
                kunde = EXCLUDED.kunde,
                titel = EXCLUDED.titel,
                art = EXCLUDED.art,
                status = EXCLUDED.status,
                faelligkeit = EXCLUDED.faelligkeit,
                uhrzeit = EXCLUDED.uhrzeit,
                notizen = EXCLUDED.notizen,
                prioritaet = EXCLUDED.prioritaet,
                zustaendig = EXCLUDED.zustaendig,
                erstellt_von = EXCLUDED.erstellt_von
        """, (
            vorgang_daten["id"],
            benutzer_id,
            team_id,
            vorgang_daten["kunde"],
            vorgang_daten["titel"],
            vorgang_daten["art"],
            vorgang_daten["status"],
            vorgang_daten["faelligkeit"],
            uhrzeit_sauber,
            vorgang_daten.get("notizen") or "",
            vorgang_daten.get("prioritaet") or "Wichtig",
            vorgang_daten.get("zustaendig") or "",
            vorgang_daten.get("erstellt_von") or ""
        ))
    else:
        conn.execute("""
            INSERT OR REPLACE INTO vorgaenge
            (id, benutzer_id, team_id, kunde, titel, art, status, faelligkeit, uhrzeit, notizen, prioritaet, zustaendig, erstellt_von)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            vorgang_daten["id"],
            benutzer_id,
            team_id,
            vorgang_daten["kunde"],
            vorgang_daten["titel"],
            vorgang_daten["art"],
            vorgang_daten["status"],
            vorgang_daten["faelligkeit"],
            uhrzeit_sauber,
            vorgang_daten.get("notizen") or "",
            vorgang_daten.get("prioritaet") or "Wichtig",
            vorgang_daten.get("zustaendig") or "",
            vorgang_daten.get("erstellt_von") or ""
        ))
    conn.commit()
    conn.close()
    historie_eintragen(vorgang_daten["id"], "Wiederhergestellt über Rückgängig")


def vorgang_aktualisieren(
    vorgang_id, team_id, kunde, titel, art, status, faelligkeit,
    notizen, prioritaet, zustaendig, erstellt_von, uhrzeit=""
):
    uhrzeit_sauber = uhrzeit_normalisieren(uhrzeit)
    conn = verbindung_holen()
    conn.execute("""
        UPDATE vorgaenge
        SET kunde = ?, titel = ?, art = ?, status = ?,
            faelligkeit = ?, uhrzeit = ?, notizen = ?, prioritaet = ?,
            zustaendig = ?, erstellt_von = ?
        WHERE id = ? AND team_id = ?
    """, (
        kunde, titel, art, status, faelligkeit,
        uhrzeit_sauber, notizen, prioritaet, zustaendig, erstellt_von,
        vorgang_id, team_id
    ))
    conn.commit()
    conn.close()
    zeit_info = f", Uhrzeit: {uhrzeit_sauber}" if uhrzeit_sauber else ""
    historie_eintragen(vorgang_id, f"Bearbeitet (Status: {status}, Fällig: {faelligkeit}{zeit_info})")


def vorgang_faelligkeit_setzen(vorgang_id, team_id, neues_datum_iso, grund_text):
    conn = verbindung_holen()
    conn.execute(
        "UPDATE vorgaenge SET faelligkeit = ? WHERE id = ? AND team_id = ?",
        (neues_datum_iso, vorgang_id, team_id)
    )
    conn.commit()
    conn.close()
    historie_eintragen(vorgang_id, f"{grund_text} -> {neues_datum_iso}")


def vorgang_loeschen(vorgang_id, team_id):
    conn = verbindung_holen()
    conn.execute(
        "DELETE FROM vorgaenge WHERE id = ? AND team_id = ?",
        (vorgang_id, team_id)
    )
    conn.commit()
    conn.close()


def erledigte_vorgaenge_loeschen(team_id):
    conn = verbindung_holen()
    cur = conn.execute(
        "DELETE FROM vorgaenge WHERE status = 'Erledigt' AND team_id = ?",
        (team_id,)
    )
    anzahl = cur.rowcount
    conn.commit()
    conn.close()
    return anzahl


def vorgaenge_laden(team_id, benutzer_id=None):
    if not team_id:
        return []
    conn = verbindung_holen()
    if benutzer_id is not None:
        conn.execute(
            "UPDATE vorgaenge SET team_id = ? WHERE team_id IS NULL AND benutzer_id = ?",
            (team_id, benutzer_id)
        )
        conn.commit()
    daten = conn.execute("""
        SELECT id, benutzer_id, team_id, kunde, titel, art, status,
               faelligkeit, uhrzeit, notizen, prioritaet,
               zustaendig, erstellt_von
        FROM vorgaenge
        WHERE team_id = ?
    """, (team_id,)).fetchall()
    conn.close()
    return [dict(zeile) for zeile in daten]


def status_aendern(vorgang_id, team_id, neuer_status):
    conn = verbindung_holen()
    conn.execute(
        "UPDATE vorgaenge SET status = ? WHERE id = ? AND team_id = ?",
        (neuer_status, vorgang_id, team_id)
    )
    conn.commit()
    conn.close()
    historie_eintragen(vorgang_id, f"Status geändert auf: {neuer_status}")


datenbank_starten()

# --------------------------------
# RÜCKGÄNGIG & KOPFLEISTE
# --------------------------------

def undo_init():
    if "undo_verlauf" not in st.session_state:
        st.session_state.undo_verlauf = []


def undo_merken(aktion):
    undo_init()
    st.session_state.undo_verlauf.append(aktion)
    if len(st.session_state.undo_verlauf) > 20:
        st.session_state.undo_verlauf.pop(0)


def letztes_undo_ausfuehren(benutzer_id, team_id):
    undo_init()
    if not st.session_state.undo_verlauf:
        return False

    aktion = st.session_state.undo_verlauf.pop()
    typ = aktion.get("typ")

    if typ == "status":
        status_aendern(aktion["id"], team_id, aktion["alter_status"])
        st.session_state.status_meldung = t(
            f"Rückgängig: Status für „{aktion.get('titel', '')}“ wieder auf „{status_label(aktion['alter_status'])}“ gesetzt.",
            f"Undo: Status for “{aktion.get('titel', '')}” restored to “{status_label(aktion['alter_status'])}”."
        )
    elif typ == "datum":
        vorgang_faelligkeit_setzen(aktion["id"], team_id, aktion["altes_datum"], "Rückgängig Fälligkeit")
        st.session_state.status_meldung = t(
            f"Rückgängig: Fälligkeit für „{aktion.get('titel', '')}“ zurückgesetzt.",
            f"Undo: Due date for “{aktion.get('titel', '')}” reverted."
        )
    elif typ == "loeschen":
        vorgang_mit_id_einfuegen(aktion["daten"], benutzer_id, team_id)
        st.session_state.status_meldung = t(
            f"Rückgängig: Vorgang „{aktion['daten'].get('titel', '')}“ wiederhergestellt.",
            f"Undo: Item “{aktion['daten'].get('titel', '')}” restored."
        )
    elif typ == "bearbeiten":
        vorher = aktion["vorher"]
        vorgang_aktualisieren(
            vorher["id"],
            team_id,
            vorher["kunde"],
            vorher["titel"],
            vorher["art"],
            vorher["status"],
            vorher["faelligkeit"],
            vorher.get("notizen") or "",
            vorher.get("prioritaet") or "Wichtig",
            vorher.get("zustaendig") or "",
            vorher.get("erstellt_von") or "",
            uhrzeit=vorher.get("uhrzeit") or ""
        )
        st.session_state.status_meldung = t(
            f"Rückgängig: Änderungen an „{vorher.get('titel', '')}“ verworfen.",
            f"Undo: Changes to “{vorher.get('titel', '')}” reverted."
        )
    elif typ == "neu":
        vorgang_loeschen(aktion["id"], team_id)
        st.session_state.status_meldung = t(
            f"Rückgängig: Neu angelegten Vorgang „{aktion.get('titel', '')}“ entfernt.",
            f"Undo: Newly created item “{aktion.get('titel', '')}” removed."
        )

    return True


def status_meldung_anzeigen(leeren=True):
    if "status_meldung" not in st.session_state:
        st.session_state.status_meldung = None
    if "toast_nachricht" not in st.session_state:
        st.session_state.toast_nachricht = None

    if st.session_state.toast_nachricht:
        st.toast(st.session_state.toast_nachricht, icon="✅")
        st.session_state.toast_nachricht = None

    if st.session_state.status_meldung:
        st.success(st.session_state.status_meldung)
        if leeren:
            st.session_state.status_meldung = None


def kopfleiste_anzeigen(benutzer_id, team_id):
    undo_init()

    hat_undo = len(st.session_state.undo_verlauf) > 0 and darf_bearbeiten()

    b_refresh, b_undo, b_mitte, b_sprache = st.columns(
        [0.85, 1.75, 4.15, 1.25],
        vertical_alignment="center"
    )

    with b_refresh:
        if st.button(
            "↻",
            key="nav_refresh",
            help=t("Seite neu laden", "Reload page"),
            use_container_width=True
        ):
            st.session_state.status_meldung = t(
                "Seite wurde neu geladen.",
                "Page was reloaded."
            )
            st.rerun()

    with b_undo:
        if st.button(
            t("↩ Rückgängig", "↩ Undo"),
            key="nav_undo",
            disabled=not hat_undo,
            use_container_width=True
        ):
            if letztes_undo_ausfuehren(benutzer_id, team_id):
                st.rerun()

    with b_mitte:
        if hat_undo:
            st.caption(f"{t('Zuletzt', 'Last')}: {st.session_state.undo_verlauf[-1].get('beschreibung', '')}")

    with b_sprache:
        st.segmented_control(
            t("Sprache", "Language"),
            SPRACHEN,
            key="top_lang_select",
            label_visibility="collapsed"
        )

    status_meldung_anzeigen(leeren=True)

# --------------------------------
# HILFSFUNKTIONEN & E-MAIL-PARSER + IMAP
# --------------------------------

def datum_aus_text_erkennen(text):
    heute = date.today()
    text_klein = text.lower()

    fristen_treffer = re.findall(
        r"(?:bis|fällig(?:\s+am)?|termin(?:\s+am)?|spätestens(?:\s+am)?)\s+(\d{1,2})\.(\d{1,2})\.(\d{4})",
        text,
        re.IGNORECASE
    )
    if fristen_treffer:
        tag, monat, jahr = map(int, fristen_treffer[-1])
        try:
            return date(jahr, monat, tag)
        except ValueError:
            pass

    datum_treffer = re.findall(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", text)
    if datum_treffer:
        tag, monat, jahr = map(int, datum_treffer[-1])
        try:
            return date(jahr, monat, tag)
        except ValueError:
            pass

    tage_treffer = re.search(r"\bin\s+(\d{1,2})\s+tag(?:en)?\b", text_klein)
    if tage_treffer:
        return heute + timedelta(days=int(tage_treffer.group(1)))
    if "übermorgen" in text_klein:
        return heute + timedelta(days=2)
    if "morgen" in text_klein:
        return heute + timedelta(days=1)
    if "nächste woche" in text_klein:
        return heute + timedelta(days=7)

    return heute


def uhrzeit_aus_text_erkennen(text):
    treffer = re.findall(r"\b([01]?\d|2[0-3]):([0-5]\d)(?:\s*uhr)?\b", text, re.IGNORECASE)
    if treffer:
        h, m = int(treffer[-1][0]), int(treffer[-1][1])
        return f"{h:02d}:{m:02d}"
    uhr_treffer = re.findall(r"\b([01]?\d|2[0-3])\s*uhr\b", text, re.IGNORECASE)
    if uhr_treffer:
        h = int(uhr_treffer[-1])
        return f"{h:02d}:00"
    return ""


def email_text_auslesen_regeln(rohtext):
    sauber = rohtext.strip()
    ergebnis = {
        "kunde": "",
        "titel": "",
        "art": "Kundenanfrage",
        "faelligkeit": datum_aus_text_erkennen(sauber),
        "uhrzeit": uhrzeit_aus_text_erkennen(sauber),
        "notizen": sauber
    }

    betreff = re.search(
        r"^(?:Betreff|Subject|Wg|Aw|Fw):\s*(.+)$",
        sauber,
        re.IGNORECASE | re.MULTILINE
    )
    if betreff:
        ergebnis["titel"] = betreff.group(1).strip()

    absender = re.search(
        r"^(?:Von|From|Absender):\s*(.+)$",
        sauber,
        re.IGNORECASE | re.MULTILINE
    )
    if absender:
        roh_absender = absender.group(1).strip()
        name = roh_absender.split("<")[0].strip().strip('"')
        ergebnis["kunde"] = name if name else roh_absender

    if not ergebnis["kunde"]:
        mail_treffer = re.search(r"[\w.+-]+@([\w-]+\.)+[\w-]+", sauber)
        if mail_treffer:
            ergebnis["kunde"] = mail_treffer.group(0)

    if not ergebnis["titel"]:
        zeilen = [z.strip() for z in sauber.splitlines() if z.strip()]
        for z in zeilen:
            if not z.lower().startswith(("von:", "from:", "an:", "to:", "datum:", "date:")):
                ergebnis["titel"] = z[:80]
                break

    text_klein = sauber.lower()
    if "angebot" in text_klein:
        ergebnis["art"] = "Angebot"
    elif "auftrag" in text_klein or "bestellung" in text_klein:
        ergebnis["art"] = "Auftrag"
    elif "rückfrage" in text_klein or "frage" in text_klein:
        ergebnis["art"] = "Rückfrage"

    return ergebnis


def email_text_auslesen_ki(rohtext):
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None

    modell = os.getenv("FOLLOWUP_AI_MODEL", "gpt-4o-mini").strip()
    heute_iso = date.today().isoformat()

    prompt = (
        f"Heute ist {heute_iso}. Extrahiere aus dem folgenden E-Mail-Text genau diese Felder "
        f"als reines JSON ohne Markdown: "
        f'{{"kunde": str, "titel": str, "art": str, "faelligkeit_iso": "YYYY-MM-DD", "uhrzeit": "HH:MM oder leer"}}. '
        f"Erlaubte Werte für 'art': {ARTEN}. "
        f"Falls kein Fälligkeitsdatum erkennbar ist, nutze {heute_iso}.\n\n"
        f"Text:\n{rohtext.strip()}"
    )

    payload = json.dumps({
        "model": modell,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": "Du extrahierst strukturierte Vorgangsdaten als gültiges JSON."},
            {"role": "user", "content": prompt}
        ]
    }).encode("utf-8")

    req = request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        },
        method="POST"
    )

    try:
        with request.urlopen(req, timeout=15) as resp:
            antwort = json.loads(resp.read().decode("utf-8"))
        inhalt = antwort["choices"][0]["message"]["content"].strip()
        inhalt = re.sub(r"^```(?:json)?\s*|\s*```$", "", inhalt, flags=re.IGNORECASE).strip()
        parsed = json.loads(inhalt)

        art_wert = parsed.get("art", "Kundenanfrage")
        if art_wert not in ARTEN:
            art_wert = "Kundenanfrage"

        faellig_obj = datum_parsen(parsed.get("faelligkeit_iso"), date.today())
        uhr_wert = uhrzeit_normalisieren(parsed.get("uhrzeit")) or uhrzeit_aus_text_erkennen(rohtext)

        return {
            "kunde": str(parsed.get("kunde") or "").strip(),
            "titel": str(parsed.get("titel") or "").strip(),
            "art": art_wert,
            "faelligkeit": faellig_obj,
            "uhrzeit": uhr_wert,
            "notizen": rohtext.strip(),
            "quelle": "KI"
        }
    except (error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError):
        return None


def email_daten_extrahieren(rohtext):
    basis = email_text_auslesen_regeln(rohtext)
    basis["quelle"] = "Regeln"
    ki_ergebnis = email_text_auslesen_ki(rohtext)
    if ki_ergebnis:
        return ki_ergebnis
    return basis


def _header_dekodieren(wert):
    if not wert:
        return ""
    teile = decode_header(wert)
    ausgabe = []
    for text_teil, zeichensatz in teile:
        if isinstance(text_teil, bytes):
            enc = zeichensatz or "utf-8"
            try:
                ausgabe.append(text_teil.decode(enc, errors="replace"))
            except LookupError:
                ausgabe.append(text_teil.decode("utf-8", errors="replace"))
        else:
            ausgabe.append(str(text_teil))
    return "".join(ausgabe).strip()


def _nachrichtentext_extrahieren(msg):
    if msg.is_multipart():
        for teil in msg.walk():
            disposition = str(teil.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            if teil.get_content_type() == "text/plain":
                payload = teil.get_payload(decode=True)
                if payload is not None:
                    enc = teil.get_content_charset() or "utf-8"
                    try:
                        return payload.decode(enc, errors="replace")
                    except LookupError:
                        return payload.decode("utf-8", errors="replace")
        for teil in msg.walk():
            disposition = str(teil.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            if teil.get_content_type() == "text/html":
                payload = teil.get_payload(decode=True)
                if payload is not None:
                    enc = teil.get_content_charset() or "utf-8"
                    try:
                        html_text = payload.decode(enc, errors="replace")
                    except LookupError:
                        html_text = payload.decode("utf-8", errors="replace")
                    return re.sub(r"<[^>]+>", " ", html_text)
        return ""
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            enc = msg.get_content_charset() or "utf-8"
            try:
                text = payload.decode(enc, errors="replace")
            except LookupError:
                text = payload.decode("utf-8", errors="replace")
            if msg.get_content_type() == "text/html":
                return re.sub(r"<[^>]+>", " ", text)
            return text
        return str(msg.get_payload() or "")


def imap_nachrichten_laden(limit=10, nur_ungelesen=True):
    host = os.getenv("IMAP_HOST", "").strip()
    user = os.getenv("IMAP_USER", "").strip()
    password = os.getenv("IMAP_PASSWORD", "").strip()
    mailbox = os.getenv("IMAP_MAILBOX", "INBOX").strip() or "INBOX"
    port_str = os.getenv("IMAP_PORT", "993").strip() or "993"

    if not host or not user or not password:
        return [], t(
            "IMAP ist nicht konfiguriert (IMAP_HOST, IMAP_USER, IMAP_PASSWORD in Umgebungsvariablen setzen).",
            "IMAP is not configured (set IMAP_HOST, IMAP_USER, IMAP_PASSWORD in environment variables)."
        )

    try:
        port = int(port_str)
    except ValueError:
        port = 993

    nachrichten = []
    client = None
    try:
        client = imaplib.IMAP4_SSL(host, port, timeout=15)
        client.login(user, password)
        status, _ = client.select(mailbox, readonly=True)
        if status != "OK":
            return [], t(
                f"Postfach „{mailbox}“ konnte nicht geöffnet werden.",
                f"Mailbox “{mailbox}” could not be opened."
            )

        kriterium = "UNSEEN" if nur_ungelesen else "ALL"
        typ, daten = client.search(None, kriterium)
        if typ != "OK" or not daten or not daten[0]:
            return [], None

        ids = daten[0].split()
        letzte_ids = list(reversed(ids[-max(1, int(limit)):]))

        for msg_id in letzte_ids:
            typ_fetch, msg_daten = client.fetch(msg_id, "(RFC822)")
            if typ_fetch != "OK" or not msg_daten:
                continue
            roh_bytes = None
            for eintrag in msg_daten:
                if isinstance(eintrag, tuple) and len(eintrag) > 1:
                    roh_bytes = eintrag[1]
                    break
            if not roh_bytes:
                continue

            msg = email.message_from_bytes(roh_bytes)
            von_dekodiert = _header_dekodieren(msg.get("From", ""))
            betreff_dekodiert = _header_dekodieren(msg.get("Subject", ""))
            datum_header = _header_dekodieren(msg.get("Date", ""))
            body_text = _nachrichtentext_extrahieren(msg).strip()

            volltext_teile = []
            if von_dekodiert:
                volltext_teile.append(f"Von: {von_dekodiert}")
            if betreff_dekodiert:
                volltext_teile.append(f"Betreff: {betreff_dekodiert}")
            if datum_header:
                volltext_teile.append(f"Datum: {datum_header}")
            if body_text:
                volltext_teile.append("")
                volltext_teile.append(body_text)

            volltext = "\n".join(volltext_teile).strip()
            vorschau_label = f"{betreff_dekodiert or '(Ohne Betreff)'} — {von_dekodiert or '(Unbekannt)'}"

            nachrichten.append({
                "id": msg_id.decode("utf-8", errors="replace"),
                "label": vorschau_label[:110],
                "von": von_dekodiert,
                "betreff": betreff_dekodiert,
                "rohtext": volltext
            })

        return nachrichten, None
    except Exception as exc:
        return [], f"IMAP: {exc}"
    finally:
        if client is not None:
            try:
                client.logout()
            except Exception:
                pass


def index_sicher(liste, wert, standard=0):
    if wert in liste:
        return liste.index(wert)
    return standard


def datum_parsen(datum_iso, fallback=None):
    if fallback is None:
        fallback = date.today()
    if not datum_iso:
        return fallback
    try:
        return date.fromisoformat(str(datum_iso))
    except ValueError:
        return fallback


def effektive_prioritaet(vorgang, heute=None):
    basis_prio = vorgang.get("prioritaet") or "Wichtig"
    if vorgang.get("status") == "Erledigt":
        return basis_prio
    if heute is None:
        heute = date.today()
    faellig_datum = datum_parsen(vorgang.get("faelligkeit"), None)
    if faellig_datum is not None and faellig_datum <= (heute + timedelta(days=2)):
        return "Sehr wichtig"
    return basis_prio


def faelligkeitsstatus(datum_iso, heute=None):
    if heute is None:
        heute = date.today()
    zehn_tage = heute + timedelta(days=10)
    faellig = datum_parsen(datum_iso, heute)

    if faellig < heute:
        return "Überfällig"
    if faellig == heute:
        return "Heute fällig"
    if faellig <= zehn_tage:
        return "Bald fällig"
    return "Im Zeitplan"


def vorgang_sortierung(vorgang, heute=None):
    prio = PRIORITAET_SORTIERUNG.get(effektive_prioritaet(vorgang, heute), 1)
    datum_obj = datum_parsen(vorgang.get("faelligkeit"), date.max)
    uhr_norm = uhrzeit_normalisieren(vorgang.get("uhrzeit"))
    uhr_sort = uhr_norm if uhr_norm else "99:99"
    return (prio, datum_obj.isoformat(), uhr_sort)


def dashboard_sortierung(vorgang, heute=None):
    datum_obj = datum_parsen(vorgang.get("faelligkeit"), date.max)
    uhr_norm = uhrzeit_normalisieren(vorgang.get("uhrzeit"))
    uhr_sort = uhr_norm if uhr_norm else "99:99"
    prio = PRIORITAET_SORTIERUNG.get(effektive_prioritaet(vorgang, heute), 1)
    return (datum_obj.isoformat(), uhr_sort, prio)


def prioritaetsfarbe(prioritaet):
    farben = {
        "Sehr wichtig": "#b91c1c",
        "Wichtig": "#b45309",
        "Weniger wichtig": "#475569"
    }
    return farben.get(prioritaet, "#475569")


def faelligkeitsfarbe(status_faellig, vorgang_status=None):
    if vorgang_status == "Erledigt":
        return "#15803d"
    if status_faellig in ("Überfällig", "Heute fällig"):
        return "#dc2626"
    if status_faellig == "Bald fällig":
        return "#c2410c"
    return "#64748b"


def karten_stil_faelligkeit(status_faellig, vorgang_status=None):
    ist_hell = st.session_state.get("user_einstellungen", {}).get("theme_mode") == "hell"
    if vorgang_status == "Erledigt":
        return (
            "background: #f0fdf4;" if ist_hell else "background: rgba(22, 163, 74, 0.22);",
            "border: 1px solid #86efac;" if ist_hell else "border: 1px solid rgba(22, 163, 74, 0.55);",
            "border-left: 6px solid #16a34a;"
        )
    if status_faellig in ("Überfällig", "Heute fällig"):
        return (
            "background: #fef2f2;" if ist_hell else "background: rgba(220, 38, 38, 0.22);",
            "border: 1px solid #fca5a5;" if ist_hell else "border: 1px solid rgba(220, 38, 38, 0.60);",
            "border-left: 6px solid #dc2626;"
        )
    if status_faellig == "Bald fällig":
        return (
            "background: #fff7ed;" if ist_hell else "background: rgba(194, 65, 12, 0.22);",
            "border: 1px solid #fdba74;" if ist_hell else "border: 1px solid rgba(194, 65, 12, 0.55);",
            "border-left: 6px solid #c2410c;"
        )
    return (
        "background: #f8fafc;" if ist_hell else "background: rgba(148, 163, 184, 0.22);",
        "border: 1px solid #cbd5e1;" if ist_hell else "border: 1px solid rgba(100, 116, 139, 0.45);",
        "border-left: 6px solid #64748b;"
    )


def zu_vorgaengen_springen(bereich_filter, ausblenden_erledigte=None):
    st.session_state.nav_radio = "Vorgänge"
    st.session_state.vorgaenge_bereich_filter = bereich_filter
    st.session_state["_pop_val_vorgaenge_bereich_filter"] = bereich_filter
    if ausblenden_erledigte is not None:
        st.session_state.vorgaenge_erledigte_ausblenden = ausblenden_erledigte


def dashboard_kennzahl_kachel(titel_text, anzahl_wert, bereich_filter, ausblenden_erledigte, key_name):
    akzent_map = {
        "Offen": ("#1d4ed8", "#eff6ff", "#93c5fd"),
        "Überfällig": ("#b91c1c", "#fef2f2", "#fca5a5"),
        "Heute fällig": ("#c2410c", "#fff7ed", "#fdba74"),
        "Bald fällig": ("#b45309", "#fffbeb", "#fcd34d"),
        "Erledigt": ("#15803d", "#f0fdf4", "#86efac")
    }
    zahl_farbe, kachel_bg, kachel_border = akzent_map.get(
        bereich_filter, ("#0f172a", "#ffffff", "#cbd5e1")
    )
    ist_hell = st.session_state.get("user_einstellungen", {}).get("theme_mode") == "hell"
    kachel_text = zahl_farbe if ist_hell else "#f8fafc"
    kachel_label = zahl_farbe if ist_hell else "#cbd5e1"

    with st.container(border=True):
        st.markdown(
            f"""
            <div style="
                {'background:' + kachel_bg + '; border:1px solid ' + kachel_border + '; border-top:4px solid ' + zahl_farbe + '; border-radius:8px; padding:8px 10px; margin-bottom:6px;' if ist_hell else 'padding-bottom:4px;'}
            ">
                <div style="font-size:12px; font-weight:700; color:{kachel_label};">
                    {titel_text}
                </div>
                <div style="font-size:28px; font-weight:800; line-height:1.15; margin-top:2px; color:{kachel_text};">
                    {anzahl_wert}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )
        st.button(
            t("Öffnen →", "Open →"),
            key=key_name,
            use_container_width=True,
            help=t(
                f"Alle {titel_text} anzeigen",
                f"Show all {titel_text}"
            ),
            on_click=zu_vorgaengen_springen,
            args=(bereich_filter, ausblenden_erledigte)
        )


def status_aktualisieren_mit_meldung(vorgang, team_id, neuer_status):
    if not darf_bearbeiten():
        return
    alter_status = vorgang.get("status") or "Offen"
    titel = vorgang.get("titel", t("Vorgang", "Item"))
    kunde = vorgang.get("kunde", "")
    kunde_zusatz = f" ({kunde})" if kunde else ""

    status_aendern(vorgang["id"], team_id, neuer_status)
    undo_merken({
        "typ": "status",
        "id": vorgang["id"],
        "titel": titel,
        "alter_status": alter_status,
        "beschreibung": t(
            f"Status von „{titel}“ auf „{status_label(neuer_status)}“ geändert",
            f"Status of “{titel}” set to “{status_label(neuer_status)}”"
        )
    })
    st.session_state.status_meldung = t(
        f"Status für „{titel}“{kunde_zusatz} auf „{status_label(neuer_status)}“ geändert.",
        f"Status for “{titel}”{kunde_zusatz} set to “{status_label(neuer_status)}”."
    )
    if neuer_status == "Erledigt":
        st.session_state.toast_nachricht = t(
            f"Vorgang „{titel}“ als erledigt markiert!",
            f"Item “{titel}” marked as done!"
        )
    st.rerun()


def faelligkeit_verschieben_mit_meldung(vorgang, team_id, neues_datum, grund_text):
    if not darf_bearbeiten():
        return
    altes_datum = vorgang.get("faelligkeit") or date.today().isoformat()
    titel = vorgang.get("titel", t("Vorgang", "Item"))
    neues_iso = neues_datum.isoformat()

    vorgang_faelligkeit_setzen(vorgang["id"], team_id, neues_iso, grund_text)
    undo_merken({
        "typ": "datum",
        "id": vorgang["id"],
        "titel": titel,
        "altes_datum": altes_datum,
        "beschreibung": t(
            f"Fälligkeit von „{titel}“ auf {neues_datum.strftime('%d.%m.%Y')} gesetzt",
            f"Due date of “{titel}” set to {neues_datum.strftime('%d.%m.%Y')}"
        )
    })
    st.session_state.status_meldung = t(
        f"Fälligkeit für „{titel}“ auf {neues_datum.strftime('%d.%m.%Y')} gesetzt.",
        f"Due date for “{titel}” set to {neues_datum.strftime('%d.%m.%Y')}."
    )
    st.rerun()


def csv_erstellen(eintraege, heute=None):
    puffer = io.StringIO()
    writer = csv.writer(puffer, delimiter=";", lineterminator="\n")
    writer.writerow([
        "ID",
        t("Kunde", "Customer"),
        t("Titel", "Title"),
        t("Art", "Type"),
        t("Status", "Status"),
        t("Priorität", "Priority"),
        t("Fälligkeit", "Due Date"),
        t("Uhrzeit", "Time"),
        t("Zuständig", "Assigned To"),
        t("Eingetragen von", "Created By"),
        t("Notizen", "Notes")
    ])
    for v in eintraege:
        datum_obj = datum_parsen(v.get("faelligkeit"), None)
        datum_str = datum_obj.strftime("%d.%m.%Y") if datum_obj else ""
        prio_eff = effektive_prioritaet(v, heute)
        writer.writerow([
            v.get("id", ""),
            v.get("kunde", ""),
            v.get("titel", ""),
            art_label(v.get("art", "")),
            status_label(v.get("status", "")),
            prio_label(prio_eff),
            datum_str,
            uhrzeit_normalisieren(v.get("uhrzeit")),
            v.get("zustaendig", ""),
            v.get("erstellt_von", ""),
            v.get("notizen") or ""
        ])
    return ("\ufeff" + puffer.getvalue()).encode("utf-8")


def vorgang_anzeigen(v, heute, kompakt=False):
    status_faellig = faelligkeitsstatus(v.get("faelligkeit"), heute)
    datum_obj = datum_parsen(v.get("faelligkeit"), heute)
    uhr_norm = uhrzeit_normalisieren(v.get("uhrzeit"))
    prio_text = effektive_prioritaet(v, heute)
    status_text = v.get("status") or "Offen"
    art_text = v.get("art") or "Sonstiges"
    kunde_text = v.get("kunde") or ""
    titel_text = v.get("titel") or ""
    zustaendig_text = (v.get("zustaendig") or "").strip()
    erstellt_von_text = (v.get("erstellt_von") or "").strip()
    ist_hell = st.session_state.get("user_einstellungen", {}).get("theme_mode") == "hell"
    text_farbe = "#0f172a" if ist_hell else "var(--text-color)"

    badge_text = faellig_label("Erledigt") if status_text == "Erledigt" else faellig_label(status_faellig)
    uhr_zusatz = f" · 🕒 {uhr_norm}" if uhr_norm else ""

    personen_teile = []
    if zustaendig_text:
        personen_teile.append(f"{t('Zuständig', 'Assigned')}: {zustaendig_text}")
    if erstellt_von_text:
        personen_teile.append(f"{t('Eingetragen von', 'Created by')}: {erstellt_von_text}")
    personen_zeile = ""
    if not kompakt and personen_teile:
        personen_zeile = (
            f"<div style='margin-top: 6px; font-size: 13px; color: {text_farbe}; opacity: 0.92;'>"
            f"{' · '.join(personen_teile)}"
            f"</div>"
        )

    bg_stil, border_stil, left_stil = karten_stil_faelligkeit(status_faellig, status_text)
    padding_stil = "8px 12px" if kompakt else "10px 14px"

    st.markdown(
        f"""
        <div style="
            {bg_stil}
            {border_stil}
            {left_stil}
            color: {text_farbe};
            padding: {padding_stil};
            border-radius: 9px;
            margin-bottom: 4px;
        ">
            <div style="font-size: 16px; font-weight: 700; color: {text_farbe};">
                {titel_text} <span style="font-weight: 500; font-size: 14px; color: {text_farbe}; opacity: 0.85;">· {kunde_text}</span>
            </div>
            <div style="margin-top: 7px;">
                <span style="
                    background: {prioritaetsfarbe(prio_text)};
                    color: #ffffff;
                    padding: 3px 8px;
                    border-radius: 5px;
                    font-size: 12px;
                    font-weight: 600;
                ">
                    {prio_label(prio_text)}
                </span>
                <span style="
                    background: {faelligkeitsfarbe(status_faellig, status_text)};
                    color: #ffffff;
                    padding: 3px 8px;
                    border-radius: 5px;
                    font-size: 12px;
                    font-weight: 600;
                    margin-left: 5px;
                ">
                    {badge_text}
                </span>
                <span style="font-size: 13px; margin-left: 8px; color: {text_farbe}; opacity: 0.92;">
                    {art_label(art_text)} · {t('Fällig', 'Due')} {datum_obj.strftime("%d.%m.%Y")}{uhr_zusatz} · {status_label(status_text)}
                </span>
            </div>
            {personen_zeile}
        </div>
        """,
        unsafe_allow_html=True
    )


def vorgang_zeile_mit_aktionen(v, heute, team_id, key_prefix, kompakt=False, hervorgehoben_id=None):
    status_faellig = faelligkeitsstatus(v.get("faelligkeit"), heute)
    status_text = v.get("status") or "Offen"
    rot_aktiv = (status_text != "Erledigt") and (status_faellig in ("Überfällig", "Heute fällig"))
    ist_fokus = hervorgehoben_id is not None and v.get("id") == hervorgehoben_id
    datum_obj = datum_parsen(v.get("faelligkeit"), heute)
    kann_edit = darf_bearbeiten()
    ist_hell = st.session_state.get("user_einstellungen", {}).get("theme_mode") == "hell"

    with st.container(border=True):
        if ist_fokus:
            st.markdown(
                f"""
                <div style="
                    background: {'#dbeafe' if ist_hell else 'rgba(37, 99, 235, 0.16)'};
                    color: {'#1e3a8a' if ist_hell else 'inherit'};
                    border-left: 4px solid #2563eb;
                    padding: 3px 10px;
                    border-radius: 5px;
                    font-size: 12px;
                    font-weight: 700;
                    margin-bottom: 6px;
                ">
                    🎯 {t("Ausgewählter Treffer", "Selected match")}
                </div>
                """,
                unsafe_allow_html=True
            )

        if rot_aktiv:
            st.markdown(
                f"""
                <div style="
                    background: {'#fee2e2' if ist_hell else 'rgba(220, 38, 38, 0.14)'};
                    color: {'#991b1b' if ist_hell else 'inherit'};
                    border-left: 4px solid #dc2626;
                    padding: 2px 8px;
                    border-radius: 4px;
                    font-size: 12px;
                    font-weight: 700;
                    margin-bottom: 6px;
                ">
                    {t("Dringend", "Urgent")} ({faellig_label(status_faellig)})
                </div>
                """,
                unsafe_allow_html=True
            )

        karte_col, aktion_col = st.columns([3.4, 1.4])

        with karte_col:
            vorgang_anzeigen(v, heute, kompakt=kompakt)
            if not kompakt and v.get("notizen"):
                st.caption(f"{t('Notiz', 'Note')}: {v['notizen']}")

        with aktion_col:
            aktueller_status = v.get("status") if v.get("status") in STATI else STATI[0]
            if kann_edit:
                neuer_status = auswahl_ohne_suche(
                    t("Status", "Status"),
                    STATI,
                    aktueller_status,
                    key=f"{key_prefix}_status_{v['id']}",
                    format_func=status_label
                )
                if neuer_status != aktueller_status:
                    status_aktualisieren_mit_meldung(v, team_id, neuer_status)

                if aktueller_status != "Erledigt":
                    if st.button(
                        t("✓ Als erledigt markieren", "✓ Mark as done"),
                        key=f"{key_prefix}_done_{v['id']}",
                        use_container_width=True
                    ):
                        status_aktualisieren_mit_meldung(v, team_id, "Erledigt")

                    q1, q2 = st.columns(2)
                    with q1:
                        if st.button(t("Heute", "Today"), key=f"{key_prefix}_today_{v['id']}", use_container_width=True):
                            faelligkeit_verschieben_mit_meldung(v, team_id, heute, "Auf heute gezogen")
                    with q2:
                        if st.button(t("+1 Tag", "+1 Day"), key=f"{key_prefix}_plus1_{v['id']}", use_container_width=True):
                            faelligkeit_verschieben_mit_meldung(v, team_id, datum_obj + timedelta(days=1), "+1 Tag verschoben")
            else:
                st.caption(t("Nur Lesezugriff (Betrachter)", "Read-only access (Viewer)"))

        if not kompakt:
            hist = historie_laden(v["id"], team_id)
            if hist:
                with st.expander(f"{t('Verlauf', 'History')} ({len(hist)})"):
                    for eintrag in hist[:8]:
                        st.caption(f"• {eintrag['zeitpunkt']} — {eintrag['aktion']}")


def _dash_treffer_filtern(liste, suchbegriff_lower, heute=None):
    if not suchbegriff_lower:
        return liste

    def _passt(v):
        prio_eff = effektive_prioritaet(v, heute)
        feld = " ".join([
            str(v.get("kunde") or ""),
            str(v.get("titel") or ""),
            str(v.get("notizen") or ""),
            str(v.get("zustaendig") or ""),
            str(v.get("erstellt_von") or ""),
            str(v.get("uhrzeit") or ""),
            str(v.get("art") or ""),
            art_label(v.get("art") or ""),
            str(v.get("status") or ""),
            status_label(v.get("status") or ""),
            prio_eff,
            prio_label(prio_eff)
        ]).lower()
        return suchbegriff_lower in feld

    return [v for v in liste if _passt(v)]


@st.fragment
def dashboard_suche_und_listen_fragment(offen_liste, sofort_liste, weitere_liste, heute_datum, aktuelles_team_id, theme_mode="system"):
    theme_css_anwenden(theme_mode)
    st.session_state.setdefault("dash_suche_live", "")
    st.session_state.setdefault("dash_suche_pending", None)
    st.session_state.setdefault("dash_fokus_id", None)

    if st.session_state.dash_suche_pending is not None:
        st.session_state.dash_suche_live = st.session_state.dash_suche_pending
        st.session_state.dash_suche_pending = None

    s_col, c_col = st.columns([5.2, 0.8], vertical_alignment="bottom")
    with s_col:
        eingabe = st.text_input(
            t("🔍 Vorgang finden (Vorschläge ab 3 Zeichen)", "🔍 Find item (suggestions from 3 chars)"),
            value=st.session_state.dash_suche_live,
            placeholder=t(
                "Kunde, Titel, Notiz, Zuständiger, Art oder Status...",
                "Customer, title, note, assignee, type, or status..."
            ),
            key="dash_suche_input"
        )
    with c_col:
        if (eingabe or "").strip() or st.session_state.dash_fokus_id is not None:
            if st.button("✕", key="dash_suche_clear", help=t("Suche & Fokus leeren", "Clear search & focus"), use_container_width=True):
                st.session_state.dash_suche_live = ""
                st.session_state.dash_suche_pending = ""
                st.session_state.dash_fokus_id = None
                st.rerun(scope="fragment")

    if eingabe != st.session_state.dash_suche_live:
        st.session_state.dash_suche_live = eingabe
        st.session_state.dash_fokus_id = None

    roh_suche = (st.session_state.dash_suche_live or "").strip()
    suche_lower = roh_suche.lower()

    if len(suche_lower) >= 3:
        vorschlaege = sorted(
            _dash_treffer_filtern(offen_liste, suche_lower, heute_datum),
            key=lambda x: dashboard_sortierung(x, heute_datum)
        )[:5]
        with st.container(border=True):
            st.caption(
                t(
                    f"Vorschläge für „{roh_suche}“ ({len(vorschlaege)}):",
                    f"Suggestions for “{roh_suche}” ({len(vorschlaege)}):"
                )
            )
            if vorschlaege:
                for idx, item in enumerate(vorschlaege):
                    d_obj = datum_parsen(item.get("faelligkeit"), heute_datum)
                    uhr_norm = uhrzeit_normalisieren(item.get("uhrzeit"))
                    uhr_part = f" · 🕒 {uhr_norm}" if uhr_norm else ""
                    v_label = (
                        f"🎯 {item.get('titel', '')} · {item.get('kunde', '')} "
                        f"({t('Fällig', 'Due')} {d_obj.strftime('%d.%m.%Y')}{uhr_part} · {status_label(item.get('status') or 'Offen')})"
                    )
                    if st.button(v_label, key=f"dash_sug_{item['id']}_{idx}", use_container_width=True):
                        ziel_wert = str(item.get("titel") or item.get("kunde") or "")
                        st.session_state.dash_suche_pending = ziel_wert
                        st.session_state.dash_fokus_id = item.get("id")
                        st.rerun(scope="fragment")
            else:
                st.caption(t("Keine passenden offenen Vorgänge gefunden.", "No matching open items found."))

    fokus_id = st.session_state.dash_fokus_id
    if fokus_id is not None:
        gefiltert_sofort = [v for v in sofort_liste if v.get("id") == fokus_id]
        gefiltert_weitere = [v for v in weitere_liste if v.get("id") == fokus_id]
    elif suche_lower:
        gefiltert_sofort = _dash_treffer_filtern(sofort_liste, suche_lower, heute_datum)
        gefiltert_weitere = _dash_treffer_filtern(weitere_liste, suche_lower, heute_datum)
    else:
        gefiltert_sofort = sofort_liste
        gefiltert_weitere = weitere_liste

    if fokus_id is not None:
        f_col_info, f_col_btn = st.columns([3.8, 1.4], vertical_alignment="center")
        with f_col_info:
            st.info(t("Du siehst gerade den direkt ausgewählten Vorgang.", "Showing the directly selected item."))
        with f_col_btn:
            if st.button(t("Alle Treffer zeigen", "Show all matches"), key="dash_fokus_reset", use_container_width=True):
                st.session_state.dash_fokus_id = None
                st.rerun(scope="fragment")

    kompakt_ansicht = st.checkbox(
        t("Kompakte Kartenansicht", "Compact card view"),
        value=False,
        key="dash_kompakt"
    )

    if not offen_liste:
        st.success(t("Aktuell sind keine offenen Vorgänge vorhanden.", "There are currently no open items."))
    else:
        st.divider()
        st.subheader(t("Sofort handeln (Überfällig & Heute fällig)", "Act now (Overdue & Due Today)"))
        if gefiltert_sofort:
            for v in sorted(gefiltert_sofort, key=lambda x: dashboard_sortierung(x, heute_datum)):
                vorgang_zeile_mit_aktionen(
                    v, heute_datum, aktuelles_team_id, "dash_sofort",
                    kompakt=kompakt_ansicht, hervorgehoben_id=fokus_id
                )
        else:
            st.info(t("Keine überfälligen oder heute fälligen Vorgänge.", "No overdue items or items due today."))

        st.divider()
        st.subheader(t("Weitere offene Vorgänge", "Other Open Items"))
        if gefiltert_weitere:
            for v in sorted(gefiltert_weitere, key=lambda x: dashboard_sortierung(x, heute_datum)):
                vorgang_zeile_mit_aktionen(
                    v, heute_datum, aktuelles_team_id, "dash_weitere",
                    kompakt=kompakt_ansicht, hervorgehoben_id=fokus_id
                )
        else:
            st.info(t("Keine weiteren offenen Vorgänge vorhanden.", "No other open items."))


def monat_verschieben(jahr, monat, delta_monate):
    gesamt = (jahr * 12 + (monat - 1)) + delta_monate
    neues_jahr = gesamt // 12
    neuer_monat = (gesamt % 12) + 1
    return neues_jahr, neuer_monat


def wiedervorlage_datum(basis_datum, tage):
    return basis_datum + timedelta(days=tage)


def vorlage_anwenden(vorlage):
    heute_lokal = date.today()
    st.session_state.neu_titel = t(vorlage["titel_de"], vorlage["titel_en"])
    st.session_state.neu_art = vorlage["art"]
    st.session_state["_pop_val_neu_art_pop"] = vorlage["art"]
    st.session_state.neu_prio = vorlage["prio"]
    st.session_state["_pop_val_neu_prio_pop"] = vorlage["prio"]
    st.session_state.neu_faellig = heute_lokal + timedelta(days=int(vorlage.get("tage") or 1))
    if not (st.session_state.get("neu_notizen") or "").strip():
        st.session_state.neu_notizen = t(vorlage["notiz_de"], vorlage["notiz_en"])
    st.session_state.status_meldung = t(
        f"Vorlage „{t(vorlage['label_de'], vorlage['label_en'])}“ angewendet.",
        f"Applied template “{t(vorlage['label_de'], vorlage['label_en'])}”."
    )


def email_feld_leeren_callback():
    st.session_state.email_import_text = ""
    st.session_state.status_meldung = t("E-Mail-Textfeld geleert.", "Email text box cleared.")


def vorgang_speichern_callback():
    benutzer_id = aktueller_benutzer_id()
    team_id = aktuelles_team_id()
    if not benutzer_id or not team_id or not darf_bearbeiten():
        return

    kunde_sauber = (st.session_state.get("neu_kunde") or "").strip()
    titel_sauber = (st.session_state.get("neu_titel") or "").strip()

    if not kunde_sauber or not titel_sauber:
        st.session_state.neu_fehler_meldung = t(
            "Bitte Kundenname und Titel ausfüllen.",
            "Please enter both customer name and title."
        )
        return

    faellig_wert = st.session_state.get("neu_faellig") or date.today()
    if isinstance(faellig_wert, datetime):
        faellig_wert = faellig_wert.date()

    uhrzeit_aktiv = bool(st.session_state.get("neu_uhrzeit_aktiv", False))
    uhrzeit_wert = st.session_state.get("neu_uhrzeit") if uhrzeit_aktiv else None
    uhrzeit_sauber = uhrzeit_normalisieren(uhrzeit_wert) if uhrzeit_aktiv else ""

    neue_id = vorgang_speichern(
        benutzer_id,
        team_id,
        kunde_sauber,
        titel_sauber,
        st.session_state.get("neu_art") or ARTEN[0],
        st.session_state.get("neu_status") or STATI[0],
        faellig_wert.isoformat(),
        (st.session_state.get("neu_notizen") or "").strip(),
        st.session_state.get("neu_prio") or PRIORITAETEN[1],
        (st.session_state.get("neu_zustaendig") or "").strip(),
        (st.session_state.get("neu_erstellt_von") or "").strip(),
        uhrzeit=uhrzeit_sauber
    )
    undo_merken({
        "typ": "neu",
        "id": neue_id,
        "titel": titel_sauber,
        "beschreibung": t(
            f"„{titel_sauber}“ angelegt",
            f"Created “{titel_sauber}”"
        )
    })

    st.session_state.neu_kunde = ""
    st.session_state.neu_titel = ""
    st.session_state.neu_zustaendig = ""
    st.session_state.neu_erstellt_von = ""
    st.session_state.neu_art = ARTEN[0]
    st.session_state.neu_prio = PRIORITAETEN[1]
    st.session_state.neu_status = STATI[0]
    st.session_state["_pop_val_neu_art_pop"] = ARTEN[0]
    st.session_state["_pop_val_neu_prio_pop"] = PRIORITAETEN[1]
    st.session_state["_pop_val_neu_status_pop"] = STATI[0]
    st.session_state.neu_faellig = date.today()
    st.session_state.neu_uhrzeit_aktiv = False
    st.session_state.neu_uhrzeit = time(9, 0)
    st.session_state.neu_notizen = ""
    st.session_state.email_import_text = ""
    st.session_state.neu_fehler_meldung = None
    st.session_state.toast_nachricht = t(
        f"Auftrag „{titel_sauber}“ gespeichert!",
        f"Item “{titel_sauber}” saved!"
    )
    st.session_state.status_meldung = t(
        f"Vorgang „{titel_sauber}“ für {kunde_sauber} wurde gespeichert.",
        f"Item “{titel_sauber}” for {kunde_sauber} was saved."
    )


def login_ansicht_anzeigen():
    theme_css_anwenden("system")
    l_col1, l_col2, _ = st.columns([4, 2, 1], vertical_alignment="center")
    with l_col1:
        st.title("📋 Goebel Planner")
    with l_col2:
        st.segmented_control(
            t("Sprache", "Language"),
            SPRACHEN,
            key="top_lang_select",
            label_visibility="collapsed"
        )

    einladung_param = str(st.query_params.get("einladung", "") or "").strip()
    einladung_info = einladung_pruefen(einladung_param) if einladung_param else None

    if einladung_param and not einladung_info:
        st.warning(
            t(
                "Der aufgerufene Einladungs-Link ist ungültig oder wurde bereits genutzt.",
                "The invitation link is invalid or has already been used."
            )
        )

    st.write(
        t(
            "Melde dich mit deinem bestehenden Konto an oder registriere einen neuen Zugang.",
            "Sign in with an existing account or register a new one."
        )
    )

    if "auth_mode_control" not in st.session_state:
        st.session_state["auth_mode_control"] = "Registrieren" if einladung_info else "Login"

    modus = st.segmented_control(
        t("Zugang", "Access"),
        ["Login", "Registrieren"],
        key="auth_mode_control",
        format_func=lambda m: t("Anmelden", "Sign In") if m == "Login" else t("Neu registrieren", "Register")
    )

    with st.container(border=True):
        if modus == "Registrieren":
            if einladung_info:
                st.subheader(
                    t(
                        f"Team „{einladung_info.get('team_name') or 'Team'}“ beitreten",
                        f"Join Team “{einladung_info.get('team_name') or 'Team'}”"
                    )
                )
                st.info(
                    t(
                        f"Zugewiesene Rolle über Einladung: {rollen_label(einladung_info['rolle'])}",
                        f"Assigned role via invitation: {rollen_label(einladung_info['rolle'])}"
                    )
                )
            else:
                st.subheader(t("Neues Team & Chef-Konto registrieren", "Register New Team & Owner Account"))

            with st.form("register_form", clear_on_submit=True):
                team_feld = None
                if not einladung_info:
                    team_feld = st.text_input(
                        t("Unternehmen / Teamname", "Company / Team Name"),
                        placeholder=t("z. B. Goebel Vertrieb", "e.g. Goebel Sales")
                    )
                reg_user = st.text_input(t("Benutzername", "Username"))
                reg_pass = st.text_input(
                    t("Passwort (mind. 6 Zeichen)", "Password (min. 6 chars)"),
                    type="password"
                )
                reg_pass2 = st.text_input(
                    t("Passwort wiederholen", "Repeat password"),
                    type="password"
                )
                submitted = st.form_submit_button(
                    t("Team beitreten", "Join Team") if einladung_info else t("Konto registrieren", "Register Account"),
                    type="primary"
                )
                if submitted:
                    if reg_pass != reg_pass2:
                        st.error(
                            t(
                                "Die Passwörter stimmen nicht überein.",
                                "Passwords do not match."
                            )
                        )
                    else:
                        user, fehler = benutzer_registrieren(
                            reg_user,
                            reg_pass,
                            team_name=team_feld,
                            einladung_code=einladung_info["code"] if einladung_info else None
                        )
                        if fehler:
                            st.error(fehler)
                        else:
                            if "einladung" in st.query_params:
                                del st.query_params["einladung"]
                            st.session_state.aktiver_benutzer = user
                            st.session_state.undo_verlauf = []
                            st.session_state.pop("user_einstellungen", None)
                            st.session_state.toast_nachricht = t(
                                f"Willkommen, {user['benutzername']}!",
                                f"Welcome, {user['benutzername']}!"
                            )
                            st.rerun()
        else:
            st.subheader(t("Anmelden", "Sign In"))
            with st.form("login_form", clear_on_submit=False):
                log_user = st.text_input(t("Benutzername", "Username"))
                log_pass = st.text_input(t("Passwort", "Password"), type="password")
                submitted = st.form_submit_button(t("Einloggen", "Sign In"), type="primary")
                if submitted:
                    user, fehler = benutzer_anmelden(log_user, log_pass)
                    if fehler:
                        st.error(fehler)
                    else:
                        st.session_state.aktiver_benutzer = user
                        st.session_state.undo_verlauf = []
                        st.session_state.pop("user_einstellungen", None)
                        st.session_state.toast_nachricht = t(
                            f"Angemeldet als {user['benutzername']}",
                            f"Signed in as {user['benutzername']}"
                        )
                        st.rerun()


# --------------------------------
# LOGIN-PRÜFUNG
# --------------------------------

st.session_state.setdefault("aktiver_benutzer", None)

if not st.session_state.aktiver_benutzer:
    login_ansicht_anzeigen()
    st.stop()

benutzer_id = aktueller_benutzer_id()
team_id = aktuelles_team_id()
benutzername_aktiv = st.session_state.aktiver_benutzer.get("benutzername", "")
team_name_aktiv = st.session_state.aktiver_benutzer.get("team_name", "Goebel Team")
rolle_aktiv = aktuelle_rolle()

if "user_einstellungen" not in st.session_state:
    st.session_state["user_einstellungen"] = benutzer_einstellungen_laden(benutzer_id)

user_einstellungen = st.session_state["user_einstellungen"]
theme_css_anwenden(user_einstellungen["theme_mode"])

# --------------------------------
# NAVIGATION & DATEN
# --------------------------------

if "nav_radio" not in st.session_state:
    st.session_state.nav_radio = SEITEN[0]

st.sidebar.title("📋 Goebel Planner")
st.sidebar.caption(f"{t('Angemeldet als', 'Signed in as')}: **{benutzername_aktiv}**")
st.sidebar.caption(f"{t('Team', 'Team')}: **{team_name_aktiv}** · **{rollen_label(rolle_aktiv)}**")
st.sidebar.caption(
    t(
        f"Datenbank: {'PostgreSQL (Cloud)' if ist_postgres() else 'SQLite (Lokal)'}",
        f"Database: {'PostgreSQL (Cloud)' if ist_postgres() else 'SQLite (Local)'}"
    )
)
if st.sidebar.button(t("Abmelden", "Sign Out"), key="btn_logout", use_container_width=True):
    st.session_state.aktiver_benutzer = None
    st.session_state.undo_verlauf = []
    st.session_state.pop("user_einstellungen", None)
    st.session_state.nav_radio = SEITEN[0]
    st.rerun()

st.sidebar.divider()
st.sidebar.caption(t("Deine offenen Vorgänge im Blick", "Keep track of your open items"))

verfuegbare_seiten = [
    s for s in SEITEN
    if not (s == "Neuer Vorgang" and not darf_bearbeiten())
]
if st.session_state.nav_radio not in verfuegbare_seiten:
    st.session_state.nav_radio = verfuegbare_seiten[0]

seite = st.sidebar.radio(
    t("Navigation", "Navigation"),
    verfuegbare_seiten,
    format_func=seite_label,
    key="nav_radio"
)

st.sidebar.divider()
st.sidebar.caption(
    t(
        "Schnellhilfe: Mit `↩ Rückgängig` oben lassen sich Status-, Datums-, Bearbeitungs- und Löschschritte sofort rückgängig machen.",
        "Quick tip: Use `↩ Undo` above to immediately revert status, due date, edit, and delete actions."
    )
)

kopfleiste_anzeigen(benutzer_id, team_id)

heute = date.today()
vorgaenge = vorgaenge_laden(team_id, benutzer_id=benutzer_id)
offen = [v for v in vorgaenge if v.get("status") != "Erledigt"]
erledigte_vorgaenge = [v for v in vorgaenge if v.get("status") == "Erledigt"]

benachrichtigungen_anzeigen(offen, user_einstellungen)

ueberfaellig = [
    v for v in offen
    if faelligkeitsstatus(v.get("faelligkeit"), heute) == "Überfällig"
]
heute_faellig = [
    v for v in offen
    if faelligkeitsstatus(v.get("faelligkeit"), heute) == "Heute fällig"
]
bald_faellig = [
    v for v in offen
    if faelligkeitsstatus(v.get("faelligkeit"), heute) == "Bald fällig"
]

sofort_handeln = [
    v for v in offen
    if faelligkeitsstatus(v.get("faelligkeit"), heute) in ("Überfällig", "Heute fällig")
]
weitere_offene = [
    v for v in offen
    if faelligkeitsstatus(v.get("faelligkeit"), heute) not in ("Überfällig", "Heute fällig")
]

# --------------------------------
# DASHBOARD
# --------------------------------

if seite == "Dashboard":
    st.title(t(f"Guten Tag, {benutzername_aktiv}!", f"Hello, {benutzername_aktiv}!"))
    st.write(
        t(
            f"Team „{team_name_aktiv}“ · Rolle: {rollen_label(rolle_aktiv)}",
            f"Team “{team_name_aktiv}” · Role: {rollen_label(rolle_aktiv)}"
        )
    )
    st.caption(
        t(
            "Tipp: Klicke auf eine Kachel, um direkt zu den passenden Vorgängen zu springen.",
            "Tip: Click a card to jump straight to those items."
        )
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        dashboard_kennzahl_kachel(
            t("Offene Vorgänge", "Open Items"),
            len(offen),
            "Offen",
            True,
            "dash_jump_offen"
        )
    with k2:
        dashboard_kennzahl_kachel(
            t("Überfällig", "Overdue"),
            len(ueberfaellig),
            "Überfällig",
            True,
            "dash_jump_ueberfaellig"
        )
    with k3:
        dashboard_kennzahl_kachel(
            t("Heute fällig", "Due Today"),
            len(heute_faellig),
            "Heute fällig",
            True,
            "dash_jump_heute"
        )
    with k4:
        dashboard_kennzahl_kachel(
            t("Bald fällig", "Due Soon"),
            len(bald_faellig),
            "Bald fällig",
            True,
            "dash_jump_bald"
        )
    with k5:
        dashboard_kennzahl_kachel(
            t("Erledigt", "Done"),
            len(erledigte_vorgaenge),
            "Erledigt",
            False,
            "dash_jump_erledigt"
        )

    if vorgaenge:
        erledigt_quote = round((len(erledigte_vorgaenge) / len(vorgaenge)) * 100)
        st.caption(
            t(
                f"Erledigt-Quote insgesamt: {len(erledigte_vorgaenge)} von {len(vorgaenge)} Vorgängen ({erledigt_quote} %)",
                f"Overall completion rate: {len(erledigte_vorgaenge)} of {len(vorgaenge)} items ({erledigt_quote}%)"
            )
        )

    dashboard_suche_und_listen_fragment(
        offen,
        sofort_handeln,
        weitere_offene,
        heute,
        team_id,
        theme_mode=user_einstellungen["theme_mode"]
    )

# --------------------------------
# KALENDER
# --------------------------------

elif seite == "Kalender":
    st.title(t("Kalender", "Calendar"))
    st.write(t("Sieh auf einen Blick, welche Vorgänge wann fällig sind.", "See at a glance which items are due when."))

    if "kal_jahr" not in st.session_state:
        st.session_state.kal_jahr = heute.year
    if "kal_monat" not in st.session_state:
        st.session_state.kal_monat = heute.month
    if "ausgewaehltes_datum" not in st.session_state:
        st.session_state.ausgewaehltes_datum = heute.isoformat()

    nur_offene_kal = st.checkbox(
        t("Nur offene Vorgänge im Kalender anzeigen", "Show only open items in calendar"),
        value=True
    )
    kalender_basis = offen if nur_offene_kal else vorgaenge

    vorgaenge_pro_tag = {}
    for v in kalender_basis:
        iso_datum = datum_parsen(v.get("faelligkeit"), heute).isoformat()
        vorgaenge_pro_tag.setdefault(iso_datum, []).append(v)

    nav_prev, nav_titel, nav_next, nav_heute = st.columns([1, 3, 1, 1.2])

    with nav_prev:
        if st.button(t("◀ Vorheriger", "◀ Previous"), use_container_width=True):
            st.session_state.kal_jahr, st.session_state.kal_monat = monat_verschieben(
                st.session_state.kal_jahr, st.session_state.kal_monat, -1
            )
            st.rerun()

    with nav_titel:
        monate_map = MONATSNAMEN_EN if sprache_holen() == "EN" else MONATSNAMEN_DE
        st.markdown(
            f"<h3 style='text-align: center; margin: 0;'>"
            f"{monate_map[st.session_state.kal_monat]} {st.session_state.kal_jahr}"
            f"</h3>",
            unsafe_allow_html=True
        )

    with nav_next:
        if st.button(t("Nächster ▶", "Next ▶"), use_container_width=True):
            st.session_state.kal_jahr, st.session_state.kal_monat = monat_verschieben(
                st.session_state.kal_jahr, st.session_state.kal_monat, 1
            )
            st.rerun()

    with nav_heute:
        if st.button(t("Heute", "Today"), use_container_width=True):
            st.session_state.kal_jahr = heute.year
            st.session_state.kal_monat = heute.month
            st.session_state.ausgewaehltes_datum = heute.isoformat()
            st.rerun()

    st.write("")

    kalender_obj = calendar.Calendar(firstweekday=0)
    wochen = kalender_obj.monthdatescalendar(
        st.session_state.kal_jahr, st.session_state.kal_monat
    )

    kopf_cols = st.columns(7)
    wochentage_aktiv = WOCHENTAGE_KURZ_EN if sprache_holen() == "EN" else WOCHENTAGE_KURZ_DE
    for idx, tag_name in enumerate(wochentage_aktiv):
        kopf_cols[idx].markdown(
            f"<div style='text-align: center; font-weight: 600; padding-bottom: 6px;'>{tag_name}</div>",
            unsafe_allow_html=True
        )

    for woche in wochen:
        tag_cols = st.columns(7)
        for idx, tag_datum in enumerate(woche):
            iso = tag_datum.isoformat()
            treffer = vorgaenge_pro_tag.get(iso, [])
            im_aktuellen_monat = tag_datum.month == st.session_state.kal_monat
            ist_heute = tag_datum == heute
            ist_ausgewaehlt = iso == st.session_state.ausgewaehltes_datum

            marker = ""
            if ist_heute:
                marker += "📍 "
            if treffer:
                marker += f"({len(treffer)})"

            label = f"{tag_datum.day}. {marker}".strip()

            with tag_cols[idx]:
                button_type = "primary" if ist_ausgewaehlt else "secondary"
                if st.button(
                    label,
                    key=f"cal_day_{iso}",
                    use_container_width=True,
                    type=button_type,
                    disabled=not im_aktuellen_monat and not treffer
                ):
                    st.session_state.ausgewaehltes_datum = iso
                    st.rerun()

                if treffer:
                    for item in treffer[:2]:
                        uhr_norm = uhrzeit_normalisieren(item.get("uhrzeit"))
                        uhr_txt = f" {uhr_norm}" if uhr_norm else ""
                        st.caption(f"•{uhr_txt} {item.get('titel', '')} ({item.get('kunde', '')})")
                    if len(treffer) > 2:
                        st.caption(
                            t(f"+ {len(treffer) - 2} weitere", f"+ {len(treffer) - 2} more")
                        )

    st.divider()

    detail_datum = datum_parsen(st.session_state.ausgewaehltes_datum, heute)

    st.subheader(
        t(
            f"Vorgänge am {detail_datum.strftime('%d.%m.%Y')}",
            f"Items on {detail_datum.strftime('%d.%m.%Y')}"
        )
    )
    tages_vorgaenge = sorted(
        vorgaenge_pro_tag.get(detail_datum.isoformat(), []),
        key=lambda x: vorgang_sortierung(x, heute)
    )

    if tages_vorgaenge:
        for v in tages_vorgaenge:
            vorgang_zeile_mit_aktionen(v, heute, team_id, "cal")
    else:
        st.info(
            t(
                "Für diesen Tag sind keine Vorgänge eingetragen.",
                "No items scheduled for this day."
            )
        )

# --------------------------------
# VORGANGSÜBERSICHT
# --------------------------------

elif seite == "Vorgänge":
    st.title(t("Alle Vorgänge", "All Items"))
    st.write(
        t(
            "Hier verwaltest du die Kundenanfragen und Aufgaben deines Teams.",
            "Manage your team's customer inquiries and tasks here."
        )
    )

    if "loesch_bestaetigung_id" not in st.session_state:
        st.session_state.loesch_bestaetigung_id = None
    if "erledigte_loeschen_bestaetigen" not in st.session_state:
        st.session_state.erledigte_loeschen_bestaetigen = False
    if "vorgaenge_bereich_filter" not in st.session_state:
        st.session_state.vorgaenge_bereich_filter = "Alle"
    if "vorgaenge_prio_filter" not in st.session_state:
        st.session_state.vorgaenge_prio_filter = "Alle"
    if "vorgaenge_art_filter" not in st.session_state:
        st.session_state.vorgaenge_art_filter = "Alle"
    if "vorgaenge_erledigte_ausblenden" not in st.session_state:
        st.session_state.vorgaenge_erledigte_ausblenden = True

    kann_edit = darf_bearbeiten()
    kann_del = darf_loeschen()

    if vorgaenge:
        suchbegriff = st.text_input(
            t("🔍 Schnellsuche (Kunde, Titel, Notiz, Zuständig)", "🔍 Quick Search (Customer, Title, Note, Assigned)"),
            value=st.session_state.get("vorgaenge_suche", ""),
            placeholder=t("Tippen zum sofortigen Filtern...", "Type to filter instantly..."),
            key="vorgaenge_suche"
        ).strip().lower()

        f_col1, f_col2, f_col3, f_col4, f_col5 = st.columns([1.35, 1.35, 1.25, 1.05, 1.05])
        with f_col1:
            bereich_filter = auswahl_ohne_suche(
                t("Bereich", "Section"),
                FAELLIGKEITS_FILTER,
                st.session_state.vorgaenge_bereich_filter,
                key="vorgaenge_bereich_filter",
                format_func=faellig_label
            )
            st.session_state.vorgaenge_bereich_filter = bereich_filter

        with f_col2:
            prio_optionen = ["Alle"] + PRIORITAETEN
            prio_filter = auswahl_ohne_suche(
                t("Priorität", "Priority"),
                prio_optionen,
                st.session_state.vorgaenge_prio_filter,
                key="vorgaenge_prio_filter",
                format_func=lambda x: t("Alle", "All") if x == "Alle" else prio_label(x)
            )
            st.session_state.vorgaenge_prio_filter = prio_filter

        with f_col3:
            art_optionen = ["Alle"] + ARTEN
            art_filter = auswahl_ohne_suche(
                t("Art", "Type"),
                art_optionen,
                st.session_state.vorgaenge_art_filter,
                key="vorgaenge_art_filter",
                format_func=lambda x: t("Alle", "All") if x == "Alle" else art_label(x)
            )
            st.session_state.vorgaenge_art_filter = art_filter

        with f_col4:
            erledigte_ausblenden = st.checkbox(
                t("Erledigte ausblenden", "Hide completed"),
                key="vorgaenge_erledigte_ausblenden"
            )
        with f_col5:
            liste_kompakt = st.checkbox(
                t("Kompakte Liste", "Compact list"),
                value=False,
                key="liste_kompakt"
            )

        def passt_bereich(vorgang_obj):
            ist_erledigt = vorgang_obj.get("status") == "Erledigt"
            f_status = faelligkeitsstatus(vorgang_obj.get("faelligkeit"), heute)

            if bereich_filter == "Alle":
                if erledigte_ausblenden and ist_erledigt:
                    return False
                return True
            if bereich_filter == "Offen":
                return not ist_erledigt
            if bereich_filter == "Erledigt":
                return ist_erledigt
            if bereich_filter in ("Überfällig", "Heute fällig", "Bald fällig"):
                return (not ist_erledigt) and (f_status == bereich_filter)
            return True

        def passt_suche(vorgang_obj):
            if not suchbegriff:
                return True
            suchtext = " ".join([
                str(vorgang_obj.get("kunde") or ""),
                str(vorgang_obj.get("titel") or ""),
                str(vorgang_obj.get("notizen") or ""),
                str(vorgang_obj.get("zustaendig") or ""),
                str(vorgang_obj.get("erstellt_von") or ""),
                str(vorgang_obj.get("uhrzeit") or "")
            ]).lower()
            return suchbegriff in suchtext

        gefiltert = [
            v for v in vorgaenge
            if (
                passt_bereich(v)
                and (prio_filter == "Alle" or effektive_prioritaet(v, heute) == prio_filter)
                and (art_filter == "Alle" or v.get("art") == art_filter)
                and passt_suche(v)
            )
        ]

        sortierte_vorgaenge = sorted(
            gefiltert,
            key=lambda v: (v.get("status") == "Erledigt", vorgang_sortierung(v, heute))
        )

        a_col1, a_col2 = st.columns([1.6, 1.8])
        with a_col1:
            st.download_button(
                label=t("📥 CSV herunterladen (aktuelle Auswahl)", "📥 Download CSV (current selection)"),
                data=csv_erstellen(sortierte_vorgaenge, heute),
                file_name=f"followup_vorgaenge_{heute.isoformat()}.csv",
                mime="text/csv"
            )
        with a_col2:
            if erledigte_vorgaenge and kann_del:
                if not st.session_state.erledigte_loeschen_bestaetigen:
                    if st.button(
                        t(
                            f"🗑️ Alle erledigten entfernen ({len(erledigte_vorgaenge)})",
                            f"🗑️ Remove all completed ({len(erledigte_vorgaenge)})"
                        ),
                        key="btn_erledigte_loeschen_anfordern"
                    ):
                        st.session_state.erledigte_loeschen_bestaetigen = True
                        st.rerun()

        if st.session_state.erledigte_loeschen_bestaetigen and kann_del:
            st.warning(
                t(
                    f"{len(erledigte_vorgaenge)} erledigte(n) Vorgang/Vorgänge endgültig aus der Datenbank entfernen?",
                    f"Permanently delete {len(erledigte_vorgaenge)} completed item(s) from the database?"
                )
            )
            c_col1, c_col2, _ = st.columns([1.2, 1.2, 3])
            with c_col1:
                if st.button(
                    t("Endgültig entfernen", "Delete permanently"),
                    key="btn_erledigte_loeschen_bestaetigen",
                    type="primary",
                    use_container_width=True
                ):
                    entfernt = erledigte_vorgaenge_loeschen(team_id)
                    st.session_state.erledigte_loeschen_bestaetigen = False
                    st.session_state.status_meldung = t(
                        f"{entfernt} erledigte(r) Vorgang/Vorgänge endgültig entfernt.",
                        f"{entfernt} completed item(s) permanently deleted."
                    )
                    st.rerun()
            with c_col2:
                if st.button(
                    t("Abbrechen", "Cancel"),
                    key="btn_erledigte_loeschen_abbrechen",
                    use_container_width=True
                ):
                    st.session_state.erledigte_loeschen_bestaetigen = False
                    st.rerun()

        if not sortierte_vorgaenge:
            st.info(
                t(
                    "Keine Vorgänge passen zu den gewählten Filtern.",
                    "No items match the selected filters."
                )
            )

        for v in sortierte_vorgaenge:
            with st.container(border=True):
                col1, col2 = st.columns([3.2, 1.6])

                with col1:
                    vorgang_anzeigen(v, heute, kompakt=liste_kompakt)
                    if not liste_kompakt and v.get("notizen"):
                        st.caption(f"{t('Notiz', 'Note')}: {v['notizen']}")

                with col2:
                    aktueller_status = v.get("status") if v.get("status") in STATI else STATI[0]
                    if kann_edit:
                        neuer_status = auswahl_ohne_suche(
                            t("Status", "Status"),
                            STATI,
                            aktueller_status,
                            key=f"status_{v['id']}",
                            format_func=status_label
                        )
                        if neuer_status != aktueller_status:
                            status_aktualisieren_mit_meldung(v, team_id, neuer_status)

                        if aktueller_status != "Erledigt":
                            if st.button(
                                t("✓ Als erledigt markieren", "✓ Mark as done"),
                                key=f"list_done_{v['id']}",
                                use_container_width=True
                            ):
                                status_aktualisieren_mit_meldung(v, team_id, "Erledigt")

                        edit_key = f"edit_faellig_{v['id']}"
                        edit_uhr_aktiv_key = f"edit_uhr_aktiv_{v['id']}"
                        edit_uhr_val_key = f"edit_uhr_val_{v['id']}"
                        vorhandene_uhr = uhrzeit_normalisieren(v.get("uhrzeit"))

                        st.session_state.setdefault(edit_key, datum_parsen(v.get("faelligkeit"), heute))
                        st.session_state.setdefault(edit_uhr_aktiv_key, bool(vorhandene_uhr))
                        st.session_state.setdefault(edit_uhr_val_key, uhrzeit_parsen(vorhandene_uhr, time(9, 0)))

                        with st.expander(t("Bearbeiten", "Edit")):
                            st.caption(t("Schnelle Wiedervorlage für Fälligkeit:", "Quick reschedule:"))
                            ew1, ew2, ew3 = st.columns(3)
                            with ew1:
                                if st.button(t("Morgen", "Tomorrow"), key=f"ew_1_{v['id']}", use_container_width=True):
                                    st.session_state[edit_key] = wiedervorlage_datum(date.today(), 1)
                                    st.rerun()
                            with ew2:
                                if st.button(t("In 3 Tagen", "In 3 Days"), key=f"ew_3_{v['id']}", use_container_width=True):
                                    st.session_state[edit_key] = wiedervorlage_datum(date.today(), 3)
                                    st.rerun()
                            with ew3:
                                if st.button(t("In 1 Woche", "In 1 Week"), key=f"ew_7_{v['id']}", use_container_width=True):
                                    st.session_state[edit_key] = wiedervorlage_datum(date.today(), 7)
                                    st.rerun()

                            e_uhr_aktiv = st.checkbox(
                                t("Uhrzeit festlegen (optional)", "Set time (optional)"),
                                key=edit_uhr_aktiv_key
                            )
                            e_uhr_zeit = None
                            if e_uhr_aktiv:
                                e_uhr_zeit = st.time_input(
                                    t("Uhrzeit", "Time"),
                                    key=edit_uhr_val_key
                                )

                            with st.form(f"edit_form_{v['id']}"):
                                e_kunde = st.text_input(t("Kunde", "Customer"), value=v.get("kunde", ""))
                                e_titel = st.text_input(t("Titel", "Title"), value=v.get("titel", ""))
                                e_zustaendig = st.text_input(
                                    t("Zuständige Person", "Assigned To"),
                                    value=v.get("zustaendig") or ""
                                )
                                e_erstellt_von = st.text_input(
                                    t("Eingetragen von", "Created By"),
                                    value=v.get("erstellt_von") or ""
                                )
                                e_art = st.selectbox(
                                    t("Art", "Type"),
                                    ARTEN,
                                    index=index_sicher(ARTEN, v.get("art"), 0),
                                    format_func=art_label
                                )
                                e_prio = st.selectbox(
                                    t("Priorität", "Priority"),
                                    PRIORITAETEN,
                                    index=index_sicher(PRIORITAETEN, v.get("prioritaet"), 1),
                                    format_func=prio_label
                                )
                                e_status = st.selectbox(
                                    t("Status", "Status"),
                                    STATI,
                                    index=index_sicher(STATI, v.get("status"), 0),
                                    format_func=status_label
                                )
                                e_faellig = st.date_input(
                                    t("Fälligkeit", "Due Date"),
                                    format="DD.MM.YYYY",
                                    key=edit_key
                                )
                                e_notizen = st.text_area(
                                    t("Notizen", "Notes"),
                                    value=v.get("notizen") or ""
                                )

                                speichern_btn = st.form_submit_button(t("Änderungen speichern", "Save changes"))
                                if speichern_btn:
                                    if e_kunde.strip() and e_titel.strip():
                                        vorher_kopie = dict(v)
                                        neue_uhr_sauber = uhrzeit_normalisieren(e_uhr_zeit) if e_uhr_aktiv else ""
                                        vorgang_aktualisieren(
                                            v["id"],
                                            team_id,
                                            e_kunde.strip(),
                                            e_titel.strip(),
                                            e_art,
                                            e_status,
                                            e_faellig.isoformat(),
                                            e_notizen.strip(),
                                            e_prio,
                                            e_zustaendig.strip(),
                                            e_erstellt_von.strip(),
                                            uhrzeit=neue_uhr_sauber
                                        )
                                        undo_merken({
                                            "typ": "bearbeiten",
                                            "vorher": vorher_kopie,
                                            "beschreibung": t(
                                                f"„{e_titel.strip()}“ bearbeitet",
                                                f"Edited “{e_titel.strip()}”"
                                            )
                                        })
                                        if st.session_state.loesch_bestaetigung_id == v["id"]:
                                            st.session_state.loesch_bestaetigung_id = None
                                        st.session_state.status_meldung = t(
                                            f"Vorgang „{e_titel.strip()}“ wurde aktualisiert.",
                                            f"Item “{e_titel.strip()}” was updated."
                                        )
                                        if e_status == "Erledigt" and vorher_kopie.get("status") != "Erledigt":
                                            st.session_state.toast_nachricht = t(
                                                f"Vorgang „{e_titel.strip()}“ als erledigt markiert!",
                                                f"Item “{e_titel.strip()}” marked as done!"
                                            )
                                        st.rerun()
                                    else:
                                        st.error(
                                            t(
                                                "Kunde und Titel dürfen nicht leer sein.",
                                                "Customer and title cannot be empty."
                                            )
                                        )
                    else:
                        st.caption(t("Nur Lesezugriff (Betrachter)", "Read-only access (Viewer)"))

                    hist = historie_laden(v["id"], team_id)
                    if hist:
                        with st.expander(f"{t('Verlauf', 'History')} ({len(hist)})"):
                            for eintrag in hist[:10]:
                                st.caption(f"• {eintrag['zeitpunkt']} — {eintrag['aktion']}")

                    if kann_del:
                        with st.expander(t("Löschen", "Delete")):
                            if st.session_state.loesch_bestaetigung_id == v["id"]:
                                st.warning(
                                    t(
                                        f"Vorgang „{v.get('titel', '')}“ wirklich endgültig löschen?",
                                        f"Permanently delete item “{v.get('titel', '')}”?"
                                    )
                                )
                                b_col1, b_col2 = st.columns(2)
                                with b_col1:
                                    if st.button(
                                        t("Endgültig löschen", "Delete permanently"),
                                        key=f"confirm_del_{v['id']}",
                                        type="primary",
                                        use_container_width=True
                                    ):
                                        geloeschter_datensatz = dict(v)
                                        vorgang_loeschen(v["id"], team_id)
                                        undo_merken({
                                            "typ": "loeschen",
                                            "daten": geloeschter_datensatz,
                                            "beschreibung": t(
                                                f"„{geloeschter_datensatz.get('titel', '')}“ gelöscht",
                                                f"Deleted “{geloeschter_datensatz.get('titel', '')}”"
                                            )
                                        })
                                        st.session_state.loesch_bestaetigung_id = None
                                        st.session_state.status_meldung = t(
                                            f"Vorgang „{geloeschter_datensatz.get('titel', '')}“ wurde gelöscht.",
                                            f"Item “{geloeschter_datensatz.get('titel', '')}” was deleted."
                                        )
                                        st.rerun()
                                with b_col2:
                                    if st.button(
                                        t("Abbrechen", "Cancel"),
                                        key=f"cancel_del_{v['id']}",
                                        use_container_width=True
                                    ):
                                        st.session_state.loesch_bestaetigung_id = None
                                        st.rerun()
                            else:
                                if st.button(
                                    t("Löschen anfordern", "Request delete"),
                                    key=f"del_{v['id']}",
                                    use_container_width=True
                                ):
                                    st.session_state.loesch_bestaetigung_id = v["id"]
                                    st.rerun()
    else:
        st.info(t("Es wurden noch keine Vorgänge angelegt.", "No items have been created yet."))

# --------------------------------
# AUSWERTUNG
# --------------------------------

elif seite == "Auswertung":
    st.title(t("Auswertung", "Analytics"))
    st.write(
        t(
            "Überblick nach Kunden, Status und Dringlichkeit.",
            "Overview by customer, status, and urgency."
        )
    )

    if not vorgaenge:
        st.info(t("Noch keine Daten für eine Auswertung vorhanden.", "No data available for analytics yet."))
    else:
        kunden_daten = {}
        for v in vorgaenge:
            k_name = (v.get("kunde") or t("Ohne Kunde", "No Customer")).strip() or t("Ohne Kunde", "No Customer")
            eintrag = kunden_daten.setdefault(
                k_name,
                {
                    t("Kunde", "Customer"): k_name,
                    t("Gesamt", "Total"): 0,
                    t("Offen", "Open"): 0,
                    t("Dringend", "Urgent"): 0,
                    t("Erledigt", "Done"): 0
                }
            )
            eintrag[t("Gesamt", "Total")] += 1
            if v.get("status") == "Erledigt":
                eintrag[t("Erledigt", "Done")] += 1
            else:
                eintrag[t("Offen", "Open")] += 1
                if faelligkeitsstatus(v.get("faelligkeit"), heute) in ("Überfällig", "Heute fällig"):
                    eintrag[t("Dringend", "Urgent")] += 1

        tabelle = sorted(
            kunden_daten.values(),
            key=lambda x: (-x[t("Dringend", "Urgent")], -x[t("Offen", "Open")], x[t("Kunde", "Customer")].lower())
        )
        st.subheader(t("Übersicht nach Kunden", "Overview by Customer"))
        st.dataframe(tabelle, use_container_width=True, hide_index=True)

        st.subheader(t("Verteilung nach Status", "Breakdown by Status"))
        s1, s2, s3 = st.columns(3)
        s1.metric(status_label("Offen"), sum(1 for v in vorgaenge if v.get("status") == "Offen"))
        s2.metric(
            status_label("Warten auf Rückmeldung"),
            sum(1 for v in vorgaenge if v.get("status") == "Warten auf Rückmeldung")
        )
        s3.metric(status_label("Erledigt"), len(erledigte_vorgaenge))

# --------------------------------
# NEUEN VORGANG ERSTELLEN
# --------------------------------

elif seite == "Neuer Vorgang":
    if not darf_bearbeiten():
        st.warning(
            t(
                "Als Betrachter hast du nur Lesezugriff und kannst keine neuen Vorgänge anlegen.",
                "As a Viewer, you have read-only access and cannot create new items."
            )
        )
        st.stop()

    st.title(t("Neuen Vorgang erstellen", "Create New Item"))
    st.write(
        t(
            "Lege einen neuen Kundenkontakt oder eine Aufgabe für dein Team an.",
            "Create a new customer contact or task for your team."
        )
    )

    st.session_state.setdefault("email_import_text", "")
    st.session_state.setdefault("imap_nachrichten", [])
    st.session_state.setdefault("imap_auswahl_label", None)
    st.session_state.setdefault("neu_kunde", "")
    st.session_state.setdefault("neu_titel", "")
    st.session_state.setdefault("neu_zustaendig", "")
    st.session_state.setdefault("neu_erstellt_von", "")
    st.session_state.setdefault("neu_art", ARTEN[0])
    st.session_state.setdefault("neu_prio", PRIORITAETEN[1])
    st.session_state.setdefault("neu_status", STATI[0])
    st.session_state.setdefault("neu_faellig", date.today())
    st.session_state.setdefault("neu_uhrzeit_aktiv", False)
    st.session_state.setdefault("neu_uhrzeit", time(9, 0))
    st.session_state.setdefault("neu_notizen", "")
    st.session_state.setdefault("neu_fehler_meldung", None)

    if st.session_state.neu_fehler_meldung:
        st.error(st.session_state.neu_fehler_meldung)
        st.session_state.neu_fehler_meldung = None

    st.caption(t("Schnell-Vorlagen:", "Quick Templates:"))
    vorlage_cols = st.columns(len(SCHNELL_VORLAGEN))
    for idx, vorlage in enumerate(SCHNELL_VORLAGEN):
        with vorlage_cols[idx]:
            if st.button(
                t(vorlage["label_de"], vorlage["label_en"]),
                key=f"vorlage_btn_{vorlage['id']}",
                use_container_width=True
            ):
                vorlage_anwenden(vorlage)
                st.rerun()

    with st.container(border=True):
        st.subheader(t("Direkt aus E-Mail übernehmen", "Import Directly from Email"))

        with st.expander(t("IMAP-Postfach abrufen", "Fetch IMAP Mailbox")):
            st.caption(
                t(
                    "Nutzt die Umgebungsvariablen IMAP_HOST, IMAP_PORT (Standard 993), IMAP_USER, IMAP_PASSWORD und optional IMAP_MAILBOX.",
                    "Uses environment variables IMAP_HOST, IMAP_PORT (default 993), IMAP_USER, IMAP_PASSWORD, and optional IMAP_MAILBOX."
                )
            )
            ic1, ic2, ic3 = st.columns([1.2, 1.4, 1.4])
            with ic1:
                imap_anzahl = st.number_input(
                    t("Anzahl", "Count"),
                    min_value=1,
                    max_value=30,
                    value=10,
                    step=1,
                    key="imap_limit"
                )
            with ic2:
                st.write("")
                st.write("")
                nur_neu = st.checkbox(
                    t("Nur ungelesene", "Unread only"),
                    value=True,
                    key="imap_nur_ungelesen"
                )
            with ic3:
                st.write("")
                st.write("")
                if st.button(
                    t("Postfach laden", "Load Mailbox"),
                    key="btn_imap_laden",
                    use_container_width=True
                ):
                    geladen, fehler = imap_nachrichten_laden(limit=int(imap_anzahl), nur_ungelesen=nur_neu)
                    if fehler:
                        st.warning(fehler)
                    else:
                        st.session_state.imap_nachrichten = geladen
                        st.session_state.imap_auswahl_label = geladen[0]["label"] if geladen else None
                        st.session_state.status_meldung = t(
                            f"{len(geladen)} E-Mail(s) aus dem Postfach geladen.",
                            f"Loaded {len(geladen)} email(s) from mailbox."
                        )
                        st.rerun()

            if st.session_state.imap_nachrichten:
                auswahl_labels = [m["label"] for m in st.session_state.imap_nachrichten]
                gewaehlt_label = auswahl_ohne_suche(
                    t("Nachricht", "Message"),
                    auswahl_labels,
                    st.session_state.imap_auswahl_label or auswahl_labels[0],
                    key="imap_auswahl_pop"
                )
                st.session_state.imap_auswahl_label = gewaehlt_label

                treffer_mail = next(
                    (m for m in st.session_state.imap_nachrichten if m["label"] == gewaehlt_label),
                    None
                )
                if treffer_mail and st.button(
                    t("Ausgewählte E-Mail ins Textfeld laden", "Load selected email into text box"),
                    key="btn_imap_uebernehmen"
                ):
                    st.session_state.email_import_text = treffer_mail["rohtext"]
                    st.session_state.status_meldung = t(
                        "E-Mail aus Postfach in das Textfeld geladen.",
                        "Email from mailbox loaded into text box."
                    )
                    st.rerun()

        st.text_area(
            t("E-Mail-Text hier einfügen", "Paste email text here"),
            key="email_import_text",
            height=130,
            placeholder=t(
                "Von: Max Mustermann <max@firma.de>\nBetreff: Angebot für neue Anlage\nBitte bis 15.01.2027 um 14:30 prüfen.",
                "From: Max Mustermann <max@company.com>\nSubject: Quote for new system\nPlease review by 15.01.2027 at 14:30."
            )
        )
        imp_col1, imp_col2, _ = st.columns([1.6, 1.4, 2.5])
        with imp_col1:
            if st.button(
                t("Aus E-Mail ausfüllen", "Fill from email"),
                key="btn_email_ausfuellen",
                use_container_width=True
            ):
                roh = st.session_state.get("email_import_text", "")
                if roh.strip():
                    daten = email_daten_extrahieren(roh)
                    st.session_state.neu_kunde = daten["kunde"]
                    st.session_state.neu_titel = daten["titel"]
                    st.session_state.neu_art = daten["art"]
                    st.session_state["_pop_val_neu_art_pop"] = daten["art"]
                    st.session_state.neu_faellig = daten["faelligkeit"]
                    if daten.get("uhrzeit"):
                        st.session_state.neu_uhrzeit_aktiv = True
                        st.session_state.neu_uhrzeit = uhrzeit_parsen(daten["uhrzeit"], time(9, 0))
                    st.session_state.neu_notizen = daten["notizen"]
                    quelle_anzeige = t("KI", "AI") if daten.get("quelle") == "KI" else t("Regeln", "Rules")
                    st.session_state.status_meldung = t(
                        f"Felder aus E-Mail übernommen (Erkennung: {quelle_anzeige}).",
                        f"Fields populated from email (Detection: {quelle_anzeige})."
                    )
                    st.rerun()
                else:
                    st.warning(
                        t(
                            "Bitte zuerst einen Text in das Feld oben einfügen.",
                            "Please paste text into the box above first."
                        )
                    )
        with imp_col2:
            st.button(
                t("Textfeld leeren", "Clear text box"),
                key="btn_email_leeren",
                use_container_width=True,
                on_click=email_feld_leeren_callback
            )

    st.divider()

    st.text_input(t("Kundenname", "Customer Name"), key="neu_kunde")
    st.text_input(
        t("Titel des Vorgangs", "Item Title"),
        placeholder=t("z. B. Angebot für neue IT-Anlage", "e.g. Quote for new IT system"),
        key="neu_titel"
    )
    p_col1, p_col2 = st.columns(2)
    with p_col1:
        st.text_input(
            t("Zuständige Person", "Assigned To"),
            placeholder=t("z. B. Max Mustermann", "e.g. Max Mustermann"),
            key="neu_zustaendig"
        )
    with p_col2:
        st.text_input(
            t("Eingetragen von", "Created By"),
            placeholder=t("z. B. Anna Schmidt", "e.g. Anna Schmidt"),
            key="neu_erstellt_von"
        )

    neue_art = auswahl_ohne_suche(
        t("Art des Vorgangs", "Item Type"),
        ARTEN,
        st.session_state.neu_art,
        key="neu_art_pop",
        format_func=art_label
    )
    st.session_state.neu_art = neue_art

    neue_prio = auswahl_ohne_suche(
        t("Priorität", "Priority"),
        PRIORITAETEN,
        st.session_state.neu_prio,
        key="neu_prio_pop",
        format_func=prio_label
    )
    st.session_state.neu_prio = neue_prio

    neuen_status = auswahl_ohne_suche(
        t("Aktueller Status", "Current Status"),
        STATI,
        st.session_state.neu_status,
        key="neu_status_pop",
        format_func=status_label
    )
    st.session_state.neu_status = neuen_status

    st.write(t("Schnelle Wiedervorlage:", "Quick reschedule:"))
    wv1, wv2, wv3 = st.columns(3)
    with wv1:
        if st.button(t("Morgen", "Tomorrow"), key="wv_1_neu", use_container_width=True):
            st.session_state.neu_faellig = wiedervorlage_datum(date.today(), 1)
            st.rerun()
    with wv2:
        if st.button(t("In 3 Tagen", "In 3 Days"), key="wv_3_neu", use_container_width=True):
            st.session_state.neu_faellig = wiedervorlage_datum(date.today(), 3)
            st.rerun()
    with wv3:
        if st.button(t("In 1 Woche", "In 1 Week"), key="wv_7_neu", use_container_width=True):
            st.session_state.neu_faellig = wiedervorlage_datum(date.today(), 7)
            st.rerun()

    st.date_input(
        t("Fälligkeitsdatum", "Due Date"),
        format="DD.MM.YYYY",
        key="neu_faellig"
    )

    st.checkbox(
        t("Uhrzeit festlegen (optional)", "Set time (optional)"),
        key="neu_uhrzeit_aktiv"
    )
    if st.session_state.neu_uhrzeit_aktiv:
        st.time_input(
            t("Uhrzeit", "Time"),
            key="neu_uhrzeit"
        )

    st.text_area(t("Notizen (optional)", "Notes (optional)"), key="neu_notizen")

    st.button(
        t("Vorgang speichern", "Save Item"),
        use_container_width=True,
        type="primary",
        on_click=vorgang_speichern_callback
    )

# --------------------------------
# TEAM & ROLLEN
# --------------------------------

elif seite == "Team":
    st.title(t("Team & Rollen", "Team & Roles"))
    st.write(
        t(
            f"Team: **{team_name_aktiv}** · Deine Rolle: **{rollen_label(rolle_aktiv)}**",
            f"Team: **{team_name_aktiv}** · Your Role: **{rollen_label(rolle_aktiv)}**"
        )
    )

    mitglieder = team_mitglieder_laden(team_id)
    st.subheader(t("Teammitglieder", "Team Members"))
    for m in mitglieder:
        with st.container(border=True):
            mc1, mc2, mc3 = st.columns([2.5, 1.5, 1.5])
            with mc1:
                st.markdown(f"**{m['benutzername']}**")
                st.caption(f"{t('Seit', 'Since')}: {m.get('erstellt_am') or '-'}")
            with mc2:
                st.write(f"{t('Rolle', 'Role')}: **{rollen_label(m.get('rolle'))}**")
            with mc3:
                if ist_chef() and m["id"] != benutzer_id:
                    akt_r = m.get("rolle") if m.get("rolle") in ROLLEN else "mitarbeiter"
                    neue_r = st.selectbox(
                        t("Rolle ändern", "Change role"),
                        ROLLEN,
                        index=index_sicher(ROLLEN, akt_r, 1),
                        format_func=rollen_label,
                        key=f"role_sel_{m['id']}"
                    )
                    if neue_r != akt_r:
                        benutzer_rolle_setzen(m["id"], team_id, neue_r)
                        st.session_state.status_meldung = t(
                            f"Rolle für {m['benutzername']} auf {rollen_label(neue_r)} gesetzt.",
                            f"Role for {m['benutzername']} set to {rollen_label(neue_r)}."
                        )
                        st.rerun()

    if ist_chef():
        st.divider()
        st.subheader(t("Einladungs-Link erstellen", "Create Invitation Link"))
        basis_url = st.text_input(
            t("App-URL überschreiben (falls automatisch erkannte URL abweicht)", "Override App URL (if auto-detected URL differs)"),
            value=st.session_state.get("team_base_url", ""),
            placeholder=app_basis_url_erkennen(""),
            key="team_base_url"
        ).strip()

        inv_rolle = st.selectbox(
            t("Rolle für eingeladene Person", "Role for invited person"),
            ["mitarbeiter", "betrachter", "chef"],
            format_func=rollen_label,
            key="inv_rolle_select"
        )

        if st.button(t("Neuen Einladungs-Link erzeugen", "Generate Invitation Link"), type="primary"):
            code_neu = einladung_erstellen(team_id, inv_rolle, benutzer_id)
            st.session_state.letzter_einladungs_code = code_neu
            st.session_state.status_meldung = t(
                f"Einladungs-Link für Rolle „{rollen_label(inv_rolle)}“ erstellt.",
                f"Invitation link created for role “{rollen_label(inv_rolle)}”."
            )
            st.rerun()

        code_anzeige = st.session_state.get("letzter_einladungs_code")
        if code_anzeige:
            voller_link = einladungs_url_bauen(code_anzeige, basis_url)
            st.code(voller_link, language="text")
            st.link_button(
                t("🔗 Einladungs-Link direkt öffnen", "🔗 Open Invitation Link"),
                voller_link
            )
            st.caption(
                t(
                    "Teile diesen vollständigen Link mit dem neuen Teammitglied. Beim Öffnen öffnet sich direkt die Registrierung mit zugewiesener Rolle – über den Tab daneben geht auch die Anmeldung.",
                    "Share this full link with the new team member. Opening it goes straight to registration with the assigned role – use the tab next to it to sign in."
                )
            )

        st.divider()
        st.subheader(t("Neuen Account direkt anlegen", "Create Account Directly"))
        with st.form("chef_create_user_form", clear_on_submit=True):
            neu_u_name = st.text_input(t("Benutzername", "Username"))
            neu_u_pass = st.text_input(t("Startpasswort (mind. 6 Zeichen)", "Initial password (min. 6 chars)"), type="password")
            neu_u_rolle = st.selectbox(
                t("Rolle zuweisen", "Assign role"),
                ["mitarbeiter", "betrachter", "chef"],
                format_func=rollen_label
            )
            create_btn = st.form_submit_button(t("Account anlegen", "Create Account"), type="primary")
            if create_btn:
                created_user, fehler = benutzer_mit_rolle_anlegen(neu_u_name, neu_u_pass, team_id, neu_u_rolle)
                if fehler:
                    st.error(fehler)
                else:
                    st.session_state.status_meldung = t(
                        f"Account „{created_user['benutzername']}“ mit Rolle „{rollen_label(neu_u_rolle)}“ angelegt.",
                        f"Account “{created_user['benutzername']}” created with role “{rollen_label(neu_u_rolle)}”."
                    )
                    st.rerun()

        einladungen = einladungen_laden(team_id)
        if einladungen:
            st.divider()
            st.subheader(t("Bisherige Einladungen", "Previous Invitations"))
            for inv in einladungen[:10]:
                status_inv = (
                    t(f"Verwendet von {inv.get('verwendet_von') or '-'}", f"Used by {inv.get('verwendet_von') or '-'}")
                    if int(inv.get("verwendet") or 0) == 1
                    else t("Offen", "Unused")
                )
                link_inv = einladungs_url_bauen(inv["code"], basis_url)
                st.caption(
                    f"• {link_inv} · {t('Rolle', 'Role')}: {rollen_label(inv.get('rolle'))} · {status_inv}"
                )
    else:
        st.info(
            t(
                "Nur der Chef kann neue Accounts anlegen, Rollen ändern oder Einladungs-Links erstellen.",
                "Only the Owner/Lead can create accounts, change roles, or generate invitation links."
            )
        )

# --------------------------------
# EINSTELLUNGEN
# --------------------------------

elif seite == "Einstellungen":
    st.title(t("Einstellungen", "Settings"))
    st.write(
        t(
            "Passe Design und Benachrichtigungen für dein Konto an.",
            "Customize appearance and notifications for your account."
        )
    )

    with st.form("settings_form", clear_on_submit=False):
        st.subheader(t("🎨 Design", "🎨 Appearance"))
        gewaehltes_theme = st.radio(
            t("Darstellung", "Theme"),
            THEME_MODI,
            index=index_sicher(THEME_MODI, user_einstellungen["theme_mode"], 0),
            format_func=theme_label,
            horizontal=True
        )

        st.divider()
        st.subheader(t("🔔 Benachrichtigungen", "🔔 Notifications"))
        set_notif_on = st.toggle(
            t("In-App-Erinnerungen aktivieren", "Enable in-app reminders"),
            value=user_einstellungen["notif_enabled"]
        )
        set_notif_lead = st.selectbox(
            t("Wann erinnern?", "When to remind?"),
            VORLAUF_OPTIONEN,
            index=index_sicher(VORLAUF_OPTIONEN, user_einstellungen["notif_lead_minutes"], 3),
            format_func=vorlauf_label
        )
        set_notif_browser = st.toggle(
            t(
                "Zusätzlich Browser-Benachrichtigungen anzeigen (wenn Tab offen)",
                "Also show browser notifications (while tab is open)"
            ),
            value=user_einstellungen["notif_browser"]
        )

        gespeichert = st.form_submit_button(
            t("Einstellungen speichern", "Save Settings"),
            type="primary",
            use_container_width=True
        )

    if gespeichert:
        ok = benutzer_einstellungen_speichern(
            benutzer_id,
            gewaehltes_theme,
            bool(set_notif_on),
            int(set_notif_lead),
            bool(set_notif_browser)
        )
        if ok:
            st.session_state["user_einstellungen"] = benutzer_einstellungen_laden(benutzer_id)
            st.session_state.notif_gesendet_keys = set()
            st.session_state.status_meldung = t(
                "Einstellungen dauerhaft gespeichert.",
                "Settings saved permanently."
            )
            st.session_state.toast_nachricht = t(
                "Einstellungen gespeichert",
                "Settings saved"
            )
            st.rerun()
        else:
            st.error(
                t(
                    "Konnte Einstellungen nicht in der Datenbank speichern.",
                    "Could not save settings to database."
                )
            )

    st.divider()
    if st.button(t("🔔 Test-Benachrichtigung senden", "🔔 Send Test Notification"), use_container_width=True):
        st.toast(
            t("Test-Benachrichtigung: So sieht ein Hinweis im Planner aus!", "Test notification: This is how a reminder looks!"),
            icon="🔔"
        )
        if user_einstellungen.get("notif_browser", False):
            _browser_notification_js([(
                "Goebel Planner – Test",
                t("Browser-Benachrichtigungen funktionieren!", "Browser notifications are working!")
            )])
        else:
            st.info(
                t(
                    "Aktiviere oben Browser-Benachrichtigungen und speichere, um auch eine Browser-Meldung zu testen.",
                    "Enable browser notifications above and save to test a browser notification too."
                )
            )

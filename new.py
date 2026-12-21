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
from datetime import date, datetime, timedelta
from email.header import decode_header
from urllib import error, request

import streamlit as st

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
    page_title="FollowUp",
    page_icon="📋",
    layout="wide"
)

DB_NAME = "followup.db"

SPRACHEN = ["DE", "EN"]

SEITEN = ["Dashboard", "Kalender", "Vorgänge", "Auswertung", "Neuer Vorgang"]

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

WOCHENTAGE_KURZ_DE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
WOCHENTAGE_KURZ_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

MONATSNAMEN_DE = {
    1: "Januar",
    2: "Februar",
    3: "März",
    4: "April",
    5: "Mai",
    6: "Juni",
    7: "Juli",
    8: "August",
    9: "September",
    10: "Oktober",
    11: "November",
    12: "Dezember"
}

MONATSNAMEN_EN = {
    1: "January",
    2: "February",
    3: "March",
    4: "April",
    5: "May",
    6: "June",
    7: "July",
    8: "August",
    9: "September",
    10: "October",
    11: "November",
    12: "December"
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
        "Neuer Vorgang": t("Neuer Vorgang", "New Item")
    }
    return mapping.get(seite_key, seite_key)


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
# DATENBANK (POSTGRESQL / SQLITE), AUTH & HISTORIE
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


def benutzer_registrieren(benutzername, passwort):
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
            INSERT INTO benutzer (benutzername, passwort_hash, salt, erstellt_am)
            VALUES (?, ?, ?, ?)
            RETURNING id
        """, (sauber, hash_hex, salt_hex, zeitstempel_jetzt())).fetchone()
        neue_id = zeile["id"]
    else:
        cur = conn.execute("""
            INSERT INTO benutzer (benutzername, passwort_hash, salt, erstellt_am)
            VALUES (?, ?, ?, ?)
        """, (sauber, hash_hex, salt_hex, zeitstempel_jetzt()))
        neue_id = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": neue_id, "benutzername": sauber}, None


def benutzer_anmelden(benutzername, passwort):
    sauber = (benutzername or "").strip().lower()
    if not sauber or not passwort:
        return None, t(
            "Bitte Benutzername und Passwort eingeben.",
            "Please enter both username and password."
        )

    conn = verbindung_holen()
    zeile = conn.execute(
        "SELECT id, benutzername, passwort_hash, salt FROM benutzer WHERE benutzername = ?",
        (sauber,)
    ).fetchone()
    conn.close()

    if not zeile or not passwort_pruefen(passwort, zeile["salt"], zeile["passwort_hash"]):
        return None, t(
            "Benutzername oder Passwort ist falsch.",
            "Username or password is incorrect."
        )

    return {"id": zeile["id"], "benutzername": zeile["benutzername"]}, None


def aktueller_benutzer_id():
    user = st.session_state.get("aktiver_benutzer")
    return user["id"] if user else None


def historie_eintragen(vorgang_id, aktion_text):
    if not vorgang_id:
        return
    conn = verbindung_holen()
    conn.execute("""
        INSERT INTO vorgaenge_historie (vorgang_id, zeitpunkt, aktion)
        VALUES (?, ?, ?)
    """, (vorgang_id, zeitstempel_jetzt(), aktion_text))
    conn.commit()
    conn.close()


def historie_laden(vorgang_id, benutzer_id):
    if not benutzer_id:
        return []
    conn = verbindung_holen()
    zeilen = conn.execute("""
        SELECT h.id, h.vorgang_id, h.zeitpunkt, h.aktion
        FROM vorgaenge_historie h
        JOIN vorgaenge v ON v.id = h.vorgang_id
        WHERE h.vorgang_id = ? AND v.benutzer_id = ?
        ORDER BY h.id DESC
    """, (vorgang_id, benutzer_id)).fetchall()
    conn.close()
    return [dict(z) for z in zeilen]


def datenbank_starten():
    conn = verbindung_holen()

    if conn.pg:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS benutzer (
                id SERIAL PRIMARY KEY,
                benutzername TEXT NOT NULL UNIQUE,
                passwort_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                erstellt_am TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vorgaenge (
                id SERIAL PRIMARY KEY,
                benutzer_id INTEGER,
                kunde TEXT NOT NULL,
                titel TEXT NOT NULL,
                art TEXT NOT NULL,
                status TEXT NOT NULL,
                faelligkeit TEXT NOT NULL,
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
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS benutzer_id INTEGER")
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS prioritaet TEXT DEFAULT 'Wichtig'")
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS zustaendig TEXT DEFAULT ''")
        conn.execute("ALTER TABLE vorgaenge ADD COLUMN IF NOT EXISTS erstellt_von TEXT DEFAULT ''")
    else:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS benutzer (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                benutzername TEXT NOT NULL UNIQUE,
                passwort_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                erstellt_am TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vorgaenge (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                benutzer_id INTEGER,
                kunde TEXT NOT NULL,
                titel TEXT NOT NULL,
                art TEXT NOT NULL,
                status TEXT NOT NULL,
                faelligkeit TEXT NOT NULL,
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

        spalten = [
            zeile["name"]
            for zeile in conn.execute("PRAGMA table_info(vorgaenge)").fetchall()
        ]
        if "benutzer_id" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN benutzer_id INTEGER")
        if "prioritaet" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN prioritaet TEXT DEFAULT 'Wichtig'")
        if "zustaendig" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN zustaendig TEXT DEFAULT ''")
        if "erstellt_von" not in spalten:
            conn.execute("ALTER TABLE vorgaenge ADD COLUMN erstellt_von TEXT DEFAULT ''")

    conn.commit()
    conn.close()


def vorgang_speichern(
    benutzer_id, kunde, titel, art, status, faelligkeit,
    notizen, prioritaet, zustaendig, erstellt_von
):
    conn = verbindung_holen()
    if conn.pg:
        zeile = conn.execute("""
            INSERT INTO vorgaenge
            (benutzer_id, kunde, titel, art, status, faelligkeit, notizen, prioritaet, zustaendig, erstellt_von)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
        """, (
            benutzer_id, kunde, titel, art, status, faelligkeit,
            notizen, prioritaet, zustaendig, erstellt_von
        )).fetchone()
        neue_id = zeile["id"]
    else:
        cur = conn.execute("""
            INSERT INTO vorgaenge
            (benutzer_id, kunde, titel, art, status, faelligkeit, notizen, prioritaet, zustaendig, erstellt_von)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            benutzer_id, kunde, titel, art, status, faelligkeit,
            notizen, prioritaet, zustaendig, erstellt_von
        ))
        neue_id = cur.lastrowid
    conn.commit()
    conn.close()
    historie_eintragen(neue_id, f"Angelegt (Status: {status}, Fällig: {faelligkeit})")
    return neue_id


def vorgang_mit_id_einfuegen(vorgang_daten, benutzer_id):
    conn = verbindung_holen()
    if conn.pg:
        conn.execute("""
            INSERT INTO vorgaenge
            (id, benutzer_id, kunde, titel, art, status, faelligkeit, notizen, prioritaet, zustaendig, erstellt_von)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (id) DO UPDATE SET
                benutzer_id = EXCLUDED.benutzer_id,
                kunde = EXCLUDED.kunde,
                titel = EXCLUDED.titel,
                art = EXCLUDED.art,
                status = EXCLUDED.status,
                faelligkeit = EXCLUDED.faelligkeit,
                notizen = EXCLUDED.notizen,
                prioritaet = EXCLUDED.prioritaet,
                zustaendig = EXCLUDED.zustaendig,
                erstellt_von = EXCLUDED.erstellt_von
        """, (
            vorgang_daten["id"],
            benutzer_id,
            vorgang_daten["kunde"],
            vorgang_daten["titel"],
            vorgang_daten["art"],
            vorgang_daten["status"],
            vorgang_daten["faelligkeit"],
            vorgang_daten.get("notizen") or "",
            vorgang_daten.get("prioritaet") or "Wichtig",
            vorgang_daten.get("zustaendig") or "",
            vorgang_daten.get("erstellt_von") or ""
        ))
    else:
        conn.execute("""
            INSERT OR REPLACE INTO vorgaenge
            (id, benutzer_id, kunde, titel, art, status, faelligkeit, notizen, prioritaet, zustaendig, erstellt_von)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            vorgang_daten["id"],
            benutzer_id,
            vorgang_daten["kunde"],
            vorgang_daten["titel"],
            vorgang_daten["art"],
            vorgang_daten["status"],
            vorgang_daten["faelligkeit"],
            vorgang_daten.get("notizen") or "",
            vorgang_daten.get("prioritaet") or "Wichtig",
            vorgang_daten.get("zustaendig") or "",
            vorgang_daten.get("erstellt_von") or ""
        ))
    conn.commit()
    conn.close()
    historie_eintragen(vorgang_daten["id"], "Wiederhergestellt über Rückgängig")


def vorgang_aktualisieren(
    vorgang_id, benutzer_id, kunde, titel, art, status, faelligkeit,
    notizen, prioritaet, zustaendig, erstellt_von
):
    conn = verbindung_holen()
    conn.execute("""
        UPDATE vorgaenge
        SET kunde = ?, titel = ?, art = ?, status = ?,
            faelligkeit = ?, notizen = ?, prioritaet = ?,
            zustaendig = ?, erstellt_von = ?
        WHERE id = ? AND benutzer_id = ?
    """, (
        kunde, titel, art, status, faelligkeit,
        notizen, prioritaet, zustaendig, erstellt_von,
        vorgang_id, benutzer_id
    ))
    conn.commit()
    conn.close()
    historie_eintragen(vorgang_id, f"Bearbeitet (Status: {status}, Fällig: {faelligkeit})")


def vorgang_faelligkeit_setzen(vorgang_id, benutzer_id, neues_datum_iso, grund_text):
    conn = verbindung_holen()
    conn.execute(
        "UPDATE vorgaenge SET faelligkeit = ? WHERE id = ? AND benutzer_id = ?",
        (neues_datum_iso, vorgang_id, benutzer_id)
    )
    conn.commit()
    conn.close()
    historie_eintragen(vorgang_id, f"{grund_text} -> {neues_datum_iso}")


def vorgang_loeschen(vorgang_id, benutzer_id):
    conn = verbindung_holen()
    conn.execute(
        "DELETE FROM vorgaenge WHERE id = ? AND benutzer_id = ?",
        (vorgang_id, benutzer_id)
    )
    conn.commit()
    conn.close()


def erledigte_vorgaenge_loeschen(benutzer_id):
    conn = verbindung_holen()
    cur = conn.execute(
        "DELETE FROM vorgaenge WHERE status = 'Erledigt' AND benutzer_id = ?",
        (benutzer_id,)
    )
    anzahl = cur.rowcount
    conn.commit()
    conn.close()
    return anzahl


def vorgaenge_laden(benutzer_id):
    if not benutzer_id:
        return []
    conn = verbindung_holen()
    daten = conn.execute("""
        SELECT id, benutzer_id, kunde, titel, art, status,
               faelligkeit, notizen, prioritaet,
               zustaendig, erstellt_von
        FROM vorgaenge
        WHERE benutzer_id = ?
    """, (benutzer_id,)).fetchall()
    conn.close()
    return [dict(zeile) for zeile in daten]


def status_aendern(vorgang_id, benutzer_id, neuer_status):
    conn = verbindung_holen()
    conn.execute(
        "UPDATE vorgaenge SET status = ? WHERE id = ? AND benutzer_id = ?",
        (neuer_status, vorgang_id, benutzer_id)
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


def letztes_undo_ausfuehren(benutzer_id):
    undo_init()
    if not st.session_state.undo_verlauf:
        return False

    aktion = st.session_state.undo_verlauf.pop()
    typ = aktion.get("typ")

    if typ == "status":
        status_aendern(aktion["id"], benutzer_id, aktion["alter_status"])
        st.session_state.status_meldung = t(
            f"Rückgängig: Status für „{aktion.get('titel', '')}“ wieder auf „{status_label(aktion['alter_status'])}“ gesetzt.",
            f"Undo: Status for “{aktion.get('titel', '')}” restored to “{status_label(aktion['alter_status'])}”."
        )
    elif typ == "datum":
        vorgang_faelligkeit_setzen(aktion["id"], benutzer_id, aktion["altes_datum"], "Rückgängig Fälligkeit")
        st.session_state.status_meldung = t(
            f"Rückgängig: Fälligkeit für „{aktion.get('titel', '')}“ zurückgesetzt.",
            f"Undo: Due date for “{aktion.get('titel', '')}” reverted."
        )
    elif typ == "loeschen":
        vorgang_mit_id_einfuegen(aktion["daten"], benutzer_id)
        st.session_state.status_meldung = t(
            f"Rückgängig: Vorgang „{aktion['daten'].get('titel', '')}“ wiederhergestellt.",
            f"Undo: Item “{aktion['daten'].get('titel', '')}” restored."
        )
    elif typ == "bearbeiten":
        vorher = aktion["vorher"]
        vorgang_aktualisieren(
            vorher["id"],
            benutzer_id,
            vorher["kunde"],
            vorher["titel"],
            vorher["art"],
            vorher["status"],
            vorher["faelligkeit"],
            vorher.get("notizen") or "",
            vorher.get("prioritaet") or "Wichtig",
            vorher.get("zustaendig") or "",
            vorher.get("erstellt_von") or ""
        )
        st.session_state.status_meldung = t(
            f"Rückgängig: Änderungen an „{vorher.get('titel', '')}“ verworfen.",
            f"Undo: Changes to “{vorher.get('titel', '')}” reverted."
        )
    elif typ == "neu":
        vorgang_loeschen(aktion["id"], benutzer_id)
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


def kopfleiste_anzeigen(benutzer_id):
    undo_init()

    hat_undo = len(st.session_state.undo_verlauf) > 0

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
            if letztes_undo_ausfuehren(benutzer_id):
                st.rerun()

    with b_mitte:
        if hat_undo:
            st.caption(f"{t('Zuletzt', 'Last')}: {st.session_state.undo_verlauf[-1].get('beschreibung', '')}")

    with b_sprache:
        st.segmented_control(
            t("Sprache", "Language"),
            SPRACHEN,
            default=sprache_holen(),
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


def email_text_auslesen_regeln(rohtext):
    sauber = rohtext.strip()
    ergebnis = {
        "kunde": "",
        "titel": "",
        "art": "Kundenanfrage",
        "faelligkeit": datum_aus_text_erkennen(sauber),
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
        f'{{"kunde": str, "titel": str, "art": str, "faelligkeit_iso": "YYYY-MM-DD"}}. '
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

        return {
            "kunde": str(parsed.get("kunde") or "").strip(),
            "titel": str(parsed.get("titel") or "").strip(),
            "art": art_wert,
            "faelligkeit": faellig_obj,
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


def vorgang_sortierung(vorgang):
    prio = PRIORITAET_SORTIERUNG.get(vorgang.get("prioritaet"), 1)
    datum_obj = datum_parsen(vorgang.get("faelligkeit"), date.max)
    return (prio, datum_obj.isoformat())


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
    if vorgang_status == "Erledigt":
        return (
            "background: rgba(22, 163, 74, 0.22);",
            "border: 1px solid rgba(22, 163, 74, 0.55);",
            "border-left: 6px solid #16a34a;"
        )
    if status_faellig in ("Überfällig", "Heute fällig"):
        return (
            "background: rgba(220, 38, 38, 0.22);",
            "border: 1px solid rgba(220, 38, 38, 0.60);",
            "border-left: 6px solid #dc2626;"
        )
    if status_faellig == "Bald fällig":
        return (
            "background: rgba(194, 65, 12, 0.22);",
            "border: 1px solid rgba(194, 65, 12, 0.55);",
            "border-left: 6px solid #c2410c;"
        )
    return (
        "background: rgba(148, 163, 184, 0.22);",
        "border: 1px solid rgba(100, 116, 139, 0.45);",
        "border-left: 6px solid #94a3b8;"
    )


def zu_vorgaengen_springen(bereich_filter, ausblenden_erledigte=None):
    st.session_state.nav_radio = "Vorgänge"
    st.session_state.vorgaenge_bereich_filter = bereich_filter
    st.session_state["_pop_val_vorgaenge_bereich_filter"] = bereich_filter
    if ausblenden_erledigte is not None:
        st.session_state.vorgaenge_erledigte_ausblenden = ausblenden_erledigte


def dashboard_kennzahl_kachel(titel_text, anzahl_wert, bereich_filter, ausblenden_erledigte, key_name):
    with st.container(border=True):
        st.caption(titel_text)
        st.button(
            str(anzahl_wert),
            key=key_name,
            use_container_width=True,
            help=t(
                f"Alle {titel_text} anzeigen",
                f"Show all {titel_text}"
            ),
            on_click=zu_vorgaengen_springen,
            args=(bereich_filter, ausblenden_erledigte)
        )


def status_aktualisieren_mit_meldung(vorgang, benutzer_id, neuer_status):
    alter_status = vorgang.get("status") or "Offen"
    titel = vorgang.get("titel", t("Vorgang", "Item"))
    kunde = vorgang.get("kunde", "")
    kunde_zusatz = f" ({kunde})" if kunde else ""

    status_aendern(vorgang["id"], benutzer_id, neuer_status)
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


def faelligkeit_verschieben_mit_meldung(vorgang, benutzer_id, neues_datum, grund_text):
    altes_datum = vorgang.get("faelligkeit") or date.today().isoformat()
    titel = vorgang.get("titel", t("Vorgang", "Item"))
    neues_iso = neues_datum.isoformat()

    vorgang_faelligkeit_setzen(vorgang["id"], benutzer_id, neues_iso, grund_text)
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


def csv_erstellen(eintraege):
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
        t("Zuständig", "Assigned To"),
        t("Eingetragen von", "Created By"),
        t("Notizen", "Notes")
    ])
    for v in eintraege:
        datum_obj = datum_parsen(v.get("faelligkeit"), None)
        datum_str = datum_obj.strftime("%d.%m.%Y") if datum_obj else ""
        writer.writerow([
            v.get("id", ""),
            v.get("kunde", ""),
            v.get("titel", ""),
            art_label(v.get("art", "")),
            status_label(v.get("status", "")),
            prio_label(v.get("prioritaet", "")),
            datum_str,
            v.get("zustaendig", ""),
            v.get("erstellt_von", ""),
            v.get("notizen") or ""
        ])
    return ("\ufeff" + puffer.getvalue()).encode("utf-8")


def vorgang_anzeigen(v, heute, kompakt=False):
    status_faellig = faelligkeitsstatus(v.get("faelligkeit"), heute)
    datum_obj = datum_parsen(v.get("faelligkeit"), heute)
    prio_text = v.get("prioritaet") or "Wichtig"
    status_text = v.get("status") or "Offen"
    art_text = v.get("art") or "Sonstiges"
    kunde_text = v.get("kunde") or ""
    titel_text = v.get("titel") or ""
    zustaendig_text = (v.get("zustaendig") or "").strip()
    erstellt_von_text = (v.get("erstellt_von") or "").strip()

    badge_text = faellig_label("Erledigt") if status_text == "Erledigt" else faellig_label(status_faellig)

    personen_teile = []
    if zustaendig_text:
        personen_teile.append(f"{t('Zuständig', 'Assigned')}: {zustaendig_text}")
    if erstellt_von_text:
        personen_teile.append(f"{t('Eingetragen von', 'Created by')}: {erstellt_von_text}")
    personen_zeile = ""
    if not kompakt and personen_teile:
        personen_zeile = (
            f"<div style='margin-top: 6px; font-size: 13px; opacity: 0.9;'>"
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
            color: var(--text-color);
            padding: {padding_stil};
            border-radius: 9px;
            margin-bottom: 4px;
        ">
            <div style="font-size: 16px; font-weight: 600;">
                {titel_text} <span style="font-weight: 400; font-size: 14px; opacity: 0.85;">· {kunde_text}</span>
            </div>
            <div style="margin-top: 7px;">
                <span style="
                    background: {prioritaetsfarbe(prio_text)};
                    color: white;
                    padding: 3px 8px;
                    border-radius: 5px;
                    font-size: 12px;
                ">
                    {prio_label(prio_text)}
                </span>
                <span style="
                    background: {faelligkeitsfarbe(status_faellig, status_text)};
                    color: white;
                    padding: 3px 8px;
                    border-radius: 5px;
                    font-size: 12px;
                    margin-left: 5px;
                ">
                    {badge_text}
                </span>
                <span style="font-size: 13px; margin-left: 8px; opacity: 0.9;">
                    {art_label(art_text)} · {t('Fällig', 'Due')} {datum_obj.strftime("%d.%m.%Y")} · {status_label(status_text)}
                </span>
            </div>
            {personen_zeile}
        </div>
        """,
        unsafe_allow_html=True
    )


def vorgang_zeile_mit_aktionen(v, heute, benutzer_id, key_prefix, kompakt=False):
    status_faellig = faelligkeitsstatus(v.get("faelligkeit"), heute)
    status_text = v.get("status") or "Offen"
    rot_aktiv = (status_text != "Erledigt") and (status_faellig in ("Überfällig", "Heute fällig"))
    datum_obj = datum_parsen(v.get("faelligkeit"), heute)

    with st.container(border=True):
        if rot_aktiv:
            st.markdown(
                """
                <div style="
                    background: rgba(220, 38, 38, 0.14);
                    border-left: 4px solid #dc2626;
                    padding: 2px 8px;
                    border-radius: 4px;
                    font-size: 12px;
                    font-weight: 600;
                    margin-bottom: 6px;
                ">
                    {} ({})
                </div>
                """.format(t("Dringend", "Urgent"), faellig_label(status_faellig)),
                unsafe_allow_html=True
            )

        karte_col, aktion_col = st.columns([3.4, 1.4])

        with karte_col:
            vorgang_anzeigen(v, heute, kompakt=kompakt)
            if not kompakt and v.get("notizen"):
                st.caption(f"{t('Notiz', 'Note')}: {v['notizen']}")

        with aktion_col:
            aktueller_status = v.get("status") if v.get("status") in STATI else STATI[0]
            neuer_status = auswahl_ohne_suche(
                t("Status", "Status"),
                STATI,
                aktueller_status,
                key=f"{key_prefix}_status_{v['id']}",
                format_func=status_label
            )
            if neuer_status != aktueller_status:
                status_aktualisieren_mit_meldung(v, benutzer_id, neuer_status)

            if aktueller_status != "Erledigt":
                if st.button(
                    t("✓ Als erledigt markieren", "✓ Mark as done"),
                    key=f"{key_prefix}_done_{v['id']}",
                    use_container_width=True
                ):
                    status_aktualisieren_mit_meldung(v, benutzer_id, "Erledigt")

                q1, q2 = st.columns(2)
                with q1:
                    if st.button(t("Heute", "Today"), key=f"{key_prefix}_today_{v['id']}", use_container_width=True):
                        faelligkeit_verschieben_mit_meldung(v, benutzer_id, heute, "Auf heute gezogen")
                with q2:
                    if st.button(t("+1 Tag", "+1 Day"), key=f"{key_prefix}_plus1_{v['id']}", use_container_width=True):
                        faelligkeit_verschieben_mit_meldung(v, benutzer_id, datum_obj + timedelta(days=1), "+1 Tag verschoben")

        if not kompakt:
            hist = historie_laden(v["id"], benutzer_id)
            if hist:
                with st.expander(f"{t('Verlauf', 'History')} ({len(hist)})"):
                    for eintrag in hist[:8]:
                        st.caption(f"• {eintrag['zeitpunkt']} — {eintrag['aktion']}")


def monat_verschieben(jahr, monat, delta_monate):
    gesamt = (jahr * 12 + (monat - 1)) + delta_monate
    neues_jahr = gesamt // 12
    neuer_monat = (gesamt % 12) + 1
    return neues_jahr, neuer_monat


def wiedervorlage_datum(basis_datum, tage):
    return basis_datum + timedelta(days=tage)


def email_feld_leeren_callback():
    st.session_state.email_import_text = ""
    st.session_state.status_meldung = t("E-Mail-Textfeld geleert.", "Email text box cleared.")


def vorgang_speichern_callback():
    benutzer_id = aktueller_benutzer_id()
    if not benutzer_id:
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

    neue_id = vorgang_speichern(
        benutzer_id,
        kunde_sauber,
        titel_sauber,
        st.session_state.get("neu_art") or ARTEN[0],
        st.session_state.get("neu_status") or STATI[0],
        faellig_wert.isoformat(),
        (st.session_state.get("neu_notizen") or "").strip(),
        st.session_state.get("neu_prio") or PRIORITAETEN[1],
        (st.session_state.get("neu_zustaendig") or "").strip(),
        (st.session_state.get("neu_erstellt_von") or "").strip()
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
    l_col1, l_col2, _ = st.columns([4, 2, 1], vertical_alignment="center")
    with l_col1:
        st.title("📋 FollowUp")
    with l_col2:
        st.segmented_control(
            t("Sprache", "Language"),
            SPRACHEN,
            default=sprache_holen(),
            key="top_lang_select",
            label_visibility="collapsed"
        )

    st.write(
        t(
            "Melde dich mit deinem Account an oder erstelle einen neuen Zugang, um deine Vorgänge getrennt zu verwalten.",
            "Sign in to your account or create a new one to manage your items separately."
        )
    )

    modus = st.segmented_control(
        t("Zugang", "Access"),
        ["Login", "Registrieren"],
        default="Login",
        format_func=lambda m: t("Anmelden", "Sign In") if m == "Login" else t("Konto erstellen", "Create Account")
    )

    with st.container(border=True):
        if modus == "Registrieren":
            st.subheader(t("Neues Konto erstellen", "Create New Account"))
            with st.form("register_form"):
                reg_user = st.text_input(t("Benutzername", "Username"))
                reg_pass = st.text_input(t("Passwort (mind. 6 Zeichen)", "Password (min. 6 chars)"), type="password")
                reg_pass2 = st.text_input(t("Passwort wiederholen", "Repeat password"), type="password")
                submitted = st.form_submit_button(t("Konto anlegen", "Create Account"), type="primary")
                if submitted:
                    if reg_pass != reg_pass2:
                        st.error(t("Die Passwörter stimmen nicht überein.", "Passwords do not match."))
                    else:
                        user, fehler = benutzer_registrieren(reg_user, reg_pass)
                        if fehler:
                            st.error(fehler)
                        else:
                            st.session_state.aktiver_benutzer = user
                            st.session_state.undo_verlauf = []
                            st.session_state.toast_nachricht = t(
                                f"Willkommen, {user['benutzername']}!",
                                f"Welcome, {user['benutzername']}!"
                            )
                            st.rerun()
        else:
            st.subheader(t("Anmelden", "Sign In"))
            with st.form("login_form"):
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
                        st.session_state.toast_nachricht = t(
                            f"Angemeldet als {user['benutzername']}",
                            f"Signed in as {user['benutzername']}"
                        )
                        st.rerun()


# --------------------------------
# DESIGN
# --------------------------------

st.markdown("""
<style>
    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    [data-testid="stMetric"] {
        background: var(--secondary-background-color);
        color: var(--text-color);
        padding: 18px;
        border-radius: 12px;
        border: 1px solid var(--border-color);
    }

    div[data-testid="stButton"] > button {
        white-space: nowrap;
        min-height: 2.5rem;
    }

    [data-testid="stAppDeployButton"],
    .stDeployButton {
        display: none !important;
    }

    h1, h2, h3 {
        color: var(--text-color);
    }
</style>
""", unsafe_allow_html=True)

# --------------------------------
# LOGIN-PRÜFUNG
# --------------------------------

st.session_state.setdefault("aktiver_benutzer", None)

if not st.session_state.aktiver_benutzer:
    login_ansicht_anzeigen()
    st.stop()

benutzer_id = aktueller_benutzer_id()
benutzername_aktiv = st.session_state.aktiver_benutzer.get("benutzername", "")

# --------------------------------
# NAVIGATION & DATEN
# --------------------------------

if "nav_radio" not in st.session_state:
    st.session_state.nav_radio = SEITEN[0]

st.sidebar.title("📋 FollowUp")
st.sidebar.caption(f"{t('Angemeldet als', 'Signed in as')}: **{benutzername_aktiv}**")
st.sidebar.caption(
    t(
        f"Datenbank: {'PostgreSQL (Cloud)' if ist_postgres() else 'SQLite (Lokal)'}",
        f"Database: {'PostgreSQL (Cloud)' if ist_postgres() else 'SQLite (Local)'}"
    )
)
if st.sidebar.button(t("Abmelden", "Sign Out"), key="btn_logout", use_container_width=True):
    st.session_state.aktiver_benutzer = None
    st.session_state.undo_verlauf = []
    st.session_state.nav_radio = SEITEN[0]
    st.rerun()

st.sidebar.divider()
st.sidebar.caption(t("Deine offenen Vorgänge im Blick", "Keep track of your open items"))

seite = st.sidebar.radio(
    t("Navigation", "Navigation"),
    SEITEN,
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

kopfleiste_anzeigen(benutzer_id)

heute = date.today()
vorgaenge = vorgaenge_laden(benutzer_id)
offen = [v for v in vorgaenge if v.get("status") != "Erledigt"]
erledigte_vorgaenge = [v for v in vorgaenge if v.get("status") == "Erledigt"]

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
    st.write(t("Hier ist deine aktuelle Übersicht.", "Here is your current overview."))
    st.caption(
        t(
            "Tipp: Klicke auf eine Zahl, um direkt zu den passenden Vorgängen zu springen.",
            "Tip: Click any number to jump straight to those items."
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

    kompakt_ansicht = st.checkbox(
        t("Kompakte Kartenansicht", "Compact card view"),
        value=False,
        key="dash_kompakt"
    )

    if not offen:
        st.success(t("Aktuell sind keine offenen Vorgänge vorhanden.", "There are currently no open items."))
    else:
        st.divider()
        st.subheader(t("Sofort handeln (Überfällig & Heute fällig)", "Act now (Overdue & Due Today)"))
        if sofort_handeln:
            for v in sorted(sofort_handeln, key=vorgang_sortierung):
                vorgang_zeile_mit_aktionen(v, heute, benutzer_id, "dash_sofort", kompakt=kompakt_ansicht)
        else:
            st.info(t("Keine überfälligen oder heute fälligen Vorgänge.", "No overdue items or items due today."))

        st.divider()
        st.subheader(t("Weitere offene Vorgänge", "Other Open Items"))
        if weitere_offene:
            for v in sorted(weitere_offene, key=vorgang_sortierung):
                vorgang_zeile_mit_aktionen(v, heute, benutzer_id, "dash_weitere", kompakt=kompakt_ansicht)
        else:
            st.info(t("Keine weiteren offenen Vorgänge vorhanden.", "No other open items."))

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
                        st.caption(f"• {item.get('titel', '')} ({item.get('kunde', '')})")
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
        key=vorgang_sortierung
    )

    if tages_vorgaenge:
        for v in tages_vorgaenge:
            vorgang_zeile_mit_aktionen(v, heute, benutzer_id, "cal")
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
            "Hier verwaltest du deine Kundenanfragen und Aufgaben.",
            "Manage your customer inquiries and tasks here."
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

    if vorgaenge:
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

        gefiltert = [
            v for v in vorgaenge
            if (
                passt_bereich(v)
                and (prio_filter == "Alle" or v.get("prioritaet") == prio_filter)
                and (art_filter == "Alle" or v.get("art") == art_filter)
            )
        ]

        sortierte_vorgaenge = sorted(
            gefiltert,
            key=lambda v: (v.get("status") == "Erledigt", vorgang_sortierung(v))
        )

        a_col1, a_col2 = st.columns([1.6, 1.8])
        with a_col1:
            st.download_button(
                label=t("📥 CSV herunterladen (aktuelle Auswahl)", "📥 Download CSV (current selection)"),
                data=csv_erstellen(sortierte_vorgaenge),
                file_name=f"followup_vorgaenge_{heute.isoformat()}.csv",
                mime="text/csv"
            )
        with a_col2:
            if erledigte_vorgaenge:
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

        if st.session_state.erledigte_loeschen_bestaetigen:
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
                    entfernt = erledigte_vorgaenge_loeschen(benutzer_id)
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
                    neuer_status = auswahl_ohne_suche(
                        t("Status", "Status"),
                        STATI,
                        aktueller_status,
                        key=f"status_{v['id']}",
                        format_func=status_label
                    )
                    if neuer_status != aktueller_status:
                        status_aktualisieren_mit_meldung(v, benutzer_id, neuer_status)

                    if aktueller_status != "Erledigt":
                        if st.button(
                            t("✓ Als erledigt markieren", "✓ Mark as done"),
                            key=f"list_done_{v['id']}",
                            use_container_width=True
                        ):
                            status_aktualisieren_mit_meldung(v, benutzer_id, "Erledigt")

                    edit_key = f"edit_faellig_{v['id']}"
                    st.session_state.setdefault(edit_key, datum_parsen(v.get("faelligkeit"), heute))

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
                                    vorgang_aktualisieren(
                                        v["id"],
                                        benutzer_id,
                                        e_kunde.strip(),
                                        e_titel.strip(),
                                        e_art,
                                        e_status,
                                        e_faellig.isoformat(),
                                        e_notizen.strip(),
                                        e_prio,
                                        e_zustaendig.strip(),
                                        e_erstellt_von.strip()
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

                    hist = historie_laden(v["id"], benutzer_id)
                    if hist:
                        with st.expander(f"{t('Verlauf', 'History')} ({len(hist)})"):
                            for eintrag in hist[:10]:
                                st.caption(f"• {eintrag['zeitpunkt']} — {eintrag['aktion']}")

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
                                    vorgang_loeschen(v["id"], benutzer_id)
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
    st.title(t("Neuen Vorgang erstellen", "Create New Item"))
    st.write(
        t(
            "Lege einen neuen Kundenkontakt oder eine Aufgabe an.",
            "Create a new customer contact or task."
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
    st.session_state.setdefault("neu_notizen", "")
    st.session_state.setdefault("neu_fehler_meldung", None)

    if st.session_state.neu_fehler_meldung:
        st.error(st.session_state.neu_fehler_meldung)
        st.session_state.neu_fehler_meldung = None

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
                "Von: Max Mustermann <max@firma.de>\nBetreff: Angebot für neue Anlage\nBitte bis 15.01.2027 prüfen.",
                "From: Max Mustermann <max@company.com>\nSubject: Quote for new system\nPlease review by 15.01.2027."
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
    st.text_area(t("Notizen (optional)", "Notes (optional)"), key="neu_notizen")

    st.button(
        t("Vorgang speichern", "Save Item"),
        use_container_width=True,
        type="primary",
        on_click=vorgang_speichern_callback
    )
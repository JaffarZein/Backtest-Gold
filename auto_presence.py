#!/usr/bin/env python3
"""
Auto-Presence LDV - Émargement automatique pour my.devinci.fr
Vérifie en boucle si l'appel est ouvert et te marque présent automatiquement.
"""

import os
import sys
import time
import re
import logging
from datetime import datetime, timedelta
from dotenv import load_dotenv
import requests
from bs4 import BeautifulSoup

load_dotenv()

# --- Configuration ---
EMAIL = os.getenv("LDV_EMAIL", "")
PASSWORD = os.getenv("LDV_PASSWORD", "")
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "30"))  # secondes entre chaque vérification
BASE_URL = "https://www.leonard-de-vinci.net"

# --- Logging ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("auto-presence")


class DevinciPresence:
    """Client pour l'émargement automatique sur le portail Devinci."""

    def __init__(self, email: str, password: str):
        self.email = email
        self.password = password
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        })
        self.logged_in = False

    def login(self) -> bool:
        """Se connecter au portail Devinci via SimpleSAML."""
        log.info("Connexion au portail Devinci...")

        try:
            # Étape 1 : Accéder à la page de login
            resp = self.session.get(BASE_URL, allow_redirects=True, timeout=30)
            resp.raise_for_status()

            # Étape 2 : Trouver le formulaire de login et soumettre l'email
            soup = BeautifulSoup(resp.text, "html.parser")

            # Le portail peut rediriger vers une page de login SimpleSAML/Microsoft
            # On cherche le formulaire de login
            login_form = soup.find("form")
            if login_form:
                action = login_form.get("action", "")
                if not action.startswith("http"):
                    from urllib.parse import urljoin
                    action = urljoin(resp.url, action)

                # Récupérer tous les champs cachés du formulaire
                inputs = login_form.find_all("input")
                form_data = {}
                for inp in inputs:
                    name = inp.get("name")
                    if name:
                        form_data[name] = inp.get("value", "")

                # Chercher le champ email/login
                email_field = None
                for field_name in ["login", "email", "username", "loginfmt", "UserName"]:
                    if field_name in form_data:
                        email_field = field_name
                        break
                    # Chercher aussi par id
                    inp = soup.find("input", {"id": field_name})
                    if inp and inp.get("name"):
                        email_field = inp.get("name")
                        break

                if email_field:
                    form_data[email_field] = self.email
                else:
                    # Fallback : mettre l'email dans le premier champ text/email
                    for inp in inputs:
                        if inp.get("type") in ("text", "email", None):
                            if inp.get("name"):
                                form_data[inp["name"]] = self.email
                                break

                log.info("Soumission du formulaire de login (email)...")
                resp = self.session.post(action, data=form_data, allow_redirects=True, timeout=30)
                resp.raise_for_status()

            # Étape 3 : Page de mot de passe
            soup = BeautifulSoup(resp.text, "html.parser")
            password_form = soup.find("form")

            if password_form:
                action = password_form.get("action", "")
                if not action.startswith("http"):
                    from urllib.parse import urljoin
                    action = urljoin(resp.url, action)

                inputs = password_form.find_all("input")
                form_data = {}
                for inp in inputs:
                    name = inp.get("name")
                    if name:
                        form_data[name] = inp.get("value", "")

                # Chercher le champ password
                pwd_field = None
                for field_name in ["password", "passwordInput", "passwd", "Password"]:
                    if field_name in form_data:
                        pwd_field = field_name
                        break
                    inp = soup.find("input", {"id": field_name})
                    if inp and inp.get("name"):
                        pwd_field = inp.get("name")
                        break
                    inp = soup.find("input", {"id": field_name.lower()})
                    if inp and inp.get("name"):
                        pwd_field = inp.get("name")
                        break

                if pwd_field:
                    form_data[pwd_field] = self.password
                else:
                    for inp in inputs:
                        if inp.get("type") == "password" and inp.get("name"):
                            form_data[inp["name"]] = self.password
                            break

                # Ajouter l'email si un champ login est aussi présent
                for field_name in ["login", "email", "username", "loginfmt"]:
                    if field_name in form_data and not form_data[field_name]:
                        form_data[field_name] = self.email

                log.info("Soumission du mot de passe...")
                resp = self.session.post(action, data=form_data, allow_redirects=True, timeout=30)
                resp.raise_for_status()

                # Vérifier les redirections SAML (formulaires auto-submit)
                for _ in range(5):
                    soup = BeautifulSoup(resp.text, "html.parser")
                    saml_form = soup.find("form")
                    if saml_form and soup.find("input", {"name": "SAMLResponse"}):
                        action = saml_form.get("action", "")
                        inputs = saml_form.find_all("input")
                        form_data = {}
                        for inp in inputs:
                            name = inp.get("name")
                            if name:
                                form_data[name] = inp.get("value", "")
                        resp = self.session.post(action, data=form_data, allow_redirects=True, timeout=30)
                        resp.raise_for_status()
                    else:
                        break

            # Vérifier qu'on est connecté
            resp = self.session.get(f"{BASE_URL}/student/presences/", allow_redirects=True, timeout=30)
            if resp.status_code == 200 and "presences" in resp.url.lower():
                log.info("Connexion réussie !")
                self.logged_in = True
                return True
            elif resp.status_code == 200:
                # Même si l'URL ne contient pas "presences", si on a un 200 on est probablement connecté
                self.logged_in = True
                log.info("Connexion probablement réussie (code 200).")
                return True
            else:
                log.error(f"Échec de connexion (status {resp.status_code})")
                return False

        except requests.RequestException as e:
            log.error(f"Erreur réseau lors de la connexion : {e}")
            return False

    def get_presences(self) -> list:
        """Récupérer la liste des cours et leur statut d'émargement."""
        if not self.logged_in:
            if not self.login():
                return []

        try:
            resp = self.session.get(
                f"{BASE_URL}/student/presences/",
                allow_redirects=True,
                timeout=30,
            )
            resp.raise_for_status()
        except requests.RequestException as e:
            log.error(f"Erreur en récupérant les présences : {e}")
            self.logged_in = False
            return []

        if "Pas de cours" in resp.text:
            log.info("Pas de cours aujourd'hui. Va dormir !")
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        rows = soup.select("table > tbody > tr")

        if not rows:
            # Essayer un sélecteur plus large
            rows = soup.select("tbody tr")

        if not rows:
            log.info("Aucun cours trouvé dans le tableau.")
            return []

        presences = []
        for row in rows:
            cols = row.find_all("td")
            if len(cols) < 4:
                continue

            horaires = cols[0].get_text(strip=True)
            title = cols[1].get_text(strip=True)
            prof = cols[2].get_text(strip=True) if len(cols) > 2 else ""

            # Trouver le lien vers la page de détail
            detail_link = None
            link_tag = cols[3].find("a") if len(cols) > 3 else None
            if link_tag:
                detail_link = link_tag.get("href", "")

            # Déterminer la classe CSS (état de la présence)
            row_class = row.get("class", [])
            if isinstance(row_class, list):
                row_class = " ".join(row_class)

            presences.append({
                "title": title,
                "horaires": horaires,
                "prof": prof,
                "detail_link": detail_link,
                "row_class": row_class,
                "type": "unknown",
                "seance_pk": None,
            })

        # Pour chaque cours, vérifier le statut détaillé
        for p in presences:
            if not p["detail_link"]:
                p["type"] = "none"
                continue

            link = p["detail_link"]
            if link.startswith("/"):
                link = link[1:]

            try:
                resp = self.session.get(
                    f"{BASE_URL}/{link}",
                    allow_redirects=True,
                    timeout=30,
                )
                if resp.status_code != 200:
                    p["type"] = "error"
                    continue

                body = resp.text
                if "pas encore ouvert" in body:
                    p["type"] = "notOpen"
                elif "Valider" in body:
                    p["type"] = "ongoing"
                    # Extraire seance_pk
                    match = re.search(r"seance_pk\s*:\s*'([^']*)'", body)
                    if match:
                        p["seance_pk"] = match.group(1)
                    else:
                        # Essayer d'autres patterns
                        match = re.search(r"seance_pk['\"]?\s*[:=]\s*['\"]?(\w+)", body)
                        if match:
                            p["seance_pk"] = match.group(1)
                elif "noté présent" in body or "présent" in body.lower():
                    p["type"] = "done"
                elif "clôturé" in body or "cloturé" in body:
                    p["type"] = "closed"
                else:
                    p["type"] = "unknown"

            except requests.RequestException as e:
                log.warning(f"Erreur en vérifiant {p['title']}: {e}")
                p["type"] = "error"

        return presences

    def set_presence(self, seance_pk: str) -> bool:
        """Marquer sa présence pour un cours donné."""
        if not self.logged_in:
            if not self.login():
                return False

        try:
            resp = self.session.post(
                f"{BASE_URL}/student/presences/upload.php",
                data=f"act=set_present&seance_pk={seance_pk}",
                headers={
                    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "X-Requested-With": "XMLHttpRequest",
                    "Origin": BASE_URL,
                    "Referer": f"{BASE_URL}/student/presences/{seance_pk}",
                    "Accept": "*/*",
                },
                allow_redirects=True,
                timeout=30,
            )
            if resp.status_code == 200:
                log.info(f"Présence marquée avec succès ! (seance_pk={seance_pk})")
                return True
            else:
                log.error(f"Échec du marquage (status {resp.status_code})")
                return False

        except requests.RequestException as e:
            log.error(f"Erreur réseau lors du marquage : {e}")
            self.logged_in = False
            return False


def print_banner():
    """Afficher la bannière du programme."""
    print("""
╔══════════════════════════════════════════════╗
║       AUTO-PRESENCE LDV                      ║
║       Émargement automatique Devinci         ║
║                                              ║
║  Tu peux aller dormir, je gère.              ║
╚══════════════════════════════════════════════╝
    """)


def run_loop(client: DevinciPresence, interval: int):
    """Boucle principale : vérifie et marque la présence en continu."""
    marked_courses = set()
    consecutive_errors = 0

    while True:
        now = datetime.now()
        hour = now.hour

        # Ne vérifier que pendant les heures de cours (7h - 21h)
        if hour < 7 or hour > 21:
            next_check = now.replace(hour=7, minute=0, second=0) + timedelta(days=1 if hour > 21 else 0)
            wait = (next_check - now).total_seconds()
            log.info(f"Hors heures de cours. Prochaine vérification à 7h00 (dans {wait/3600:.1f}h)")
            time.sleep(min(wait, 3600))  # Réveiller toutes les heures max pour recalculer
            continue

        try:
            log.info("Vérification des cours...")
            presences = client.get_presences()
            consecutive_errors = 0

            if not presences:
                log.info(f"Rien à faire. Prochaine vérification dans {interval}s.")
                time.sleep(interval)
                continue

            for p in presences:
                status_icon = {
                    "done": "OK",
                    "ongoing": ">>",
                    "notOpen": "..",
                    "closed": "XX",
                    "none": "--",
                    "error": "!!",
                    "unknown": "??",
                }.get(p["type"], "??")

                log.info(f"  [{status_icon}] {p['horaires']} - {p['title']} ({p['type']})")

                # Si l'appel est ouvert et qu'on ne l'a pas encore marqué
                course_key = f"{p['title']}_{p['horaires']}"
                if p["type"] == "ongoing" and p["seance_pk"] and course_key not in marked_courses:
                    log.info(f"  >>> APPEL OUVERT ! Marquage en cours pour : {p['title']}")
                    if client.set_presence(p["seance_pk"]):
                        marked_courses.add(course_key)
                        log.info(f"  >>> PRESENT ! Tu es marqué pour : {p['title']}")
                    else:
                        log.warning(f"  >>> Échec du marquage pour : {p['title']}")

            # Vérifier si tous les cours sont terminés
            all_done = all(p["type"] in ("done", "closed", "none") for p in presences)
            if all_done:
                log.info("Tous les cours sont terminés ou marqués. Attente plus longue.")
                time.sleep(interval * 4)
            else:
                time.sleep(interval)

        except KeyboardInterrupt:
            log.info("Arrêt demandé par l'utilisateur.")
            break
        except Exception as e:
            consecutive_errors += 1
            log.error(f"Erreur inattendue : {e}")
            if consecutive_errors >= 5:
                log.error("Trop d'erreurs consécutives. Tentative de reconnexion...")
                client.logged_in = False
                consecutive_errors = 0
            # Backoff exponentiel en cas d'erreur
            wait = min(interval * (2 ** consecutive_errors), 300)
            log.info(f"Prochaine tentative dans {wait}s")
            time.sleep(wait)


def main():
    print_banner()

    if not EMAIL or not PASSWORD:
        log.error("Identifiants manquants !")
        log.error("Crée un fichier .env avec :")
        log.error("  LDV_EMAIL=ton.email@edu.devinci.fr")
        log.error("  LDV_PASSWORD=ton_mot_de_passe")
        sys.exit(1)

    log.info(f"Email : {EMAIL}")
    log.info(f"Intervalle de vérification : {CHECK_INTERVAL}s")

    client = DevinciPresence(EMAIL, PASSWORD)

    if not client.login():
        log.error("Impossible de se connecter. Vérifie tes identifiants.")
        sys.exit(1)

    log.info("Démarrage de la boucle de surveillance...")
    log.info("Appuie sur Ctrl+C pour arrêter.")
    run_loop(client, CHECK_INTERVAL)


if __name__ == "__main__":
    main()

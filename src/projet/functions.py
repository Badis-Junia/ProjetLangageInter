import csv
import json
import logging
import time
import webbrowser
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import folium
import requests
import yaml
from rich.console import Console
from rich.live import Live
from rich.panel import Panel

PROJECT_DIR = Path(__file__).parent

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()],
)

# ----------------------------------------------------------------------------


def init_parser(force: bool = False):
    """Initialise la configuration et les fichiers de données de V'Lille.

    Crée le fichier config.yaml avec les paramètres par défaut s'il n'existe
    pas (ou le réécrit si force vaut True), crée le dossier de données puis
    télécharge les fichiers d'informations du réseau.

    Args:
        force: Force la recréation du fichier de configuration existant.

    Raises:
        requests.RequestException: Si le téléchargement des données échoue.
        OSError: En cas d'erreur d'accès ou d'écriture sur le système de fichiers.
        ValueError, KeyError, TypeError: Si les données reçues sont invalides.
    """
    config_dir = Path.home() / ".config" / "velo"
    config_file = config_dir / "config.yaml"
    data_dir = Path.home() / ".local" / "share" / "velo"

    default_config = {
        "network": {
            "name": "V'Lille",
            "gbfs_url": "https://media.ilevia.fr/opendata/gbfs.json",
        },
        "data": {
            "folder": str(data_dir),
        },
        "refresh": {
            "max_age_days": 7,
        },
        "collect": {
            "interval_seconds": 120,
        },
        "alerts": {
            "low_bikes": 2,
            "low_docks": 2,
        },
        "dashboard": {
            "refresh_seconds": 60,
        },
        "logging": {
            "level": "INFO",
        },
    }

    try:
        config_dir.mkdir(parents=True, exist_ok=True)

        if not config_file.exists() or force:
            with open(config_file, "w", encoding="utf-8") as f:
                yaml.dump(default_config, f, allow_unicode=True, sort_keys=False)
            logger.info("Configuration créée: %s", config_file)
        else:
            logger.info("Configuration déjà existante: %s", config_file)

        # --- Création du dossier data --- #

        if not data_dir.exists():
            data_dir.mkdir(parents=True, exist_ok=True)
            logger.info("Dossier de données créé : %s", data_dir)

        # --- Téléchargement des 3 fichiers --- #

        response = []
        urls = [
            "https://media.ilevia.fr/opendata/station_information.json",
            "https://media.ilevia.fr/opendata/system_information.json",
            "https://media.ilevia.fr/opendata/vehicle_types.json",
        ]

        for url in urls:
            try:
                resultat = requests.get(url, timeout=15)
                resultat.raise_for_status()
                response.append(resultat)
            except requests.RequestException as error:
                logger.error("Erreur lors du téléchargement de %s : %s", url, error)
                raise

        with open(data_dir / "station_information.json", "wb") as file:
            file.write(response[0].content)

        with open(data_dir / "system_information.json", "wb") as file:
            file.write(response[1].content)

        with open(data_dir / "vehicle_types.json", "wb") as file:
            file.write(response[2].content)

        with open(data_dir / "station_information.json", "rb") as file:
            data = json.load(file)
            stations = data.get("data", {}).get("stations", [])
            stations_amount = len(stations)

        logger.info("Connexion à V'Lille : OK (%s stations)", stations_amount)

    except (
        requests.RequestException,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as error:
        logger.error("Erreur lors de l'initialisation : %s", error)
        raise


# ----------------------------------------------------------------------------


def station_list():
    """Récupère et affiche la liste des stations du réseau V'Lille.

    Affiche dans les logs l'identifiant et le nom de chaque station.

    Raises:
        requests.RequestException: Si la requête HTTP échoue.
        ValueError, KeyError, TypeError: Si la réponse ne contient pas les données attendues.
    """
    url = "https://media.ilevia.fr/opendata/station_information.json"

    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()

        stations = response.json()
        logger.info("ID     Station")

        for station in stations["data"]["stations"]:
            logger.info("%03d    %s", int(station["station_id"]), station["name"])

    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        logger.error("Impossible de récupérer la liste des stations : %s", error)
        raise


def station_search(search: str):
    """Recherche des stations par identifiant ou par nom.

    La recherche n'est pas sensible à la casse et accepte une correspondance
    partielle. Les résultats sont affichés dans les logs.

    Args:
        search: Texte ou identifiant à rechercher.

    Raises:
        requests.RequestException: Si la requête HTTP échoue.
        ValueError, KeyError, TypeError: Si la réponse reçue est invalide.
    """
    url = "https://media.ilevia.fr/opendata/station_information.json"

    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()

        stations = response.json()["data"]["stations"]

        logger.info("ID     Station")

        search = search.lower().strip()
        found = False

        for station in stations:
            station_id = str(station["station_id"])
            station_name = station["name"].lower().strip()

            if search in station_id or search in station_name:
                logger.info("%03d    %s", int(station_id), station["name"])
                found = True

        if not found:
            logger.info("Aucune station trouvée.")

    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        logger.error("Erreur lors de la recherche de station : %s", error)
        raise


# ----------------------------------------------------------------------------


def refresh(afficher: bool = True):
    """Télécharge et met à jour les données locales du réseau V'Lille.

    Actualise les informations des stations, du système et des types de vélos.
    Les favoris enregistrés sont également actualisés.

    Args:
        afficher: Indique si les dates de mise à jour et le nombre de stations
            doivent être affichés dans les logs.

    Raises:
        requests.RequestException: Si le téléchargement échoue.
        OSError: En cas d'erreur de lecture ou d'écriture.
        ValueError, KeyError, TypeError: Si les données sont invalides.
    """
    data_dir = Path.home() / ".local" / "share" / "velo"

    try:
        response = []
        urls = [
            "https://media.ilevia.fr/opendata/station_information.json",
            "https://media.ilevia.fr/opendata/system_information.json",
            "https://media.ilevia.fr/opendata/vehicle_types.json",
        ]

        for url in urls:
            try:
                resultat = requests.get(url, timeout=15)
                resultat.raise_for_status()
                response.append(resultat)
            except requests.RequestException as error:
                logger.error("Erreur lors du téléchargement de %s : %s", url, error)
                raise

        # Station_Information

        with open(data_dir / "station_information.json", "wb") as file:
            file.write(response[0].content)

        with open(data_dir / "station_information.json", "rb") as file:
            data = json.load(file)
            date_timestamp = data.get("last_updated")
            stations = data.get("data", {}).get("stations", [])
            stations_amount = len(stations)

            if afficher:
                logger.info(
                    "Last updated (station_information.json) : %s",
                    date.fromtimestamp(date_timestamp),
                )

        # System_Information

        with open(data_dir / "system_information.json", "wb") as file:
            file.write(response[1].content)

        with open(data_dir / "system_information.json", "rb") as file:
            data = json.load(file)
            date_timestamp = data.get("last_updated")

            if afficher:
                logger.info(
                    "Last updated (system_information.json) : %s",
                    date.fromtimestamp(date_timestamp),
                )

        # Vehicle_Types

        with open(data_dir / "vehicle_types.json", "wb") as file:
            file.write(response[2].content)

        with open(data_dir / "vehicle_types.json", "rb") as file:
            data = json.load(file)
            date_timestamp = data.get("last_updated")

            if afficher:
                logger.info(
                    "Last updated (vehicle_types.json) : %s",
                    date.fromtimestamp(date_timestamp),
                )

        # Favorites

        favorites = {}

        if FAVORITES_FILE.exists():
            try:
                with FAVORITES_FILE.open("r", encoding="utf-8") as file:
                    contenu = file.read().strip()

                    if contenu:
                        data_fav = json.loads(contenu)

                        if isinstance(data_fav, dict):
                            favorites = data_fav

            except json.JSONDecodeError as error:
                logger.error("Fichier favorites.json invalide : %s", error)

                with FAVORITES_FILE.open("w", encoding="utf-8") as file:
                    json.dump({}, file)

        if favorites:
            ids_a_refresh = [
                int(station["station_id"]) for station in favorites.values()
            ]

            for station_id in ids_a_refresh:
                favorite_delete(station_id)

            for station_id in ids_a_refresh:
                favorite_add(station_id)

            if afficher:
                logger.info(
                    "Last updated (favorites.json) : %s",
                    date.fromtimestamp(date_timestamp),
                )

        if afficher:
            logger.info("Il y a %s stations", stations_amount)

    except (
        requests.RequestException,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as error:
        logger.error("Erreur lors du rafraîchissement : %s", error)
        raise


# ----------------------------------------------------------------------------


def velo_status(afficher: bool = True):
    """Récupère les statuts des stations et calcule les statistiques du réseau.

    Calcule notamment le nombre de stations en service, hors service, vides
    ou pleines, le nombre de vélos disponibles, de places libres et le taux
    de remplissage.

    Args:
        afficher: Indique si les statistiques doivent être affichées dans les logs.

    Returns:
        dict: Statistiques du réseau avec les clés total_stations, en_service,
        hors_service, vides, pleines, velos_disponibles, places_libres et
        taux_remplissage.

    Raises:
        requests.RequestException: Si la récupération du statut échoue.
        OSError, ValueError, KeyError, TypeError: En cas de données ou fichiers invalides.
    """
    data_dir = Path.home() / ".local" / "share" / "velo"

    try:
        url_statuts = "https://media.ilevia.fr/opendata/station_status.json"

        response = requests.get(url_statuts, timeout=15)
        response.raise_for_status()

        status_file = data_dir / "station_status.json"

        with open(status_file, "wb") as file:
            file.write(response.content)

        with open(data_dir / "station_information.json", "r", encoding="utf-8") as file:
            informations = json.load(file)["data"]["stations"]

        with open(status_file, "r", encoding="utf-8") as file:
            statuts = json.load(file)["data"]["stations"]

        statuts_par_id = {}

        for statut in statuts:
            station_id = statut["station_id"]
            statuts_par_id[station_id] = statut

        en_service = 0
        hors_service = 0
        vides = 0
        pleines = 0
        velos_disponibles = 0
        places_libres = 0

        for station in informations:
            station_id = station["station_id"]
            statut = statuts_par_id.get(station_id)

            if statut is None:
                continue

            if (
                statut["is_installed"] == 1
                and statut["is_renting"] == 1
                and statut["is_returning"] == 1
            ):
                en_service += 1
            else:
                hors_service += 1

            velos = statut["num_bikes_available"]
            places = statut["num_docks_available"]

            if velos == 0:
                vides += 1

            if places == 0:
                pleines += 1

            velos_disponibles += velos
            places_libres += places

        capacite_totale = velos_disponibles + places_libres

        if capacite_totale > 0:
            taux_remplissage = round(velos_disponibles / capacite_totale * 100)
        else:
            taux_remplissage = 0

        stats = {
            "total_stations": len(informations),
            "en_service": en_service,
            "hors_service": hors_service,
            "vides": vides,
            "pleines": pleines,
            "velos_disponibles": velos_disponibles,
            "places_libres": places_libres,
            "taux_remplissage": taux_remplissage,
        }

        if afficher:
            logger.info(
                "Stations          en service      %s/%s", en_service, len(informations)
            )
            logger.info("                  hors service     %s", hors_service)
            logger.info("                  vides             %s", vides)
            logger.info("                  pleines           %s", pleines)

            logger.info("")
            logger.info("Vélos             disponibles       %s", velos_disponibles)
            logger.info("                  places libres      %s", places_libres)
            logger.info("                  taux de remplissage %s%%", taux_remplissage)

        return stats

    except (
        requests.RequestException,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as error:
        logger.error("Erreur lors de la récupération des statuts : %s", error)
        raise


# ----------------------------------------------------------------------------

FAVORITES_FILE = PROJECT_DIR / "favorites" / "favorites.json"


def favorite_state():
    """Affiche les favoris enregistrés et leur disponibilité.

    Lit le fichier favorites.json puis affiche, pour chaque station favorite,
    son identifiant, le nombre de vélos et le nombre de places disponibles.
    Signale également les stations vides ou pleines.
    """
    favorites = {}

    if FAVORITES_FILE.exists():
        try:
            with FAVORITES_FILE.open("r", encoding="utf-8") as jsonfile:
                contenu = jsonfile.read().strip()

                if contenu:
                    data_fav = json.loads(contenu)

                    if isinstance(data_fav, dict):
                        favorites = data_fav

        except json.JSONDecodeError as error:
            logger.error("Fichier favorites.json invalide : %s", error)

            with FAVORITES_FILE.open("w", encoding="utf-8") as jsonfile:
                json.dump({}, jsonfile)

    if not favorites:
        logger.info("Aucun favori enregistré.")
        return

    logger.info("%s    %-20s %6s  %6s", "ID", "Station", "Vélos", "Places")

    for station_name, station in list(favorites.items()):
        velos = station.get("num_bikes_available", 0)
        places = station.get("num_docks_available", 0)

        if velos == 0:
            etat = "vide"
        elif places == 0:
            etat = "plein"
        else:
            etat = ""

        logger.info(
            "%03d   %-20s %6s  %6s  %s",
            int(station["station_id"]),
            station_name,
            velos,
            places,
            etat,
        )


def favorite_add(id: int):
    """Ajoute une station aux favoris.

    Récupère les informations et le statut de la station, vérifie qu'elle
    existe, qu'elle n'est pas déjà enregistrée et que la limite de dix favoris
    n'est pas atteinte, puis met à jour le fichier favorites.json.

    Args:
        id: Identifiant de la station à ajouter.

    Raises:
        requests.RequestException: Si la récupération des données échoue.
        ValueError: Si la station est introuvable, déjà favorite, ou si la
            limite de favoris est atteinte.
        OSError, KeyError, TypeError: En cas d'erreur de fichier ou de données.
    """
    urls = [
        "https://media.ilevia.fr/opendata/station_status.json",
        "https://media.ilevia.fr/opendata/station_information.json",
    ]

    param = {"station_id": id}
    response = []

    try:
        for url in urls:
            resultat = requests.get(url, params=param, timeout=15)
            resultat.raise_for_status()
            response.append(resultat)

        status_stations = response[0].json()["data"]["stations"]
        information_stations = response[1].json()["data"]["stations"]

        station_names = {
            str(station["station_id"]): station["name"]
            for station in information_stations
        }

        FAVORITES_FILE.parent.mkdir(parents=True, exist_ok=True)

        data = {}

        if FAVORITES_FILE.exists():
            try:
                with FAVORITES_FILE.open("r", encoding="utf-8") as file:
                    contenu = file.read().strip()

                    if contenu:
                        data_fav = json.loads(contenu)

                        if isinstance(data_fav, dict):
                            data = data_fav

            except json.JSONDecodeError as error:
                logger.error("Fichier favorites.json invalide : %s", error)

                with FAVORITES_FILE.open("w", encoding="utf-8") as file:
                    json.dump({}, file)

        if any(str(station.get("station_id")) == str(id) for station in data.values()):
            error = "Station déjà présente dans le fichier favorites.json"
            logger.error(error)
            raise ValueError(error)

        if len(data) >= 10:
            error = "Limite de favoris atteinte."
            logger.error(error)
            raise ValueError(error)

        for station in status_stations:
            if str(id) == str(station["station_id"]):
                favoritePath = FAVORITES_FILE
                favoritePath.parent.mkdir(parents=True, exist_ok=True)

                favorites = {}

                if favoritePath.exists():
                    try:
                        with favoritePath.open("r", encoding="utf-8") as jsonfile:
                            contenu = jsonfile.read().strip()

                            if contenu:
                                data_fav = json.loads(contenu)

                                if isinstance(data_fav, dict):
                                    favorites = data_fav

                    except json.JSONDecodeError as error:
                        logger.error("Fichier favorites.json invalide : %s", error)
                        favorites = {}

                station_name = station_names.get(str(station["station_id"]))

                if station_name is None:
                    error = "Nom de station introuvable."
                    logger.error(error)
                    raise ValueError(error)

                favorites[station_name] = station

                with favoritePath.open("w", encoding="utf-8") as jsonfile:
                    json.dump(favorites, jsonfile, indent=2, ensure_ascii=False)

                return

        error = f"Aucune station trouvée avec l'identifiant {id}."
        logger.error(error)
        raise ValueError(error)

    except requests.RequestException as error:
        logger.error("Erreur lors de la récupération de la station : %s", error)
        raise

    except (OSError, ValueError, KeyError, TypeError) as error:
        if not isinstance(error, ValueError):
            logger.error("Erreur lors de l'ajout du favori : %s", error)
        raise


def favorite_delete(id: int):
    """Supprime une station du fichier des favoris.

    Args:
        id: Identifiant de la station à retirer des favoris.

    Raises:
        ValueError: Si aucun favori ne correspond à cet identifiant.
        OSError: Si le fichier des favoris ne peut pas être écrit.
    """
    favorites = {}

    if FAVORITES_FILE.exists():
        try:
            with FAVORITES_FILE.open("r", encoding="utf-8") as jsonfile:
                contenu = jsonfile.read().strip()

                if contenu:
                    data_fav = json.loads(contenu)

                    if isinstance(data_fav, dict):
                        favorites = data_fav

        except json.JSONDecodeError as error:
            logger.error("Fichier favorites.json invalide : %s", error)

            with FAVORITES_FILE.open("w", encoding="utf-8") as jsonfile:
                json.dump({}, jsonfile)

    if not favorites:
        logger.info("Aucun favori n'existe pour le moment.")
        return

    found = False

    for station_name, station in list(favorites.items()):
        if str(station.get("station_id")) == str(id):
            del favorites[station_name]
            found = True
            break

    if not found:
        error = "Station absente du fichier favorites.json"
        logger.error(error)
        raise ValueError(error)

    try:
        with open(FAVORITES_FILE, "w", encoding="utf-8") as jsonfile:
            json.dump(favorites, jsonfile, indent=2)

    except OSError as error:
        logger.error("Erreur lors de la suppression du favori : %s", error)
        raise


def alerts(low_bikes, low_docks, afficher=True):
    """Identifie les stations nécessitant une attention particulière.

    Classe les stations comme hors service, presque vides ou presque pleines
    en fonction de leur statut et des seuils fournis.

    Args:
        low_bikes: Seuil maximal de vélos disponibles pour signaler une station
            vide ou presque.
        low_docks: Seuil maximal de places disponibles pour signaler une station
            pleine ou presque.
        afficher: Indique si les alertes doivent être affichées dans les logs.

    Returns:
        dict: Trois listes, accessibles par les clés hors_service, vides et pleines.

    Raises:
        OSError, ValueError, KeyError, TypeError: En cas d'erreur de lecture
            ou de données invalides.
    """
    data_dir = Path.home() / ".local" / "share" / "velo"

    try:
        with open(data_dir / "station_information.json", "r", encoding="utf-8") as file:
            informations = json.load(file)["data"]["stations"]

        noms_par_id = {s["station_id"]: s["name"] for s in informations}

        with open(data_dir / "station_status.json", "rb") as file:
            data = json.load(file)

            date_timestamp = data.get("last_updated")
            dt = datetime.fromtimestamp(date_timestamp)

            if afficher:
                logger.info("V'Lille - alertes du %s à %s", dt.date(), dt.time())

            hors_service, vides, pleines = [], [], []

            for s in data["data"]["stations"]:
                station_id = s.get("station_id")
                nom = noms_par_id.get(station_id, "")
                label = f"{int(station_id)} {nom}".strip()

                if (
                    s["is_installed"] is False
                    or s["is_renting"] is False
                    or s["is_returning"] is False
                ):
                    hors_service.append(label)

                elif int(s["num_bikes_available"]) <= low_bikes:
                    vides.append(f"{label} ({int(s['num_bikes_available'])})")

                elif int(s["num_docks_available"]) <= low_docks:
                    docks = int(s["num_docks_available"])
                    unite = "place" if docks <= 1 else "places"
                    pleines.append(f"{label} ({docks} {unite})")

            alerts_velo = {
                "hors_service": hors_service,
                "vides": vides,
                "pleines": pleines,
            }

            if afficher:
                logger.info(
                    "Hors service (%s) %s", len(hors_service), ", ".join(hors_service)
                )
                logger.info("\nVides ou presque (%s) %s", len(vides), ", ".join(vides))
                logger.info(
                    "\nPleines ou presque (%s) %s", len(pleines), ", ".join(pleines)
                )

            return alerts_velo

    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.error("Erreur lors de la récupération des alertes : %s", error)
        raise


# ----------------------------------------------------------------------------


def dashboard(refresh_seconds: int):
    """Lance le tableau de bord interactif du réseau V'Lille.

    Affiche en continu les statistiques du réseau, les favoris et les alertes.
    Les informations sont actualisées à intervalles réguliers. Le tableau de
    bord peut être interrompu avec Ctrl+C.

    Args:
        refresh_seconds: Délai souhaité, en secondes, entre deux actualisations.
            Une valeur inférieure à 60 est ramenée à 60 secondes. Si la valeur
            est None, le délai est lu dans la configuration.

    Raises:
        OSError, ValueError, KeyError, TypeError: En cas de problème de fichier
            ou de configuration.
        requests.RequestException: Si la récupération des données échoue.
    """
    console = Console()
    data_dir = Path.home() / ".local" / "share" / "velo"
    config_dir = Path.home() / ".config" / "velo"
    config_file = config_dir / "config.yaml"

    try:
        refresh(False)

        with open(
            data_dir / "system_information.json", "r", encoding="utf-8"
        ) as fichier:
            data = json.load(fichier)

        with open(config_file, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}

        if refresh_seconds is not None:
            refresh_time = refresh_seconds
        else:
            refresh_time = config.get("dashboard", {}).get("refresh_seconds", 60)

        refresh_time = max(refresh_time, 60)

        FAVORITES_FILE.parent.mkdir(parents=True, exist_ok=True)

        favoris_json = {}

        if FAVORITES_FILE.exists():
            try:
                with FAVORITES_FILE.open("r", encoding="utf-8") as file:
                    contenu = file.read().strip()

                    if contenu:
                        data_fav = json.loads(contenu)

                        if isinstance(data_fav, dict):
                            favoris_json = data_fav

            except json.JSONDecodeError as error:
                logger.error("Fichier favorites.json invalide : %s", error)

                with FAVORITES_FILE.open("w", encoding="utf-8") as file:
                    json.dump({}, file)
        else:
            favoris_json = {}

        network_name = data["data"]["name"]

        network_last_updated = datetime.fromtimestamp(
            data["last_updated"], tz=ZoneInfo("Europe/Paris")
        ).strftime("%d/%m/%Y %H:%M:%S")

        def charger_favoris_en_direct():
            favs = {}

            if FAVORITES_FILE.exists():
                try:
                    with FAVORITES_FILE.open("r", encoding="utf-8") as file:
                        contenu = file.read().strip()

                        if contenu:
                            data_fav = json.loads(contenu)

                            if isinstance(data_fav, dict):
                                favs = data_fav

                except json.JSONDecodeError as error:
                    logger.error("Fichier favorites.json invalide : %s", error)

                    with FAVORITES_FILE.open("w", encoding="utf-8") as file:
                        json.dump({}, file)

            if not favs:
                return {}

            status_path = data_dir / "station_status.json"

            if status_path.exists():
                with open(status_path, "r", encoding="utf-8") as f:
                    statuts = {
                        str(s["station_id"]): s
                        for s in json.load(f)["data"]["stations"]
                    }

                for infos in favs.values():
                    st_id = str(infos["station_id"])

                    if st_id in statuts:
                        infos["num_bikes_available"] = statuts[st_id][
                            "num_bikes_available"
                        ]
                        infos["num_docks_available"] = statuts[st_id][
                            "num_docks_available"
                        ]

            return favs

        low_bikes = config.get("alerts", {}).get("low_bikes", 2)
        low_docks = config.get("alerts", {}).get("low_docks", 2)

        stats = velo_status(afficher=False)
        alerts_velo = alerts(low_bikes, low_docks, afficher=False)
        favoris_json = charger_favoris_en_direct()
        temps_restant = refresh_time

        def generer_panneau(
            stats_actuelles,
            favoris_actuels,
            network_last_updated,
            secondes_restantes,
            alerts_velo_actuelles,
        ):

            texte_fav = ""

            for nom_station, infos in favoris_actuels.items():
                stations_id = infos["station_id"]
                velos = infos["num_bikes_available"]
                places = infos["num_docks_available"]

                texte_fav += (
                    f" - {nom_station} ({stations_id}) : "
                    f"{velos} velos, {places} places disponibles\n"
                )

            hors_service = (
                "\n - ".join(alerts_velo_actuelles["hors_service"]) or "Aucune"
            )
            vides = "\n - ".join(alerts_velo_actuelles["vides"]) or "Aucune"
            pleines = "\n - ".join(alerts_velo_actuelles["pleines"]) or "Aucune"

            return Panel.fit(
                f"[bold cyan]Réseau {network_name}[/bold cyan]\n"
                f"[dim]Mise à jour : {network_last_updated}[/dim]\n\n"
                f"Prochain rafraîchissement dans : [bold yellow]{secondes_restantes}s[/bold yellow]\n\n"
                f"[bold]Stations :[/bold] {stats_actuelles['en_service']}/{stats_actuelles['total_stations']} en service "
                f"({stats_actuelles['vides']} vides, {stats_actuelles['pleines']} pleines)\n"
                f"[bold]Vélos :[/bold] {stats_actuelles['velos_disponibles']} dispos | "
                f"{stats_actuelles['places_libres']} places ({stats_actuelles['taux_remplissage']}%)\n\n"
                f"[bold]Mes favoris :[/bold]\n"
                f"{texte_fav}\n"
                f"[bold]Les alertes :[/bold]\n"
                f"Hors Service ({len(alerts_velo_actuelles['hors_service'])}) :\n - {hors_service}\n\n"
                f"Vide ou presque ({len(alerts_velo_actuelles['vides'])}) :\n - {vides}\n\n"
                f"Pleine ou presque ({len(alerts_velo_actuelles['pleines'])}) :\n - {pleines}\n\n"
            )

        with Live(
            generer_panneau(
                stats, favoris_json, network_last_updated, temps_restant, alerts_velo
            ),
            console=console,
            refresh_per_second=4,
        ) as live:
            try:
                while True:
                    time.sleep(1)
                    temps_restant -= 1

                    if temps_restant <= 0:
                        stats = velo_status(afficher=False)
                        favoris_json = charger_favoris_en_direct()
                        alerts_velo = alerts(low_bikes, low_docks, afficher=False)

                        with open(
                            data_dir / "station_status.json", "r", encoding="utf-8"
                        ) as f:
                            status_data = json.load(f)

                        network_last_updated = datetime.fromtimestamp(
                            status_data["last_updated"], tz=ZoneInfo("Europe/Paris")
                        ).strftime("%d/%m/%Y %H:%M:%S")

                        temps_restant = refresh_time

                    live.update(
                        generer_panneau(
                            stats,
                            favoris_json,
                            network_last_updated,
                            temps_restant,
                            alerts_velo,
                        )
                    )

            except KeyboardInterrupt:
                logger.info("Dashboard interrompu par l'utilisateur.")

    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        requests.RequestException,
    ) as error:
        logger.error("Erreur dans le dashboard : %s", error)
        raise


# ----------------------------------------------------------------------------


def generate_map():
    """Génère et ouvre une carte des stations V'Lille.

    Convertit les coordonnées des stations en données GeoJSON, enregistre le
    fichier stations.geojson, crée une carte Folium avec une fenêtre
    d'information par station, puis ouvre la carte HTML dans le navigateur.

    Raises:
        OSError: En cas d'erreur de lecture ou d'écriture.
        ValueError, KeyError, TypeError: Si les données des stations sont invalides.
    """
    data_dir = Path.home() / ".local" / "share" / "velo"

    try:
        with open(
            data_dir / "station_information.json", "r", encoding="utf-8"
        ) as fichier:
            data = json.load(fichier)

        stations = data["data"]["stations"]

        features = []

        for station in stations:
            lon = station.get("lon")
            lat = station.get("lat")

            if lon is None or lat is None:
                continue

            properties = {k: v for k, v in station.items() if k not in ("lat", "lon")}

            feature = {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [float(lon), float(lat)]},
                "properties": properties,
            }

            features.append(feature)

        geojson_data = {"type": "FeatureCollection", "features": features}

        with open(data_dir / "stations.geojson", "w", encoding="utf-8") as f:
            json.dump(geojson_data, f, ensure_ascii=False, indent=2)

        m = folium.Map(
            location=[50.636, 3.063],
            zoom_start=13,
            tiles="https://{s}.tile.openstreetmap.fr/osmfr/{z}/{x}/{y}.png",
            attr='&copy; OpenStreetMap France | &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        )

        folium.GeoJson(
            geojson_data,
            name="Stations V'Lille",
            popup=folium.GeoJsonPopup(
                fields=["name", "capacity", "post_code"],
                aliases=["Station :", "Capacité :", "Code postal :"],
            ),
        ).add_to(m)

        carte_path = data_dir / "carte_stations.html"
        m.save(carte_path)

        webbrowser.open(carte_path.resolve().as_uri())

    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.error("Erreur lors de la génération de la carte : %s", error)
        raise


# ----------------------------------------------------------------------------


def collect(interval=None, duration=None, until=None, once=False):
    """Collecte périodiquement les statuts des stations et les archive en CSV.

    Récupère l'URL du flux station_status depuis le flux GBFS configuré, puis
    enregistre les relevés dans un fichier CSV quotidien. Un relevé n'est
    enregistré que si son horodatage diffère du précédent.

    Args:
        interval: Intervalle entre deux tentatives de collecte, en secondes.
            Si None, utilise la valeur définie dans la configuration.
        duration: Durée maximale de la collecte, en secondes.
        until: Date et heure de fin, sous la forme 'AAAA-MM-JJ HH:MM', ou
            objet datetime. Une date sans fuseau est interprétée en heure de Paris.
        once: Si True, effectue une seule tentative de collecte.

    Raises:
        ValueError: Si les paramètres sont incompatibles ou invalides, ou si
            le flux GBFS requis est introuvable.
        requests.RequestException: Si une requête HTTP échoue.
        OSError, KeyError, TypeError: En cas d'erreur de fichier ou de données.

    Note:
        Une interruption clavier est interceptée. Un bilan de la collecte est
        affiché à la fin de l'exécution.
    """
    config_path = Path.home() / ".config" / "velo" / "config.yaml"

    debut = datetime.now(ZoneInfo("Europe/Paris"))
    fin = None
    nombre_releves = 0

    try:
        with open(config_path, "r", encoding="utf-8") as file:
            config = yaml.safe_load(file)

        if interval is None:
            interval = config["collect"]["interval_seconds"]

        if interval < 60:
            error = "L'intervalle doit être au minimum de 60 secondes."
            logger.error(error)
            raise ValueError(error)

        if duration is not None and until is not None:
            error = "--duration et --until ne peuvent pas être utilisés ensemble."
            logger.error(error)
            raise ValueError(error)

        if duration is not None and duration <= 0:
            error = "La durée doit être positive."
            logger.error(error)
            raise ValueError(error)

        if until is not None:
            if isinstance(until, str):
                try:
                    until = datetime.strptime(until, "%Y-%m-%d %H:%M").replace(
                        tzinfo=ZoneInfo("Europe/Paris")
                    )
                except ValueError as error:
                    logger.error("Format de date invalide pour --until : %s", error)
                    raise
            elif until.tzinfo is None:
                until = until.replace(tzinfo=ZoneInfo("Europe/Paris"))

            if until <= debut:
                error = "La date de fin doit être dans le futur."
                logger.error(error)
                raise ValueError(error)

        data_folder = Path(config["data"]["folder"])
        history_folder = data_folder / "vlille" / "history"
        history_folder.mkdir(parents=True, exist_ok=True)

        gbfs_url = config["network"]["gbfs_url"]

        response = requests.get(gbfs_url, timeout=15)
        response.raise_for_status()
        gbfs_data = response.json()

        data = gbfs_data.get("data", {})

        feeds = data.get("feeds")

        if feeds is None:
            for contenu in data.values():
                if isinstance(contenu, dict) and "feeds" in contenu:
                    feeds = contenu["feeds"]
                    break

        if not feeds:
            error = (
                f"Flux GBFS introuvables. "
                f"Version : {gbfs_data.get('version')}, "
                f"Clés de data : {list(data.keys())}"
            )
            logger.error(error)
            raise ValueError(error)

        station_status_url = next(
            (feed["url"] for feed in feeds if feed.get("name") == "station_status"),
            None,
        )

        if station_status_url is None:
            error = "Flux station_status introuvable."
            logger.error(error)
            raise ValueError(error)

        dernier_timestamp = None

        fichiers = sorted(history_folder.glob("*.csv"), reverse=True)

        for chemin in fichiers:
            with open(chemin, "r", encoding="utf-8", newline="") as file:
                lignes = list(csv.DictReader(file))

            if lignes:
                dernier_timestamp = lignes[-1]["timestamp"]
                break

        date_fin = time.monotonic() + duration if duration is not None else None

        while True:
            maintenant = datetime.now(ZoneInfo("Europe/Paris"))

            if until is not None and maintenant >= until:
                break

            if date_fin is not None and time.monotonic() >= date_fin:
                break

            try:
                response = requests.get(station_status_url, timeout=15)
                response.raise_for_status()
                data = response.json()

                last_updated = data["last_updated"]

                date_releve = datetime.fromtimestamp(
                    last_updated, tz=ZoneInfo("Europe/Paris")
                )

                timestamp = date_releve.isoformat(timespec="seconds")

                if timestamp != dernier_timestamp:
                    stations = data["data"]["stations"]

                    nom_fichier = date_releve.strftime("%Y-%m-%d") + ".csv"
                    chemin_fichier = history_folder / nom_fichier

                    colonnes = [
                        "timestamp",
                        "station_id",
                        "bikes",
                        "docks",
                        "is_installed",
                        "is_renting",
                        "is_returning",
                        "last_reported",
                    ]

                    with open(
                        chemin_fichier, "a", encoding="utf-8", newline=""
                    ) as file:
                        writer = csv.DictWriter(file, fieldnames=colonnes)

                        if (
                            not chemin_fichier.exists()
                            or chemin_fichier.stat().st_size == 0
                        ):
                            writer.writeheader()

                        for station in stations:
                            last_reported = datetime.fromtimestamp(
                                station["last_reported"], tz=ZoneInfo("Europe/Paris")
                            ).isoformat(timespec="seconds")

                            writer.writerow(
                                {
                                    "timestamp": timestamp,
                                    "station_id": station["station_id"],
                                    "bikes": station["num_bikes_available"],
                                    "docks": station["num_docks_available"],
                                    "is_installed": station["is_installed"],
                                    "is_renting": station["is_renting"],
                                    "is_returning": station["is_returning"],
                                    "last_reported": last_reported,
                                }
                            )

                    dernier_timestamp = timestamp
                    nombre_releves += 1

                    logger.info("Relevé enregistré : %s", timestamp)

            except (
                requests.RequestException,
                KeyError,
                ValueError,
                StopIteration,
            ) as error:
                logger.error("Erreur pendant la collecte : %s", error)

            if once:
                break

            attente = interval

            if date_fin is not None:
                temps_restant = date_fin - time.monotonic()
                attente = min(attente, temps_restant)

            if until is not None:
                temps_restant = (
                    until - datetime.now(ZoneInfo("Europe/Paris"))
                ).total_seconds()
                attente = min(attente, temps_restant)

            if attente <= 0:
                break

            time.sleep(attente)

    except KeyboardInterrupt:
        logger.info("Collecte interrompue par l'utilisateur.")

    except (
        requests.RequestException,
        KeyError,
        OSError,
        ValueError,
        TypeError,
    ) as error:
        logger.error("Impossible de démarrer la collecte : %s", error)

    finally:
        fin = datetime.now(ZoneInfo("Europe/Paris"))

        duree = fin - debut

        logger.info("\n--- Bilan de la collecte ---")
        logger.info("Nombre de relevés : %s", nombre_releves)
        logger.info("Début : %s", debut.strftime("%d/%m/%Y %H:%M:%S"))
        logger.info("Fin : %s", fin.strftime("%d/%m/%Y %H:%M:%S"))
        logger.info("Durée : %s", duree)


def history(date_from=None, date_to=None):
    """Affiche les périodes disponibles dans l'historique des collectes.

    Parcourt les fichiers CSV d'historique, conserve les relevés compris dans
    l'intervalle de dates demandé, puis regroupe les relevés consécutifs en
    périodes. Une interruption est considérée lorsqu'un écart dépasse trois
    fois l'intervalle de collecte configuré.

    Args:
        date_from: Date de début au format 'AAAA-MM-JJ' (incluse).
        date_to: Date de fin au format 'AAAA-MM-JJ' (incluse).

    Raises:
        ValueError: Si les dates sont invalides ou si la date de début suit
            la date de fin.
        OSError, KeyError, TypeError: En cas d'erreur de lecture ou de configuration.
    """
    config_path = Path.home() / ".config" / "velo" / "config.yaml"

    try:
        with open(config_path, "r", encoding="utf-8") as file:
            config = yaml.safe_load(file)

        data_folder = Path(config["data"]["folder"])
        history_folder = data_folder / "vlille" / "history"

        interval = config["collect"]["interval_seconds"]

        if date_from is not None:
            date_from = datetime.strptime(date_from, "%Y-%m-%d").date()

        if date_to is not None:
            date_to = datetime.strptime(date_to, "%Y-%m-%d").date()

        if date_from and date_to and date_from > date_to:
            raise ValueError("La date de début doit précéder la date de fin.")

        fichiers = sorted(history_folder.glob("*.csv"))

        if not fichiers:
            logger.info(
                "Aucun historique disponible. "
                "Lancez 'velo collect' pour enregistrer des relevés."
            )
            return

        releves = set()

        for fichier in fichiers:
            with open(fichier, "r", encoding="utf-8", newline="") as file:
                reader = csv.DictReader(file)

                for ligne in reader:
                    try:
                        timestamp = datetime.fromisoformat(ligne["timestamp"])

                        if date_from and timestamp.date() < date_from:
                            continue

                        if date_to and timestamp.date() > date_to:
                            continue

                        releves.add(timestamp)

                    except (ValueError, KeyError, TypeError):
                        logger.warning("Ligne invalide ignorée dans %s", fichier.name)

        releves = sorted(releves)

        if not releves:
            logger.info("Aucun relevé trouvé pour cette sélection.")
            return

        seuil = interval * 3

        periodes = []
        debut = releves[0]
        precedent = releves[0]
        nombre = 1

        for timestamp in releves[1:]:
            ecart = (timestamp - precedent).total_seconds()

            if ecart <= seuil:
                nombre += 1
            else:
                periodes.append((debut, precedent, nombre))

                debut = timestamp
                nombre = 1

            precedent = timestamp

        periodes.append((debut, precedent, nombre))

        nombre_total = sum(p[2] for p in periodes)

        logger.info(
            "Historique %s : %s périodes, %s relevés",
            config["network"]["name"],
            len(periodes),
            nombre_total,
        )

        logger.info(
            "%-5s %-20s %-20s %-15s %s",
            "#",
            "Début",
            "Fin",
            "Durée",
            "Relevés",
        )

        for numero, (debut, fin, nombre) in enumerate(periodes, start=1):
            duree = fin - debut
            secondes = int(duree.total_seconds())

            heures, reste = divmod(secondes, 3600)
            minutes = reste // 60

            duree_affichee = f"{heures} h {minutes:02d}"

            logger.info(
                "%-5s %-20s %-20s %-15s %s",
                numero,
                debut.strftime("%d/%m/%Y %H:%M"),
                fin.strftime("%d/%m/%Y %H:%M"),
                duree_affichee,
                nombre,
            )

    except (OSError, KeyError, ValueError, TypeError) as error:
        logger.error("Erreur lors de la lecture de l'historique : %s", error)
        raise


# Ruff veut absolument mettre ça comme ça c'est moche mais sinon j'ai des erreurs
def query(
    metriques: list[str] | None = None,
    date: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    periods: list[int] | None = None,
    days: str | list[str | int] | None = None,
    hours: str | list[int] | None = None,
    station_id: int | str | None = None,
    by: str | None = None,
    top: int | None = None,
    afficher: bool = True,
):
    """Interroge l'historique des relevés et calcule des métriques agrégées.

    Charge les relevés CSV, identifie les périodes de collecte, applique les
    filtres de dates, de périodes, de jours, d'heures et de station, puis
    calcule les métriques demandées. Les résultats peuvent être regroupés et
    limités aux premières valeurs d'un classement.

    Args:
        metriques: Métriques à calculer : avg_bikes (moyenne de vélos),
            avg_docks (moyenne de places), empty_rate (pourcentage de relevés
            où la station est vide) et full_rate (pourcentage de relevés où
            elle est pleine).
        date: Jour à sélectionner, au format ISO (AAAA-MM-JJ). Incompatible
            avec date_from et date_to.
        date_from: Début de l'intervalle de dates ou date-heures au format ISO.
        date_to: Fin de l'intervalle de dates ou date-heures au format ISO.
            Une date seule inclut toute la journée.
        periods: Numéros des périodes de collecte à conserver.
        days: Jours à conserver, sous forme de liste ou de chaîne séparée par
            des virgules. Accepte les noms anglais des jours, leurs numéros
            (lundi = 0), ainsi que 'weekdays' et 'weekend'.
        hours: Heures à conserver, sous forme de liste, de valeurs séparées
            par des virgules ou d'une plage telle que '8-18'.
        station_id: Identifiant de la station à sélectionner.
        by: Regroupement des résultats : 'station', 'hour', 'weekday' ou 'day'.
            Si None, les relevés sont agrégés dans un seul groupe.
        top: Nombre maximal de résultats à conserver après classement selon
            la première métrique demandée.
        afficher: Indique si le tableau des résultats doit être affiché dans
            les logs.

    Returns:
        list[dict] | None: Liste des résultats calculés, ou None lorsqu'aucun
        fichier d'historique n'est disponible.

    Raises:
        ValueError: Si les métriques, filtres ou paramètres sont invalides,
            ou si aucun relevé ne correspond à la sélection.
        OSError, KeyError, TypeError: En cas de problème de lecture ou de données.
    """
    config_path = Path.home() / ".config" / "velo" / "config.yaml"

    try:
        with open(config_path, "r", encoding="utf-8") as file:
            config = yaml.safe_load(file)

        data_folder = Path(config["data"]["folder"])
        history_folder = data_folder / "vlille" / "history"

        fichiers = sorted(history_folder.glob("*.csv"))
        if not fichiers:
            logger.info("Aucun historique disponbile")
            return

        lignes_valides = []

        for fichier in fichiers:
            with open(fichier, "r", encoding="utf-8") as file:
                reader = csv.DictReader(file)

                for ligne in reader:
                    try:
                        heure = datetime.fromisoformat(ligne["timestamp"])
                        bikes = int(ligne["bikes"])
                        docks = int(ligne["docks"])
                        stations_id = str(ligne["station_id"])

                        lignes_valides.append(
                            {
                                "timestamp": heure,
                                "bikes": bikes,
                                "docks": docks,
                                "station_id": stations_id,
                            }
                        )
                    except (ValueError, KeyError, TypeError):
                        # normalement devrait pas y avoir de lignes invalides mais on sait jamais
                        logger.warning("Ligne invalide ignorée dans %s", fichier.name)

        # TODO: faut filtrer à partir des options et du coup appliquer les métriques puis faire le regroupement
        metriques_valides = {
            "avg_bikes",
            "avg_docks",
            "empty_rate",
            "full_rate",
        }

        if not metriques:
            raise ValueError("Au moins une métrique doit être fournie")
        if any(m not in metriques_valides for m in metriques):
            raise ValueError(
                f"Métrique inconnue. Métriques disponibles : {sorted(metriques_valides)}"
            )

        if by not in (None, "station", "hour", "weekday", "day"):
            raise ValueError("Le regroupement doit être station, hour, weekday ou day.")

        if top is not None and top <= 0:
            raise ValueError("La valeur de --top doit être positive.")

        if date is not None and (date_from is not None or date_to is not None):
            raise ValueError("--date ne peut pas être utilisé avec --from ou --to.")

        # 2. Création des périodes à partir des relevés disponibles

        interval = config["collect"]["interval_seconds"]
        seuil = interval * 3

        timestamps = sorted({ligne["timestamp"] for ligne in lignes_valides})

        periodes = []
        debut_periode = timestamps[0]
        precedent = timestamps[0]
        numero_periode = 1

        correspondance_periodes = {}

        for timestamp in timestamps:
            if timestamp != timestamps[0]:
                ecart = (timestamp - precedent).total_seconds()

                if ecart > seuil:
                    periodes.append((numero_periode, debut_periode, precedent))
                    numero_periode += 1
                    debut_periode = timestamp

            correspondance_periodes[timestamp] = numero_periode
            precedent = timestamp

        periodes.append((numero_periode, debut_periode, precedent))

        # 3. Préparation des dates

        def convertir_date(valeur, fin=False):
            if valeur is None:
                return None

            resultat = datetime.fromisoformat(valeur)

            if resultat.tzinfo is None:
                resultat = resultat.replace(tzinfo=ZoneInfo("Europe/Paris"))

            elif resultat.tzinfo != ZoneInfo("Europe/Paris"):
                resultat = resultat.astimezone(ZoneInfo("Europe/Paris"))

            # Si seule une date est fournie pour la fin, on prend la journée commplète
            if fin and len(valeur) == 10:
                resultat = resultat.replace(hour=23, minute=59, second=59)

            return resultat

        if date is not None:
            date_debut = convertir_date(date)
            date_fin = date_debut.replace(hour=23, minute=59, second=59)
        else:
            date_debut = convertir_date(date_from)
            date_fin = convertir_date(date_to, fin=True)

        # 4. Préparation des jours

        jours = None

        if days is not None:
            if isinstance(days, str):
                jours = days.split(",")
            else:
                jours = days

            jours = [str(jour).lower() for jour in jours]

            noms_jours = {
                "monday": 0,
                "tuesday": 1,
                "wednesday": 2,
                "thursday": 3,
                "friday": 4,
                "saturday": 5,
                "sunday": 6,
            }

            if jours == ["weekdays"]:
                jours = [0, 1, 2, 3, 4]
            elif jours == ["weekend"]:
                jours = [5, 6]
            else:
                jours = [
                    noms_jours[jour] if jour in noms_jours else int(jour)
                    for jour in jours
                ]

            if any(jour not in range(7) for jour in jours):
                raise ValueError("Jour de la semaine invalide.")

        # 5. Préparation des heures

        heures = None

        if hours is not None:
            if isinstance(hours, str):
                if "-" in hours:
                    heure_debut, heure_fin = map(int, hours.split("-"))

                    if not (0 <= heure_debut <= heure_fin <= 23):
                        raise ValueError("Plage horaire invalide.")

                    heures = list(range(heure_debut, heure_fin + 1))
                else:
                    heures = [int(h) for h in hours.split(",")]
            else:
                heures = [int(h) for h in hours]

            if any(h not in range(24) for h in heures):
                raise ValueError("Heure invalide.")

        # 6. Filtrage des relevés

        lignes_filtrees = []

        for ligne in lignes_valides:
            timestamp = ligne["timestamp"]

            if date_debut is not None and timestamp < date_debut:
                continue

            if date_fin is not None and timestamp > date_fin:
                continue

            if (
                periods is not None
                and correspondance_periodes[timestamp] not in periods
            ):
                continue

            if jours is not None and timestamp.weekday() not in jours:
                continue

            if heures is not None and timestamp.hour not in heures:
                continue

            if station_id is not None and ligne["station_id"] != str(station_id):
                continue

            lignes_filtrees.append(ligne)

        # 7. Vérification des résultats

        if not lignes_filtrees:
            logger.error("Aucune donnée trouvée pour cette sélection.")

            logger.info("Périodes disponibles :")

            for numero, debut, fin in periodes:
                logger.info(
                    "%s : %s - %s",
                    numero,
                    debut.strftime("%d/%m/%Y %H:%M"),
                    fin.strftime("%d/%m/%Y %H:%M"),
                )

            raise ValueError("Aucune donnée pour cette sélection.")

        releves_utilises = sorted({ligne["timestamp"] for ligne in lignes_filtrees})

        nombre_releves = len(releves_utilises)

        # 8. Détection des interruptions

        interruption = False

        for i in range(1, len(releves_utilises)):
            ecart = (releves_utilises[i] - releves_utilises[i - 1]).total_seconds()

            if ecart > seuil:
                interruption = True
                break

        if interruption:
            logger.warning("La sélection comporte des interruptions.")

        # 9. Regroupement des données

        groupes = {}

        for ligne in lignes_filtrees:
            timestamp = ligne["timestamp"]

            if by == "station":
                cle = ligne["station_id"]

            elif by == "hour":
                cle = timestamp.hour

            elif by == "weekday":
                cle = timestamp.weekday()

            elif by == "day":
                cle = timestamp.date()

            else:
                cle = "Total"

            if cle not in groupes:
                groupes[cle] = []

            groupes[cle].append(ligne)

        # 10. Calcul des métriques

        resultats = []

        noms_jours_affichage = [
            "Lundi",
            "Mardi",
            "Mercredi",
            "Jeudi",
            "Vendredi",
            "Samedi",
            "Dimanche",
        ]

        for cle, lignes in groupes.items():
            nombre = len(lignes)

            total_bikes = sum(ligne["bikes"] for ligne in lignes)

            total_docks = sum(ligne["docks"] for ligne in lignes)

            nombre_vides = sum(ligne["bikes"] == 0 for ligne in lignes)

            nombre_pleines = sum(ligne["docks"] == 0 for ligne in lignes)

            resultat = {}

            if by is not None:
                if by == "weekday":
                    resultat["Groupe"] = noms_jours_affichage[cle]
                elif by == "hour":
                    resultat["Groupe"] = f"{cle} h"
                elif by == "day":
                    resultat["Groupe"] = cle.strftime("%d/%m/%Y")
                else:
                    resultat["Groupe"] = cle

            if "avg_bikes" in metriques:
                resultat["avg_bikes"] = total_bikes / nombre

            if "avg_docks" in metriques:
                resultat["avg_docks"] = total_docks / nombre

            if "empty_rate" in metriques:
                resultat["empty_rate"] = nombre_vides / nombre * 100

            if "full_rate" in metriques:
                resultat["full_rate"] = nombre_pleines / nombre * 100

            # Nombre de relevés distincts utilisés dans ce groupe
            resultat["Relevés"] = len({ligne["timestamp"] for ligne in lignes})

            resultats.append(resultat)

        # 11. Classement et top N

        if top is not None:
            metrique_tri = metriques[0]

            resultats.sort(
                key=lambda resultat: resultat[metrique_tri],
                reverse=True,
            )

            resultats = resultats[:top]  # on display en partant du haut (top N)

        # 12. Affichage

        if afficher:
            logger.info(
                "Données : %s relevés utilisés",
                nombre_releves,
            )

            entetes = []

            if by is not None:
                entetes.append("Groupe")

            entetes.extend(metriques)
            entetes.append("Relevés")

            logger.info(" | ".join(entetes))

            for resultat in resultats:
                valeurs = []

                if by is not None:
                    valeurs.append(str(resultat["Groupe"]))

                for metrique in metriques:
                    valeur = resultat[metrique]

                    if metrique in ("empty_rate", "full_rate"):
                        valeurs.append(f"{valeur:.2f} %")
                    else:
                        valeurs.append(f"{valeur:.2f}")

                valeurs.append(str(resultat["Relevés"]))

                logger.info(" | ".join(valeurs))

        return resultats

    except (OSError, KeyError, ValueError, TypeError) as error:
        logger.error("Erreur lors de l'exécution de la requête : %s", error)
        raise


# query(
#     ["avg_bikes", "avg_docks"],
#     date_from="2026-12-09",
#     date_to="2026-12-10",
#     by="station",
#     station_id=2,
#     top=2,
#     afficher=True,
# )

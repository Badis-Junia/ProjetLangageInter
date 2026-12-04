import requests
import yaml
import csv
import json
from pathlib import Path
from datetime import datetime, date, timedelta
from rich.console import Console
from rich.panel import Panel
from zoneinfo import ZoneInfo
from rich.live import Live
from rich.table import Table
import time
import folium
import webbrowser
import logging

PROJECT_DIR = Path(__file__).parent


# ----------------------------------------------------------------------------


def init_parser(force: bool = False):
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

    config_dir.mkdir(parents=True, exist_ok=True)

    if not config_file.exists() or force:
        with open(config_file, "w", encoding="utf-8") as f:
            yaml.dump(default_config, f, allow_unicode=True, sort_keys=False)
        print(f"Configuration créée: {config_file}")
    else:
        print(f"Configuration déjà existante: {config_file}")

    # --- Création du dossier data --- #

    if not data_dir.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        print(f"Dossier de données créé : {data_dir}")

    # --- Téléchargement des 3 fichiers --- #

    response = []
    urls = [
        "https://media.ilevia.fr/opendata/station_information.json",
        "https://media.ilevia.fr/opendata/system_information.json",
        "https://media.ilevia.fr/opendata/vehicle_types.json",
    ]
    for i in range(len(urls)):
        response.append(requests.get(urls[i]))
        response[i].raise_for_status()

    with open(f"{data_dir}/station_information.json", "wb") as file:
        file.write(response[0].content)
    with open(f"{data_dir}/system_information.json", "wb") as file:
        file.write(response[1].content)
    with open(f"{data_dir}/vehicle_types.json", "wb") as file:
        file.write(response[2].content)

    with open(f"{data_dir}/station_information.json", "rb") as file:
        data = json.load(file)
        stations = data.get("data").get("stations")
        stations_amount = len(stations)

    print(f"Connexion à V'Lille : OK ({stations_amount} stations)")


# ----------------------------------------------------------------------------


def station_list():
    url = "https://media.ilevia.fr/opendata/station_information.json"

    response = requests.get(url)

    if response.status_code == 200:
        stations = response.json()
        print("ID     Station")

        for station in stations["data"]["stations"]:
            print(f"{int(station['station_id']):03d}    {station['name']}")


def station_search(search: str):
    url = "https://media.ilevia.fr/opendata/station_information.json"

    response = requests.get(url)
    response.raise_for_status()

    stations = response.json()["data"]["stations"]

    print("ID     Station")

    search = search.lower().strip()
    found = False

    for station in stations:
        station_id = str(station["station_id"])
        station_name = station["name"].lower().strip()

        if search in station_id or search in station_name:
            print(f"{int(station_id):03d}    {station['name']}")
            found = True

    if not found:
        print("Aucune station trouvée.")


# ----------------------------------------------------------------------------


def refresh(afficher: bool = True):
    data_dir = Path.home() / ".local" / "share" / "velo"

    response = []
    urls = [
        "https://media.ilevia.fr/opendata/station_information.json",
        "https://media.ilevia.fr/opendata/system_information.json",
        "https://media.ilevia.fr/opendata/vehicle_types.json",
    ]
    for i in range(len(urls)):
        response.append(requests.get(urls[i]))
        response[i].raise_for_status()

    # Station_Information

    with open(f"{data_dir}/station_information.json", "wb") as file:
        file.write(response[0].content)
    with open(f"{data_dir}/station_information.json", "rb") as file:
        data = json.load(file)
        date_timestamp = data.get("last_updated")
        stations = data.get("data").get("stations")
        stations_amount = len(stations)
        if afficher:
            print(
                f"Last updated (station_information.json) : {date.fromtimestamp(date_timestamp)}"
            )

    # System_Information

    with open(f"{data_dir}/system_information.json", "wb") as file:
        file.write(response[1].content)
    with open(f"{data_dir}/system_information.json", "rb") as file:
        data = json.load(file)
        date_timestamp = data.get("last_updated")
        if afficher:
            print(
                f"Last updated (system_information.json) : {date.fromtimestamp(date_timestamp)}"
            )

    # Vehicle_Types

    with open(f"{data_dir}/vehicle_types.json", "wb") as file:
        file.write(response[2].content)
    with open(f"{data_dir}/vehicle_types.json", "rb") as file:
        data = json.load(file)
        date_timestamp = data.get("last_updated")
        if afficher:
            print(
                f"Last updated (vehicle_types.json) : {date.fromtimestamp(date_timestamp)}"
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
        except json.JSONDecodeError:
            with FAVORITES_FILE.open("w", encoding="utf-8") as file:
                json.dump({}, file)

    if favorites:
        ids_a_refresh = [int(station["station_id"]) for station in favorites.values()]

        for station_id in ids_a_refresh:
            favorite_delete(station_id)

        for station_id in ids_a_refresh:
            favorite_add(station_id)

        if afficher:
            print(
                f"Last updated (favorites.json) : {date.fromtimestamp(date_timestamp)}"
            )

    if afficher:
        print(f"Il y a {stations_amount} stations")


# ----------------------------------------------------------------------------


def velo_status(afficher: bool = True):
    data_dir = Path.home() / ".local" / "share" / "velo"

    url_statuts = "https://media.ilevia.fr/opendata/station_status.json"

    response = requests.get(url_statuts)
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
        print("V'Lille - Statistiques des stations")
        print()

        print("Stations          en service     ", en_service, "/", len(informations))
        print("                  hors service    ", hors_service)
        print("                  vides            ", vides)
        print("                  pleines          ", pleines)

        print()
        print("Vélos             disponibles      ", velos_disponibles)
        print("                  places libres     ", places_libres)
        print("                  taux de remplissage", taux_remplissage, "%")

    return stats


# ----------------------------------------------------------------------------

FAVORITES_FILE = PROJECT_DIR / "favorites" / "favorites.json"


def favorite_state():
    favorites = {}
    if FAVORITES_FILE.exists():
        try:
            with FAVORITES_FILE.open("r", encoding="utf-8") as jsonfile:
                contenu = jsonfile.read().strip()
                if contenu:
                    data_fav = json.loads(contenu)
                    if isinstance(data_fav, dict):
                        favorites = data_fav
        except json.JSONDecodeError:
            with FAVORITES_FILE.open("w", encoding="utf-8") as jsonfile:
                json.dump({}, jsonfile)

    if not favorites:
        print("Aucun favori enregistré.")
        return

    print(f"{'ID'}    {'Station':<20} {'Vélos':>6}  {'Places':>6}")
    for station_name, station in list(favorites.items()):
        velos = station.get("num_bikes_available", 0)
        places = station.get("num_docks_available", 0)
        if velos == 0:
            etat = "vide"
        elif places == 0:
            etat = "plein"
        else:
            etat = ""

        print(
            f"{int(station['station_id']):03d}   {station_name:<20} {velos:>6}  {places:>6}  {etat}"
        )


def favorite_add(id: int):
    urls = [
        "https://media.ilevia.fr/opendata/station_status.json",
        "https://media.ilevia.fr/opendata/station_information.json",
    ]
    param = {"station_id": id}
    response = []

    for i in range(len(urls)):
        response.append(requests.get(urls[i], param))
        response[i].raise_for_status()

    status_stations = response[0].json()["data"]["stations"]
    information_stations = response[1].json()["data"]["stations"]
    station_names = {
        str(station["station_id"]): station["name"] for station in information_stations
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
        except json.JSONDecodeError:
            with FAVORITES_FILE.open("w", encoding="utf-8") as file:
                json.dump({}, file)

    if any(str(station.get("station_id")) == str(id) for station in data.values()):
        print("Cette station est déjà dans vos favoris.")
        raise ValueError("Station déjà présente dans le fichier favorites.json")
    if len(data) >= 10:
        print("Vous possédez plus de 10 favoris, veuillez en retirer un.")
        raise ValueError("Limite de favoris atteinte.")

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
                except json.JSONDecodeError:
                    favorites = {}

            station_name = station_names.get(str(station["station_id"]))
            if station_name is None:
                return

            favorites[station_name] = station
            with favoritePath.open("w", encoding="utf-8") as jsonfile:
                json.dump(favorites, jsonfile, indent=2, ensure_ascii=False)
            return


def favorite_delete(id: int):
    favorites = {}
    if FAVORITES_FILE.exists():
        try:
            with FAVORITES_FILE.open("r", encoding="utf-8") as jsonfile:
                contenu = jsonfile.read().strip()
                if contenu:
                    data_fav = json.loads(contenu)
                    if isinstance(data_fav, dict):
                        favorites = data_fav
        except json.JSONDecodeError:
            with FAVORITES_FILE.open("w", encoding="utf-8") as jsonfile:
                json.dump({}, jsonfile)

    if not favorites:
        print("Aucun favori n'existe pour le moment.")
        return

    found = False
    for station_name, station in list(favorites.items()):
        if str(station.get("station_id")) == str(id):
            del favorites[station_name]
            found = True
            break

    if not found:
        print("Cette station n'est pas dans vos favoris.")
        raise ValueError("Station absente du fichier favorites.json")

    with open(FAVORITES_FILE, "w", encoding="utf-8") as jsonfile:
        json.dump(favorites, jsonfile, indent=2)


def alerts(low_bikes, low_docks, afficher=True):

    data_dir = Path.home() / ".local" / "share" / "velo"
    with open(f"{data_dir}/station_information.json", "r", encoding="utf-8") as file:
        informations = json.load(file)["data"]["stations"]

    noms_par_id = {s["station_id"]: s["name"] for s in informations}

    with open(f"{data_dir}/station_status.json", "rb") as file:
        data = json.load(file)
        date_timestamp = data.get("last_updated")
        dt = datetime.fromtimestamp(date_timestamp)
        if afficher:
            print(f"V'Lille - alertes du {dt.date()} à {dt.time()}")
        hors_service, vides, pleines = [], [], []
        for s in data["data"]["stations"]:
            station_id = s.get("station_id")
            nom = noms_par_id.get(station_id, "")
            label = f"{int(station_id)} {nom}".strip()

            if s["is_installed"] == False or s["is_renting"] == False or s["is_returning"] == False:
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
            print(f"Hors service ({len(hors_service)}) {', '.join(hors_service)}")
            print(f"\nVides ou presque ({len(vides)}) {', '.join(vides)}")
            print(f"\nPleines ou presque ({len(pleines)}) {', '.join(pleines)}")

        return alerts_velo

# ----------------------------------------------------------------------------

def dashboard(refresh_seconds: int | None = None):
    console = Console()
    data_dir = Path.home() / ".local" / "share" / "velo"
    config_dir = Path.home() / ".config" / "velo"
    config_file = config_dir / "config.yaml"

    refresh(False)

    with open(data_dir / "system_information.json", "r", encoding="utf-8") as fichier:
        data = json.load(fichier)

    with open(config_file, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}

    if refresh_seconds is not None:
        refresh_time = refresh_seconds
    else:
        refresh_time = config.get("dashboard", {}).get("refresh_seconds", 60)

    if refresh_time < 60:
        refresh_time = 60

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
        except json.JSONDecodeError:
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
            except json.JSONDecodeError:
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
            for nom, infos in favs.items():
                st_id = str(infos["station_id"])
                if st_id in statuts:
                    infos["num_bikes_available"] = statuts[st_id]["num_bikes_available"]
                    infos["num_docks_available"] = statuts[st_id]["num_docks_available"]
        return favs

    low_bikes = config.get("alerts", {}).get("low_bikes", 2)
    low_docks = config.get("alerts", {}).get("low_docks", 2)
    stats = velo_status(afficher=False)
    alerts_velo = alerts(low_bikes, low_docks, afficher=False)
    favoris_json = charger_favoris_en_direct()
    temps_restant = refresh_time

    def generer_panneau(stats_actuelles, favoris_actuels, network_last_updated, secondes_restantes, alerts_velo_actuelles):

        texte_fav = ""
        texte_alerts = ""

        for nom_station, infos in favoris_actuels.items():
            stations_id = infos["station_id"]
            velos = infos["num_bikes_available"]
            places = infos["num_docks_available"]
            texte_fav += f" - {nom_station} ({stations_id}) : {velos} velos, {places} places disponibles\n"

        hors_service = "\n - ".join(alerts_velo_actuelles["hors_service"]) or "Aucune"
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
        generer_panneau(stats, favoris_json,network_last_updated, temps_restant, alerts_velo),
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

                live.update(generer_panneau(stats, favoris_json,network_last_updated, temps_restant, alerts_velo))
        except KeyboardInterrupt:
            pass

def generate_map():
    data_dir = Path.home() / ".local" / "share" / "velo"

    with open(data_dir / "station_information.json", "r", encoding="utf-8") as fichier:
        data = json.load(fichier)

    stations = data["data"]["stations"]

    features = []

    for station in stations:
        lon = station.get("lon")
        lat = station.get("lat")

        if lon is None or lat is None:
            continue

        properties = {
            k: v for k, v in station.items()
            if k not in ("lat", "lon")
        }

        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [float(lon), float(lat)]
            },
            "properties": properties
        }

        features.append(feature)

    geojson_data = {
        "type": "FeatureCollection",
        "features": features
    }

    with open(data_dir / "stations.geojson", "w", encoding="utf-8") as f:
        json.dump(geojson_data, f, ensure_ascii=False, indent=2)

    m = folium.Map(
        location=[50.636, 3.063],
        zoom_start=13,
        tiles="https://{s}.tile.openstreetmap.fr/osmfr/{z}/{x}/{y}.png",
        attr='&copy; OpenStreetMap France | &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
    )

    folium.GeoJson(
        geojson_data,
        name="Stations V'Lille",
        popup=folium.GeoJsonPopup(
            fields=["name", "capacity", "post_code"],
            aliases=["Station :", "Capacité :", "Code postal :"]
        )
    ).add_to(m)


    carte_path = data_dir / "carte_stations.html"
    m.save(carte_path)



    webbrowser.open(carte_path.resolve().as_uri())





def collect(interval=None, duration=None, until=None, once=False):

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
            raise ValueError("L'intervalle doit être au minimum de 60 secondes.")

        if duration is not None and until is not None:
            raise ValueError("--duration et --until ne peuvent pas être utilisés ensemble.")

        if duration is not None and duration <= 0:
            raise ValueError("La durée doit être positive.")

        
        if until is not None:
            if isinstance(until, str):
                until = datetime.strptime(
                    until, "%Y-%m-%d %H:%M"
                ).replace(tzinfo=ZoneInfo("Europe/Paris"))
            elif until.tzinfo is None:
                until = until.replace(tzinfo=ZoneInfo("Europe/Paris"))

            if until <= debut:
                raise ValueError("La date de fin doit être dans le futur.")

        
        data_folder = Path(config["data"]["folder"])
        history_folder = data_folder / "vlille" / "history"
        history_folder.mkdir(parents=True, exist_ok=True)

        
        gbfs_url = config["network"]["gbfs_url"]

        response = requests.get(gbfs_url, timeout=15)
        response.raise_for_status()
        gbfs_data = response.json()

        gbfs_data = response.json()

        data = gbfs_data.get("data", {})


        feeds = data.get("feeds")

        if feeds is None:
            for langue, contenu in data.items():
                if isinstance(contenu, dict) and "feeds" in contenu:
                    feeds = contenu["feeds"]
                    break

        if not feeds:
            raise ValueError(
                f"Flux GBFS introuvables. "
                f"Version : {gbfs_data.get('version')}, "
                f"Clés de data : {list(data.keys())}"
            )

        station_status_url = next(
            (
                feed["url"]
                for feed in feeds
                if feed.get("name") == "station_status"
            ),
            None
        )

        if station_status_url is None:
            raise ValueError("Flux station_status introuvable.")

        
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
                    last_updated,
                    tz=ZoneInfo("Europe/Paris")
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
                        "last_reported"
                    ]

                    
                    with open(
                        chemin_fichier,
                        "a",
                        encoding="utf-8",
                        newline=""
                    ) as file:

                        writer = csv.DictWriter(
                            file,
                            fieldnames=colonnes
                        )

                        if not chemin_fichier.exists() or chemin_fichier.stat().st_size == 0:
                            writer.writeheader()

                        for station in stations:

                            last_reported = datetime.fromtimestamp(
                                station["last_reported"],
                                tz=ZoneInfo("Europe/Paris")
                            ).isoformat(timespec="seconds")

                            writer.writerow({
                                "timestamp": timestamp,
                                "station_id": station["station_id"],
                                "bikes": station["num_bikes_available"],
                                "docks": station["num_docks_available"],
                                "is_installed": station["is_installed"],
                                "is_renting": station["is_renting"],
                                "is_returning": station["is_returning"],
                                "last_reported": last_reported
                            })

                    dernier_timestamp = timestamp
                    nombre_releves += 1

                    logging.info("Relevé enregistré : %s", timestamp)

            except (
                requests.RequestException,
                KeyError,
                ValueError,
                StopIteration
            ) as error:

                logging.error("Erreur pendant la collecte : %s", error)

            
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
        logging.info("Collecte interrompue par l'utilisateur.")

    except (
        requests.RequestException,
        KeyError,
        OSError,
        ValueError,
        TypeError
    ) as error:
        logging.error("Impossible de démarrer la collecte : %s", error)

    finally:
        fin = datetime.now(ZoneInfo("Europe/Paris"))

        
        duree = fin - debut

        print("\n--- Bilan de la collecte ---")
        print(f"Nombre de relevés : {nombre_releves}")
        print(f"Début : {debut.strftime('%d/%m/%Y %H:%M:%S')}")
        print(f"Fin : {fin.strftime('%d/%m/%Y %H:%M:%S')}")
        print(f"Durée : {duree}")

collect()

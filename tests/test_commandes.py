import json
from unittest.mock import Mock, patch

import pytest

from projet.functions import (
    favorite_add,
    favorite_delete,
    favorite_state,
    station_list,
    station_search,
    velo_status,
    refresh
)


def test_station_list(caplog):
    """
    caplog va capturer caplog (donc ce qui sort dans le logger) ce qui va permettre de regarder
    si ce qui est capturé est bien ce qui est attendu par l'appel
    """
    caplog.set_level("INFO", logger="projet.functions")
    fake_data = {
        "data": {
            "stations": [
                {"station_id": "1", "name": "Rihour"},
                {"station_id": "100", "name": "Saint Maur"},
            ]
        }
    }

    # créer une fake_data et une fake_response permet de simuler le comportement
    # sans avoir à charger toutes les stations, tout en reprenant la structure
    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.json.return_value = fake_data

    with patch("projet.functions.requests.get", return_value=fake_response):
        station_list()

    assert "ID     Station" in caplog.text
    assert "001    Rihour" in caplog.text
    assert "100    Saint Maur" in caplog.text


def test_station_search(caplog):
    caplog.set_level("INFO", logger="projet.functions")
    fake_data = {
        "data": {
            "stations": [
                {"station_id": "1", "name": "Rihour"},
            ]
        }
    }

    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.json.return_value = fake_data

    with patch("projet.functions.requests.get", return_value=fake_response):
        station_search(search="1")

    assert "ID     Station" in caplog.text
    assert "001    Rihour" in caplog.text


def test_favorite_state(caplog, tmp_path):
    caplog.set_level("INFO", logger="projet.functions")
    fake_data = {
        "Rue de Gand": {
            "station_id": "30",
            "num_bikes_available": 5,
            "vehicle_types_available": [{"count": 5, "vehicle_type_id": "bike"}],
            "num_docks_available": 14,
            "is_installed": True,
            "is_renting": True,
            "is_returning": True,
            "last_reported": 1796294329,
        }
    }

    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.json.return_value = fake_data

    # favorite_state lit le fichier des favoris : on lui donne un fichier temporaire rempli
    fake_file = tmp_path / "favorites.json"
    fake_file.write_text(json.dumps(fake_data), encoding="utf-8")

    with (
        patch("projet.functions.requests.get", return_value=fake_response),
        patch("projet.functions.FAVORITES_FILE", fake_file),
    ):
        favorite_state()

    assert "ID    Station               Vélos  Places" in caplog.text
    assert "030   Rue de Gand" in caplog.text


def test_favorite_state_vide(caplog):
    fake_data = {}

    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.json.return_value = fake_data

    with patch("projet.functions.requests.get", return_value=fake_response):
        favorite_state()

    assert "" in caplog.text


def test_favorite_add(tmp_path):
    fake_data = {
        "data": {
            "stations": [
                {
                    "station_id": "10",
                    "num_bikes_available": 5,
                    "vehicle_types_available": [
                        {"count": 5, "vehicle_type_id": "bike"}
                    ],
                    "num_docks_available": 14,
                    "is_installed": True,
                    "is_renting": True,
                    "is_returning": True,
                    "last_reported": 1796294329,
                }
            ]
        }
    }

    fake_data_information = {
        "data": {
            "stations": [
                {
                    "name": "Rihour",
                    "capacity": 36,
                    "station_id": "10",
                    "lat": 50.63589,
                    "lon": 3.062471,
                    "post_code": "59000",
                    "parking_type": "street_parking",
                    "parking_hoop": True,
                    "is_virtual_station": False,
                }
            ]
        }
    }

    # crée deux réponses fictives en env restreint
    fake_response = Mock()
    fake_response.json.return_value = fake_data

    mock_information = Mock()
    mock_information.json.return_value = fake_data_information

    # remplace le fichier json par un fichier temporaire
    fake_file = tmp_path / "favorites.json"

    with (
        patch(
            "projet.functions.requests.get",
            side_effect=[fake_response, mock_information],
        ),
        patch("projet.functions.FAVORITES_FILE", fake_file),
    ):
        favorite_add(10)

    with fake_file.open("r", encoding="utf-8") as file:
        result = json.load(file)

    assert "Rihour" in result
    assert result["Rihour"]["station_id"] == "10"


def test_favorite_delete(tmp_path):
    fake_favorites = {
        "Rue de Gand": {
            "station_id": "30",
            "num_bikes_available": 5,
            "vehicle_types_available": [{"count": 5, "vehicle_type_id": "bike"}],
            "num_docks_available": 14,
            "is_installed": True,
            "is_renting": True,
            "is_returning": True,
            "last_reported": 1796294329,
        }
    }

    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.json.return_value = fake_favorites

    fake_file = tmp_path / "favorites.json"

    with fake_file.open("w", encoding="utf-8") as file:
        json.dump(fake_favorites, file)

    with patch("projet.functions.FAVORITES_FILE", fake_file):
        favorite_delete(30)

    with fake_file.open("r", encoding="utf-8") as file:
        # on lit les deux premiers caractères, si on a {}
        # ça veut dire que le favorite a été delete et que le
        # dico du fichier json est vide
        characters = file.read(2)
        assert characters == "{}"


def test_favorite_delete_not_found(tmp_path):
    fake_favorites = {
        "Rue de Gand": {
            "station_id": "30",
            "num_bikes_available": 5,
            "vehicle_types_available": [{"count": 5, "vehicle_type_id": "bike"}],
            "num_docks_available": 14,
            "is_installed": True,
            "is_renting": True,
            "is_returning": True,
            "last_reported": 1796294329,
        }
    }
    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.json.return_value = fake_favorites

    fake_file = tmp_path / "favorites.json"

    with fake_file.open("w", encoding="utf-8") as file:
        json.dump(fake_favorites, file)

    with patch("projet.functions.FAVORITES_FILE", fake_file):
        # on vérifie qu'il raise l'erreur ValueError avec le message attendu
        # quand la station n'est pas dans les favoris
        with pytest.raises(ValueError) as excinfo:
            favorite_delete(40)

        assert "Station absente du fichier favorites.json" in str(excinfo.value)


def test_favorite_delete_vide(tmp_path, caplog):
    caplog.set_level("INFO", logger="projet.functions")
    fake_favorites = {}

    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.json.return_value = fake_favorites

    fake_file = tmp_path / "favorites.json"

    with fake_file.open("w", encoding="utf-8") as file:
        json.dump(fake_favorites, file)

    with patch("projet.functions.FAVORITES_FILE", fake_file):
        favorite_delete(30)
        assert "Aucun favori n'existe pour le moment." in caplog.text


def test_refresh(tmp_path):
    data_dir = tmp_path / ".local" / "share" / "velo"
    data_dir.mkdir(parents=True)

    fake_data = [
        {
            "last_updated": 1796294329,
            "data": {
                "stations": [
                    {"station_id": "1", "name": "Rihour"},
                    {"station_id": "2", "name": "République"},
                ]
            },
        },
        {
            "last_updated": 1796294329,
            "data": {"name": "V'Lille"},
        },
        {
            "last_updated": 1796294329,
            "data": {"vehicle_types": []},
        },
    ]

    fake_responses = []

    for data in fake_data:
        response = Mock()
        response.status_code = 200
        response.raise_for_status.return_value = None
        response.json.return_value = data
        response.content = json.dumps(data).encode("utf-8")
        fake_responses.append(response)

    with (
        patch("projet.functions.Path.home", return_value=tmp_path),
        patch(
            "projet.functions.requests.get",
            side_effect=fake_responses,
        ) as mock_get,
        patch(
            "projet.functions.FAVORITES_FILE",
            tmp_path / "favorites.json",
        ),
    ):
        refresh()

    # Vérifie les trois appels à l'API
    assert mock_get.call_count == 3

    # Vérifie les fichiers créés
    assert (data_dir / "station_information.json").exists()
    assert (data_dir / "system_information.json").exists()
    assert (data_dir / "vehicle_types.json").exists()

    # Vérifie le contenu du fichier des stations
    with open(
        data_dir / "station_information.json",
        encoding="utf-8",
    ) as file:
        result = json.load(file)

    assert len(result["data"]["stations"]) == 2
    assert result["data"]["stations"][0]["name"] == "Rihour"

    # Vérifie le contenu du fichier système
    with open(
        data_dir / "system_information.json",
        encoding="utf-8",
    ) as file:
        result = json.load(file)

    assert result["data"]["name"] == "V'Lille"

    # Vérifie le contenu du fichier des types de véhicules
    with open(
        data_dir / "vehicle_types.json",
        encoding="utf-8",
    ) as file:
        result = json.load(file)

    assert result["data"]["vehicle_types"] == []


def test_velo_status(tmp_path):
    data_dir = tmp_path / ".local" / "share" / "velo"
    data_dir.mkdir(parents=True)

    fake_information = {
        "data": {
            "stations": [
                {"station_id": "1", "name": "Rihour"},
                {"station_id": "2", "name": "République"},
                {"station_id": "3", "name": "Lille Flandres"},
            ]
        }
    }

    fake_status = {
        "data": {
            "stations": [
                {
                    "station_id": "1",
                    "num_bikes_available": 5,
                    "num_docks_available": 10,
                    "is_installed": True,
                    "is_renting": True,
                    "is_returning": True,
                },
                {
                    "station_id": "2",
                    "num_bikes_available": 0,
                    "num_docks_available": 15,
                    "is_installed": True,
                    "is_renting": True,
                    "is_returning": True,
                },
                {
                    "station_id": "3",
                    "num_bikes_available": 8,
                    "num_docks_available": 0,
                    "is_installed": False,
                    "is_renting": True,
                    "is_returning": True,
                },
            ]
        }
    }

    # Crée le fichier des informations des stations
    with open(
        data_dir / "station_information.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(fake_information, file)

    # Simule la réponse de l'API
    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.raise_for_status.return_value = None
    fake_response.content = json.dumps(fake_status).encode("utf-8")

    with (
        patch("projet.functions.Path.home", return_value=tmp_path),
        patch(
            "projet.functions.requests.get",
            return_value=fake_response,
        ) as mock_get,
    ):
        result = velo_status()

    # Vérifie l'appel API
    mock_get.assert_called_once_with(
        "https://media.ilevia.fr/opendata/station_status.json",
        timeout=15,
    )

    # Vérifie la création du fichier des statuts
    assert (data_dir / "station_status.json").exists()

    # Vérifie le nombre total de stations
    assert result["total_stations"] == 3

    # Vérifie les stations en service et hors service
    assert result["en_service"] == 2
    assert result["hors_service"] == 1

    # Vérifie les stations vides et pleines
    assert result["vides"] == 1
    assert result["pleines"] == 1

    # Vérifie le nombre de vélos et de places disponibles
    assert result["velos_disponibles"] == 13
    assert result["places_libres"] == 25

    # Vérifie le taux de remplissage
    assert result["taux_remplissage"] == 34

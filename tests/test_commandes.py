import json
from unittest.mock import Mock, patch

import pytest

from projet.functions import (
    favorite_add,
    favorite_delete,
    favorite_state,
    station_list,
    station_search,
)


@pytest.fixture()
def test_station_list(caplog):
    """
    caplog va capturer caplog (donc ce qui sort dans le logger) ce qui va permettre de regarder
    si ce qui est capturé est bien ce qui est attendu par l'appel
    """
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


@pytest.fixture()
def test_station_search(caplog):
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


def test_refresh():
    # je n'ai strictement aucune idée de comment tester le refresh tel qu'il est
    pass


def test_status():
    # aucune idée non plus je le cache pas
    pass


@pytest.fixture()
def test_favorite_state(caplog):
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

    favorite_state()

    assert "ID    Station               Vélos  Places" in caplog.text
    assert "030   Rue de Gand" in caplog.text


@pytest.fixture()
def test_favorite_state_vide(caplog):
    fake_data = {}

    fake_response = Mock()
    fake_response.status_code = 200
    fake_response.json.return_value = fake_data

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


def test_favorite_delete_vide(tmp_path):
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


def test_alerts(caplog):
    pass


def test_dashboard():
    pass

from unittest.mock import Mock, patch
import pytest, json
from unittest.mock import patch, Mock

from projet.functions import (
    favorite_state,
    favorite_add,
    station_list,
    station_search,
)


def test_station_list(capsys):
    """
    capsys va capturer stdout (donc la sortie des print) ce qui va permettre de regarder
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

    captured = capsys.readouterr()

    assert "ID     Station" in captured.out
    assert "001    Rihour" in captured.out
    assert "100    Saint Maur" in captured.out


def test_station_search(capsys):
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

    captured = capsys.readouterr()

    assert "ID     Station" in captured.out
    assert "001    Rihour" in captured.out


def test_refresh():
    # je n'ai strictement aucune idée de comment tester le refresh tel qu'il est
    pass


def test_velo_status():
    pass


def test_favorite_state(capsys):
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
    captured = capsys.readouterr()

    assert "ID    Station               Vélos  Places" in captured.out
    assert "030   Rue de Gand" in captured.out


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


def test_favorite_delete():
    pass


def test_alerts():
    pass


def test_dashboard():
    pass

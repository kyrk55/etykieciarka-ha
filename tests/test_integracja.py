import base64
import io

from PIL import Image

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.etykieciarka.const import DOMAIN


async def _dodaj(hass, drukarka):
    wynik = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert wynik["type"] == "menu"
    wynik = await hass.config_entries.flow.async_configure(wynik["flow_id"], {"next_step_id": "reczny"})
    assert wynik["step_id"] == "reczny"
    wynik = await hass.config_entries.flow.async_configure(
        wynik["flow_id"], {"adres": "127.0.0.1", "port": drukarka.port, "nazwa": "Testowa"}
    )
    assert wynik["type"] == "create_entry", wynik
    await hass.async_block_till_done()
    return wynik["result"]


async def test_flow_zly_adres(hass: HomeAssistant, socket_enabled):
    wynik = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    wynik = await hass.config_entries.flow.async_configure(wynik["flow_id"], {"next_step_id": "reczny"})
    wynik = await hass.config_entries.flow.async_configure(
        wynik["flow_id"], {"adres": "127.0.0.1", "port": 1, "nazwa": ""}
    )
    assert wynik["type"] == "form"
    assert wynik["errors"] == {"base": "brak_polaczenia"}


async def test_calosc(hass: HomeAssistant, hass_ws_client, drukarka):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "homeassistant", {})
    wpis = await _dodaj(hass, drukarka)

    stan = hass.states.get("sensor.testowa_status")
    assert stan is not None, [s.entity_id for s in hass.states.async_all()]
    assert stan.state == "gotowa do pracy"
    assert hass.states.get("button.testowa_kalibracja") is not None

    # drukarka bez obslugi statusu po LAN: sensor pokazuje sama dostepnosc
    drukarka.status = False
    await hass.services.async_call("homeassistant", "update_entity", {"entity_id": "sensor.testowa_status"}, blocking=True)
    assert hass.states.get("sensor.testowa_status").state == "dostępna"
    assert hass.states.get("sensor.testowa_status").attributes["status_obslugiwany"] is False

    # zalegly tekst w buforze drukarki nie moze byc brany za status
    drukarka.smieci = b"XD81-model\r"
    await hass.services.async_call("homeassistant", "update_entity", {"entity_id": "sensor.testowa_status"}, blocking=True)
    assert hass.states.get("sensor.testowa_status").state == "dostępna"
    drukarka.smieci = b""
    drukarka.status = True

    klient = await hass_ws_client(hass)

    await klient.send_json({"id": 1, "type": "etykieciarka/start"})
    start = (await klient.receive_json())["result"]
    assert start["drukarki"][0]["entry_id"] == wpis.entry_id
    assert start["szablony"], "brak szablonu przykladowego"
    assert "(wbudowana)" in start["czcionki"]

    await klient.send_json({"id": 2, "type": "etykieciarka/szablon", "szablon_id": start["szablony"][0]["id"]})
    odp = await klient.receive_json()
    assert odp["success"], odp
    szablon = odp["result"]["szablon"]

    # obraz po referencji
    obraz = Image.new("RGB", (120, 60), "gray")
    bufor = io.BytesIO()
    obraz.save(bufor, "PNG")
    await klient.send_json({"id": 3, "type": "etykieciarka/obraz",
                            "dane": "data:image/png;base64," + base64.b64encode(bufor.getvalue()).decode()})
    odp = await klient.receive_json()
    assert odp["success"], odp
    assert odp["result"]["rozmiar"] == [120, 60]
    szablon["elementy"].append({"typ": "obraz", "x_mm": 30, "y_mm": 3, "szer_mm": 20, "wys_mm": 10,
                                "dane_ref": odp["result"]["dane_ref"], "metoda_obrazu": "Atkinson"})
    szablon["elementy"].append({"typ": "tekst", "tresc": "Klient {klient}", "x_mm": 3, "y_mm": 36,
                                "pismo_mm": 3, "czcionka": "(wbudowana)"})

    await klient.send_json({"id": 4, "type": "etykieciarka/podglad", "szablon": szablon,
                            "zmienne": {"klient": "Kowalski"}})
    odp = await klient.receive_json()
    assert odp["success"], odp
    assert odp["result"]["szer"] == 456 and odp["result"]["wys"] == 344
    assert len(odp["result"]["obrysy"]) == len(szablon["elementy"])

    await klient.send_json({"id": 5, "type": "etykieciarka/szablon/zapisz", "szablon_id": None,
                            "szablon": dict(szablon, nazwa="Mój szablon")})
    odp = await klient.receive_json()
    assert odp["success"], odp
    nowy_id = odp["result"]["id"]
    zapisany = hass.data[DOMAIN]["magazyn"].szablony[nowy_id]
    assert zapisany["nazwa"] == "Mój szablon"
    assert zapisany["elementy"][-2]["dane"], "obraz nie zostal rozwiniety z referencji"
    assert "dane_ref" not in zapisany["elementy"][-2]

    await klient.send_json({"id": 6, "type": "etykieciarka/drukuj", "szablon": szablon, "kopie": 3})
    odp = await klient.receive_json()
    assert odp["success"], odp
    assert odp["result"]["zadan"] == 3  # szablon ma {nr}, wiec 3 osobne zadania
    assert drukarka.odebrane.count(b"PRINT 1,1") == 3
    assert b"BITMAP 0,0,57,344,0," in drukarka.odebrane
    assert b'BARCODE 24,192,"128",96,1,0,2,4,"000001"' in drukarka.odebrane
    assert b'"000003"' in drukarka.odebrane

    await klient.send_json({"id": 7, "type": "etykieciarka/diagnostyka"})
    odp = await klient.receive_json()
    assert odp["success"], odp
    assert odp["result"]["Model"] == "XP-TEST"

    # uslugi
    drukarka.odebrane.clear()
    await hass.services.async_call(DOMAIN, "drukuj", {"szablon": "mój szablon", "kopie": 1}, blocking=True)
    assert b"PRINT 1,1" in drukarka.odebrane

    drukarka.odebrane.clear()
    odpowiedz = await hass.services.async_call(
        DOMAIN, "drukuj_tekst", {"tekst": "<b>Hej</b> {x}", "zmienne": {"x": "1"}, "kopie": 2},
        blocking=True, return_response=True,
    )
    assert odpowiedz["zadan"] == 1
    assert b"PRINT 2,1" in drukarka.odebrane

    drukarka.odebrane.clear()
    await hass.services.async_call("button", "press", {"entity_id": "button.testowa_kalibracja"}, blocking=True)
    assert b"GAPDETECT" in drukarka.odebrane

    # opcje
    wynik = await hass.config_entries.options.async_init(wpis.entry_id)
    assert wynik["type"] == "form"
    wynik = await hass.config_entries.options.async_configure(
        wynik["flow_id"],
        {"adres": "127.0.0.1", "port": drukarka.port, "szer_mm": 40, "wys_mm": 30, "przerwa_mm": 3,
         "dpi": 203, "gestosc": 10, "predkosc": 3, "kierunek": "0", "interwal": 30,
         "github_url": "https://github.com/kyrk55/etykieciarka-ha/tree/main/szablony", "github_token": ""},
    )
    assert wynik["type"] == "create_entry", wynik
    await hass.async_block_till_done()
    domyslny = hass.data[DOMAIN]["drukarki"][wpis.entry_id].szablon_domyslny()
    assert domyslny["etykieta"]["szer_mm"] == 40 and domyslny["wydruk"]["kierunek"] == "0"

    assert await hass.config_entries.async_unload(wpis.entry_id)


async def test_szukaj(hass: HomeAssistant, drukarka):
    wynik = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    wynik = await hass.config_entries.flow.async_configure(wynik["flow_id"], {"next_step_id": "szukaj"})
    assert wynik["step_id"] == "szukaj"
    wynik = await hass.config_entries.flow.async_configure(
        wynik["flow_id"], {"port": drukarka.port, "podsieci": "127.0.0.1/32"}
    )
    assert wynik["step_id"] == "wybor", wynik
    wynik = await hass.config_entries.flow.async_configure(
        wynik["flow_id"], {"urzadzenie": "127.0.0.1", "po_nazwie": False, "nazwa": "Znaleziona"}
    )
    assert wynik["type"] == "create_entry"
    assert wynik["data"]["adres"] == "127.0.0.1"


def test_zamienniki_czcionek(tmp_path):
    """Nazwy czcionek Windows trafiaja na zamienniki o tej samej metryce."""
    from custom_components.etykieciarka import rdzen

    katalog = tmp_path / "pobrane"
    katalog.mkdir()
    zrodlo = rdzen._sciezka_czcionki("DejaVuSans") or rdzen._sciezka_czcionki("(wbudowana)")
    if zrodlo is None:
        import pytest

        pytest.skip("brak czcionki testowej w systemie")
    for plik in ("Carlito-Regular.ttf", "Carlito-Bold.ttf"):
        (katalog / plik).write_bytes(open(zrodlo.partition("#")[0], "rb").read())
    rdzen.ustaw_katalogi_czcionek([str(tmp_path)])
    try:
        assert rdzen._sciezka_czcionki("calibri").endswith("Carlito-Regular.ttf")
        assert rdzen._sciezka_czcionki("Calibri").endswith("Carlito-Regular.ttf")
        assert rdzen.wariant_czcionki("calibri", True, False) == ("calibrib", False, False)
        assert "calibri" in rdzen.lista_czcionek()
        assert rdzen.brakujace_zamienniki(str(katalog)) and "Carlito-Regular.ttf" not in rdzen.brakujace_zamienniki(str(katalog))
    finally:
        rdzen.ustaw_katalogi_czcionek([])
